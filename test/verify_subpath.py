#!/usr/bin/env python3
"""GitHub Pages 처럼 하위 경로(/english-step/)에 올렸을 때 동작 확인"""
import asyncio, http.server, os, re, socketserver, threading
from playwright.async_api import async_playwright

PARENT = "/workspace"
PORT = 8751


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=PARENT, **kw)

    def log_message(self, *a):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path) or self.headers.get("Range") is None:
            return super().send_head()
        try:
            f = open(path, "rb")
        except OSError:
            self.send_error(404)
            return None
        size = os.fstat(f.fileno()).st_size
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers["Range"].strip())
        if not m:
            f.close()
            return super().send_head()
        start = int(m.group(1) or 0)
        end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
        if start > end:
            f.close()
            self.send_error(416)
            return None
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
            chunk = source.read(min(65536, left))
            if not chunk:
                break
            outputfile.write(chunk)
            left -= len(chunk)


async def main():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), RangeHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/english-step/" % PORT
    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        pg = await b.new_page(viewport={"width": 360, "height": 800})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append("console:" + m.text) if m.type == "error" else None)
        await pg.goto(url, wait_until="networkidle")
        await pg.wait_for_timeout(900)
        cards = await pg.locator("#setList .set-card").count()
        print("하위 경로 목록 카드:", cards)
        await pg.click("#setList .set-card:first-child")
        await pg.wait_for_timeout(700)
        dur = await pg.evaluate("() => document.getElementById('audio').duration")
        print("하위 경로 오디오 길이:", dur)
        await pg.click('.speed-btn[data-speed="0.8"]')
        await pg.click("#sentenceList .sentence[data-idx='6']")
        await pg.wait_for_timeout(800)
        t = await pg.evaluate("() => document.getElementById('audio').currentTime")
        print("문장7 재생 위치:", round(t or 0, 2))
        await pg.wait_for_timeout(600)
        sw = await pg.evaluate("""async () => { const r = await navigator.serviceWorker.getRegistration();
            return r ? {scope: r.scope, active: !!r.active} : null; }""")
        print("SW:", sw)
        caches = await pg.evaluate("""async () => { const keys = await caches.keys(); const o={};
            for (const k of keys) o[k] = (await (await caches.open(k)).keys()).length; return o; }""")
        print("캐시:", caches)
        ok = cards == 80 and (dur or 0) > 20 and (t or 0) > 0.5 and not errors
        print("RESULT", "OK" if ok else "FAIL", errors[:3])
        await b.close()
    httpd.shutdown()


asyncio.run(main())
