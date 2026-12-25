let stream = null;
let context = null;
let node = null;

export async function openMic(onChunk, onLevel) {
  stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true },
  });
  context = new AudioContext();
  await context.audioWorklet.addModule("pcm-worklet.js");
  const source = context.createMediaStreamSource(stream);
  node = new AudioWorkletNode(context, "pcm-processor");
  node.port.onmessage = (event) => {
    onChunk(event.data.chunk);
    if (onLevel) onLevel(event.data.level);
  };
  source.connect(node);
}

export function closeMic() {
  if (node) { node.disconnect(); node = null; }
  if (stream) { stream.getTracks().forEach((t) => t.stop()); stream = null; }
  if (context) { context.close(); context = null; }
}

export function micErrorMessage(err) {
  switch (err && err.name) {
    case "NotAllowedError":
      return "Microphone permission was denied. Allow it in your browser settings, then try again.";
    case "NotFoundError":
      return "No microphone was found on this device.";
    case "NotReadableError":
      return "Your microphone is busy in another app. Close it and try again.";
    default:
      return "Could not start the microphone. Please try again.";
  }
}
