// Runs in the audio thread. Downsamples to 16 kHz mono Int16 and posts
// roughly 100 ms chunks (1600 samples) to the main thread.
class PcmProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = [];
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;
    const ratio = sampleRate / 16000;
    const outLength = Math.floor(channel.length / ratio);
    let level = 0;
    for (let i = 0; i < outLength; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(channel.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = start; j < end; j++) sum += channel[j];
      const sample = sum / Math.max(1, end - start);
      level += sample * sample;
      const clamped = Math.max(-1, Math.min(1, sample));
      this.buffer.push(clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff);
    }
    if (this.buffer.length >= 1600) {
      const chunk = new Int16Array(this.buffer.splice(0, 1600));
      this.port.postMessage(
        { chunk: chunk.buffer, level: Math.min(1, Math.sqrt(level / outLength) * 4) },
        [chunk.buffer],
      );
    }
    return true;
  }
}

registerProcessor("pcm-processor", PcmProcessor);
