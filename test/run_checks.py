#!/usr/bin/env python3
"""english-step 헤드리스 Chromium 검증 (360x800 / 1000x800)

  LD_LIBRARY_PATH=/workspace/.browserdeps/root/usr/lib/x86_64-linux-gnu python3 english-step/test/run_checks.py
"""
import asyncio, functools, http.server, json, os, re, socketserver, sys, threading
from playwright.async_api import async_playwright

ROOT = "/workspace/english-step"
PORT = 8721
SHOTS = "/workspace/downloads"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  ·  " + str(detail)) if detail and not ok else ""))


def serve():
    # Range 요청을 지원하는 정적 서버 (실제 호스팅과 같은 조건에서 탐색 테스트)
    class RangeHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=ROOT, **kw)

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
            end = int(m.group(2)) if m.group(2) else size - 1
            end = min(end, size - 1)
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

    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), RangeHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


async def no_overflow(pg):
    return await pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")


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
        await pg.wait_for_timeout(700)

        # 1. 홈 기본
        check("T01 홈 로드 · 이어서 공부하기 카드", await pg.is_visible("#resumeCard"))
        check("T02 전체 진행 0/320 표시", "0" in await pg.inner_text("#resumeCount"))
        n_cards = await pg.locator("#setList .set-card").count()
        check("T03 1단계 묶음 80개 목록", n_cards == 80, n_cards)
        first = await pg.inner_text("#setList .set-card:first-child")
        check("T04 첫 묶음 = 기초 1 · 아침 인사", "아침 인사" in first and "기초 1" in first, first.replace("\n", " | "))
        check("T05 360 가로 넘침 없음", await no_overflow(pg))

        # 2. 탭
        counts = {}
        for t, name in (("2", "확장"), ("3", "중급"), ("4", "고급")):
            await pg.click('.tab[data-tab="%s"]' % t)
            await pg.wait_for_timeout(350)
            counts[name] = await pg.locator("#setList .set-card").count()
        check("T06 2~4단계 각 80묶음", all(v == 80 for v in counts.values()), counts)
        await pg.click('.tab[data-tab="2"]')
        await pg.wait_for_timeout(350)
        tab2_first = await pg.inner_text("#setList .set-card:first-child")
        check("T07 2단계 첫 묶음 = 기초확장 1 · 은행에서", "은행에서" in tab2_first, tab2_first.replace("\n", " | "))

        # 3. 학습 화면
        await pg.click('.tab[data-tab="1"]')
        await pg.wait_for_timeout(300)
        await pg.click("#setList .set-card:first-child")
        await pg.wait_for_timeout(600)
        check("T08 학습 화면 열림 · 기초 1", await pg.is_visible("#study") and "기초 1" == (await pg.inner_text("#studyLabel")))
        check("T09 문장 10개 표시", await pg.locator("#sentenceList .sentence").count() == 10)
        s1 = await pg.inner_text("#sentenceList .sentence:first-child")
        check("T10 영어·한국어·발음 모두 표시", ("Did you sleep well" in s1) and ("잘 잤어" in s1) and ("디쥬" in s1), s1.replace("\n", " | "))
        check("T11 학습 화면 가로 넘침 없음", await no_overflow(pg))

        # 오디오 길이/큐 로드 확인
        dur = await pg.evaluate("""async () => {
            const a = document.getElementById('audio');
            if (a.readyState < 1) await new Promise(r => { a.addEventListener('loadedmetadata', r, {once:true}); a.load(); });
            return a.duration;
        }""")
        check("T12 MP3 메타데이터 로드 (23~25초)", 20 < (dur or 0) < 27, dur)

        # 4. 전체 듣기
        await pg.click("#playAllBtn")
        await pg.wait_for_timeout(1600)
        state = await pg.evaluate("""() => {
            const a = document.getElementById('audio');
            return { t: a.currentTime, paused: a.paused, rate: a.playbackRate };
        }""")
        active = await pg.locator("#sentenceList .sentence.is-active").count()
        check("T13 전체 듣기 재생 진행", (state["t"] or 0) > 0.6 and not state["paused"], state)
        check("T14 재생 중 문장 하이라이트", active == 1, active)
        check("T15 재생 버튼이 멈춤으로 바뀜", "멈춤" in await pg.inner_text("#playAllText"))

        # 문장 이동 확인 (약 2초 뒤 다음 문장으로)
        await pg.wait_for_timeout(1800)
        idx = await pg.evaluate("""() => {
            const r = document.querySelector('#sentenceList .sentence.is-active');
            return r ? Number(r.dataset.idx) : -1;
        }""")
        check("T16 순차 재생으로 다음 문장 이동", idx >= 1, idx)

        await pg.click("#playAllBtn")   # 멈춤
        await pg.wait_for_timeout(300)
        check("T17 멈춤 동작", await pg.evaluate("() => document.getElementById('audio').paused"))

        # 5. 속도
        await pg.click('.speed-btn[data-speed="1.2"]')
        await pg.wait_for_timeout(200)
        rate = await pg.evaluate("() => document.getElementById('audio').playbackRate")
        check("T18 속도 1.2x 적용", abs((rate or 0) - 1.2) < 0.01, rate)

        # 6. 보기 모드
        await pg.click('.mode-btn[data-mode="ko"]')
        await pg.wait_for_timeout(300)
        filt_en = await pg.evaluate("() => getComputedStyle(document.querySelector('#sentenceList .sentence .en')).filter")
        check("T19 한국어만 모드 · 영어 흐림", "blur" in filt_en, filt_en)
        await pg.screenshot(path="/workspace/browser/english-step-mode-ko-360.png")
        await pg.click("#sentenceList .sentence:first-child .en")
        await pg.wait_for_timeout(250)
        revealed = await pg.locator("#sentenceList .sentence:first-child.revealed").count()
        check("T20 흐린 영어 눌러서 보기", revealed == 1, revealed)

        await pg.click('.mode-btn[data-mode="en"]')
        await pg.wait_for_timeout(300)
        filt_ko = await pg.evaluate("() => getComputedStyle(document.querySelector('#sentenceList .sentence .ko')).filter")
        en_clear = await pg.evaluate("() => getComputedStyle(document.querySelector('#sentenceList .sentence .en')).filter")
        check("T21 영어만 모드 · 한국어 흐림 / 영어 선명", "blur" in filt_ko and en_clear == "none", (filt_ko, en_clear))

        await pg.click('.mode-btn[data-mode="all"]')
        await pg.wait_for_timeout(250)

        # 7. 문장별 재생 (큐 구간)
        await pg.click('.speed-btn[data-speed="1"]')
        await pg.click("#sentenceList .sentence[data-idx='4']")
        await pg.wait_for_timeout(700)
        t4 = await pg.evaluate("() => document.getElementById('audio').currentTime")
        cues = await pg.evaluate("""async () => (await (await fetch('data/level1.json')).json()).sets[0].cues""")
        c4 = cues[4]
        check("T22 문장5 탭 → 해당 구간부터 재생", c4[0] - 0.05 <= t4 <= c4[1], (round(t4, 2), c4))
        await pg.evaluate("() => document.getElementById('audio').pause()")

        # 8. 별표
        await pg.click("#sentenceList .sentence[data-idx='2'] .star-btn")
        await pg.wait_for_timeout(250)
        on = await pg.locator("#sentenceList .sentence[data-idx='2'] .star-btn.on").count()
        check("T23 별표 담기", on == 1, on)

        # 9. 완료 체크
        await pg.click("#doneBtn")
        await pg.wait_for_timeout(400)
        check("T24 완료 체크 표시", "완료됨" in await pg.inner_text("#doneBtn"))
        await pg.click("#backBtn")
        await pg.wait_for_timeout(600)
        check("T25 목록 복귀 · 완료 1/320", "1" in await pg.inner_text("#resumeCount"))
        done_card = await pg.locator("#setList .set-card.is-done").count()
        check("T26 목록에 완료 표시", done_card == 1, done_card)

        # 10. 별표 탭
        await pg.click('.tab[data-tab="star"]')
        await pg.wait_for_timeout(400)
        star_cards = await pg.locator("#setList .result-card").count()
        star_text = await pg.inner_text("#setList") if star_cards else ""
        check("T27 별표 복습 목록에 1문장", star_cards == 1 and "" in star_text, star_cards)
        check("T28 별표 문장이 맞음", "몇 시에 일어났어" in star_text, star_text[:60].replace("\n", " | "))

        # 11. 이어서 공부하기 (완료한 묶음 다음으로)
        await pg.click('.tab[data-tab="1"]')
        await pg.wait_for_timeout(300)
        await pg.click("#resumeBtn")
        await pg.wait_for_timeout(700)
        label = await pg.inner_text("#studyLabel")
        check("T29 이어서 공부하기 → 마지막 묶음(L1-01) 열림", label == "기초 1", label)
        await pg.click("#nextBtn")
        await pg.wait_for_timeout(700)
        check("T30 다음 묶음 → 기초 2", (await pg.inner_text("#studyLabel")) == "기초 2")
        await pg.click("#backBtn")
        await pg.wait_for_timeout(400)

        # 12. 검색
        await pg.fill("#searchInput", "coffee")
        await pg.wait_for_timeout(900)
        res = await pg.locator("#searchResults .result-card").count()
        note = await pg.inner_text("#searchResults .list-note")
        check("T31 검색 'coffee' 결과 있음", res > 0, note)
        await pg.fill("#searchInput", "은행")
        await pg.wait_for_timeout(900)
        res_ko = await pg.locator("#searchResults .result-card").count()
        check("T32 한국어 검색 '은행' 결과 있음", res_ko > 0, res_ko)
        await pg.fill("#searchInput", "기초확장 80")
        await pg.wait_for_timeout(900)
        res_set = await pg.locator("#searchResults .result-card").count()
        check("T33 묶음 이름 검색 = 10문장", res_set == 10, res_set)
        await pg.fill("#searchInput", "")
        await pg.wait_for_timeout(700)
        check("T34 검색 지우면 목록 복귀", await pg.locator("#setList .set-card").count() == 80)

        # 13. 검색 결과 → 해당 문장 열기
        await pg.fill("#searchInput", "아이스 라떼")
        await pg.wait_for_timeout(900)
        if await pg.locator("#searchResults .result-card").count():
            await pg.click("#searchResults .result-card")
            await pg.wait_for_timeout(800)
            check("T35 검색 결과 탭 → 그 묶음/문장 열림", await pg.is_visible("#study"))
            check("T36 열린 묶음이 2단계 카페", "카페" in (await pg.inner_text("#studyTheme")))
            await pg.click("#backBtn")
            await pg.wait_for_timeout(400)
        else:
            check("T35 검색 결과 탭 → 그 묶음/문장 열림", False, "결과 없음")

        # 14. 설정 · 백업
        await pg.click("#settingsBtn")
        await pg.wait_for_timeout(300)
        check("T37 설정 모달 열림", await pg.is_visible("#settingsModal"))
        async with pg.expect_download() as dl_info:
            await pg.click("#exportBtn")
        dl = await dl_info.value
        path = await dl.path()
        payload = json.load(open(path, encoding="utf-8"))
        check("T38 JSON 백업 파일 생성", payload.get("app") == "english-step" and len(payload.get("done", {})) >= 1, list(payload.keys()))
        await pg.click("#closeSettings")
        await pg.wait_for_timeout(200)

        # 15. 새로고침 후 기록 유지
        await pg.reload(wait_until="networkidle")
        await pg.wait_for_timeout(800)
        check("T39 새로고침 후 완료 기록 유지", "1" in await pg.inner_text("#resumeCount"))

        # 16. 스크린샷 (360)
        await pg.screenshot(path=SHOTS + "/english-step-360.png")
        await pg.click('.tab[data-tab="2"]')
        await pg.wait_for_timeout(400)
        await pg.screenshot(path="/workspace/browser/english-step-list2-360.png")
        await pg.click('.tab[data-tab="1"]')
        await pg.wait_for_timeout(300)
        await pg.click("#setList .set-card:nth-child(3)")
        await pg.wait_for_timeout(700)
        await pg.click('.mode-btn[data-mode="all"]')
        await pg.wait_for_timeout(300)
        await pg.screenshot(path=SHOTS + "/english-step-study-360.png")

        # 17. 이전 묶음 버튼 (다음 묶음을 잘못 눌렀을 때 되돌아가기)
        base_label = await pg.inner_text("#studyLabel")
        pv = await pg.evaluate("""() => { const b = document.getElementById('prevBtn');
            return { t: b.textContent.trim(), dis: b.disabled }; }""")
        check("T45 이전 묶음 버튼 표시 · 사용 가능", "이전" in pv["t"] and not pv["dis"], pv)

        # 다음 ×2 → 이전 ×2 로 원래 묶음 복귀
        await pg.click("#nextBtn"); await pg.wait_for_timeout(600)
        await pg.click("#nextBtn"); await pg.wait_for_timeout(600)
        after_two = await pg.inner_text("#studyLabel")
        await pg.click("#prevBtn"); await pg.wait_for_timeout(600)
        await pg.click("#prevBtn"); await pg.wait_for_timeout(600)
        back_two = await pg.inner_text("#studyLabel")
        check("T46 다음×2 뒤 이전×2 → 원래 묶음으로 복귀", after_two != base_label and back_two == base_label,
              (base_label, after_two, back_two))

        # 이전으로 돌아온 묶음의 제목·문장이 실제 그 묶음인지
        theme_back = await pg.inner_text("#studyTheme")
        first_sentence = (await pg.inner_text("#sentenceList .sentence:first-child .en")).strip()
        lvl1 = await pg.evaluate("""async () => (await (await fetch('data/level1.json')).json()).sets""")
        target = next((s for s in lvl1 if s["label"] == base_label), None)
        check("T47 이전 이동 후 제목·문장이 그 묶음", target is not None and theme_back == target["theme"]
              and first_sentence == target["items"][0]["en"].strip(), (theme_back, first_sentence[:40]))

        # 첫 묶음(기초 1)에서는 이전 버튼 비활성
        await pg.click("#backBtn"); await pg.wait_for_timeout(600)
        await pg.click('.tab[data-tab="1"]'); await pg.wait_for_timeout(350)
        await pg.click("#setList .set-card:first-child"); await pg.wait_for_timeout(800)
        check("T48 첫 묶음 = 기초 1", (await pg.inner_text("#studyLabel")) == "기초 1")
        pv1 = await pg.evaluate("""() => { const b = document.getElementById('prevBtn');
            return { dis: b.disabled, op: getComputedStyle(b).opacity }; }""")
        check("T49 기초 1에서 이전 버튼 비활성", pv1["dis"], pv1)
        await pg.click("#prevBtn", force=True); await pg.wait_for_timeout(500)
        check("T50 비활성 이전 버튼 눌러도 이동 없음", (await pg.inner_text("#studyLabel")) == "기초 1")

        # 단계 경계: 기초 80 → 다음 → 기초확장 1 → 이전 → 기초 80
        await pg.click("#backBtn"); await pg.wait_for_timeout(600)
        await pg.click('.tab[data-tab="1"]'); await pg.wait_for_timeout(350)
        await pg.click("#setList .set-card:nth-child(80)"); await pg.wait_for_timeout(900)
        check("T51 기초 80 열림", (await pg.inner_text("#studyLabel")) == "기초 80")
        await pg.click("#nextBtn"); await pg.wait_for_timeout(1000)
        lab_next = await pg.inner_text("#studyLabel"); theme_next = await pg.inner_text("#studyTheme")
        check("T52 단계 경계 다음 → 기초확장 1 · 은행에서", lab_next == "기초확장 1" and theme_next == "은행에서",
              (lab_next, theme_next))
        await pg.click("#prevBtn"); await pg.wait_for_timeout(1000)
        check("T53 단계 경계 이전 → 기초 80 복귀", (await pg.inner_text("#studyLabel")) == "기초 80",
              await pg.inner_text("#studyLabel"))

        # 재생 중 이전 이동 → 오디오 정지
        await pg.click("#playAllBtn"); await pg.wait_for_timeout(1300)
        await pg.click("#prevBtn"); await pg.wait_for_timeout(900)
        st_audio = await pg.evaluate("""() => { const a = document.getElementById('audio');
            return { paused: a.paused, t: a.currentTime }; }""")
        check("T54 이전 이동 시 오디오 정지", st_audio["paused"], st_audio)

        # 마지막 묶음(고급 80)에서는 다음 버튼 비활성
        await pg.click("#backBtn"); await pg.wait_for_timeout(600)
        await pg.click('.tab[data-tab="4"]'); await pg.wait_for_timeout(400)
        await pg.click("#setList .set-card:nth-child(80)"); await pg.wait_for_timeout(1000)
        nx_dis = await pg.evaluate("() => document.getElementById('nextBtn').disabled")
        check("T55 마지막 묶음(고급 80)에서 다음 버튼 비활성",
              nx_dis and (await pg.inner_text("#studyLabel")) == "고급 80", nx_dis)

        # 360 레이아웃: 이전·다음이 한 줄에 나란히, 잘림·넘침 없음
        await pg.click("#backBtn"); await pg.wait_for_timeout(600)
        await pg.click('.tab[data-tab="1"]'); await pg.wait_for_timeout(350)
        await pg.click("#setList .set-card:nth-child(2)"); await pg.wait_for_timeout(900)
        geo = await pg.evaluate("""() => {
            const r = (id) => { const b = document.getElementById(id); const q = b.getBoundingClientRect();
              return { x: q.x, y: q.y, w: q.width, h: q.height, over: b.scrollWidth - b.clientWidth }; };
            return { p: r('prevBtn'), n: r('nextBtn'), d: r('doneBtn'),
                     vw: innerWidth, sw: document.documentElement.scrollWidth }; }""")
        p_, n_ = geo["p"], geo["n"]
        check("T56 이전·다음 버튼 한 줄에 나란히", abs(p_["y"] - n_["y"]) < 1 and p_["x"] + p_["w"] <= n_["x"] + 1, geo)
        check("T57 버튼이 화면 안 · 가로 넘침 없음",
              p_["x"] >= 0 and n_["x"] + n_["w"] <= geo["vw"] + 0.5 and geo["sw"] <= geo["vw"] + 1, geo)
        check("T58 버튼 글자 잘림 없음 · 높이 44px 이상",
              p_["over"] <= 0 and n_["over"] <= 0 and p_["h"] >= 44 and n_["h"] >= 44, geo)
        await pg.screenshot(path=SHOTS + "/english-step-prev-next-360.png")
        await pg.locator(".study-bottom").screenshot(path="/workspace/browser/english-step-prev-next-bar.png")

        # 18. 1000x800
        pg2 = await ctx.new_page()
        pg2.on("pageerror", lambda e: errors.append("wide:" + str(e)))
        pg2.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        await pg2.set_viewport_size({"width": 1000, "height": 800})
        await pg2.goto(base, wait_until="networkidle")
        await pg2.wait_for_timeout(600)
        check("T40 1000px 가로 넘침 없음", await no_overflow(pg2))
        await pg2.screenshot(path=SHOTS + "/english-step-1000.png")
        await pg2.click("#setList .set-card:nth-child(20)")
        await pg2.wait_for_timeout(600)
        check("T41 1000px 학습 화면 넘침 없음", await no_overflow(pg2))
        await pg2.screenshot(path="/workspace/browser/english-step-study-1000.png")
        await pg2.close()

        # 19. 서비스 워커 / 오프라인
        await pg.wait_for_timeout(1200)
        sw_ready = await pg.evaluate("""async () => {
            if (!('serviceWorker' in navigator)) return 'no-sw';
            const reg = await navigator.serviceWorker.getRegistration();
            return reg ? (reg.active ? 'active' : 'registered') : 'none';
        }""")
        check("T42 서비스 워커 등록/활성", sw_ready in ("active", "registered"), sw_ready)
        caches = await pg.evaluate("""async () => { const keys = await caches.keys(); const out = {};
            for (const k of keys) out[k] = (await (await caches.open(k)).keys()).length; return out; }""")
        check("T43 캐시에 앱 껍데기+데이터 저장", any(v >= 4 for v in caches.values()), caches)

        check("T44 콘솔/페이지 오류 0건", not errors and not console_errors, (errors[:3], console_errors[:3]))

        await b.close()
    httpd.shutdown()

    fails = [r for r in RESULTS if not r[1]]
    print("\n%d checks · %d passed · %d failed" % (len(RESULTS), len(RESULTS) - len(fails), len(fails)))
    for f in fails:
        print("  FAIL", f[0], f[2])
    sys.exit(1 if fails else 0)


asyncio.run(main())
