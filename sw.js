/* 매일영어 연습 서비스 워커
   - 앱 껍데기 + 데이터(JSON)는 설치 시 캐시
   - MP3 는 처음 재생할 때 그때그때 통째로 받아 캐시 (56MB 선다운로드 방지)
   - 캐시된 MP3 는 Range 요청에도 206 으로 잘라 응답해 탐색(문장 이동)이 된다
*/
const VERSION = 'v6';
const SHELL = 'shell-' + VERSION;
const DATA = 'data-' + VERSION;
const MEDIA = 'media-' + VERSION;

const SHELL_FILES = [
  './',
  './index.html',
  './styles.css',
  './app.js',
  './manifest.webmanifest',
  './icons/icon-192.png?v=5',
  './icons/icon-512.png?v=5'
];
const DATA_FILES = [
  './data/level1.json',
  './data/level2.json',
  './data/level3.json',
  './data/level4.json'
];

self.addEventListener('install', (e) => {
  e.waitUntil((async () => {
    const shell = await caches.open(SHELL);
    await shell.addAll(SHELL_FILES);
    const data = await caches.open(DATA);
    await data.addAll(DATA_FILES);
    self.skipWaiting();
  })());
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => ![SHELL, DATA, MEDIA].includes(k)).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

function rangedFrom(response, rangeHeader) {
  return response.arrayBuffer().then((buf) => {
    const size = buf.byteLength;
    const m = /bytes=(\d*)-(\d*)/.exec(rangeHeader || '');
    if (!m) {
      return new Response(buf, {
        headers: { 'Content-Type': 'audio/mpeg', 'Content-Length': String(size), 'Accept-Ranges': 'bytes' }
      });
    }
    let start = m[1] ? parseInt(m[1], 10) : 0;
    let end = m[2] ? parseInt(m[2], 10) : size - 1;
    end = Math.min(end, size - 1);
    if (start > end) start = end;
    const chunk = buf.slice(start, end + 1);
    return new Response(chunk, {
      status: 206,
      headers: {
        'Content-Type': 'audio/mpeg',
        'Content-Range': 'bytes ' + start + '-' + end + '/' + size,
        'Content-Length': String(end - start + 1),
        'Accept-Ranges': 'bytes'
      }
    });
  });
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  const path = url.pathname;

  if (/\.mp3$/i.test(path)) {
    e.respondWith((async () => {
      const cache = await caches.open(MEDIA);
      let full = await cache.match(path);
      if (!full) {
        try {
          const res = await fetch(url.href, { credentials: 'same-origin' });  // Range 없는 전체 요청
          if (res && res.status === 200) {
            await cache.put(path, res.clone());
            full = res;
          } else {
            return res;
          }
        } catch (err) {
          return Response.error();
        }
      }
      const range = req.headers.get('Range');
      return range ? rangedFrom(full, range) : full;
    })());
    return;
  }

  if (/\/data\/level[1-4]\.json$/i.test(path)) {
    e.respondWith((async () => {
      const cache = await caches.open(DATA);
      const hit = await cache.match(req, { ignoreSearch: true });
      if (hit) return hit;
      try {
        const res = await fetch(req);
        if (res && res.ok) await cache.put(req, res.clone());
        return res;
      } catch (err) {
        return Response.error();
      }
    })());
    return;
  }

  if (req.mode === 'navigate') {
    e.respondWith((async () => {
      try {
        return await fetch(req);
      } catch (err) {
        const shell = await caches.open(SHELL);
        return (await shell.match('./index.html')) || Response.error();
      }
    })());
    return;
  }

  e.respondWith((async () => {
    const cache = await caches.open(SHELL);
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    try {
      const res = await fetch(req);
      if (res && res.ok) await cache.put(req, res.clone());
      return res;
    } catch (err) {
      return Response.error();
    }
  })());
});
