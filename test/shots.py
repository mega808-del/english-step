#!/usr/bin/env python3
"""english-step 스크린샷 (사용자에게 보여줄 화면)

컨테이너에는 한글/라틴 sans 폰트가 없어 DSF=2 에서 기본 서체가 세리프로 떨어지는 문제가 있어,
스크린샷용 컨텍스트에서만 설치된 sans 폰트를 우선 지정한다(실제 기기에서는 CSS 폰트 스택 그대로
Roboto / Apple SD Gothic Neo 가 쓰인다).

  LD_LIBRARY_PATH=/workspace/.browserdeps/root/usr/lib/x86_64-linux-gnu python3 english-step/test/shots.py
"""
import asyncio, http.server, json, os, socketserver, threading
from playwright.async_api import async_playwright

ROOT = "/workspace/english-step"
PORT = 8741
SHOTS = "/workspace/downloads"

FONT_FIX = """
* { font-family: "Liberation Sans", "Noto Sans CJK KR", sans-serif !important; }
"""

SEED = {
    "done": {("L1-%02d" % i): True for i in range(1, 13)},
    "stars": {"L1-12#2": True, "L1-12#7": True, "L2-21#4": True},
    "lastSet": "L1-13",
    "speed": 1,
    "mode": "all"
}


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


async def main():
    httpd = serve()
    base = "http://127.0.0.1:%d/" % PORT
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        ctx = await b.new_context(viewport={"width": 360, "height": 800}, device_scale_factor=2)
        pg = await ctx.new_page()
        await pg.add_init_script("localStorage.setItem('english-step.v1', %s)" % json.dumps(json.dumps(SEED)))
        await pg.goto(base, wait_until="networkidle")
        await pg.wait_for_timeout(900)
        await pg.add_style_tag(content=FONT_FIX)
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=SHOTS + "/english-step-360.png")

        # 학습 화면 (점심·커피·외출 = 기초 12)
        await pg.click("#setList .set-card:nth-child(12)")
        await pg.wait_for_timeout(900)
        await pg.add_style_tag(content=FONT_FIX)
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=SHOTS + "/english-step-study-360.png")

        # 한국어만 보고 말하기 모드 (영어 가림) — 추가 자료
        await pg.click('.mode-btn[data-mode="ko"]')
        await pg.wait_for_timeout(500)
        await pg.screenshot(path="/workspace/browser/english-step-study-ko-360.png")
        await pg.click('.mode-btn[data-mode="all"]')
        await pg.wait_for_timeout(300)

        # 넓은 화면
        pg2 = await ctx.new_page()
        await pg2.add_init_script("localStorage.setItem('english-step.v1', %s)" % json.dumps(json.dumps(SEED)))
        await pg2.set_viewport_size({"width": 1000, "height": 800})
        await pg2.goto(base, wait_until="networkidle")
        await pg2.wait_for_timeout(800)
        await pg2.add_style_tag(content=FONT_FIX)
        await pg2.wait_for_timeout(300)
        await pg2.screenshot(path=SHOTS + "/english-step-1000.png")

        await b.close()
    httpd.shutdown()
    print("saved screenshots")


asyncio.run(main())
