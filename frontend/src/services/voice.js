export function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function supportsMediaRecorder() {
  return (
    typeof window !== 'undefined' &&
    typeof window.MediaRecorder !== 'undefined' &&
    Boolean(navigator?.mediaDevices?.getUserMedia)
  );
}

export function isVoiceInputSupported() {
  return Boolean(getSpeechRecognitionCtor()) || supportsMediaRecorder();
}

export function isSecureVoiceContext() {
  if (typeof window === 'undefined') return false;
  return Boolean(window.isSecureContext) || ['localhost', '127.0.0.1'].includes(window.location.hostname);
}

export function mapSpeechError(errorCode) {
  switch (errorCode) {
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Microphone access was blocked. Allow microphone permission in your browser settings and try again.';
    case 'audio-capture':
      return 'No microphone was detected. Connect a microphone and try again.';
    case 'no-speech':
      return 'No speech was detected. Try speaking clearly closer to your microphone.';
    case 'network':
      return 'Browser speech recognition network error. Switching to server audio transcription if available.';
    case 'aborted':
      return '';
    default:
      return `Voice recognition error (${errorCode || 'unknown'}).`;
  }
}

export function pickPreferredMimeType() {
  if (typeof window === 'undefined' || typeof window.MediaRecorder === 'undefined') return '';
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
    'audio/ogg',
  ];
  return candidates.find(type => window.MediaRecorder.isTypeSupported?.(type)) || '';
}

export function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = String(reader.result || '');
      const comma = result.indexOf(',');
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(new Error('Could not read recorded audio.'));
    reader.readAsDataURL(blob);
  });
}

export function cleanTextForSpeech(rawText) {
  if (!rawText) return '';
  return rawText
    .replace(/```[\s\S]*?```/g, ' Code block omitted. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/[*_~>|]+/g, ' ')
    .replace(/^\s*[-+•]\s+/gm, '')
    .replace(/^\s*\d+\.\s+/gm, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function splitIntoSpeechChunks(text, maxLength = 180) {
  const cleaned = cleanTextForSpeech(text);
  if (!cleaned) return [];
  const sentences = cleaned.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || [cleaned];
  const chunks = [];
  let current = '';

  for (const raw of sentences) {
    const sentence = raw.trim();
    if (!sentence) continue;
    if (sentence.length > maxLength) {
      if (current) {
        chunks.push(current);
        current = '';
      }
      const words = sentence.split(/\s+/);
      for (const word of words) {
        if ((current + ' ' + word).trim().length > maxLength) {
          if (current) chunks.push(current);
          current = word;
        } else {
          current = current ? `${current} ${word}` : word;
        }
      }
    } else if ((current + ' ' + sentence).trim().length > maxLength) {
      if (current) chunks.push(current);
      current = sentence;
    } else {
      current = current ? `${current} ${sentence}` : sentence;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export function selectBestVoice(voices, preferredName = '', preferredLang = 'en-US') {
  if (!voices || !voices.length) return null;
  if (preferredName) {
    const exact = voices.find(v => v.name === preferredName);
    if (exact) return exact;
  }
  const langLower = (preferredLang || 'en-US').toLowerCase();
  const langPrefix = langLower.split('-')[0];

  return (
    voices.find(v => v.lang?.toLowerCase() === langLower && /natural|neural|google|enhanced/i.test(v.name)) ||
    voices.find(v => v.lang?.toLowerCase() === langLower && /male|daniel|david|uk|george/i.test(v.name)) ||
    voices.find(v => v.lang?.toLowerCase() === langLower) ||
    voices.find(v => v.lang?.toLowerCase().startsWith(`${langPrefix}-`)) ||
    voices.find(v => v.name.includes('Google UK English Male')) ||
    voices.find(v => v.default) ||
    voices[0]
  );
}

let speechSessionId = 0;
let keepAliveTimer = null;

export function unlockSpeechSynthesis() {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
  try {
    if (window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
    }
  } catch {
    // Ignore browser speech state quirks.
  }
}

export function stopSpeaking() {
  speechSessionId += 1;
  if (keepAliveTimer) {
    clearInterval(keepAliveTimer);
    keepAliveTimer = null;
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // Ignore cancel failures on unsupported mobile webviews.
    }
  }
}

export function speakText(text, options = {}) {
  const {
    voiceName = '',
    lang = 'en-US',
    rate = 1.0,
    pitch = 0.95,
    onStart,
    onEnd,
    onError,
  } = options;

  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    onError?.('Your browser does not support voice output.');
    return false;
  }

  const chunks = splitIntoSpeechChunks(text);
  if (!chunks.length) {
    onEnd?.();
    return false;
  }

  stopSpeaking();
  const currentSession = ++speechSessionId;
  const voices = window.speechSynthesis.getVoices();
  const chosenVoice = selectBestVoice(voices, voiceName, lang);

  let index = 0;
  let started = false;

  // Workaround for Chrome silently pausing utterances longer than ~15s.
  keepAliveTimer = setInterval(() => {
    if (currentSession !== speechSessionId) {
      clearInterval(keepAliveTimer);
      keepAliveTimer = null;
      return;
    }
    if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
      window.speechSynthesis.pause();
      window.speechSynthesis.resume();
    }
  }, 10000);

  const speakNext = () => {
    if (currentSession !== speechSessionId) return;
    if (index >= chunks.length) {
      if (keepAliveTimer) {
        clearInterval(keepAliveTimer);
        keepAliveTimer = null;
      }
      onEnd?.();
      return;
    }

    const utterance = new SpeechSynthesisUtterance(chunks[index]);
    index += 1;
    if (chosenVoice) utterance.voice = chosenVoice;
    utterance.lang = chosenVoice?.lang || lang;
    utterance.rate = Math.min(2.0, Math.max(0.5, Number(rate) || 1.0));
    utterance.pitch = Math.min(2.0, Math.max(0.5, Number(pitch) || 0.95));

    utterance.onstart = () => {
      if (currentSession !== speechSessionId) return;
      if (!started) {
        started = true;
        onStart?.();
      }
    };
    utterance.onend = () => {
      if (currentSession !== speechSessionId) return;
      speakNext();
    };
    utterance.onerror = (event) => {
      if (currentSession !== speechSessionId) return;
      if (event.error === 'canceled' || event.error === 'interrupted') return;
      if (keepAliveTimer) {
        clearInterval(keepAliveTimer);
        keepAliveTimer = null;
      }
      onError?.(`Voice playback error (${event.error || 'unknown'}).`);
      onEnd?.();
    };

    try {
      window.speechSynthesis.speak(utterance);
    } catch (err) {
      if (keepAliveTimer) {
        clearInterval(keepAliveTimer);
        keepAliveTimer = null;
      }
      onError?.(err.message || 'Voice playback failed.');
      onEnd?.();
    }
  };

  speakNext();
  return true;
}
