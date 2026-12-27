import { useCallback, useEffect, useRef, useState } from 'react';
import { closeDesktopShare, desktopFrame, desktopOptions, desktopPresentation, openDesktopShare, readDesktopEvents } from '../services/desktopClient.js';
import { describeScreen, meaningKey, speechChunk, visualMeaningKey } from '../services/screenGuide.js';
import { localScreenMeaning, preloadScreenLexicon } from '../services/screenLexicon.js';

const INSTALLER_ORIGIN = 'https://jarvis-ai-assistant-eta-three.vercel.app';
const WINDOWS_INSTALLER = 'https://github.com/anirudhh55/Jarvis-Ai-Assistant/releases/download/screen-explainer-v1.0.0/JarvisScreenExplainerSetup.exe';
const COMPANION_LAUNCH_URL = 'jarvis-screen-explainer://open';

export default function DesktopGuide({ onFrame, model, hinglish, live, blocked, speak, enableAudio, stopSpeech }) {
  const hasInstaller = window.location.origin === INSTALLER_ORIGIN;
  const [code, setCode] = useState('');
  const [needsCode, setNeedsCode] = useState(!hasInstaller && !['localhost', '127.0.0.1'].includes(window.location.hostname));
  const [showLauncher, setShowLauncher] = useState(false);
  const [auto, setAuto] = useState(true);
  const [readAloud, setReadAloud] = useState(true);
  const [status, setStatus] = useState('');
  const [image, setImage] = useState(null);
  const [label, setLabel] = useState('');
  const [answer, setAnswer] = useState('');
  const [working, setWorking] = useState(false);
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

  const stop = useCallback(() => {
    const key = session.current;
    session.current = null;
    stream.current?.abort();
    stream.current = null;
    request.current?.abort();
    request.current = null;
    requestKind.current = null;
    resumeSpeech.current = null;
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
    setImage(null);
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
    setImage(null);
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
    setImage(null);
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
      setImage(frame.image);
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
        void present('Ask about this in voice or chat.');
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

  async function start(event, launch = false) {
    event.preventDefault();
    if (stream.current) return;
    enableAudio();
    const controller = new AbortController();
    stream.current = controller;
    setStatus('Connecting');
    setAnswer('');
    try {
      if (launch) window.location.assign(COMPANION_LAUNCH_URL);
      const key = await openDesktopShare(code.trim(), controller.signal, launch ? 8000 : 0);
      if (controller.signal.aborted) {
        void closeDesktopShare(key).catch(() => {});
        return;
      }
      session.current = key;
      setShowLauncher(false);
      setCode('');
      if (!options.current.auto) await desktopOptions(key, { hover: false });
      await readDesktopEvents(key, event => {
        if (event.kind === 'ready') setStatus('Screen Explainer active');
        else if (event.kind === 'stopped') updateStopped();
        else if (event.kind === 'hover-left') clearHover();
        else if (['hover', 'selection', 'hotkey'].includes(event.kind)) void handleTarget(event, key);
      }, controller.signal);
      if (!controller.signal.aborted) updateStopped();
    } catch (error) {
      if (controller.signal.aborted) return;
      updateStopped();
      if (error.status === 401) setNeedsCode(true);
      if (hasInstaller && error.code === 'DESKTOP_UNREACHABLE') setShowLauncher(true);
      setAnswer(error.message);
    }
  }

  return <section className="jarvis-screen-guide jarvis-desktop-guide" aria-label="Screen Explainer">
    <div>
      {!status ? <form className="jarvis-screen-controls" onSubmit={start}>
        {needsCode && <label>Pairing code <input type="password" value={code} autoComplete="off" onChange={event => setCode(event.target.value)} required /></label>}
        <button type="submit">{hasInstaller && !needsCode ? 'Enable Screen Explainer' : 'Start Screen Explainer'}</button>
        {hasInstaller && <a href={WINDOWS_INSTALLER}>Download Windows installer</a>}
        {showLauncher && <button type="button" onClick={event => void start(event, true)}>Open installed companion</button>}
      </form> : <div className="jarvis-screen-controls">
        <strong role="status">{status}</strong>
        <button type="button" onClick={updateStopped}>Stop Screen Explainer</button>
        <label><input type="checkbox" checked={auto} onChange={event => {
          setAuto(event.target.checked);
          if (!event.target.checked) clearHover();
          if (session.current) void desktopOptions(session.current, { hover: event.target.checked }).catch(error => setAnswer(error.message));
        }} /> Explain on hover</label>
        <label><input type="checkbox" checked={readAloud} onChange={event => { setReadAloud(event.target.checked); if (!event.target.checked) { activeSpeech.current = null; stopSpeech(); } }} /> Read aloud</label>
      </div>}
      <p>Hover over a word for its meaning or an image for what it shows. Highlight text to explain a passage. Shift+F8 explains the current target. Shift+F9 stops.</p>
      {!status && hasInstaller && <p>Install the companion once, then click Enable Screen Explainer and approve the connection in Windows.</p>}
      {!status && <details><summary>Manual companion setup</summary>
        <p><a href="/jarvis-desktop.py" download>Download the Python companion</a> and run <code>py -m pip install Pillow comtypes</code> once. Start it from your Downloads folder with <code>py jarvis-desktop.py --origin {window.location.origin}</code>. Enter its pairing code if prompted.</p>
      </details>}
      {label && <p><strong>{label}</strong></p>}
      <p aria-live="polite">{answer || (working ? 'Finding the meaning…' : live && image ? 'Ask about the selected item in Live Voice.' : '')}</p>
    </div>
    {image && <img src={image} alt="Last desktop area around your pointer" />}
  </section>;
}
