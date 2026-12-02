#!/usr/bin/env python3
"""deepai-bridge — a bare OpenAI-compatible bridge for DeepAI Code.

Bring your own DeepAI account: set DEEPAI_API_KEY to the API key from your
own DeepAI Code app, run this bridge, then point any OpenAI-compatible
client at http://127.0.0.1:18630/v1 with any (or your configured) key.

The bridge is a transparent pass-through. DeepAI Code's API authenticates
with an `Api-Key` header plus the client-lane header
`X-DeepAI-Code-Theos`; the bridge adds those two headers and forwards
everything else — request bodies, streaming, status codes and error
bodies — unchanged.

Deliberate scope: ONE key (yours), no rotation, no proxy support, no
account tooling. It is a client adapter, nothing more.

Config (environment):
  DEEPAI_API_KEY   required — your own DeepAI Code API key
  BRIDGE_API_KEY   optional — if set, /v1/* requires `Authorization: Bearer <this>`
  PORT             listen port (default 18630)
  DEEPAI_BASE_URL  upstream base (default https://api.deepai.org/deepai_code)
"""
import hmac
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

DEEPAI_API_KEY = os.environ.get("DEEPAI_API_KEY", "").strip()
BRIDGE_API_KEY = os.environ.get("BRIDGE_API_KEY", "").strip()
BASE_URL = os.environ.get("DEEPAI_BASE_URL", "https://api.deepai.org/deepai_code").rstrip("/")
THEOS = "8"  # DeepAI Code client-lane version header

# Fallback model list (the DeepAI Code free catalog) used only when the
# upstream /models call fails; normally /v1/models is proxied live.
FALLBACK_MODELS = [
    "glm-5.3-flash",
    "deepseek-v4.1-flash",
    "mimo-2.6-flash",
    "mimo-2.6-pro",
    "qwen-3.8-flash",
    "minimax-m3.1-flash",
    "claude-haiku-5-5",
    "gpt-6-luna",
    "muse-ember",
    "glyph-cluster",
    "deepai-cyber",
    "ergo-1.0",
]

app = FastAPI(title="deepai-bridge", docs_url=None, redoc_url=None)

# trust_env=False: no proxy is ever taken from the environment. This bridge
# talks to DeepAI directly from wherever you run it.
client = httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(600.0, connect=30.0))


def upstream_headers() -> dict:
    return {
        "Api-Key": DEEPAI_API_KEY,
        "X-DeepAI-Code-Theos": THEOS,
        "Content-Type": "application/json",
    }


def authorized(req: Request) -> bool:
    if not BRIDGE_API_KEY:
        return True
    auth = req.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    return hmac.compare_digest(token, BRIDGE_API_KEY)


def auth_error() -> JSONResponse:
    return JSONResponse(
        {"error": {"message": "Invalid bridge API key.", "type": "invalid_request_error", "code": "invalid_api_key"}},
        status_code=401,
    )


@app.get("/")
async def root():
    return {"service": "deepai-bridge", "upstream": BASE_URL, "key_configured": bool(DEEPAI_API_KEY)}


@app.get("/v1/models")
async def models(req: Request):
    if not authorized(req):
        return auth_error()
    ids = []
    if DEEPAI_API_KEY:
        try:
            r = await client.get(BASE_URL + "/models", headers=upstream_headers())
            if r.status_code == 200:
                # Upstream answers {"models": [{"id": ...}, ...]} — normalize
                # it into the OpenAI list shape.
                upstream = r.json()
                entries = upstream.get("models") or upstream.get("data") or []
                ids = [e["id"] for e in entries if isinstance(e, dict) and e.get("id")]
        except Exception:
            ids = []  # fall through to the built-in list
    if not ids:
        ids = FALLBACK_MODELS
    return {
        "object": "list",
        "data": [{"id": m, "object": "model", "owned_by": "deepai"} for m in ids],
    }


@app.post("/v1/chat/completions")
async def chat_completions(req: Request):
    if not authorized(req):
        return auth_error()
    if not DEEPAI_API_KEY:
        return JSONResponse(
            {"error": {"message": "DEEPAI_API_KEY is not configured on this bridge.", "type": "server_error", "code": "no_upstream_key"}},
            status_code=503,
        )
    try:
        payload = await req.json()
    except Exception:
        return JSONResponse(
            {"error": {"message": "Request body must be JSON.", "type": "invalid_request_error", "code": "bad_json"}},
            status_code=400,
        )
    stream = bool(payload.get("stream"))
    if not stream:
        r = None
        last_exc = None
        # One retry when the connection drops before any response arrives
        # (the upstream occasionally closes non-stream requests); a request
        # that got a response — even an error — is never retried.
        for _attempt in range(2):
            try:
                r = await client.post(BASE_URL + "/chat/completions", headers=upstream_headers(), json=payload)
                break
            except (httpx.RemoteProtocolError, httpx.ConnectError) as e:
                last_exc = e
                r = None
            except Exception as e:
                last_exc = e
                break
        if r is None:
            return JSONResponse(
                {"error": {"message": "Upstream unreachable: %s" % str(last_exc)[:160], "type": "server_error", "code": "upstream_unreachable"}},
                status_code=502,
            )
        return Response(content=r.content, status_code=r.status_code, media_type="application/json")

    async def gen():
        try:
            async with client.stream("POST", BASE_URL + "/chat/completions", headers=upstream_headers(), json=payload) as r:
                async for chunk in r.aiter_bytes():
                    yield chunk
        except Exception:
            return

    return StreamingResponse(gen(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "18630")))
