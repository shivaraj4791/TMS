// Minimal service worker so phones offer "Install app". It caches nothing: order details
// always come fresh from the shop and are never stored on the phone.
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener("fetch", function () { /* network as usual */ });
