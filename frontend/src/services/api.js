const RAW_BASE = (import.meta.env?.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
export const API_BASE = RAW_BASE;

const TOKEN_STORAGE_KEY = 'jarvis.auth.token';
let inMemoryToken = null;
let unauthorizedHandler = null;

function isCrossOrigin() {
  if (!API_BASE) return false;
  if (typeof window === 'undefined') return true;
  try {
    return new URL(API_BASE, window.location.origin).origin !== window.location.origin;
  } catch {
    return true;
  }
}

export function setAuthToken(token) {
  const crossOrigin = isCrossOrigin();
  inMemoryToken = token && crossOrigin ? token : null;
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    if (token && crossOrigin) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Private browsing or storage quota disabled.
  }
}

export function getAuthToken() {
  if (!isCrossOrigin()) return null;
  if (inMemoryToken) return inMemoryToken;
  if (typeof window === 'undefined') return null;
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    inMemoryToken = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    return inMemoryToken;
  } catch {
    return null;
  }
}

export function onUnauthorized(handler) {
  unauthorizedHandler = handler;
}

export function buildHeaders(extra = {}) {
  const headers = { ...extra };
  const token = getAuthToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body,
    headers = {},
    signal,
    timeoutMs = 20000,
    skipAuthEvent = false,
  } = options;

  const controller = new AbortController();
  const timer = timeoutMs ? setTimeout(() => controller.abort(), timeoutMs) : null;
  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      signal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  try {
    const reqHeaders = buildHeaders(headers);
    let payload = body;
    if (body !== undefined && !(body instanceof FormData) && typeof body !== 'string') {
      reqHeaders['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }

    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: reqHeaders,
      body: payload,
      credentials: 'include',
      signal: controller.signal,
    });

    if (response.status === 401 && !skipAuthEvent && typeof unauthorizedHandler === 'function') {
      setAuthToken(null);
      unauthorizedHandler();
    }

    if (response.status === 204) {
      return null;
    }

    const contentType = response.headers.get('content-type') || '';
    const data = contentType.includes('application/json')
      ? await response.json().catch(() => ({}))
      : await response.text().catch(() => '');

    if (!response.ok) {
      let detail = `Request failed (${response.status}).`;
      if (data && typeof data === 'object') {
        if (typeof data.detail === 'string') {
          detail = data.detail;
        } else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
          detail = String(data.detail[0].msg).replace(/^Value error,\s*/i, '');
        } else if (typeof data.error === 'string') {
          detail = data.error;
        }
      }
      const err = new Error(detail);
      err.status = response.status;
      err.data = data;
      throw err;
    }

    return data;
  } catch (error) {
    if (error.name === 'AbortError') {
      const abortErr = new Error(signal?.aborted ? 'Request cancelled.' : 'Request timed out. Please try again.');
      abortErr.name = 'AbortError';
      throw abortErr;
    }
    throw error;
  } finally {
    if (timer) clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onExternalAbort);
  }
}

