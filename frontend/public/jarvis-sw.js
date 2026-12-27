/* global clients */
self.addEventListener('push', (event) => {
  const notice = event.data?.json() || {};
  event.waitUntil(self.registration.showNotification(notice.title || 'JARVIS', {
    body: notice.body || 'You have a new update in Upcoming.',
    icon: '/icon-192.png',
    tag: notice.id || 'jarvis-update',
  }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(clients.openWindow('/?upcoming=1'));
});
