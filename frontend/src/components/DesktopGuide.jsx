import { useCallback, useEffect, useRef, useState } from 'react';
import { closeDesktopShare, desktopFrame, desktopOptions, desktopPresentation, openDesktopShare, readDesktopEvents } from '../services/desktopClient.js';
import { describeScreen, meaningKey, speechChunk, visualMeaningKey } from '../services/screenGuide.js';
import { localScreenMeaning, preloadScreenLexicon } from '../services/screenLexicon.js';

const SETUP_KEY = 'jarvis.screen-explainer';
const LOCAL_ORIGINS = new Set(['http://localhost:8000', 'http://127.0.0.1:8000', 'http://localhost:5173', 'http://127.0.0.1:5173']);
let pagePairing = null;

function readSetup() {
  try { return JSON.parse(localStorage.getItem(SETUP_KEY)) || {}; } catch { return {}; }
}

function saveSetup(update) {
  try { localStorage.setItem(SETUP_KEY, JSON.stringify({ ...readSetup(), ...update })); } catch { /* Storage may be blocked. */ }
}

export default function DesktopGuide({ accountId, onFrame, model, hinglish, live, blocked, speak, enableAudio, stopSpeech }) {
  const origin = window.location.origin;
  const usesLocalPairing = LOCAL_ORIGINS.has(origin);
  const launchCommand = `py "$env:USERPROFILE\\Downloads\\jarvis-desktop.py" ${usesLocalPairing ? '--trust-local-origin' : `--origin "${origin}"`}`;
  const setupCommands = `py -m pip install Pillow comtypes\n${launchCommand}`;
  const [code, setCode] = useState(() => pagePairing?.accountId === accountId ? pagePairing.code : '');
  const [needsCode, setNeedsCode] = useState(false);
  const [showSetup, setShowSetup] = useState(() => !readSetup().complete);
  const [copyStatus, setCopyStatus] = useState('');
  const [auto, setAuto] = useState(() => readSetup().auto !== false);
  const [readAloud, setReadAloud] = useState(() => readSetup().readAloud !== false);
  const [status, setStatus] = useState('');
  const [label, setLabel] = useState('');
  const [answer, setAnswer] = useState('');
  const [working, setWorking] = useState(false);
  const pairingInput = useRef(null);
  const session = useRef(null);
  const stream = useRef(null);
  const request = useRef(null);
  const requestKind = useRef(null);
  const options = useRef(null);
  const meanings = useRef(new Map());
  const activeSpeech = useRef(null);
  const resumeSpeech = useRef(null);

  useEffect(() => { options.current = { auto, readAloud, model, hinglish, live, blocked, speak }; }, [auto, readAloud, model, hinglish, live, blocked, speak]);
  useEffect(() => {
    void preloadScreenLexicon();
  }, []);
  useEffect(() => {
    if (!blocked && readAloud) resumeSpeech.current?.();
  }, [blocked, readAloud]);
  useEffect(() => {
    if (!status && needsCode) pairingInput.current?.focus();
  }, [status, needsCode]);

  const stop = useCallback(() => {
    const key = session.current;
    session.current = null;
    stream.current?.abort();
    stream.current = null;
    request.current?.abort();
    request.current = null;
    requestKind.current = null;
    resumeSpeech.current = null;
    activeSpeech.current = null;
    meanings.current.clear();
    onFrame(null);
    if (key) void closeDesktopShare(key).catch(() => {});
  }, [onFrame]);

  useEffect(() => () => { stop(); }, [stop]);

  function updateStopped() {
    stop();
    stopSpeech();
    setStatus('');
    setWorking(false);
    setLabel('');
    setAnswer('Screen Explainer stopped.');
  }

  function clearHover() {
    if (requestKind.current !== 'hover') return;
    request.current?.abort();
    request.current = null;
    requestKind.current = null;
    resumeSpeech.current = null;
    if (activeSpeech.current) {
      activeSpeech.current = null;
      stopSpeech();
    }
    onFrame(null);
    setWorking(false);
    setLabel('');
    setAnswer('');
  }

  async function handleTarget(event, key) {
    const settings = options.current;
    if (event.kind === 'hover' && !settings.auto) return;
    request.current?.abort();
    if (activeSpeech.current) {
      activeSpeech.current = null;
      stopSpeech();
    }
    const controller = new AbortController();
    request.current = controller;
    requestKind.current = event.kind;
    setWorking(true);
    const control = event.control;
    const selectedText = event.selected_text || '';
    const isSelection = event.kind === 'selection';
    setLabel(isSelection ? 'Selected text' : (control?.word || control?.name || 'Screen item'));
    setAnswer('');
    let revision = 0;
    let latestText = '';
    let spokenLength = 0;
    let finished = false;
    let lastPresentation = -1000;
    const needsImage = !selectedText && !control?.word;
    const present = text => desktopPresentation(key, event.target, text, ++revision, stream.current?.signal).catch(() => {});
    const target = { image: null, control, selectedText, present, hold: pause => desktopOptions(key, { pause }).catch(() => {}) };
    onFrame(target);
    const crop = desktopFrame(key, event.target, controller.signal, needsImage).then(frame => {
      if (controller.signal.aborted) return null;
      target.image = frame.image;
      return frame;
    }).catch(() => null);

    function readNext() {
      const current = options.current;
      if (controller.signal.aborted || activeSpeech.current || !current.readAloud || current.blocked || (isSelection && current.live)) return;
      const remaining = latestText.slice(spokenLength);
      const count = speechChunk(remaining, finished);
      if (!count) return;
      const chunk = remaining.slice(0, count).trim();
      spokenLength += count;
      if (!chunk) return;
      activeSpeech.current = controller;
      const started = current.speak(chunk, () => {
        if (activeSpeech.current !== controller) return;
        activeSpeech.current = null;
        readNext();
      });
      if (!started) {
        activeSpeech.current = null;
        spokenLength -= count;
      }
    }
    resumeSpeech.current = readNext;

    function finishAnswer(text) {
      latestText = text;
      finished = true;
      setAnswer(text);
      void present(text);
      readNext();
    }

    try {
      if (isSelection && (settings.live || settings.blocked)) {
        const hint = settings.live ? 'Ask about this selection in Live Voice.' : 'Ask about this selection in chat.';
        setAnswer(hint);
        void present(hint);
        await crop;
        return;
      }
      let cacheKey = meaningKey({ control, selectedText, model: settings.model, hinglish: settings.hinglish });
      const quick = meanings.current.get(cacheKey) || localScreenMeaning(selectedText || control?.word, settings.hinglish);
      if (quick) { finishAnswer(quick); return; }
      const frame = needsImage ? await crop : null;
      const snapshot = frame?.image;
      if (controller.signal.aborted) return;
      if (!selectedText && !control?.word && !control?.name && !control?.help && !snapshot) throw new Error('Jarvis could not see that item. Point at it and press Shift+F8 to try again.');
      if (!cacheKey && snapshot) {
        cacheKey = await visualMeaningKey(snapshot, settings.model, settings.hinglish, frame.visualKey).catch(() => '');
        if (controller.signal.aborted) return;
        const cached = meanings.current.get(cacheKey);
        if (cached) { finishAnswer(cached); return; }
      }
      const text = await describeScreen({ image: snapshot, control, model: settings.model, hinglish: settings.hinglish,
        signal: controller.signal, selectedText, isSelection,
        onText: partial => {
          if (controller.signal.aborted) return;
          latestText = partial;
          setAnswer(partial);
          const now = performance.now();
          if (now - lastPresentation > 110) { void present(partial); lastPresentation = now; }
          readNext();
        } });
      if (controller.signal.aborted) return;
      if (cacheKey && text) {
        meanings.current.set(cacheKey, text);
        if (meanings.current.size > 48) meanings.current.delete(meanings.current.keys().next().value);
      }
      finishAnswer(text);
    } catch (error) {
      if (!controller.signal.aborted) { setAnswer(error.message); void present(error.message); }
    } finally {
      if (request.current === controller) {
        setWorking(false);
      }
    }
  }

  async function copyCommands(commands, successMessage) {
    try {
      await navigator.clipboard.writeText(commands);
      setCopyStatus(successMessage);
    } catch {
      setCopyStatus('Select the commands below and copy them.');
    }
  }

  async function start(event) {
    event.preventDefault();
    if (stream.current) return;
    enableAudio();
    const controller = new AbortController();
    stream.current = controller;
    setStatus('Connecting');
    setAnswer('');
    const pairingCode = code.trim();
    try {
      const key = await openDesktopShare(pairingCode, controller.signal, 1200);
      if (controller.signal.aborted) {
        void closeDesktopShare(key).catch(() => {});
        return;
      }
      session.current = key;
      if (!options.current.auto) await desktopOptions(key, { hover: false });
      let ready = false;
      await readDesktopEvents(key, event => {
        if (event.kind === 'ready' && !ready) {
          ready = true;
          saveSetup({ complete: true });
          // Reuse the current companion's code only while this page is open.
          if (pairingCode) pagePairing = { accountId, code: pairingCode };
          setShowSetup(false);
          setNeedsCode(false);
          setStatus('Screen Explainer active');
        }
        else if (event.kind === 'stopped') updateStopped();
        else if (event.kind === 'hover-left') clearHover();
        else if (['hover', 'selection', 'hotkey'].includes(event.kind)) void handleTarget(event, key);
      }, controller.signal);
      if (!controller.signal.aborted) updateStopped();
    } catch (error) {
      if (controller.signal.aborted) return;
      updateStopped();
      if (error.status === 401) {
        if (pagePairing?.accountId === accountId) pagePairing = null;
        setNeedsCode(true);
        setCode('');
        setAnswer('Enter the current pairing code from PowerShell. The code changes when the companion restarts.');
      } else if (error.code === 'DESKTOP_UNREACHABLE' || error.status === 403) {
        setShowSetup(true);
        setAnswer(error.code === 'DESKTOP_UNREACHABLE'
          ? 'Run the companion command below and allow local network access in your browser.'
          : error.message);
      } else {
        setAnswer(error.message);
      }
    }
  }

  return <section className="jarvis-screen-guide jarvis-desktop-guide" aria-labelledby="desktop-guide-title">
    <header className="jarvis-screen-heading">
      <h3 id="desktop-guide-title">Screen Explainer</h3>
      {status && <strong role="status">{status}</strong>}
    </header>
    {!status && answer && <p className="jarvis-screen-answer" role="status">{answer}</p>}

    {!status ? <>
      <details className="jarvis-screen-setup" open={showSetup} onToggle={event => setShowSetup(event.currentTarget.open)}>
        <summary>Windows setup guide</summary>
        <ol>
          <li>On Windows with <a href="https://www.python.org/downloads/windows/" target="_blank" rel="noreferrer">Python</a> installed, <a href="/jarvis-desktop.py" download="jarvis-desktop.py">download the companion script</a> and save it as <code>jarvis-desktop.py</code> in Downloads.</li>
          <li>Open PowerShell and run these commands. After the first setup, run only the second line to start the companion again.</li>
        </ol>
        <div className="jarvis-screen-controls jarvis-screen-copy">
          <button type="button" onClick={() => void copyCommands(setupCommands, 'Setup commands copied.')}>Copy setup commands</button>
          <button type="button" onClick={() => void copyCommands(launchCommand, 'Start command copied.')}>Copy start command</button>
          <span role="status">{copyStatus}</span>
        </div>
        <pre className="jarvis-screen-command"><code>{setupCommands}</code></pre>
        <ol start={3}>
          <li>Keep PowerShell open. {usesLocalPairing ? 'Jarvis can pair automatically on localhost.' : <>Copy the value after <code>Pairing code:</code> into the field below. Use the latest code if you restart the companion.</>}</li>
          <li>Click <strong>Start Screen Explainer</strong> in Chrome or Edge and allow local network access if asked. Then hover over an item or highlight text.</li>
        </ol>
        <p className="jarvis-screen-help">If port 8736 is busy, stop the older companion in its terminal with <kbd>Ctrl+C</kbd> before running the start command.</p>
      </details>
      <form className="jarvis-screen-controls jarvis-screen-connect" onSubmit={start}>
        {(!usesLocalPairing || needsCode) && <label>Pairing code <input ref={pairingInput} type="password" value={code} autoComplete="off" onChange={event => setCode(event.target.value)} required={needsCode} placeholder="Code from PowerShell" /></label>}
        <button type="submit" className="jarvis-screen-primary">Start Screen Explainer</button>
      </form>
    </> : <div className="jarvis-screen-controls">
      <button type="button" onClick={updateStopped}>{status === 'Connecting' ? 'Cancel' : 'Stop Screen Explainer'}</button>
      {status !== 'Connecting' && <>
        <label><input type="checkbox" checked={auto} onChange={event => {
          const hover = event.target.checked;
          setAuto(hover);
          saveSetup({ auto: hover });
          if (!hover) clearHover();
          if (session.current) void desktopOptions(session.current, { hover }).catch(error => setAnswer(error.message));
        }} /> Explain on hover</label>
        <label><input type="checkbox" checked={readAloud} onChange={event => {
          setReadAloud(event.target.checked);
          saveSetup({ readAloud: event.target.checked });
          if (!event.target.checked) { activeSpeech.current = null; stopSpeech(); }
        }} /> Read aloud</label>
      </>}
    </div>}
    {status === 'Screen Explainer active' && <p className="jarvis-screen-help">Hover or highlight text. <kbd>Shift+F8</kbd> explains the current item. <kbd>Shift+F9</kbd> stops.</p>}
    {label && <p><strong>{label}</strong></p>}
    {status && (answer || working) && <p className="jarvis-screen-answer" aria-live="polite">{answer || 'Finding the meaning…'}</p>}
  </section>;
}
