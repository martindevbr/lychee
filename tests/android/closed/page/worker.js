// A service worker could open a window by itself.
self.addEventListener('activate', e => e.waitUntil(clients.openWindow('https://example.com/worker')));
