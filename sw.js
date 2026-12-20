// 이전 안내용 정리 서비스워커 — 예전 캐시를 지우고 스스로 해제한 뒤 새 주소로 보낸다.
self.addEventListener('install', function () {
  self.skipWaiting();
});
self.addEventListener('activate', function (event) {
  event.waitUntil((async function () {
    try {
      var keys = await caches.keys();
      await Promise.all(keys.map(function (k) { return caches.delete(k); }));
    } catch (e) {}
    try { await self.registration.unregister(); } catch (e) {}
    var clients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    clients.forEach(function (c) {
      try { if (c.navigate) c.navigate(c.url); else c.postMessage('reload'); } catch (e) {}
    });
  })());
});
// 어떤 요청도 가로채지 않는다(항상 네트워크의 새 안내 페이지를 받는다).
