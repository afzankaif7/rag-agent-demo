import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
APP_API_KEY = os.getenv("APP_API_KEY", "")  # simple auth for the API; empty = open (local dev only)

EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
S3_BUCKET = os.getenv("S3_BUCKET", "")  # empty = local-only storage
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
DATA_DIR = os.getenv("DATA_DIR", "/tmp/rag-index")

CHUNK_WORDS = int(os.getenv("CHUNK_WORDS", "250"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "40"))
TOP_K = int(os.getenv("TOP_K", "4"))
MAX_AGENT_STEPS = int(os.getenv("MAX_AGENT_STEPS", "4"))
