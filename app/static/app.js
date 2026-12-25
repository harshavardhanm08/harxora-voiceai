import { createRoom, joinRoom, rejoinRoom, getHistory, closeRoom } from "./api.js";
import { openMic, closeMic, micErrorMessage } from "./microphone.js";
import { PushToTalk } from "./push-to-talk.js";

const $ = (id) => document.getElementById(id);
const LANG_NAMES = { "te-IN": "తెలుగు · Telugu", "hi-IN": "हिन्दी · Hindi", "en-IN": "English" };
const BACKOFF = [1, 2, 4, 8, 15];

const state = {
  token: null, participantId: null, roomCode: null, roomId: null,
  people: [], socket: null, reconnectAttempt: 0, reconnectTimer: null,
  intentionalLeave: false, lastTokenRenewal: 0, audio: null,
};

let noticeKey = "";
function showNotice(text, buttons = []) {
  const key = text + "|" + buttons.map((b) => b.label).join(",");
  if (key === noticeKey) return; // don't rebuild buttons under a finger
  noticeKey = key;
  const box = $("notice");
  if (!text) { box.hidden = true; return; }
  box.hidden = false;
  $("notice-text").textContent = text;
  const holder = $("notice-buttons");
  holder.replaceChildren();
  for (const b of buttons) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = b.label;
    if (b.secondary) btn.className = "secondary";
    btn.addEventListener("click", b.onClick);
    holder.append(btn);
  }
}
function clearNotice() { showNotice(""); }

const ptt = new PushToTalk({
  send: (event) => sendEvent(event),
  sendAudio: (chunk) => {
    if (state.socket && state.socket.readyState === WebSocket.OPEN) {
      state.socket.send(chunk);
    }
  },
  openMic: async (onChunk) => {
    try {
      await openMic(onChunk, (level) => {
        $("talk-button").style.setProperty("--level", level.toFixed(2));
      });
    } catch (err) {
      err.message = micErrorMessage(err);
      throw err;
    }
  },
  closeMic,
  onChange: renderTalk,
});

function renderTalk() {
  const btn = $("talk-button");
  const status = $("talk-status");
  btn.className = "";
  const labels = {
    ready: "Ready — hold to talk",
    requesting: "Getting the turn…",
    recording: "Recording… release to send",
    processing: "Translating…",
    waiting: "The other person is speaking",
    error: "Microphone problem",
  };
  status.textContent = labels[ptt.view] || "";
  if (ptt.view === "recording") btn.classList.add("recording");
  if (["processing", "waiting", "requesting"].includes(ptt.view)) btn.classList.add("busy");
  if (ptt.view === "error") {
    btn.classList.add("error");
    showNotice(ptt.notice ? ptt.notice.message : "Microphone problem.", [
      { label: "Try again", onClick: () => { clearNotice(); ptt.setView("ready", null); } },
    ]);
  }
}

function sendEvent(event) {
  if (state.socket && state.socket.readyState === WebSocket.OPEN) {
    state.socket.send(JSON.stringify(event));
  }
}

// ---------- join / rejoin ----------

function savedSeat(code) {
  try {
    const raw = localStorage.getItem(`seat:${code}`);
    if (!raw) return null;
    const seat = JSON.parse(raw);
    if (Date.now() - seat.savedAt > 7 * 24 * 3600 * 1000) {
      localStorage.removeItem(`seat:${code}`);
      return null;
    }
    return seat;
  } catch { return null; }
}

function saveSeat(code, seat) {
  localStorage.setItem(`seat:${code}`, JSON.stringify({ ...seat, savedAt: Date.now() }));
}

