"""Tool-calling agent: the LLM decides when to search the knowledge base or use a calculator."""
import ast
import json
import operator as op

from groq import Groq

from . import config

SYSTEM_PROMPT = (
    "You are a helpful assistant that answers questions using a private knowledge base.\n"
    "- For any factual question about the documents, call search_knowledge_base first.\n"
    "- You may search multiple times with different queries.\n"
    "- Use calculator for arithmetic.\n"
    "- Answer ONLY from retrieved context. If it is not there, say you could not find it.\n"
    "- Cite sources like [filename] after the claims they support."
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": "Semantic search over the uploaded documents. Returns the most relevant passages.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Evaluate an arithmetic expression, e.g. '(12.5 * 4) / 3'.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
]

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.Pow: op.pow, ast.Mod: op.mod, ast.USub: op.neg}


def safe_eval(expr: str) -> float:
    """Arithmetic only: never use eval() on LLM output."""
    def _ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](_ev(n.left), _ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](_ev(n.operand))
        raise ValueError("unsupported expression")
    return _ev(ast.parse(expr, mode="eval").body)


class RagAgent:
    def __init__(self, store):
        self.store = store
        self.client = Groq(api_key=config.GROQ_API_KEY)

    def _run_tool(self, name: str, args: dict, used_sources: dict) -> str:
        if name == "search_knowledge_base":
            hits = self.store.search(args.get("query", ""))
            if not hits:
                return "No relevant passages found."
            for h in hits:
                used_sources[h["id"]] = {"source": h["source"], "score": round(h["score"], 3), "text": h["text"][:300]}
            return "\n\n".join(f"[{h['source']}] {h['text']}" for h in hits)
        if name == "calculator":
            try:
                return str(safe_eval(args.get("expression", "")))
            except Exception as e:
                return f"Error: {e}"
        return f"Unknown tool {name}"

    def chat(self, question: str, history: list[dict] | None = None) -> dict:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *(history or []),
                    {"role": "user", "content": question}]
        used_sources: dict = {}
        trace: list[dict] = []

        for _ in range(config.MAX_AGENT_STEPS):
            resp = self.client.chat.completions.create(
                model=config.GROQ_MODEL, messages=messages, tools=TOOLS,
                tool_choice="auto", temperature=0.1, max_tokens=800,
            )
            msg = resp.choices[0].message
            if not msg.tool_calls:
                return {"answer": msg.content, "sources": list(used_sources.values()), "trace": trace}

            messages.append({
                "role": "assistant", "content": msg.content or "",
                "tool_calls": [{"id": t.id, "type": "function",
                                "function": {"name": t.function.name, "arguments": t.function.arguments}}
                               for t in msg.tool_calls],
            })
            for t in msg.tool_calls:
                args = json.loads(t.function.arguments or "{}")
                result = self._run_tool(t.function.name, args, used_sources)
                trace.append({"tool": t.function.name, "args": args})
                messages.append({"role": "tool", "tool_call_id": t.id, "content": result})

        return {"answer": "I couldn't finish within the step limit. Try a more specific question.",
                "sources": list(used_sources.values()), "trace": trace}
