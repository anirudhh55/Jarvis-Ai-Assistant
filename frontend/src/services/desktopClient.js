const COMPANION = 'http://127.0.0.1:8736';

async function desktopRequest(path, options) {
  let response;
  try {
    response = await fetch(`${COMPANION}${path}`, {
      ...options, credentials: 'omit', mode: 'cors', targetAddressSpace: 'loopback', cache: 'no-store', redirect: 'error',
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    const networkError = new Error('Could not reach this PC’s companion. Allow local network access if your browser asks.', { cause: error });
    networkError.code = 'DESKTOP_UNREACHABLE';
    throw networkError;
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = new Error(body.detail || `Desktop companion returned ${response.status}.`);
    error.status = response.status;
    throw error;
  }
  return response;
}

export async function openDesktopShare(code, signal, waitMs = 0) {
  const headers = code ? { Authorization: `Bearer ${code}` } : {};
  const deadline = performance.now() + waitMs;
  while (true) {
    signal?.throwIfAborted();
    try {
      const response = await desktopRequest('/session', { method: 'POST', headers, signal });
      const { session } = await response.json();
      return session;
    } catch (error) {
      if (error.code !== 'DESKTOP_UNREACHABLE' || performance.now() >= deadline) throw error;
      await new Promise(resolve => setTimeout(resolve, 350));
    }
  }
}

export async function closeDesktopShare(session) {
  await desktopRequest('/session', { method: 'DELETE', headers: { 'X-Jarvis-Session': session }, keepalive: true });
}

export async function readDesktopEvents(session, onEvent, signal) {
  const response = await desktopRequest('/events', { headers: { 'X-Jarvis-Session': session }, signal });
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = '';
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read();
      if (done) return;
      pending += value;
      const lines = pending.split('\n');
      pending = lines.pop();
      for (const line of lines) if (line) onEvent(JSON.parse(line));
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

export function desktopPresentation(session, target, text, revision, signal) {
  return desktopRequest(`/present/${encodeURIComponent(target)}`, { method: 'POST', signal,
    headers: { 'X-Jarvis-Session': session, 'Content-Type': 'application/json' }, body: JSON.stringify({ text, revision }) });
}

export function desktopOptions(session, options) {
  return desktopRequest('/options', { method: 'POST', headers: { 'X-Jarvis-Session': session, 'Content-Type': 'application/json' }, body: JSON.stringify(options) });
}

export async function desktopFrame(session, target, signal, wide = false) {
  const capture = () => desktopRequest(`/${wide ? 'context' : 'frame'}/${encodeURIComponent(target)}`, { headers: { 'X-Jarvis-Session': session }, signal });
  const response = await capture().catch(error => {
    if (error.status !== 422 || signal?.aborted) throw error;
    return capture();
  });
  const blob = await response.blob();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Could not read the captured desktop image.'));
    reader.onload = () => resolve({ image: reader.result, visualKey: response.headers.get('X-Jarvis-Visual-Key') || '' });
    reader.readAsDataURL(blob);
  });
}
