# Acceptance checklist

- [x] Backend tests pass (`python -m pytest`)
- [x] Frontend tests pass (`node --test tests/js/*.test.mjs`)
- [x] Third person joining a full room gets 409
- [x] History/delete without a token get 401; another room's token gets 403
- [x] Bad WebSocket token closes with 4401; replaced tab closes with 4000
- [x] Rate limit triggers on repeated room creation
- [x] CSP and other security headers present
- [x] Rejoin with saved seat works; wrong key gets 403
- [ ] Live check with a real Sarvam key: all six language pairs
      (te↔hi, te↔en, hi↔en), release-to-audio latency ~2–2.5 s
- [ ] Two-phone test over HTTPS (ngrok or deployed URL): mic permission,
      hold-to-talk, translation playback, reconnect after network drop
- [ ] Screenshots for the README (join screen + room, light and dark)
