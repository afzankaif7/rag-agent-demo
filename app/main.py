from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from . import config
from .agent import RagAgent
from .rag import VectorStore

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["store"] = VectorStore()
    state["agent"] = RagAgent(state["store"])
    yield


app = FastAPI(title="RAG Agent", version="1.0.0", lifespan=lifespan)


def auth(x_api_key: str = Header(default="")):
    if config.APP_API_KEY and x_api_key != config.APP_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")


class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = []


@app.get("/health")
def health():
    return {"status": "ok", "chunks": len(state["store"].chunks) if "store" in state else 0}


@app.post("/ingest", dependencies=[Depends(auth)])
def ingest(file: UploadFile = File(...)):
    if not file.filename.lower().endswith((".pdf", ".txt", ".md")):
        raise HTTPException(400, "Only .pdf, .txt, .md supported")
    n = state["store"].add_document(file.filename, file.file.read())
    if n == 0:
        raise HTTPException(422, "No text could be extracted")
    return {"filename": file.filename, "chunks_added": n}


@app.get("/documents", dependencies=[Depends(auth)])
def documents():
    return state["store"].sources()


@app.post("/chat", dependencies=[Depends(auth)])
def chat(req: ChatRequest):
    history = [t.model_dump() for t in req.history[-6:]]
    return state["agent"].chat(req.question, history)