function refreshRejoinBox() {
  const code = $("code-input").value.trim().toUpperCase();
  const seat = code.length === 6 ? savedSeat(code) : null;
  $("rejoin-box").hidden = !seat;
  if (seat) {
    $("rejoin-button").textContent = `Rejoin as ${seat.name}`;
    $("rejoin-button").onclick = async () => {
      try {
        unlockAudio();
        const result = await rejoinRoom(code, seat.participantId, seat.rejoinKey);
        enterRoom(result, code);
      } catch (err) {
        if ([403, 404, 410].includes(err.status)) localStorage.removeItem(`seat:${code}`);
        showJoinError(err.message);
        refreshRejoinBox();
      }
    };
  }
}

function showJoinError(message) {
  const el = $("join-error");
  el.textContent = message;
  el.hidden = !message;
}

function unlockAudio() {
  // A user gesture now lets translated audio play later without prompts.
  if (!state.audio) state.audio = new Audio();
  state.audio.play().catch(() => {});
}

async function handleJoin(event) {
  event.preventDefault();
  showJoinError("");
  unlockAudio();
  const name = $("name-input").value.trim();
  const language = document.querySelector("input[name=language]:checked").value;
  let code = $("code-input").value.trim().toUpperCase();
  $("join-button").disabled = true;
  try {
    if (!code) {
      const room = await createRoom();
      code = room.room_code;
    }
    const result = await joinRoom(code, name, language);
    saveSeat(code, {
      participantId: result.participant_id, rejoinKey: result.rejoin_key,
      name, language,
    });
    enterRoom(result, code);
  } catch (err) {
    showJoinError(err.message);
  } finally {
    $("join-button").disabled = false;
  }
}

function enterRoom(result, code) {
  state.token = result.token;
  state.participantId = result.participant_id;
  state.roomCode = code;
  state.roomId = result.room.id;
  state.intentionalLeave = false;
  sessionStorage.setItem("session", JSON.stringify({
    token: state.token, participantId: state.participantId,
    roomCode: code, roomId: state.roomId,
  }));
  $("join-screen").hidden = true;
  $("room-screen").hidden = false;
  $("room-code").textContent = code;
  history.replaceState(null, "", `?room=${code}`);
  connect();
  loadHistory();
}

async function loadHistory() {
  try {
    const messages = await getHistory(state.roomCode, state.token);
    for (const m of messages) addBubble(m, m.speaker_id === state.participantId);
  } catch { /* history is a nicety; the live room still works */ }
}

// ---------- websocket ----------

function connect() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(
    `${proto}//${location.host}/ws/rooms/${state.roomCode}?token=${encodeURIComponent(state.token)}`,
  );
  state.socket = socket;
  socket.binaryType = "arraybuffer";
  $("connection-status").textContent = "Connecting…";

  socket.onopen = () => {
    state.reconnectAttempt = 0;
    $("connection-status").textContent = "Connected";
    clearNotice();
  };
  socket.onmessage = (msg) => {
    let event;
    try { event = JSON.parse(msg.data); } catch { return; }
    handleServerEvent(event);
  };
  socket.onclose = (event) => handleClose(event.code);
}

async function handleClose(code) {
  if (state.intentionalLeave) return;
  $("connection-status").textContent = "Disconnected";
  ptt.turnCompleted();
  if (code === 4000) {
    showNotice("You opened this room in another tab, so this one was disconnected.");
    return;
  }
  if (code === 4403 || code === 4410) {
    showNotice(code === 4410 ? "This room was closed." : "You are not part of this room.", [
      { label: "Back to start", onClick: backToStart },
    ]);
    return;
  }
  if (code === 4401 && await renewToken()) {
    connect();
    return;
  }
  scheduleReconnect();
}

async function renewToken() {
  // Server restarted without a fixed secret: trade the saved seat for a
  // fresh token, at most once every 10 seconds.
  if (Date.now() - state.lastTokenRenewal < 10000) return false;
  state.lastTokenRenewal = Date.now();
  const seat = savedSeat(state.roomCode);
  if (!seat) return false;
  try {
    const result = await rejoinRoom(state.roomCode, seat.participantId, seat.rejoinKey);
    state.token = result.token;
    return true;
  } catch { return false; }
}

