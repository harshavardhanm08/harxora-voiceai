# Sarvam notes

Models and limits used by Harxora VoiceAI:

| Stage | Model | Notes |
| --- | --- | --- |
| Speech to text | `saaras:v4`, mode `transcribe` | 16 kHz mono 16-bit PCM wrapped in WAV; clips under 30 s |
| Translation | `sarvam-translate:v1`, mode `formal` | `mayura:v1` dropped words Hindi → Telugu in testing, so it is not used |
| Text to speech | `bulbul:v4-flash`, MP3 out | `enable_preprocessing=True` reads names, numbers and times correctly |

Voices: Telugu `kavitha_te_conversation`, Hindi
`shreya_hi_conversational`, English `simran_en_conversation`. If a voice
name is ever rejected, check the current voice list in the Sarvam docs
and pick a conversational voice per language.

Caps enforced in code: translation input 2000 characters, speech input
2500 characters, audio 0.3–30 seconds. The SDK retries 5xx/408/409/429
itself, so there is no extra retry loop.

Get a key at https://dashboard.sarvam.ai and set it as `SARVAM_API_KEY`
in `.env` locally, or in your host's secret store in production. The key
never reaches the browser.
