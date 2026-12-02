# AGENTS.md — working on deepai-bridge

Guidance for any AI agent (or human) maintaining this bridge. Read this before
touching code, config, or a running instance.

## What this is

A single-file FastAPI bridge (`app.py`) that adapts DeepAI Code's API to the
OpenAI client dialect. It holds **one** DeepAI API key — the operator's own —
adds the two headers DeepAI Code requires (`Api-Key` and
`X-DeepAI-Code-Theos`), and forwards everything else unchanged. Default bind
is `127.0.0.1:18630`.

## Hard rules

1. **Credentials never enter this repo, a log line, or a chat message.**
   `DEEPAI_API_KEY` and `BRIDGE_API_KEY` arrive via the environment only.
   There is no config file and there must never be one holding a key. Refer
   to keys by name, never by value. If a task seems to require printing a
   credential, the task is wrong — find another way.
2. **The bare scope is the product — defend it.** One key (the operator's
   own), no key pools, no rotation, **no proxy support**, no account
   tooling (no signup, no harvesting). `trust_env=False` on the HTTP client
   is deliberate: the bridge must never silently inherit a proxy from the
   environment. Changes that widen this scope are out of bounds by design,
   however reasonable they look.
3. **Transparency is a feature, not a bug.** The bridge never rewrites a
   prompt, injects a system message, or substitutes a model. Responses —
   including error bodies and the served `model` field — are forwarded
   as-is. Any change that hides what upstream actually did breaks the
   bridge's core promise.
4. **Verification standard: the served `model` field.** A model counts as
   working only when a chat completion returns HTTP 200 **and** the
   response `model` is that model's genuine upstream id. A 200 alone
   proves nothing: upstream has silently served a different model behind a
   retired slug before (the `solar-mini-4` slug answering with
   `zai/glm-5.3-flash`, observed 2026-12-02). Rule 3 exists so this check
   stays meaningful.
5. **Localhost by default.** `__main__` binds `127.0.0.1`. If an operator
   deliberately serves it wider, `BRIDGE_API_KEY` must be set — say so,
   don't silently allow an open relay holding someone's DeepAI key.
6. **The retry rule is exact: one retry, dropped connections only,
   non-stream only.** Retry a non-stream POST once when the connection
   dies before any response (`RemoteProtocolError` / `ConnectError`).
   Never retry after a response arrived, never retry streaming, never
   grow this into a retry loop.

## Architecture in 60 seconds

- `app.py` — everything: env config, auth check, the three endpoints, the
  one-retry non-stream forward, the SSE pass-through.
- Upstream base: `https://api.deepai.org/deepai_code`
  - `GET /models` — answers `{"models": [{"id", "name", "premier",
    "theosPerRequest", "contextWindow", ...}]}` (28 entries at last check,
    free + premier). The bridge normalizes this to the OpenAI
    `{"object": "list", "data": [{"id", ...}]}` shape.
  - `POST /chat/completions` — OpenAI-shaped already; forwarded verbatim.
- Auth contract (the whole reason this bridge exists): upstream ignores
  `Authorization: Bearer`; it wants `Api-Key: <key>` plus
  `X-DeepAI-Code-Theos: <lane version>`. The lane version is the `THEOS`
  constant in `app.py` — currently `"8"`.
- `FALLBACK_MODELS` — the free catalog, used only when upstream `/models`
  is unreachable or unparseable. Keep it in sync with the free tier; the
  live endpoint is the source of truth.

## Common tasks

**DeepAI ships a new client and requests start dying with 426**
The lane version moved. Update the `THEOS` constant to the new client's
version and re-verify per rule 4. (Precedent: lane `"4"` died with 426 when
the client moved on.)

**Add / refresh the fallback model list**
1. Read the live upstream catalog (`GET /models` with valid headers).
2. Copy the free entries (`premier: false`, `theosPerRequest: "0"`) into
   `FALLBACK_MODELS`.
3. The catalog changes without notice — models appear (`ergo-1.0`,
   2026-12-02) and vanish (`solar-mini-4`, same day). A stale fallback list
   is a cosmetic issue only; never present it as the live catalog.

**Diagnose a failure**
- `503 no_upstream_key` → `DEEPAI_API_KEY` not set in the bridge's
  environment. Not a code bug.
- `401` from the bridge itself → client didn't send the `BRIDGE_API_KEY`
  Bearer token (only when one is configured).
- Upstream `401 not_available` mentioning VPN → upstream refuses this
  host's egress (datacenter/VPN classification, first seen 2026-12-02).
  That is upstream policy; per rule 2 the bridge offers no workaround.
- Empty `content` with `finish_reason: "length"` → the model spent the
  whole `max_tokens` budget on reasoning. Raise the budget; not a bridge
  bug.
- Intermittent dropped non-stream calls → known upstream behavior; the
  single retry (rule 6) absorbs most of it. If drops become constant,
  check upstream status before touching code.

## Testing checklist (before claiming any change works)

- [ ] `GET /` → 200, `key_configured: true`
- [ ] With `BRIDGE_API_KEY` set: `GET /v1/models` without it → 401
- [ ] `GET /v1/models` → OpenAI list shape; ids match the live upstream catalog
- [ ] Non-stream chat → 200 + served `model` is the genuine upstream id (rule 4)
- [ ] Streaming chat → SSE chunks arrive carrying the same genuine `model`
- [ ] `git status` shows no `.env`, key file, or credential staged — ever

## Known quirks (do not "fix" these blindly)

- **Upstream `/models` is not OpenAI-shaped.** The normalization in the
  `/v1/models` handler is load-bearing; removing it breaks every client's
  model picker.
- **Slugs can outlive their model.** A retired model id may keep answering
  with a substitute behind it (rule 4). The bridge forwards the truth;
  clients and operators decide what to do with it.
- **The free catalog is a moving target.** Premier flags and per-request
  Theos costs change with upstream releases. The bridge takes no position
  on metering — it is an adapter, not a billing layer.
