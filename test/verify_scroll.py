#!/usr/bin/env python3
"""전체 듣기 자동 스크롤 검증 (360x800 모바일)

  LD_LIBRARY_PATH=/workspace/.browserdeps/root/usr/lib/x86_64-linux-gnu \
    python3 english-step/test/verify_scroll.py

확인 항목
  - 전체 듣기 시작(문장 1)부터 10번까지, 문장이 바뀔 때마다 활성 문장이
    고정 상단바 아래·화면 안(고정 하단 버튼바 위)에 완전히 보이게 스크롤되는지
  - 스크롤은 문장이 바뀔 때 한 번만 (timeupdate/raf 마다 반복 호출하지 않음)
  - 🔁 반복으로 1번 문장으로 돌아갈 때도 스크롤되는지
  - prefers-reduced-motion 이면 behavior 'auto'
  - 콘솔/페이지 오류 0건
"""
import asyncio, http.server, os, re, socketserver, sys, threading
from playwright.async_api import async_playwright

ROOT = "/workspace/english-step"
PORT = 8761
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  ·  " + str(detail)) if detail and not ok else ""))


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


TRACK = """() => {
  if (window.__scrollTracked) return;
  window.__scrollTracked = true;
  window.__sc = [];
  const orig = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function (opts) {
    window.__sc.push({ idx: this.dataset ? this.dataset.idx : null, opts: opts || null, t: Math.round(performance.now()) });
    return orig.apply(this, arguments);
  };
}"""

GEO = """() => {
  const out = { calls: window.__sc.length, lastCall: window.__sc[window.__sc.length - 1] || null };
  const row = document.querySelector('#sentenceList .sentence.is-active');
  if (!row) return Object.assign(out, { active: -1 });
  const r = row.getBoundingClientRect();
  const tb = document.querySelector('.topbar').getBoundingClientRect();
  const bb = document.querySelector('.study-bottom').getBoundingClientRect();
  return Object.assign(out, {
    active: Number(row.dataset.idx),
    top: Math.round(r.top * 10) / 10,
    bottom: Math.round(r.bottom * 10) / 10,
    topbarBottom: Math.round(tb.bottom * 10) / 10,
    bottomBarTop: Math.round(bb.top * 10) / 10,
    vh: window.innerHeight,
    scrollY: Math.round(window.scrollY)
  });
}"""


def visible(g):
    """활성 문장이 상단바에 가리지 않고 화면 안에 완전히 보이는가"""
    return g.get("active", -1) >= 0 and g["top"] >= g["topbarBottom"] - 0.5 and g["bottom"] <= g["vh"] + 0.5


def above_bottom_bar(g):
    return g["bottom"] <= g["bottomBarTop"] + 0.5


