/* global AudioWorkletProcessor, registerProcessor */
class JarvisMicrophone extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Int16Array(1024);
    this.offset = 0;
  }

  process(inputs) {
    const samples = inputs[0]?.[0];
    if (!samples) return true;
    for (const value of samples) {
      const sample = Math.max(-1, Math.min(1, value));
      this.buffer[this.offset] = sample * (sample < 0 ? 32768 : 32767);
      this.offset += 1;
      if (this.offset === this.buffer.length) {
        this.port.postMessage(this.buffer.buffer, [this.buffer.buffer]);
        this.buffer = new Int16Array(1024);
        this.offset = 0;
      }
    }
    return true;
  }
}

registerProcessor('jarvis-microphone', JarvisMicrophone);
