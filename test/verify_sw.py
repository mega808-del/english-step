#!/usr/bin/env python3
"""서비스 워커 검증: MP3 온디맨드 캐시 · 오프라인 재생 · 오프라인 탐색(Range)"""
import asyncio, http.server, os, re, socketserver, threading
from playwright.async_api import async_playwright

PARENT = "/workspace"
PORT = 8752


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=PARENT, **kw)

    def log_message(self, *a):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path) or self.headers.get("Range") is None:
            return super().send_head()
        f = open(path, "rb")
        size = os.fstat(f.fileno()).st_size
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers["Range"].strip())
        if not m:
            f.close()
            return super().send_head()
        start = int(m.group(1) or 0)
        end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        f.seek(start)
        self._range_left = end - start + 1
        return f

    def copyfile(self, source, outputfile):
        left = getattr(self, "_range_left", None)
        if left is None:
            return super().copyfile(source, outputfile)
        while left > 0:
            c = source.read(min(65536, left))
            if not c:
                break
            outputfile.write(c)
            left -= len(c)


async def main():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/english-step/" % PORT
    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))
        print(("PASS " if ok else "FAIL ") + name + (("  ·  " + str(detail)) if detail and not ok else ""))

    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        ctx = await b.new_context(viewport={"width": 360, "height": 800})
        pg = await ctx.new_page()
        await pg.goto(base, wait_until="networkidle")
        await pg.wait_for_timeout(1500)
        await pg.reload(wait_until="networkidle")
        await pg.wait_for_timeout(900)

        await pg.click("#setList .set-card:first-child")
        await pg.wait_for_timeout(700)
        await pg.click("#playAllBtn")
        await pg.wait_for_timeout(1800)
        await pg.click("#playAllBtn")
        await pg.wait_for_timeout(600)
        media = await pg.evaluate("""async () => { const keys = await caches.keys();
            const name = keys.find(k => k.startsWith('media-')); if (!name) return {count: 0, first: null};
            const c = await caches.open(name); const k = await c.keys();
            return {name: name, count: k.length, first: k[0] ? k[0].url : null}; }""")
        check("S1 재생한 MP3 가 캐시에 저장됨", media["count"] >= 1, media)

        # 오프라인: 앱 껍데기 + 목록
        await ctx.set_offline(True)
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_timeout(1200)
        cards = await pg.locator("#setList .set-card").count()
        check("S2 오프라인에서도 1단계 80묶음 로드", cards == 80, cards)
        if await pg.is_visible("#study"):
            await pg.click("#backBtn")
            await pg.wait_for_timeout(500)

        # 오프라인: 캐시된 MP3 재생 + 문장 탐색
        await pg.click("#setList .set-card:first-child")
        await pg.wait_for_timeout(700)
        await pg.click("#sentenceList .sentence[data-idx='7']")
        await pg.wait_for_timeout(1200)
        t = await pg.evaluate("() => document.getElementById('audio').currentTime")
        check("S3 오프라인에서도 캐시된 MP3 구간 재생(Range)", (t or 0) > 10, t)
        await ctx.set_offline(False)

        fails = [r for r in results if not r[1]]
        print("\n%d checks · %d passed" % (len(results), len(results) - len(fails)))
        await b.close()
    httpd.shutdown()


asyncio.run(main())
