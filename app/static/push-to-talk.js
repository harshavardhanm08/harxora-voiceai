// Push-to-talk state machine. No DOM dependency so Node can test it
// with a fake microphone and socket.

export class PushToTalk {
  constructor({ send, sendAudio, openMic, closeMic, onChange }) {
    this.send = send;
    this.sendAudio = sendAudio;
    this.openMic = openMic;
    this.closeMic = closeMic;
    this.onChange = onChange || (() => {});
    this.view = "ready"; // ready | requesting | recording | processing | waiting | error
    this.messageId = null;
    this.notice = null;
    this.held = false;
    this.lastRecording = [];
  }

  setView(view, notice = this.notice) {
    this.view = view;
    this.notice = notice;
    this.onChange(this);
  }

  press() {
    if (this.view !== "ready") return;
    this.held = true;
    this.setView("requesting", null);
    this.send({ type: "request_turn" });
  }

  async granted(messageId) {
    this.messageId = messageId;
    if (!this.held) {
      this.send({ type: "cancel_turn" });
      this.setView("ready");
      return;
    }
    try {
      await this.openMic((chunk) => {
        if (this.view === "recording") {
          this.lastRecording.push(chunk);
          this.sendAudio(chunk);
        }
      });
    } catch (err) {
      this.send({ type: "cancel_turn" });
      this.setView("error", { code: "mic", message: err.message, name: err.name });
      return;
    }
    this.lastRecording = [];
    this.send({ type: "start_speaking" });
    this.setView("recording", null);
    if (!this.held) this.release();
  }

  denied(message) {
    this.held = false;
    this.setView("ready", { code: "turn_denied", message });
  }

  release() {
    this.held = false;
    if (this.view === "recording") {
      this.closeMic();
      this.send({ type: "stop_speaking" });
      this.setView("processing", null);
    } else if (this.view === "requesting") {
      // granted() will cancel when the grant arrives.
      this.setView("ready");
    }
  }

  cancelRecording() {
    if (this.view === "recording" || this.view === "requesting") {
      this.held = false;
      this.closeMic();
      this.send({ type: "cancel_turn" });
      this.setView("ready");
    }
  }

  turnCompleted() {
    if (["processing", "waiting", "recording", "requesting"].includes(this.view)) {
      this.closeMic();
      this.setView("ready");
    }
  }

  otherSpeaking() {
    if (this.view === "ready") this.setView("waiting");
  }

  otherDone() {
    if (this.view === "waiting") this.setView("ready");
  }

  resendLast() {
    // Re-send the last recording without re-recording: request a fresh
    // turn, then stream the saved chunks once granted.
    if (!this.lastRecording.length || this.view !== "ready") return false;
    const chunks = this.lastRecording;
    this.held = true;
    this.setView("requesting", null);
    this.pendingResend = chunks;
    this.send({ type: "request_turn" });
    return true;
  }

  async grantedResend(messageId) {
    const chunks = this.pendingResend;
    this.pendingResend = null;
    this.messageId = messageId;
    this.send({ type: "start_speaking" });
    for (const chunk of chunks) this.sendAudio(chunk);
    this.send({ type: "stop_speaking" });
    this.held = false;
    this.setView("processing", null);
  }
}
