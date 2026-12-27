import { actionsApi } from './api.js';
import { browserTimezone } from './actions.js';

const LIVE_SOCKET = 'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained';

export function supportsLiveVoice() {
  return Boolean(window.isSecureContext && window.AudioContext && window.AudioWorkletNode && navigator.mediaDevices?.getUserMedia);
}

function pcmToBase64(buffer) {
  return btoa(String.fromCharCode(...new Uint8Array(buffer)));
}

function playPcm(context, part, startAt) {
  const rate = Number(part.mimeType.match(/rate=(\d+)/)?.[1]) || 24000;
  const bytes = Uint8Array.from(atob(part.data), char => char.charCodeAt(0));
  const view = new DataView(bytes.buffer);
  const audio = context.createBuffer(1, Math.floor(view.byteLength / 2), rate);
  const values = audio.getChannelData(0);
  for (let index = 0; index < values.length; index += 1) {
    values[index] = view.getInt16(index * 2, true) / 32768;
  }
  const source = context.createBufferSource();
  source.buffer = audio;
  source.connect(context.destination);
  source.start(startAt);
  return source;
}

export function connectLiveVoice({ onStatus, onTranscript, onEnd, getFrame, onSpeechStart, onSpeechEnd, onTool, allowFocus, hinglish }) {
  const controller = new AbortController();
  const context = new AudioContext({ sampleRate: 16000 });
  const playback = new Set();
  const pendingTools = new Map();
  let nextStart = 0;
  let socket;
  let microphone;
  let processor;
  let frames;
  let unopened;
  let limit;
  let ready = false;
  let lastFrame = null;
  let speechFrames = 0;
  let targetPinned = false;
  let muteMicrophoneUntil = 0;

  function clearPlayback() {
    for (const source of playback) source.stop();
    playback.clear();
    nextStart = 0;
  }

  function stop(error) {
    if (controller.signal.aborted) return;
    controller.abort();
    for (const request of pendingTools.values()) request.abort();
    pendingTools.clear();
    clearInterval(frames);
    clearTimeout(unopened);
    clearTimeout(limit);
    clearPlayback();
    socket?.close();
    microphone?.getTracks().forEach(track => track.stop());
    processor?.disconnect();
    void context.close().catch(() => {});
    onSpeechEnd?.();
    onEnd(error);
  }

  function sendFrame() {
    const frame = getFrame();
    if (!frame) lastFrame = null;
    else if (frame !== lastFrame && send({ video: { mimeType: 'image/jpeg', data: frame.split(',')[1] } })) lastFrame = frame;
  }

  function receiveMicrophone(buffer) {
    if (performance.now() < muteMicrophoneUntil) return;
    if (ready && onSpeechStart && !targetPinned) {
      const samples = new Int16Array(buffer);
      let energy = 0;
      for (const sample of samples) energy += sample * sample;
      speechFrames = energy / samples.length > 550 ** 2 ? speechFrames + 1 : 0;
      if (speechFrames >= 2) {
        targetPinned = true;
        onSpeechStart();
        sendFrame();
      }
    }
    send({ audio: { mimeType: `audio/pcm;rate=${context.sampleRate}`, data: pcmToBase64(buffer) } });
  }

  function quietMicrophone(active) {
    if (active) {
      if (targetPinned || playback.size) return false;
      speechFrames = 0;
      muteMicrophoneUntil = Infinity;
    } else if (muteMicrophoneUntil === Infinity) {
      muteMicrophoneUntil = performance.now() + 180;
    }
    return true;
  }

  function send(input) {
    if (ready && socket.readyState === WebSocket.OPEN && socket.bufferedAmount < 262144) {
      socket.send(JSON.stringify({ realtimeInput: input }));
      return true;
    }
    return false;
  }

  async function handleTool(call) {
    if (!call.id || pendingTools.has(call.id) || controller.signal.aborted) return;
    const request = new AbortController();
    pendingTools.set(call.id, request);
    let result;
    try {
      result = await onTool(call.name, call.args || {}, request.signal);
    } catch (error) {
      result = { status: 'error', detail: error.message };
    } finally {
      pendingTools.delete(call.id);
    }
    if (!request.signal.aborted && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ toolResponse: { functionResponses: [{ id: call.id, name: call.name, response: result }] } }));
    }
  }

  function receive(event) {
    try {
      const message = JSON.parse(typeof event.data === 'string' ? event.data : new TextDecoder().decode(event.data));
      if (message.setupComplete !== undefined) {
        ready = true;
        clearTimeout(unopened);
        onStatus('Listening');
        frames = setInterval(sendFrame, 350);
      }
      const content = message.serverContent;
      for (const id of message.toolCallCancellation?.ids || []) pendingTools.get(id)?.abort();
      for (const call of message.toolCall?.functionCalls || []) void handleTool(call);
      if (content?.interrupted) {
        clearPlayback();
        onStatus('Listening');
      }
      const input = content?.inputTranscription?.text;
      const output = content?.outputTranscription?.text;
      if (input || output || content?.turnComplete || content?.interrupted) {
        onTranscript({ input, output, complete: Boolean(content.turnComplete || content.interrupted) });
      }
      if (content?.turnComplete || content?.interrupted) {
        targetPinned = false;
        speechFrames = 0;
        onSpeechEnd?.();
      }
      if (!content?.interrupted) {
        for (const part of content?.modelTurn?.parts || []) {
          if (!part.inlineData?.mimeType?.startsWith('audio/pcm') || !part.inlineData.data) continue;
          const startAt = Math.max(nextStart, context.currentTime + 0.025);
          const source = playPcm(context, part.inlineData, startAt);
          nextStart = startAt + source.buffer.duration;
          playback.add(source);
          onStatus('Speaking');
          source.onended = () => {
            playback.delete(source);
            if (!playback.size && !controller.signal.aborted) onStatus('Listening');
          };
        }
      }
      if (message.goAway) stop(new Error('The Live Voice session ended. Start a new session to continue.'));
    } catch {
      stop(new Error('Live Voice received an unexpected response.'));
    }
  }

  async function start() {
    try {
      await context.resume();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
      if (controller.signal.aborted) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      microphone = stream;
      microphone.getAudioTracks()[0]?.addEventListener('ended', () => stop(new Error('The microphone was disconnected.')), { once: true });
      await context.audioWorklet.addModule('/jarvis-microphone.js');
      const { token, setup } = await actionsApi.liveToken({ timezone: browserTimezone(), allow_focus: allowFocus, hinglish }, controller.signal);
      if (controller.signal.aborted) return;
      processor = new AudioWorkletNode(context, 'jarvis-microphone');
      processor.port.onmessage = event => receiveMicrophone(event.data);
      context.createMediaStreamSource(microphone).connect(processor);
      // The processor writes no output. Keeping it connected lets browsers process the input.
      processor.connect(context.destination);
      socket = new WebSocket(`${LIVE_SOCKET}?access_token=${encodeURIComponent(token)}`);
      socket.binaryType = 'arraybuffer';
      socket.onopen = () => socket.send(JSON.stringify({ setup }));
      socket.onmessage = receive;
      socket.onerror = () => stop(new Error('Could not connect to Gemini Live.'));
      socket.onclose = () => stop(new Error('The Live Voice session ended.'));
      unopened = setTimeout(() => stop(new Error('Gemini Live did not answer in time.')), 15000);
      limit = setTimeout(() => stop(new Error('The 15-minute Live Voice session ended.')), 15 * 60 * 1000);
    } catch (error) {
      stop(error);
    }
  }

  void start();
  return { stop, quietMicrophone };
}
