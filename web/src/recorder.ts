// Record from the microphone and return a 16 kHz mono WAV file. WAV is read by every speech model,
// whereas browsers record webm/ogg by default.
export type Recording = { stop: () => Promise<File> };

export async function startRecording(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const rec = new MediaRecorder(stream);
  const chunks: BlobPart[] = [];
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.start();
  return {
    stop: () =>
      new Promise<File>((resolve, reject) => {
        rec.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          try {
            const raw = await new Blob(chunks, { type: rec.mimeType }).arrayBuffer();
            const ctx = new AudioContext();
            const decoded = await ctx.decodeAudioData(raw);
            await ctx.close();
            resolve(new File([toWav(decoded, 16000)], "voice.wav", { type: "audio/wav" }));
          } catch (e) {
            reject(e);
          }
        };
        rec.stop();
      }),
  };
}

function toWav(buf: AudioBuffer, rate: number): Blob {
  const ch = buf.getChannelData(0);
  const ratio = buf.sampleRate / rate;
  const n = Math.floor(ch.length / ratio);
  const out = new DataView(new ArrayBuffer(44 + n * 2));
  const str = (o: number, s: string) => [...s].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); out.setUint32(4, 36 + n * 2, true); str(8, "WAVEfmt ");
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true);
  out.setUint16(34, 16, true); str(36, "data"); out.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) {
    const v = Math.max(-1, Math.min(1, ch[Math.floor(i * ratio)] || 0));
    out.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  return new Blob([out], { type: "audio/wav" });
}