function scheduleReconnect() {
  const delay = BACKOFF[Math.min(state.reconnectAttempt, BACKOFF.length - 1)];
  state.reconnectAttempt += 1;
  let remaining = delay;
  const tick = () => {
    showNotice(`Connection lost. Reconnecting in ${remaining}s…`, [
      { label: "Reconnect now", onClick: () => { clearTimeout(state.reconnectTimer); connect(); } },
    ]);
    if (remaining-- > 0) state.reconnectTimer = setTimeout(tick, 1000);
    else connect();
  };
  tick();
}

function handleServerEvent(event) {
  switch (event.type) {
    case "room_joined":
      state.people = event.participants;
      renderPeople(event.turn);
      if (event.turn && event.turn.owner_id !== state.participantId) ptt.otherSpeaking();
      break;
    case "participant_joined": {
      const i = state.people.findIndex((p) => p.id === event.participant.id);
      if (i >= 0) state.people[i] = { ...event.participant, online: true };
      else state.people.push({ ...event.participant, online: true });
      renderPeople();
      break;
    }
    case "participant_left": {
      const person = state.people.find((p) => p.id === event.participant_id);
      if (person) person.online = false;
      renderPeople();
      break;
    }
    case "turn_granted":
      if (ptt.pendingResend) ptt.grantedResend(event.message_id);
      else ptt.granted(event.message_id);
      break;
    case "turn_denied":
      ptt.denied(event.message);
      showNotice(event.message);
      setTimeout(clearNotice, 3000);
      break;
    case "turn_state":
      renderPeople(event.turn);
      if (event.turn.owner_id !== state.participantId) ptt.otherSpeaking();
      break;
    case "turn_completed":
      renderPeople(null);
      ptt.turnCompleted();
      ptt.otherDone();
      break;
    case "message_sent":
      addBubble(event, true);
      break;
    case "translation_ready":
      addBubble(event, false);
      playTranslation(event);
      break;
    case "room_closed":
      state.intentionalLeave = true;
      showNotice("This room was closed.", [{ label: "Back to start", onClick: backToStart }]);
      break;
    case "error":
      handleErrorEvent(event);
      break;
  }
}

function handleErrorEvent(event) {
  ptt.turnCompleted();
  if (event.code === "no_speech" || event.code === "audio_rejected") {
    showNotice(event.message, [
      { label: "Record again", onClick: clearNotice },
    ]);
  } else if (["listener_offline", "provider_error", "internal_error"].includes(event.code)) {
    const buttons = [];
    if (ptt.lastRecording.length) {
      buttons.push({
        label: "Send again",
        onClick: () => { clearNotice(); ptt.setView("ready", null); ptt.resendLast(); },
      });
    }
    buttons.push({ label: "Dismiss", secondary: true, onClick: clearNotice });
    showNotice(event.message, buttons);
  } else {
    showNotice(event.message, [{ label: "Dismiss", onClick: clearNotice }]);
  }
}

// ---------- rendering (textContent only: names/transcripts are untrusted) ----------

function renderPeople(turn) {
  const holder = $("people");
  holder.replaceChildren();
  const me = state.people.find((p) => p.id === state.participantId);
  const other = state.people.find((p) => p.id !== state.participantId);
  holder.append(personCard(me, true, turn));
  if (other) holder.append(personCard(other, false, turn));
  else {
    const waiting = document.createElement("div");
    waiting.className = "person waiting";
    waiting.textContent = "Waiting for the other person… Share the invite link.";
    holder.append(waiting);
  }
}