async def main():
    httpd = serve()
    base = "http://127.0.0.1:%d/" % PORT
    errors, console_errors = [], []
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        ctx = await b.new_context(viewport={"width": 360, "height": 800}, device_scale_factor=2)
        pg = await ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

        await pg.goto(base, wait_until="networkidle")
        await pg.wait_for_timeout(600)
        await pg.evaluate(TRACK)

        await pg.click("#setList .set-card:first-child")
        await pg.wait_for_timeout(700)
        cues = await pg.evaluate("""async () => (await (await fetch('data/level1.json')).json()).sets[0].cues""")
        check("S00 큐 10개 로드", len(cues) == 10, len(cues))

        # 스크롤을 아래로 끝까지 내려 1번 문장이 화면에서 사라지게 한 뒤 전체 듣기 시작
        await pg.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        await pg.wait_for_timeout(400)
        before = await pg.evaluate("() => ({y: Math.round(scrollY), n: window.__sc.length})")
        await pg.click("#playAllBtn")
        await pg.wait_for_timeout(1000)
        g = await pg.evaluate(GEO)
        check("S01 전체 듣기 시작 → 1번 문장 자동 스크롤", visible(g) and g["active"] == 0, g)
        check("S02 시작 시 스크롤 1회 호출", g["calls"] - before["n"] == 1, (before, g["calls"]))
        first_call = await pg.evaluate("() => window.__sc[window.__sc.length - 1]")
        check("S03 smooth + block:center 로 호출", first_call and first_call["opts"]
              and first_call["opts"].get("behavior") == "smooth" and first_call["opts"].get("block") == "center", first_call)
        check("S04 하단 고정 버튼바에도 가리지 않음", above_bottom_bar(g), g)

        # 문장 1..9 로 진행시키며 매번 화면 밖으로 스크롤한 뒤 자동 스크롤 확인
        ok_all, detail_bad = True, None
        for i in range(9):
            # 번갈아 가며 위/아래 끝으로 스크롤 (사용자가 손으로 움직인 상황)
            pos = "top" if i % 2 == 0 else "bottom"
            await pg.evaluate("(p) => window.scrollTo(0, p === 'top' ? 0 : document.documentElement.scrollHeight)", pos)
            await pg.wait_for_timeout(250)
            before = await pg.evaluate("() => ({y: Math.round(scrollY), n: window.__sc.length})")
            # 재생 위치를 지금 문장 끝으로 점프 → 다음 문장으로 넘어감
            await pg.evaluate("(end) => { const a = document.getElementById('audio'); a.currentTime = end - 0.01; }", cues[i][1])
            await pg.wait_for_timeout(1000)
            g = await pg.evaluate(GEO)
            delta = g["calls"] - before["n"]
            ok = visible(g) and g["active"] == i + 1 and delta == 1
            if not ok:
                ok_all = False
                detail_bad = {"step": i + 1, "scrolledFrom": pos, "before": before, "geo": g, "delta": delta}
            check("S%02d 문장 %d → 자동 스크롤 · 화면 안" % (10 + i + 1, i + 2), ok, detail_bad)

            # 같은 문장이 이어지는 동안(raf 는 60fps 로 돎)에는 스크롤을 다시 부르지 않아야 한다
            if i == 3:
                n0 = g["calls"]
                await pg.evaluate("(s) => { document.getElementById('audio').currentTime = s; }", cues[4][0])
                await pg.wait_for_timeout(1200)
                g_mid = await pg.evaluate(GEO)
                check("S20 같은 문장 재생 중 추가 스크롤 없음 (raf 60fps)",
                      g_mid["calls"] - n0 == 0 and g_mid["active"] == 4, {"n0": n0, "geo": g_mid})

        # 마지막 문장이 끝나 재생이 멈출 때도 스크롤을 부르지 않는다
        n_end = (await pg.evaluate(GEO))["calls"]
        await pg.wait_for_timeout(1800)
        g_end = await pg.evaluate(GEO)
        check("S20b 마지막 문장 종료 시 추가 스크롤 없음", g_end["calls"] == n_end, {"n_end": n_end, "geo": g_end})

        # 🔁 반복: 마지막 문장 끝에서 1번으로 돌아갈 때도 스크롤
        await pg.click("#playAllBtn")      # 전체 듣기 다시 시작
        await pg.wait_for_timeout(900)
        await pg.click("#repeatBtn")
        await pg.wait_for_timeout(200)
        for i in range(9):                   # 0 → 9 까지 빠르게 넘겨 마지막 문장 도달
            await pg.evaluate("(end) => { const a = document.getElementById('audio'); a.currentTime = end - 0.01; }", cues[i][1])
            await pg.wait_for_timeout(280)
        g9 = await pg.evaluate(GEO)
        check("S20c 반복 준비: 마지막 문장(10번) 도달", g9.get("active") == 9, g9)
        await pg.evaluate("() => window.scrollTo(0, 0)")
        await pg.wait_for_timeout(300)
        before = await pg.evaluate("() => ({y: Math.round(scrollY), n: window.__sc.length})")
        await pg.evaluate("(end) => { const a = document.getElementById('audio'); a.currentTime = end - 0.01; }", cues[9][1])
        await pg.wait_for_timeout(1300)
        g = await pg.evaluate(GEO)
        check("S21 🔁 반복으로 1번 문장 복귀 → 자동 스크롤", visible(g) and g["active"] == 0 and g["calls"] - before["n"] == 1,
              {"before": before, "geo": g})
        await pg.click("#playAllBtn")   # 멈춤
        await pg.wait_for_timeout(400)

        # 사용자가 문장을 직접 눌러 한 개만 들을 때는 자동 스크롤을 하지 않는다
        await pg.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        await pg.wait_for_timeout(300)
        before = await pg.evaluate("() => window.__sc.length")
        await pg.evaluate("""() => {
          const row = document.querySelector('#sentenceList .sentence[data-idx="2"]');
          const r = row.getBoundingClientRect();
          const y = r.top + window.scrollY - 300;
          window.scrollTo(0, y);
        }""")
        await pg.wait_for_timeout(200)
        before = await pg.evaluate("() => window.__sc.length")
        await pg.click("#sentenceList .sentence[data-idx='3']")
        await pg.wait_for_timeout(700)
        after = await pg.evaluate("() => window.__sc.length")
        check("S22 문장 하나만 들을 때는 자동 스크롤 없음", after == before, (before, after))
        await pg.evaluate("() => document.getElementById('audio').pause()")

        check("S23 콘솔/페이지 오류 0건", not errors and not console_errors, (errors[:3], console_errors[:3]))
        await pg.close()

        # prefers-reduced-motion → behavior 'auto'
        ctx2 = await b.new_context(viewport={"width": 360, "height": 800}, reduced_motion="reduce")
        pg2 = await ctx2.new_page()
        pg2.on("pageerror", lambda e: errors.append("rm:" + str(e)))
        await pg2.goto(base, wait_until="networkidle")
        await pg2.wait_for_timeout(600)
        await pg2.evaluate(TRACK)
        await pg2.click("#setList .set-card:first-child")
        await pg2.wait_for_timeout(700)
        await pg2.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
        await pg2.wait_for_timeout(300)
        await pg2.click("#playAllBtn")
        await pg2.wait_for_timeout(800)
        call = await pg2.evaluate("() => window.__sc[window.__sc.length - 1]")
        g2 = await pg2.evaluate(GEO)
        check("S24 reduced-motion 이면 behavior 'auto'", call and call["opts"] and call["opts"].get("behavior") == "auto", call)
        check("S25 reduced-motion 에서도 문장이 화면 안", visible(g2) and g2["active"] == 0, g2)
        check("S26 reduced-motion 오류 0건", not errors and not console_errors, (errors[:3], console_errors[:3]))
        await pg2.close()

        await b.close()
    httpd.shutdown()

    fails = [r for r in RESULTS if not r[1]]
    print("\n%d checks · %d passed · %d failed" % (len(RESULTS), len(RESULTS) - len(fails), len(fails)))
    for f in fails:
        print("  FAIL", f[0], f[2])
    sys.exit(1 if fails else 0)


asyncio.run(main())
