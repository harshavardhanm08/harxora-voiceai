# Architecture

Harxora VoiceAI is a two-person voice translation room. One person holds
a button and speaks Telugu, Hindi or English; the other hears it spoken
in their own language, and both see a transcript.

## Flow

1. Browser captures mic audio with an AudioWorklet, downsamples to
   16 kHz mono Int16 PCM, and streams 100 ms chunks over a WebSocket —
   only while that person holds the speaking turn.
2. On release, the server runs the pipeline: speech-to-text (Sarvam
   `saaras:v4`) → translate (`sarvam-translate:v1`) → save transcript →
   text-to-speech (`bulbul:v4-flash`) → deliver audio + transcript to the
   listener, transcript to the speaker.
3. The turn stays in `waiting_for_playback` until the listener confirms
   playback finished (or a timeout frees it), so people never talk over
   the translation.

## Pieces

- `app/api/rooms.py` — create/join/rejoin/history/close over REST.
- `app/api/websocket.py` — presence, turns, audio frames.
- `app/core/turn_manager.py` — one turn per room, state machine with
  versioned timeouts (granted 10 s, recording 35 s, processing 30 s,
  delivering 15 s, waiting_for_playback 45 s).
- `app/core/connections.py` — live sockets, one tab per person.
- `app/services/` — Sarvam wrappers and the pipeline. Audio exists only
  in memory; it is never written to disk or the database.
- `app/static/` — plain HTML/CSS/ES modules, no build step.

## Why one worker

Room, connection and turn state live in process memory, and SQLite is a
single file. Run exactly one Uvicorn worker. To scale beyond that:
sticky sessions at the load balancer, Redis pub/sub for connection and
turn state, and Postgres instead of SQLite. The API and event shapes
would not need to change.

## Limits

- Exactly two people per room; one speaker at a time.
- Clips under 30 seconds (Sarvam REST limit).
- In-memory state is lost on restart; saved seats + rejoin keys let
  people back into their room afterwards.
- Transcripts are deleted when a room closes, and rooms older than
  `RETENTION_DAYS` (default 7) are purged hourly.
