"""Vector store: chunking -> embeddings (fastembed/ONNX) -> FAISS, persisted to S3."""
import io
import json
import os
import threading

import faiss
import numpy as np
from fastembed import TextEmbedding
from pypdf import PdfReader

from . import config

try:
    import boto3
except ImportError:  # pragma: no cover
    boto3 = None


def chunk_text(text: str, size: int = config.CHUNK_WORDS, overlap: int = config.CHUNK_OVERLAP):
    words = text.split()
    if not words:
        return []
    step = max(size - overlap, 1)
    return [" ".join(words[i:i + size]) for i in range(0, len(words), step)]


def extract_text(filename: str, data: bytes) -> str:
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    return data.decode("utf-8", errors="ignore")


class VectorStore:
    def __init__(self):
        self.lock = threading.Lock()
        self.embedder = TextEmbedding(model_name=config.EMBED_MODEL)
        self.dim = len(next(iter(self.embedder.embed(["warmup"]))))
        self.index = faiss.IndexFlatIP(self.dim)  # cosine similarity on normalised vectors
        self.chunks: list[dict] = []
        self.s3 = boto3.client("s3", region_name=config.AWS_REGION) if (config.S3_BUCKET and boto3) else None
        os.makedirs(config.DATA_DIR, exist_ok=True)
        self._load()

    # ---------- embeddings ----------
    def _embed(self, texts: list[str]) -> np.ndarray:
        vecs = np.array(list(self.embedder.embed(texts)), dtype="float32")
        faiss.normalize_L2(vecs)
        return vecs

    # ---------- persistence (App Runner disk is ephemeral, so S3 is the source of truth) ----------
    def _paths(self):
        return (os.path.join(config.DATA_DIR, "index.faiss"), os.path.join(config.DATA_DIR, "chunks.json"))

    def _load(self):
        idx_path, chunks_path = self._paths()
        if self.s3:
            for key, path in (("index/index.faiss", idx_path), ("index/chunks.json", chunks_path)):
                try:
                    self.s3.download_file(config.S3_BUCKET, key, path)
                except Exception:
                    return  # nothing stored yet
        if os.path.exists(idx_path) and os.path.exists(chunks_path):
            self.index = faiss.read_index(idx_path)
            with open(chunks_path) as f:
                self.chunks = json.load(f)

    def _save(self):
        idx_path, chunks_path = self._paths()
        faiss.write_index(self.index, idx_path)
        with open(chunks_path, "w") as f:
            json.dump(self.chunks, f)
        if self.s3:
            self.s3.upload_file(idx_path, config.S3_BUCKET, "index/index.faiss")
            self.s3.upload_file(chunks_path, config.S3_BUCKET, "index/chunks.json")

    # ---------- public API ----------
    def add_document(self, filename: str, data: bytes) -> int:
        text = extract_text(filename, data)
        pieces = chunk_text(text)
        if not pieces:
            return 0
        vecs = self._embed(pieces)
        with self.lock:
            start = len(self.chunks)
            self.index.add(vecs)
            self.chunks += [{"id": start + i, "source": filename, "text": t} for i, t in enumerate(pieces)]
            self._save()
            if self.s3:
                self.s3.put_object(Bucket=config.S3_BUCKET, Key=f"docs/{filename}", Body=data)
        return len(pieces)

    def search(self, query: str, k: int = config.TOP_K) -> list[dict]:
        if self.index.ntotal == 0:
            return []
        scores, ids = self.index.search(self._embed([query]), min(k, self.index.ntotal))
        return [{**self.chunks[i], "score": float(s)} for s, i in zip(scores[0], ids[0]) if i != -1]

    def sources(self) -> dict:
        counts: dict[str, int] = {}
        for c in self.chunks:
            counts[c["source"]] = counts.get(c["source"], 0) + 1
        return counts
