import { test } from "node:test";
import assert from "node:assert/strict";
import { PushToTalk } from "../../app/static/push-to-talk.js";

function harness() {
  const sent = [];
  const audio = [];
  let micCallback = null;
  const ptt = new PushToTalk({
    send: (e) => sent.push(e.type),
    sendAudio: (chunk) => audio.push(chunk),
    openMic: async (cb) => { micCallback = cb; },
    closeMic: () => {},
    onChange: () => {},
  });
  return { ptt, sent, audio, mic: () => micCallback };
}

test("press, grant, record, release sends stop", async () => {
  const { ptt, sent, audio, mic } = harness();
  ptt.press();
  assert.deepEqual(sent, ["request_turn"]);
  await ptt.granted("m1");
  assert.equal(ptt.view, "recording");
  mic()(new ArrayBuffer(3200));
  assert.equal(audio.length, 1);
  ptt.release();
  assert.equal(ptt.view, "processing");
  assert.deepEqual(sent, ["request_turn", "start_speaking", "stop_speaking"]);
  ptt.turnCompleted();
  assert.equal(ptt.view, "ready");
});

test("release before grant cancels", async () => {
  const { ptt, sent } = harness();
  ptt.press();
  ptt.release();
  await ptt.granted("m1");
  assert.ok(sent.includes("cancel_turn"));
  assert.equal(ptt.view, "ready");
});

test("denied returns to ready with notice", () => {
  const { ptt } = harness();
  ptt.press();
  ptt.denied("The other person is speaking.");
  assert.equal(ptt.view, "ready");
  assert.equal(ptt.notice.message, "The other person is speaking.");
});

test("mic failure shows error and cancels turn", async () => {
  const sent = [];
  const ptt = new PushToTalk({
    send: (e) => sent.push(e.type),
    sendAudio: () => {},
    openMic: async () => { const e = new Error("denied"); e.name = "NotAllowedError"; throw e; },
    closeMic: () => {},
    onChange: () => {},
  });
  ptt.press();
  await ptt.granted("m1");
  assert.equal(ptt.view, "error");
  assert.ok(sent.includes("cancel_turn"));
});
