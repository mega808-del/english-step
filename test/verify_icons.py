#!/usr/bin/env python3
"""아이콘 교체 검증: manifest 아이콘 URL·서비스 워커 셸 캐시(v5)·favicon 로드

  LD_LIBRARY_PATH=/workspace/.browserdeps/root/usr/lib/x86_64-linux-gnu python3 english-step/test/verify_icons.py
"""
import asyncio, http.server, json, os, socketserver, threading
from playwright.async_api import async_playwright

ROOT = "/workspace/english-step"
PORT = 8781
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  ·  " + str(detail)) if detail else ""))


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


async def main():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}/"

    manifest = json.load(open(os.path.join(ROOT, "manifest.webmanifest")))
    srcs = [i["src"] for i in manifest["icons"]]
    check("manifest 아이콘 src에 캐시 버스터", all("v=5" in s for s in srcs), srcs)
    check("manifest maskable 항목 존재", any(i["purpose"] == "maskable" for i in manifest["icons"]))

    swsrc = open(os.path.join(ROOT, "sw.js")).read()
    check("sw.js VERSION v5", "const VERSION = 'v5';" in swsrc)

    # 말풍선 아래에 '매일영어' 흰 글자가 실제로 그려졌는지 (글자 띠의 흰 픽셀)
    import numpy as np
    from PIL import Image
    icon = Image.open(os.path.join(ROOT, "icons/icon-512.png")).convert("RGB")
    band = np.asarray(icon.crop((90, 315, 420, 400)))
    white = int((band.min(axis=2) > 235).sum())
    check("icon-512 말풍선 아래 '매일영어' 글자 픽셀", white > 3000, white)

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 360, "height": 800})
        page = await ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        await page.goto(base, wait_until="load")

        # 서비스 워커 등록·활성화
        state = await page.evaluate(
            """async () => {
                const r = await navigator.serviceWorker.ready;
                for (let i = 0; i < 60 && !navigator.serviceWorker.controller; i++)
                    await new Promise(s => setTimeout(s, 250));
                return { scope: r.scope, active: !!r.active, controlled: !!navigator.serviceWorker.controller };
            }"""
        )
        check("서비스 워커 활성", state["active"], state)
        check("페이지가 SW 제어 하에 있음", state["controlled"], state)

        # 셸 캐시에 새 아이콘이 들어갔는지
        cached = await page.evaluate(
            """async () => {
                const out = {};
                for (const name of await caches.keys()) {
                    const c = await caches.open(name);
                    const keys = (await c.keys()).map(r => new URL(r.url).pathname + new URL(r.url).search);
                    out[name] = keys;
                }
                return out;
            }"""
        )
        shell = cached.get("shell-v5", [])
        check("shell-v5 캐시 존재", "shell-v5" in cached, list(cached.keys()))
        check("shell-v5에 /icons/icon-192.png?v=5", "/icons/icon-192.png?v=5" in shell, shell[:12])
        check("shell-v5에 /icons/icon-512.png?v=5", "/icons/icon-512.png?v=5" in shell, shell[:12])

        # 실제 로드 (HTTP 200 + 크기)
        for path, want in (("icons/icon-192.png?v=5", 192), ("icons/icon-512.png?v=5", 512)):
            url = base + path
            res = await ctx.request.get(url)
            body = await res.body()
            check(f"HTTP 200 {path}", res.status == 200, res.status)
            w = h = None
            if len(body) > 24:
                w = int.from_bytes(body[16:20], "big")
                h = int.from_bytes(body[20:24], "big")
            check(f"{path} PNG {want}x{want}", (w, h) == (want, want), (w, h, len(body)))

        # favicon 링크가 새 아이콘을 가리키는지
        href = await page.evaluate("document.querySelector('link[rel=icon]').getAttribute('href')")
        check("head favicon href v=5", href == "icons/icon-192.png?v=5", href)

        check("콘솔 오류 없음", not errors, errors[:3])
        await browser.close()

    httpd.shutdown()
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과" + (f" · 실패: {failed}" if failed else ""))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