export const authApi = {
  getSettings: () => apiRequest('/api/v1/settings', { skipAuthEvent: true }),
  me: () => apiRequest('/api/v1/auth/me', { skipAuthEvent: true }),
  register: (payload) => apiRequest('/api/v1/auth/register', { method: 'POST', body: payload, skipAuthEvent: true }),
  login: (payload) => apiRequest('/api/v1/auth/login', { method: 'POST', body: payload, skipAuthEvent: true }),
  logout: () => apiRequest('/api/v1/auth/logout', { method: 'POST', skipAuthEvent: true }),
  updateProfile: (displayName) => apiRequest('/api/v1/auth/me', { method: 'PATCH', body: { display_name: displayName } }),
  changePassword: (currentPassword, newPassword) => apiRequest('/api/v1/auth/change-password', {
    method: 'POST',
    body: { current_password: currentPassword, new_password: newPassword },
  }),
  deleteAccount: (password) => apiRequest('/api/v1/auth/me', { method: 'DELETE', body: { password } }),
  listSessions: () => apiRequest('/api/v1/auth/sessions'),
  revokeSession: (sessionId) => apiRequest(`/api/v1/auth/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' }),
};

export const prefsApi = {
  get: () => apiRequest('/api/v1/preferences'),
  update: (payload) => apiRequest('/api/v1/preferences', { method: 'PUT', body: payload }),
};

export const conversationsApi = {
  list: () => apiRequest('/api/v1/conversations'),
  create: (title = 'New conversation', project_id = null) => apiRequest('/api/v1/conversations', { method: 'POST', body: { title, project_id } }),
  get: (id) => apiRequest(`/api/v1/conversations/${encodeURIComponent(id)}`),
  rename: (id, title) => apiRequest(`/api/v1/conversations/${encodeURIComponent(id)}`, { method: 'PATCH', body: { title } }),
  remove: (id) => apiRequest(`/api/v1/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  saveMessage: (conversationId, message) => apiRequest(`/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: 'POST',
    body: message,
    timeoutMs: 30000,
  }),
};

export const memoriesApi = {
  list: () => apiRequest('/api/v1/memories'),
  create: (fact, category = 'Saved by user') => apiRequest('/api/v1/memories', { method: 'POST', body: { fact, category } }),
  remove: (id) => apiRequest(`/api/v1/memories/${encodeURIComponent(id)}`, { method: 'DELETE' }),
};

export const actionsApi = {
  tasks: (signal) => apiRequest('/api/v1/tasks', { signal }),
  schedule: (body) => apiRequest('/api/v1/tasks', { method: 'POST', body }),
  cancel: (id) => apiRequest(`/api/v1/tasks/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  notices: () => apiRequest('/api/v1/notices'),
  read: (id) => apiRequest(`/api/v1/notices/${encodeURIComponent(id)}/read`, { method: 'POST' }),
  subscribe: (body) => apiRequest('/api/v1/push/subscription', { method: 'PUT', body }),
  unsubscribe: (endpoint) => apiRequest('/api/v1/push/subscription', { method: 'DELETE', body: { endpoint } }),
  focus: (body) => apiRequest('/api/v1/system/focus', { method: 'POST', body }),
  liveToken: (body, signal) => apiRequest('/api/v1/live/token', { method: 'POST', body, signal }),
};

export const calendarApi = {
  status: (signal) => apiRequest('/api/v1/calendar', { signal }),
  authorize: (actions = false) => apiRequest(`/api/v1/calendar/authorize?actions=${actions}`, { method: 'POST' }),
  complete: (body) => apiRequest('/api/v1/calendar/complete', { method: 'POST', body }),
  disconnect: () => apiRequest('/api/v1/calendar', { method: 'DELETE' }),
  availability: (body) => apiRequest('/api/v1/calendar/availability', { method: 'POST', body }),
  createEvent: (body) => apiRequest('/api/v1/calendar/events', { method: 'POST', body }),
};

export const workspaceApi = {
  projects: () => apiRequest('/api/v1/projects'),
  saveProject: (body, id) => apiRequest(id ? `/api/v1/projects/${id}` : '/api/v1/projects', { method: id ? 'PUT' : 'POST', body }),
  removeProject: (id) => apiRequest(`/api/v1/projects/${id}`, { method: 'DELETE' }),
  documents: (id) => apiRequest(`/api/v1/projects/${id}/documents`),
  uploadPdf: async (id, file) => {
    const response = await fetch(`${API_BASE}/api/v1/projects/${id}/documents?filename=${encodeURIComponent(file.name)}`, {
      method: 'POST', credentials: 'include', headers: buildHeaders({ 'Content-Type': 'application/pdf' }), body: file,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Could not upload the PDF.');
    return result;
  },
  removeDocument: (project, document) => apiRequest(`/api/v1/projects/${project}/documents/${document}`, { method: 'DELETE' }),
  page: (project, document, page) => apiRequest(`/api/v1/projects/${project}/documents/${document}/pages/${page}`),
  context: (id, query, signal) => apiRequest(`/api/v1/projects/${id}/context?query=${encodeURIComponent(query.slice(0, 2000))}`, { signal }),
  routines: () => apiRequest('/api/v1/routines'),
  saveRoutine: (body, id) => apiRequest(id ? `/api/v1/routines/${id}` : '/api/v1/routines', { method: id ? 'PUT' : 'POST', body }),
  removeRoutine: (id) => apiRequest(`/api/v1/routines/${id}`, { method: 'DELETE' }),
  runRoutine: (id, body) => apiRequest(`/api/v1/routines/${id}/run`, { method: 'POST', body }),
};
