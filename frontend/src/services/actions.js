import { actionsApi } from './api.js';

export const CALENDAR_PENDING = 'jarvis.calendar.pending';

export function browserTimezone() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
}

export function scheduleLabel(task) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium', timeStyle: 'short', timeZone: task.timezone,
  }).format(new Date(task.next_run_at)) + ` (${task.timezone})`;
}

export function supportsPush() {
  return window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

export async function pushSubscription() {
  if (!supportsPush()) return null;
  const registration = await navigator.serviceWorker.getRegistration('/');
  return registration ? registration.pushManager.getSubscription() : null;
}

export async function enablePush(publicKey) {
  if (await Notification.requestPermission() !== 'granted') {
    throw new Error('Allow notifications in your browser to enable push.');
  }
  await navigator.serviceWorker.register('/jarvis-sw.js', { scope: '/' });
  const registration = await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  const keyBytes = Uint8Array.from(atob(publicKey.replace(/-/g, '+').replace(/_/g, '/')), char => char.charCodeAt(0));
  const subscription = existing || await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes });
  try {
    await actionsApi.subscribe(subscription.toJSON());
  } catch (error) {
    if (!existing || error.status === 409) await subscription.unsubscribe();
    throw error;
  }
}

export async function disablePush(notifyServer = true) {
  const subscription = await pushSubscription();
  if (!subscription) return;
  try {
    if (notifyServer) await actionsApi.unsubscribe(subscription.endpoint);
  } finally {
    await subscription.unsubscribe();
  }
}
