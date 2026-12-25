import { test } from "node:test";
import assert from "node:assert/strict";
import { resampleTo16k, floatToInt16, inputLevel } from "../../app/static/resampler.js";

test("48kHz downsamples to a third", () => {
  const input = new Float32Array(4800).fill(0.5);
  const out = resampleTo16k(input, 48000);
  assert.equal(out.length, 1600);
  assert.ok(Math.abs(out[0] - 0.5) < 1e-6);
});

test("16kHz passes through", () => {
  const input = Float32Array.from([0.1, -0.2, 0.3]);
  assert.deepEqual([...resampleTo16k(input, 16000)], [...input]);
});

test("floatToInt16 clamps", () => {
  const out = floatToInt16(Float32Array.from([0, 1, -1, 2, -2]));
  assert.equal(out[0], 0);
  assert.equal(out[1], 32767);
  assert.equal(out[2], -32768);
  assert.equal(out[3], 32767);
  assert.equal(out[4], -32768);
});

test("inputLevel is 0 for silence and positive for signal", () => {
  assert.equal(inputLevel(new Float32Array(100)), 0);
  assert.ok(inputLevel(new Float32Array(100).fill(0.25)) > 0);
});
