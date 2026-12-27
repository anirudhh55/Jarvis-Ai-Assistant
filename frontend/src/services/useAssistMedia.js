import { useCallback, useEffect, useRef, useState } from 'react';
import { connectLiveVoice } from './liveVoice.js';

const EMPTY_TRANSCRIPT = { input: '', output: '', complete: false };

export function useAssistMedia(notify) {
  const [liveStatus, setLiveStatus] = useState('');
  const [liveTranscript, setLiveTranscript] = useState(EMPTY_TRANSCRIPT);
  const liveSession = useRef(null);
  const quietLiveMicrophone = useCallback(active => liveSession.current?.quietMicrophone(active) ?? true, []);

  const stopLive = useCallback(() => {
    liveSession.current?.stop();
    setLiveTranscript(EMPTY_TRANSCRIPT);
  }, []);

  const startLive = useCallback(({ onTool, allowFocus, hinglish, getDesktopFrame, onSpeechStart, onSpeechEnd, onDesktopTranscript }) => {
    if (liveSession.current) return;
    setLiveStatus('Connecting');
    setLiveTranscript(EMPTY_TRANSCRIPT);
    try {
      liveSession.current = connectLiveVoice({
        onTool,
        allowFocus,
        hinglish,
        onSpeechStart,
        onSpeechEnd,
        onStatus: setLiveStatus,
        getFrame: () => getDesktopFrame?.(),
        onTranscript: ({ input, output, complete }) => {
          onDesktopTranscript?.(output, complete);
          setLiveTranscript(previous => {
            const reset = previous.complete && (input || output);
            return {
              input: ((reset ? '' : previous.input) + (input || '')).slice(-600),
              output: ((reset ? '' : previous.output) + (output || '')).slice(-600),
              complete: complete || (previous.complete && !reset),
            };
          });
        },
        onEnd: (error) => {
          liveSession.current = null;
          setLiveStatus('');
          if (error && error.name !== 'AbortError') notify(error.message || 'Live Voice ended.', 'error');
        },
      });
    } catch (error) {
      setLiveStatus('');
      notify(error.message || 'Could not start Live Voice.', 'error');
    }
  }, [notify]);

  useEffect(() => () => {
    liveSession.current?.stop();
  }, []);

  return { liveStatus, liveTranscript, startLive, stopLive, quietLiveMicrophone };
}
