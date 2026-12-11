"""Local OpenAI-compatible /v1/embeddings + NVIDIA-style /v1/ranking for Auto Ontology.
Vectors are zero-padded to 2048 dims (Auto Ontology's fixed column size); padding keeps cosine similarity unchanged."""
import os
import json, time, httpx
from fastapi import FastAPI, Request
from fastapi.responses import Response, StreamingResponse
from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder

DIM = 2048
EMB = TextEmbedding(os.environ.get("EMB_MODEL", "BAAI/bge-base-en-v1.5"))
RR = TextCrossEncoder(os.environ.get("RR_MODEL", "BAAI/bge-reranker-base"))
app = FastAPI()

@app.post("/v1/embeddings")
async def embeddings(req: Request):
    b = await req.json()
    inp = b["input"] if isinstance(b["input"], list) else [b["input"]]
    data = []
    for i, v in enumerate(EMB.embed(inp)):
        v = list(map(float, v)); v += [0.0] * (DIM - len(v))
        data.append({"object": "embedding", "index": i, "embedding": v})
    return {"object": "list", "data": data, "model": b.get("model"), "usage": {"prompt_tokens": 0, "total_tokens": 0}}

@app.post("/v1/ranking")
async def ranking(req: Request):
    b = await req.json()
    q = b["query"]["text"]; docs = [p["text"] for p in b["passages"]]
    scores = list(RR.rerank(q, docs))
    return {"rankings": sorted(({"index": i, "logit": float(s)} for i, s in enumerate(scores)), key=lambda r: -r["logit"])}

@app.get("/health")
def health(): return {"ok": True}


# Chat: forward to Anthropic's OpenAI-compatible endpoint. Auto Ontology only treats a model as Claude (ChatOpenAI +
# tool-calling structured output) when its name has an aws/ / openai/ prefix, so strip that prefix here.
# The caller's Authorization header (its REASONING_API_KEY) is passed through unchanged; nothing is stored.
LOG = open("chat_usage.jsonl", "a")
@app.post("/v1/chat/completions")
async def chat(req: Request):
    b = await req.json()
    b["model"] = b["model"].split("/")[-1]
    # gpt-* models go to OpenAI (the caller's key is passed through); everything else to Anthropic
    upstream = "https://api.openai.com/v1/chat/completions" if b["model"].startswith("gpt-") else "https://api.anthropic.com/v1/chat/completions"
    if b["model"].startswith("gpt-") and "max_tokens" in b:
        b["max_completion_tokens"] = b.pop("max_tokens")  # newer OpenAI models reject max_tokens
    if b["model"].startswith("gpt-"):
        # the same reasoning setting for every caller: gpt-6-luna only accepts function tools on chat completions with
        # reasoning off, so both tools run it with reasoning_effort "none"
        # gpt-6.2-sol has no "none"; its lowest setting is "low" (again the same for both tools)
        b["reasoning_effort"] = "low" if b["model"].startswith("gpt-6.2-sol") else "none"
    b.pop("tool_choice", None) if b.get("tool_choice") is None else None
    t = time.time()
    hdr = {"authorization": req.headers.get("authorization", ""), "content-type": "application/json"}
    if b.get("stream"):
        b.setdefault("stream_options", {"include_usage": True})
        async def gen():
            async with httpx.AsyncClient(timeout=300) as c:
                async with c.stream("POST", upstream, json=b, headers=hdr) as r:
                    async for chunk in r.aiter_raw():
                        yield chunk
            LOG.write(json.dumps({"t": t, "s": round(time.time() - t, 2), "stream": True, "model": b["model"]}) + "\n"); LOG.flush()
        return StreamingResponse(gen(), media_type="text/event-stream")
    async with httpx.AsyncClient(timeout=300) as c:
        r = await c.post(upstream, json=b,
                         headers={"authorization": req.headers.get("authorization", ""), "content-type": "application/json"})
    try:
        u = r.json().get("usage") or {}
    except Exception:
        u = {}
    ua = req.headers.get("user-agent", "")
    rec = {"t": t, "s": round(time.time() - t, 2), "status": r.status_code, "model": b["model"], "usage": u,
           "src": "ao" if ("python" in ua.lower() or "openai/" in ua.lower()) else "vp", "ua": ua[:60]}
    if r.status_code >= 400:
        rec["error"] = r.text[:400]; rec["keys"] = sorted(k for k in b.keys() if k != "messages")
    LOG.write(json.dumps(rec) + "\n"); LOG.flush()
    return Response(r.content, status_code=r.status_code, media_type="application/json")
