#!/usr/bin/env python3
"""전체 듣기 자동 스크롤 화면 캡처 (사용자에게 보여줄 360x800 스크린샷)

  LD_LIBRARY_PATH=/workspace/.browserdeps/root/usr/lib/x86_64-linux-gnu python3 english-step/test/shots_scroll.py
"""
import asyncio, http.server, socketserver, threading
from playwright.async_api import async_playwright

ROOT = "/workspace/english-step"
PORT = 8777
SHOTS = "/workspace/downloads"

FONT_FIX = """
* { font-family: "Liberation Sans", "Noto Sans CJK KR", sans-serif !important; }
"""

GEO = """() => {
  const row = document.querySelector('#sentenceList .sentence.is-active');
  if (!row) return { idx: -1 };
  const r = row.getBoundingClientRect();
  return { idx: Number(row.dataset.idx), top: Math.round(r.top), bottom: Math.round(r.bottom), vh: window.innerHeight };
}"""


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


async def main():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/" % PORT

    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        ctx = await b.new_context(viewport={"width": 360, "height": 800}, device_scale_factor=2)
        pg = await ctx.new_page()
        await pg.goto(base, wait_until="networkidle")
        await pg.wait_for_timeout(700)
        await pg.add_style_tag(content=FONT_FIX)

        await pg.click("#setList .set-card:nth-child(5)")     # 기초 5
        await pg.wait_for_timeout(800)
        await pg.add_style_tag(content=FONT_FIX)
        cues = await pg.evaluate("""async () => (await (await fetch('data/level1.json')).json()).sets[4].cues""")

        # 손으로 맨 아래까지 내려 1번 문장이 안 보이게 만든 상태
        await pg.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        await pg.wait_for_timeout(400)
        await pg.add_style_tag(content=FONT_FIX)
        await pg.screenshot(path=SHOTS + "/english-step-scroll-before.png")

        await pg.click("#playAllBtn")
        await pg.wait_for_timeout(1200)
        await pg.add_style_tag(content=FONT_FIX)
        print("start:", await pg.evaluate(GEO))
        await pg.screenshot(path=SHOTS + "/english-step-scroll-1.png")

        for i in range(5):   # 문장 1 → 6
            await pg.evaluate("(e) => { document.getElementById('audio').currentTime = e - 0.01; }", cues[i][1])
            await pg.wait_for_timeout(1100)
        await pg.add_style_tag(content=FONT_FIX)
        print("sentence 6:", await pg.evaluate(GEO))
        await pg.screenshot(path=SHOTS + "/english-step-scroll-2.png")

        # 사용자가 맨 위로 올려도, 다음 문장으로 넘어가면 다시 따라온다
        await pg.evaluate("() => window.scrollTo(0, 0)")
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=SHOTS + "/english-step-scroll-away.png")
        await pg.evaluate("(e) => { document.getElementById('audio').currentTime = e - 0.01; }", cues[5][1])
        await pg.wait_for_timeout(1300)
        await pg.add_style_tag(content=FONT_FIX)
        print("follow:", await pg.evaluate(GEO))
        await pg.screenshot(path=SHOTS + "/english-step-scroll-3.png")

        await b.close()
    httpd.shutdown()
    print("saved screenshots")


asyncio.run(main())
