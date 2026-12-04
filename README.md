<div align="center">

# 🌉 deepai-bridge

**A bare OpenAI-compatible bridge for DeepAI Code.**
*Bring your own key. Plug in any OpenAI client. Done.*

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![OpenAI-compatible](https://img.shields.io/badge/OpenAI-compatible-412991?logo=openai&logoColor=white)
![Single file](https://img.shields.io/badge/code-single%20file-success)
![BYOK](https://img.shields.io/badge/key-bring%20your%20own-orange)

</div>

---

## Why does this exist?

DeepAI Code's API doesn't speak the plain OpenAI client dialect:

- it authenticates with an **`Api-Key` header** — Bearer tokens are ignored, and
- it expects the client-lane header **`X-DeepAI-Code-Theos`**.

So off-the-shelf OpenAI clients can't talk to it directly. This bridge can:
it adds exactly those two headers and passes **everything else through
untouched** — request bodies, streaming, status codes, and error responses
arrive exactly as DeepAI sent them.

```
┌────────────────┐   OpenAI dialect    ┌───────────────┐   + Api-Key          ┌──────────────┐
│  your client   │ ──────────────────► │ deepai-bridge │ ───────────────────► │  DeepAI Code │
│ (any SDK / app)│ ◄────────────────── │   (app.py)    │ ◄─────────────────── │     API      │
└────────────────┘   OpenAI dialect    └───────────────┘   + Theos header     └──────────────┘
```

## ✨ Features

- 🔌 **Drop-in `/v1` API** — `/v1/models` and `/v1/chat/completions`, including SSE streaming
- 🪶 **Single file, three dependencies** — FastAPI + Uvicorn + httpx, nothing else
- 🔑 **Bring your own key** — one DeepAI account, yours; no pools, no rotation
- 🪞 **Transparent by design** — no prompt rewriting, no injected system messages, no hidden model swaps: the `model` field in every response is the model that actually served you
- 🛡️ **Optional bridge key** — lock the bridge itself behind a Bearer token if you expose it beyond localhost
- 🔁 **One honest retry** — if DeepAI drops a non-stream connection before answering, the bridge retries exactly once; a request that got a response is never retried

## 🚀 Quick start

```bash
git clone https://github.com/keicodex/deepai-bridge
cd deepai-bridge
pip install -r requirements.txt

DEEPAI_API_KEY=<your-deepai-code-key> python app.py
# → listening on http://127.0.0.1:18630
```

Call it with anything that speaks OpenAI:

```bash
curl http://127.0.0.1:18630/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'
```

…or the Python SDK:

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:18630/v1", api_key="anything")
print(client.chat.completions.create(
    model="ergo-1.0",
    messages=[{"role": "user", "content": "Hello!"}],
).choices[0].message.content)
```

## ⚙️ Configuration

| Env var           | Required | Default                              | Notes                                            |
| ----------------- | -------- | ------------------------------------ | ------------------------------------------------ |
| `DEEPAI_API_KEY`  | **yes**  | —                                    | API key from your own DeepAI Code account        |
| `BRIDGE_API_KEY`  | no       | —                                    | If set, `/v1/*` requires `Authorization: Bearer` |
| `PORT`            | no       | `18630`                              | Listen port                                      |
| `DEEPAI_BASE_URL` | no       | `https://api.deepai.org/deepai_code` | Upstream base URL                                |

## 📡 Endpoints

| Endpoint                 | What it does                                                                 |
| ------------------------ | ---------------------------------------------------------------------------- |
| `GET /`                  | Service info + whether an upstream key is configured                         |
| `GET /v1/models`         | The upstream catalog, normalized to the OpenAI list shape (built-in fallback list if upstream is unreachable) |
| `POST /v1/chat/completions` | Full pass-through — streaming and non-streaming, errors included          |

## 🤖 Models

Whatever your DeepAI Code account can serve. The free catalog at the time of
writing:

`deepseek-v4.1-flash` · `glm-5.3-flash` · `qwen-3.8-flash` · `mimo-2.6-flash` ·
`mimo-2.6-pro` · `minimax-m3.1-flash` · `claude-haiku-5-5` · `gpt-6-luna` ·
`muse-ember` · `glyph-cluster` · `deepai-cyber` · `ergo-1.0`

> 💡 Reasoning models can spend a small `max_tokens` budget entirely on
> reasoning and return empty content — give them room.

## 🚧 Scope — what this bridge deliberately is *not*

- ❌ **No proxy support.** It connects to DeepAI directly from wherever you run it (`trust_env=False`, on purpose).
- ❌ **No key pools or rotation.** One operator, one key.
- ❌ **No account tooling.** No signup automation, no harvesting, nothing but the adapter.
- ❌ **No opinion about your traffic.** It never edits a prompt or substitutes a model.

## 📝 Notes

- You are responsible for your own DeepAI account and for complying with DeepAI's terms of service.
- This project is not affiliated with DeepAI.
- Catalog changes happen upstream without notice — `GET /v1/models` is always the source of truth.

*This project was made using [REA Bridge](https://github.com/keicodex/rea-bridge).*
