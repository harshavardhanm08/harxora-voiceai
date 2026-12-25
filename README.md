# Harxora VoiceAI

**Talk in your language. Be heard in theirs.**

Harxora VoiceAI is a browser app where two people who speak different
languages talk through their phones. One person holds a button and
speaks; the other hears it translated and spoken aloud in their own
language, and both see a transcript. Supports Telugu, Hindi and English.

Built by Harsha Vardhan Maradana.

## How it works

- Exactly two people per room, push-to-talk turns — one speaker at a time.
- Speech-to-text, translation and text-to-speech run server-side through
  Sarvam AI (`saaras:v4`, `sarvam-translate:v1`, `bulbul:v4-flash`).
- Audio is processed in memory and never stored. Transcripts live only
  for the room's history and are deleted when the room closes.
- Backend: Python, FastAPI, WebSockets, SQLite. Frontend: plain
  HTML/CSS/ES modules, no build step.

## Run locally

You need Python 3.12+, Node 20+ (for frontend tests) and a Sarvam API
key from https://dashboard.sarvam.ai.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env: set SARVAM_API_KEY, and TOKEN_SECRET to 32+ random characters
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://localhost:8000 in two browser windows (one normal, one
private) to try a conversation with yourself. API docs live at
http://localhost:8000/docs.

### Test on two phones

Microphones need HTTPS. With [ngrok](https://ngrok.com):

```bash
ngrok http 8000
```

Open the `https://…ngrok…` URL on both phones, start a room on one, and
share the invite link. On the free plan each phone first sees ngrok's
"Visit Site" warning — tap through it once.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
node --test tests/js/*.test.mjs
```

Tests use fakes for Sarvam and a temporary database; they never call the
real API.

## Configuration

All settings are environment variables; see `.env.example`. The two
secrets are `SARVAM_API_KEY` and `TOKEN_SECRET`. Useful guardrails:
`MAX_ROOMS`, `MAX_UTTERANCES_PER_ROOM_PER_DAY`,
`MAX_UTTERANCES_PER_DAY`, `TRANSLATION_ENABLED` (kill switch),
`RETENTION_DAYS`, `ALLOWED_HOSTS`, `ALLOWED_ORIGINS`.

## Deployment

The app is a long-running FastAPI + WebSocket + SQLite process, so it
needs a container/VM host — it cannot run on Cloudflare Pages or Workers
directly. Two setups that work well with Cloudflare:

### Option A: container host + Cloudflare in front (recommended)

1. Deploy the Docker image to any container host (a small VPS, Fly.io,
   Railway, Render, etc.):

   ```bash
   docker build -t harxora-voiceai .
   docker run -d --name harxora-voiceai \
     -e SARVAM_API_KEY=... \
     -e TOKEN_SECRET=... \
     -e ALLOWED_HOSTS=voice.example.com \
     -v harxora-data:/data \
     -p 8000:8000 harxora-voiceai
   ```

   Or use `docker-compose.yml` with secrets in a local `.env`.
   **Put the secrets in the host's secret/env settings, never in the
   repo or the image.**

2. In Cloudflare DNS, point `voice.example.com` at the host (proxied,
   orange cloud). Set SSL/TLS mode to **Full (Strict)** with a valid
   certificate on the origin (Caddy in `docker-compose.yml` can handle
   this, or use a Cloudflare Origin Certificate).
3. Cloudflare proxies WebSockets by default on proxied records — no
   extra setting needed for the `/ws/…` endpoint.
4. Optional hardening in Cloudflare: rate-limiting rule on
   `/api/rooms/*/join`, and Bot Fight Mode. The app already rate-limits
   and validates everything server-side.

### Option B: Cloudflare Tunnel (self-host, no open ports)

Run the container anywhere (even a home machine) and expose it through a
tunnel — Cloudflare terminates HTTPS, so the microphone works:

```bash
docker compose up -d
cloudflared tunnel create harxora-voiceai
cloudflared tunnel route dns harxora-voiceai voice.example.com
cloudflared tunnel run --url http://localhost:8000 harxora-voiceai
```

Secrets still go in the local `.env`/host secret store, not Cloudflare —
the tunnel only carries traffic. (If you later move to Cloudflare
Containers, set `SARVAM_API_KEY` and `TOKEN_SECRET` as secrets in the
Cloudflare dashboard / `wrangler secret put`, never in `wrangler.toml`.)

### Health checks

`GET /api/health` for liveness, `GET /api/ready` for readiness
(database + configuration). Logs are structured JSON with request ids.

## Known limits

- Two people per room, one speaker at a time, clips under 30 seconds.
- One server worker by design (in-memory room/turn state); see
  `docs/architecture.md` for the scaling path.
- In-memory state is lost on restart; saved seats let people rejoin.
- Translation quality and latency depend on Sarvam; expect roughly
  2–2.5 seconds from release to the listener hearing audio.

## Project layout

```
app/
  main.py            FastAPI app, security headers, health checks
  core/              config, tokens, connections, turn manager, rate limits
  db/                SQLAlchemy models and session, retention purge
  api/               rooms REST API, WebSocket, event shapes
  services/          Sarvam wrappers and the translation pipeline
  static/            browser client (no build step)
tests/               pytest suite + node tests for browser logic
docs/                architecture, Sarvam notes, acceptance checklist
```

See `SECURITY.md` for the security model and secret handling.
