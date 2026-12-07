# RAG Agent on AWS

A tool-calling RAG agent. Upload PDFs/text, then chat; the LLM decides when to search the knowledge base or use a calculator, and answers with citations.

## Architecture
Client -> **AWS Lambda** (FastAPI in a Docker image from **ECR**, public Function URL)
 - Embeddings: fastembed (BAAI/bge-small, ONNX, runs in-container, no API cost)
 - Vector search: FAISS, index persisted to **S3** (Lambda disk is ephemeral)
 - LLM + tool calling: Groq (GPT-OSS 120B)
 - Config/keys: Lambda environment variables; least-privilege **IAM** role (S3 only)

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill GROQ_API_KEY
export $(grep -v '^#' .env | xargs)
uvicorn app.main:app --reload
```
Open http://localhost:8000/docs, then:
```bash
curl -F "file=@sample_docs/company_policy.md" -H "x-api-key: $APP_API_KEY" localhost:8000/ingest
curl -X POST localhost:8000/chat -H "x-api-key: $APP_API_KEY" -H "Content-Type: application/json" \
  -d '{"question":"How many sick leave days do I get, and what if I take 5 days in a row?"}'
```
Tests: `pytest -q`

## Deploy
```bash
aws configure
export GROQ_API_KEY=... APP_API_KEY=... && ./deploy.sh   # in Git Bash
```
Remove everything with `./teardown.sh`.