function personCard(person, isMe, turn) {
  const card = document.createElement("div");
  card.className = "person";
  if (turn && person && turn.owner_id === person.id) card.classList.add("speaking");
  if (!person) return card;
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = person.display_name.trim().charAt(0).toUpperCase() || "?";
  const dot = document.createElement("span");
  dot.className = "dot" + (person.online ? " online" : "");
  avatar.append(dot);
  const info = document.createElement("div");
  const name = document.createElement("div");
  name.className = "name";
  name.textContent = person.display_name + (isMe ? " (you)" : "");
  const lang = document.createElement("div");
  lang.className = "lang";
  lang.textContent = LANG_NAMES[person.spoken_language] || person.spoken_language;
  info.append(name, lang);
  card.append(avatar, info);
  return card;
}

function addBubble(message, mine) {
  $("empty-hint").hidden = true;
  const bubble = document.createElement("div");
  bubble.className = "bubble " + (mine ? "me" : "them");
  const main = document.createElement("div");
  main.className = "main";
  main.textContent = mine ? message.original_text : message.translated_text;
  const other = document.createElement("div");
  other.className = "other";
  other.textContent = mine ? message.translated_text : message.original_text;
  bubble.append(main, other);
  if (!mine && message.audio_base64) {
    const replay = document.createElement("button");
    replay.type = "button";
    replay.textContent = "▶ Play again";
    replay.addEventListener("click", () => playAudio(message.audio_base64, null));
    bubble.append(replay);
  }
  const transcript = $("transcript");
  transcript.append(bubble);
  transcript.scrollTop = transcript.scrollHeight;
}

function playTranslation(event) {
  playAudio(event.audio_base64, () => {
    sendEvent({ type: "playback_completed", message_id: event.message_id });
  }, event);
}

function playAudio(base64, onDone, event) {
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], { type: "audio/mpeg" }));
  const audio = state.audio || new Audio();
  state.audio = audio;
  audio.src = url;
  audio.onended = () => { URL.revokeObjectURL(url); if (onDone) onDone(); };
  audio.play().catch(() => {
    if (!event) return;
    showNotice("Your browser blocked the audio. Tap to play it.", [
      { label: "Play", onClick: () => { clearNotice(); playAudio(base64, onDone, event); } },
      {
        label: "Skip", secondary: true,
        onClick: () => {
          clearNotice();
          sendEvent({ type: "playback_completed", message_id: event.message_id });
        },
      },
    ]);
  });
}

function backToStart() {
  state.intentionalLeave = true;
  if (state.socket) state.socket.close();
  sessionStorage.removeItem("session");
  location.href = location.pathname;
}

// ---------- wiring ----------

$("join-form").addEventListener("submit", handleJoin);
$("code-input").addEventListener("input", refreshRejoinBox);
$("copy-link").addEventListener("click", async () => {
  const link = `${location.origin}${location.pathname}?room=${state.roomCode}`;
  try {
    await navigator.clipboard.writeText(link);
    $("connection-status").textContent = "Invite link copied";
  } catch {
    showNotice(`Share this link: ${link}`);
  }
});
$("leave-button").addEventListener("click", async () => {
  state.intentionalLeave = true;
  sendEvent({ type: "leave_room" });
  if (state.socket) state.socket.close();
  backToStart();
});

const talk = $("talk-button");
talk.addEventListener("pointerdown", (e) => { e.preventDefault(); talk.setPointerCapture(e.pointerId); ptt.press(); });
talk.addEventListener("pointerup", () => ptt.release());
talk.addEventListener("pointercancel", () => ptt.cancelRecording());
window.addEventListener("blur", () => ptt.cancelRecording());
document.addEventListener("visibilitychange", () => {
  if (document.hidden) ptt.cancelRecording();
});

// Prefill from invite link, resume this tab's session after a reload.
const params = new URLSearchParams(location.search);
if (params.get("room")) $("code-input").value = params.get("room").toUpperCase();
refreshRejoinBox();
try {
  const session = JSON.parse(sessionStorage.getItem("session") || "null");
  if (session && session.roomCode) {
    enterRoom(
      { token: session.token, participant_id: session.participantId, room: { id: session.roomId } },
      session.roomCode,
    );
  }
} catch { /* fresh start */ }

$("join-button").disabled = false;
renderTalk();
