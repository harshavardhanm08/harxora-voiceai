# Security

## Secrets

Two secrets exist, and both live only on the server:

- `SARVAM_API_KEY` — speech/translation provider key.
- `TOKEN_SECRET` — signs participant tokens. At least 32 characters in
  production; the app refuses to start without it.

Locally they go in `.env` (gitignored). In production they go in the
host's secret store (container host env/secret settings, or Cloudflare
dashboard secrets if you run the container through Cloudflare). They are
never committed, never sent to the browser, and never logged.

To rotate `TOKEN_SECRET`: set the new value and restart. Existing tokens
stop working; people rejoin with their saved seat, which issues a fresh
token. To rotate `SARVAM_API_KEY`: create a new key in the Sarvam
dashboard, update the secret, restart, then delete the old key.

## What is protected

- Every room-scoped REST call and the WebSocket requires a valid,
  unexpired HMAC-SHA256 token for that exact room.
- Rejoin keys are stored only as SHA-256 hashes and compared in
  constant time.
- Room codes are random 6-character codes from an unambiguous alphabet;
  no sequential ids are exposed for joining.
- Rate limits per IP on room creation, join, rejoin and WebSocket
  connections. Caps on open rooms, and per-room/per-day utterance quotas
  plus a `TRANSLATION_ENABLED` kill switch to bound provider spend.
- Strict input validation: language allowlist (te-IN/hi-IN/en-IN), name
  and text length caps, audio frame and clip size caps, binary frames
  accepted only during a granted recording turn.
- Security headers: CSP (`default-src 'self'`, no inline scripts),
  `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`
  (microphone same-origin only), frame denial, and HSTS in production.
  CORS is same-origin unless `ALLOWED_ORIGINS` is set explicitly.
- Names and transcripts are rendered with `textContent` only, never
  `innerHTML`. Auth uses Bearer tokens, not cookies, so there is no
  CSRF surface.
- Audio is processed in memory and never stored. Transcripts are
  deleted when a room closes; rooms older than `RETENTION_DAYS`
  (default 7) are purged hourly. Logs contain metadata only — no audio,
  transcripts, tokens or keys.
- Dependencies are pinned, audited in CI with `pip-audit`, and kept
  current by Dependabot. The Docker image runs as a non-root user with
  no secrets baked in.

## Reporting

If you find a security issue, please open a private report or contact
the maintainer instead of filing a public issue with details.
