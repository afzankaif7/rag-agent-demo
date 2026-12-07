# from contextlib import asynccontextmanager

# from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
# from pydantic import BaseModel, Field

# from . import config
# from .agent import RagAgent
# from .rag import VectorStore

# state: dict = {}


# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     state["store"] = VectorStore()
#     state["agent"] = RagAgent(state["store"])
#     yield


# app = FastAPI(title="RAG Agent", version="1.0.0", lifespan=lifespan)


# def auth(x_api_key: str = Header(default="")):
#     if config.APP_API_KEY and x_api_key != config.APP_API_KEY:
#         raise HTTPException(status_code=401, detail="Invalid API key")


# class Turn(BaseModel):
#     role: str = Field(pattern="^(user|assistant)$")
#     content: str


# class ChatRequest(BaseModel):
#     question: str = Field(min_length=1, max_length=2000)
#     history: list[Turn] = []


# @app.get("/health")
# def health():
#     return {"status": "ok", "chunks": len(state["store"].chunks) if "store" in state else 0}


# @app.post("/ingest", dependencies=[Depends(auth)])
# def ingest(file: UploadFile = File(...)):
#     if not file.filename.lower().endswith((".pdf", ".txt", ".md")):
#         raise HTTPException(400, "Only .pdf, .txt, .md supported")
#     n = state["store"].add_document(file.filename, file.file.read())
#     if n == 0:
#         raise HTTPException(422, "No text could be extracted")
#     return {"filename": file.filename, "chunks_added": n}


# @app.get("/documents", dependencies=[Depends(auth)])
# def documents():
#     return state["store"].sources()


# @app.post("/chat", dependencies=[Depends(auth)])
# def chat(req: ChatRequest):
#     history = [t.model_dump() for t in req.history[-6:]]
#     return state["agent"].chat(req.question, history)








from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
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


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>RAG Agent</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body { font-family: system-ui, sans-serif; max-width: 720px; margin: 2rem auto; padding: 0 1rem; background: #f9fafb; color: #111827; }
            .card { background: white; padding: 1.25rem; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); margin-bottom: 1rem; }
            input, button { padding: 0.6rem; border-radius: 6px; border: 1px solid #d1d5db; font-size: 0.95rem; }
            button { background: #2563eb; color: white; border: none; cursor: pointer; font-weight: 500; }
            button:hover { background: #1d4ed8; }
            #chat-box { height: 320px; overflow-y: auto; border: 1px solid #e5e7eb; padding: 1rem; border-radius: 6px; margin-bottom: 0.75rem; background: #fff; }
            .msg { margin-bottom: 0.75rem; line-height: 1.4; }
            .user { color: #1d4ed8; font-weight: 600; }
            .bot { color: #111827; }
            .row { display: flex; gap: 0.5rem; }
            .row input[type="text"] { flex: 1; }
        </style>
    </head>
    <body>
        <h2>RAG Knowledge Base Agent</h2>
        <div class="card">
            <label><strong>API Key</strong> (if required):</label><br><br>
            <input type="password" id="apiKey" placeholder="Enter APP_API_KEY" style="width: 100%; box-sizing: border-box;">
        </div>
        <div class="card">
            <strong>1. Upload Document (.pdf, .txt, .md)</strong><br><br>
            <div class="row">
                <input type="file" id="fileInput" accept=".pdf,.txt,.md">
                <button onclick="uploadFile()">Upload</button>
            </div>
            <p id="uploadStatus" style="font-size: 0.9rem; color: #4b5563;"></p>
        </div>
        <div class="card">
            <strong>2. Ask a Question</strong><br><br>
            <div id="chat-box"></div>
            <div class="row">
                <input type="text" id="question" placeholder="Ask something about your documents..." onkeydown="if(event.key==='Enter') sendMessage()">
                <button onclick="sendMessage()">Send</button>
            </div>
        </div>
        <script>
            let history = [];
            const headers = () => ({ 'x-api-key': document.getElementById('apiKey').value });

            async function uploadFile() {
                const file = document.getElementById('fileInput').files[0];
                if (!file) return alert('Select a file first.');
                const status = document.getElementById('uploadStatus');
                status.innerText = 'Uploading...';
                const form = new FormData();
                form.append('file', file);
                const res = await fetch('/ingest', { method: 'POST', headers: headers(), body: form });
                const data = await res.json();
                status.innerText = res.ok ? `Added ${data.chunks_added} chunks from ${data.filename}` : `Error: ${data.detail}`;
            }

            async function sendMessage() {
                const input = document.getElementById('question');
                const q = input.value.trim();
                if (!q) return;
                input.value = '';
                const box = document.getElementById('chat-box');
                box.innerHTML += `<div class="msg"><span class="user">You:</span> ${q}</div>`;
                box.scrollTop = box.scrollHeight;

                const res = await fetch('/chat', {
                    method: 'POST',
                    headers: { ...headers(), 'Content-Type': 'application/json' },
                    body: JSON.stringify({ question: q, history })
                });
                const data = await res.json();
                if (res.ok) {
                    box.innerHTML += `<div class="msg"><span class="bot"><strong>Agent:</strong></span> ${data.answer}</div>`;
                    history.push({ role: 'user', content: q }, { role: 'assistant', content: data.answer });
                } else {
                    box.innerHTML += `<div class="msg" style="color:red;">Error: ${data.detail}</div>`;
                }
                box.scrollTop = box.scrollHeight;
            }
        </script>
    </body>
    </html>
    """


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

