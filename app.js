/* 매일영어 연습 · 1~4단계 320묶음 / 3,200문장
   - 데이터: data/level1.json ~ level4.json (묶음당 10문장 + MP3 cues)
   - 기록: localStorage 'english-step.v1' = { done:{setId:true}, stars:{"setId#idx":true}, lastSet }
*/
(function () {
  'use strict';

  const LS_KEY = 'english-step.v1';
  const LEVEL_NAMES = {
    1: '1단계 영어 기초',
    2: '2단계 영어 기초 확장',
    3: '3단계 중급 영어',
    4: '4단계 고급 영어'
  };
  const TAB_LABEL = { 1: '1단계 기초', 2: '2단계 확장', 3: '3단계 중급', 4: '4단계 고급', star: '⭐ 별표 복습' };

  const el = (id) => document.getElementById(id);
  const audio = el('audio');

  /* ---------------- 상태 ---------------- */
  const defaultState = () => ({ done: {}, stars: {}, lastSet: null, speed: 1, mode: 'all' });

  function loadState() {
    try {
      const raw = localStorage.getItem(LS_KEY);
      if (!raw) return defaultState();
      const s = JSON.parse(raw);
      return Object.assign(defaultState(), s, {
        done: s.done && typeof s.done === 'object' ? s.done : {},
        stars: s.stars && typeof s.stars === 'object' ? s.stars : {}
      });
    } catch (e) {
      return defaultState();
    }
  }

  let state = loadState();
  let tab = '1';
  let currentSet = null;      // set object (with items, cues)
  let currentLevel = null;    // level object
  let currentCues = null;
  let revealAll = false;

  function saveState() {
    try { localStorage.setItem(LS_KEY, JSON.stringify(state)); } catch (e) { /* 저장 공간 부족 등 */ }
  }

  /* ---------------- 데이터 ---------------- */
  const levelCache = {};
  function getLevel(n) {
    if (!levelCache[n]) {
      levelCache[n] = fetch('data/level' + n + '.json')
        .then((r) => { if (!r.ok) throw new Error('데이터를 불러오지 못했습니다 (' + r.status + ')'); return r.json(); })
        .catch((e) => { delete levelCache[n]; throw e; });
    }
    return levelCache[n];
  }
  function getAllLevels() { return Promise.all([1, 2, 3, 4].map(getLevel)); }

  let allSets = null;         // [{set, level}] 전체 순서
  async function buildAllSets() {
    if (allSets) return allSets;
    const levels = await getAllLevels();
    const order = [];
    for (const lv of levels) for (const s of lv.sets) order.push({ set: s, level: lv.level });
    allSets = order;
    return order;
  }

  function totalDone() { return Object.keys(state.done).length; }
  function levelDone(n) {
    let c = 0;
    Object.keys(state.done).forEach((k) => { if (k.indexOf('L' + n + '-') === 0) c++; });
    return c;
  }
  function starCount() { return Object.keys(state.stars).length; }

  /* ---------------- 공통 UI ---------------- */
  let toastTimer = null;
  function toast(msg) {
    const t = el('toast');
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2200);
  }

  function showScreen(which) {
    const home = el('home');
    const study = el('study');
    if (which === 'study') { home.hidden = true; study.hidden = false; window.scrollTo(0, 0); }
    else { study.hidden = true; home.hidden = false; }
  }

  /* ---------------- 홈: 진행 상황 ---------------- */
  async function renderHome() {
    const done = totalDone();
    el('resumeCount').innerHTML = '<b>' + done + '</b><span>/ 320묶음</span>';
    el('resumeBar').style.width = (done / 320 * 100).toFixed(2) + '%';

    el('levelBars').innerHTML = [1, 2, 3, 4].map((n) => {
      const d = levelDone(n);
      return '<div class="level-bar"><div class="lb-top"><span>' + n + '단계</span><span>' + d + '/80</span></div>' +
        '<div class="lb-track"><div class="lb-fill" style="width:' + (d / 80 * 100).toFixed(1) + '%"></div></div></div>';
    }).join('');

    await buildAllSets();
    let target = allSets.find((x) => x.set.id === state.lastSet);
    if (!target) target = allSets.find((x) => !state.done[x.set.id]) || allSets[0];
    el('resumeTitle').textContent = target.set.label + ' · ' + target.set.theme;
    el('resumeBtn').textContent = state.lastSet === target.set.id ? '이어서 공부하기 →' : '다음 묶음 시작하기 →';
  }

  /* ---------------- 홈: 탭 / 목록 ---------------- */
  function renderTabs() {
    document.querySelectorAll('.tab').forEach((b) => {
      b.classList.toggle('is-active', b.dataset.tab === tab);
    });
  }

  async function renderList() {
    const list = el('setList');
    const note = el('listNote');
    const results = el('searchResults');
    results.hidden = true;
    list.hidden = false;
    list.innerHTML = '';
    note.hidden = false;

    if (tab === 'star') {
      note.textContent = '별표한 문장 ' + starCount() + '개';
      const levels = await getAllLevels();
      const rows = [];
      levels.forEach((lv) => lv.sets.forEach((s) => s.items.forEach((it, i) => {
        if (state.stars[s.id + '#' + i]) rows.push({ set: s, idx: i, item: it });
      })));
      if (!rows.length) {
        list.innerHTML = '<p class="result-empty">아직 별표한 문장이 없어요.<br>문장 오른쪽 ⭐를 눌러 모아 두세요.</p>';
        return;
      }
      list.innerHTML = rows.map((r) =>
        '<div class="result-card" data-set="' + r.set.id + '" data-idx="' + r.idx + '">' +
        '<div class="rc-en">' + esc(r.item.en) + '</div>' +
        '<div class="rc-ko">' + esc(r.item.ko) + '</div>' +
        '<div class="rc-meta"><span>' + r.set.label + ' · ' + esc(r.set.theme) + '</span><span>⭐ ' + (r.idx + 1) + '번</span></div>' +
        '</div>').join('');
      return;
    }

    const lv = await getLevel(Number(tab));
    note.textContent = LEVEL_NAMES[lv.level] + ' · 완료 ' + levelDone(lv.level) + ' / 80묶음';
    list.innerHTML = lv.sets.map((s) =>
      '<button class="set-card' + (state.done[s.id] ? ' is-done' : '') + '" data-set="' + s.id + '">' +
      '<span class="sc-no">' + s.no + '</span>' +
      '<span class="sc-body"><span class="sc-theme">' + esc(s.theme) + '</span>' +
      '<span class="sc-sub">' + esc(s.label) + ' · 문장 10개</span></span>' +
      '<span class="sc-mark">' + (state.done[s.id] ? '✅' : '') + '</span>' +
      '</button>').join('');
  }

  function esc(s) {
    return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }

  /* ---------------- 검색 ---------------- */
  let searchTimer = null;
  function onSearchInput() {
    const q = el('searchInput').value.trim();
    clearTimeout(searchTimer);
    if (!q) { el('searchResults').hidden = true; el('setList').hidden = false; el('listNote').hidden = false; renderList(); return; }
    searchTimer = setTimeout(() => runSearch(q), 200);
  }

  async function runSearch(q) {
    const needle = q.toLowerCase();
    const levels = await getAllLevels();
    const hits = [];
    levels.forEach((lv) => lv.sets.forEach((s) => {
      const setHit = s.theme.toLowerCase().includes(needle) || s.label.toLowerCase().includes(needle);
      s.items.forEach((it, i) => {
        if (setHit || it.en.toLowerCase().includes(needle) || it.ko.includes(q) || (it.pron || '').includes(q)) {
          hits.push({ set: s, idx: i, item: it, setHit });
        }
      });
    }));
    const shown = hits.slice(0, 60);
    const list = el('setList');
    const res = el('searchResults');
    list.hidden = true;
    el('listNote').hidden = true;
    res.hidden = false;
    res.innerHTML = '<p class="list-note">‘' + esc(q) + '’ 검색 결과 ' + hits.length + '문장' +
      (hits.length > shown.length ? ' (앞 ' + shown.length + '개 표시)' : '') + '</p>' +
      (shown.length ? shown.map((h) =>
        '<div class="result-card" data-set="' + h.set.id + '" data-idx="' + h.idx + '">' +
        '<div class="rc-en">' + esc(h.item.en) + '</div>' +
        '<div class="rc-ko">' + esc(h.item.ko) + '</div>' +
        '<div class="rc-meta"><span>' + h.set.label + ' · ' + esc(h.set.theme) + '</span><span>' + (h.idx + 1) + '번 문장</span></div>' +
        '</div>').join('')
        : '<p class="result-empty">찾는 문장이 없어요. 다른 단어로 검색해 보세요.</p>');
  }

  /* ---------------- 학습 화면 ---------------- */
  function applyMode() {
    const list = el('sentenceList');
    list.classList.toggle('hide-en', state.mode === 'ko');
    list.classList.toggle('hide-ko', state.mode === 'en');
    document.querySelectorAll('.mode-btn').forEach((b) => b.classList.toggle('is-active', b.dataset.mode === state.mode));
    document.querySelectorAll('.sentence').forEach((row) => {
      const ko = row.querySelector('.ko');
      const en = row.querySelector('.en');
      const hint = row.querySelector('.hidden-hint');
      if (!hint) return;
      if (state.mode === 'ko') hint.textContent = '눌러서 영어 보기';
      else if (state.mode === 'en') hint.textContent = '눌러서 한국어 보기';
      hint.style.display = row.classList.contains('revealed') ? 'none' : '';
      if (ko) ko.setAttribute('aria-hidden', state.mode === 'en' ? 'true' : 'false');
      if (en) en.setAttribute('aria-hidden', state.mode === 'ko' ? 'true' : 'false');
    });
  }

  function renderSet() {
    const s = currentSet;
    el('studyLabel').textContent = s.label;
    el('studyTheme').textContent = s.theme;
    el('studyDoneMark').hidden = !state.done[s.id];
    el('doneBtn').classList.toggle('is-done', !!state.done[s.id]);
    el('doneBtn').textContent = state.done[s.id] ? '✅ 완료됨' : '✅ 이 묶음 완료';
    updateNavButtons();

    el('sentenceList').innerHTML = s.items.map((it, i) =>
      '<li class="sentence" data-idx="' + i + '">' +
      '<span class="sn">' + (i + 1) + '</span>' +
      '<span class="body"><span class="en">' + esc(it.en) + '</span>' +
      '<span class="ko">' + esc(it.ko) + '</span>' +
      '<span class="pron">' + esc(it.pron || '') + '</span>' +
      '<span class="hidden-hint">눌러서 보기</span></span>' +
      '<button class="star-btn' + (state.stars[s.id + '#' + i] ? ' on' : '') + '" data-star="' + i + '" ' +
      'aria-label="' + (i + 1) + '번 문장 별표" aria-pressed="' + (state.stars[s.id + '#' + i] ? 'true' : 'false') + '">★</button>' +
      '</li>').join('');

    applyMode();
    setPlaying(false);
    stopPlayback();
  }

  /* ---------------- 묶음 이동 (이전 / 다음) ---------------- */
  const pad2 = (n) => (n < 10 ? '0' + n : String(n));

  /* 현재 묶음의 앞/뒤 묶음 id. 전체 순서(1단계 80 → 4단계 80)를 기준으로
     단계 경계(L1-80 ↔ L2-01)도 넘어간다. allSets 가 있으면 그 순서를 그대로 쓴다. */
  function neighborIds() {
    if (!currentSet) return { prev: null, next: null };
    if (allSets) {
      const i = allSets.findIndex((x) => x.set.id === currentSet.id);
      if (i >= 0) {
        return {
          prev: i > 0 ? allSets[i - 1].set.id : null,
          next: i < allSets.length - 1 ? allSets[i + 1].set.id : null
        };
      }
    }
    const m = /^L(\d)-(\d+)$/.exec(currentSet.id);
    if (!m) return { prev: null, next: null };
    const lv = Number(m[1]), no = Number(m[2]);
    return {
      prev: no > 1 ? 'L' + lv + '-' + pad2(no - 1) : (lv > 1 ? 'L' + (lv - 1) + '-80' : null),
      next: no < 80 ? 'L' + lv + '-' + pad2(no + 1) : (lv < 4 ? 'L' + (lv + 1) + '-01' : null)
    };
  }

  function updateNavButtons() {
    const nav = neighborIds();
    const prev = el('prevBtn'), next = el('nextBtn');
    if (prev) prev.disabled = !nav.prev;      // 첫 묶음(기초 1)에서는 누를 수 없음
    if (next) next.disabled = !nav.next;      // 마지막 묶음(고급 80)에서는 누를 수 없음
  }

  /* 재생을 즉시 멈추고 다른 묶음으로 이동 (단계가 바뀌면 홈 탭도 그 단계로) */
  function goToSet(id) {
    if (!id) return;
    if (isPlayingNow()) { stopPlayback(); setPlaying(false); }
    const lv = Number(String(id).split('-')[0].slice(1));
    if (lv !== currentLevel.level) tab = String(lv);
    openSet(id);
  }

  function isPlayingNow() { return playing || !audio.paused; }

  async function openSet(setId, opts) {
    opts = opts || {};
    const levelNo = Number(String(setId).split('-')[0].slice(1));
    const lv = await getLevel(levelNo);
    const s = lv.sets.find((x) => x.id === setId);
    if (!s) { toast('묶음을 찾지 못했습니다'); return; }
    currentLevel = lv;
    currentSet = s;
    currentCues = s.cues;
    revealAll = false;
    state.lastSet = setId;
    saveState();
    audio.src = s.audio;
    audio.playbackRate = Number(state.speed) || 1;
    renderSet();
    showScreen('study');
    history.replaceState(null, '', '#/set/' + setId);
    if (typeof opts.idx === 'number') {
      const row = el('sentenceList').querySelector('.sentence[data-idx="' + opts.idx + '"]');
      if (row) {
        row.scrollIntoView({ block: 'center' });
        if (opts.play) playCue(opts.idx, false);
      }
    }
  }

  /* ---------------- 재생 ---------------- */
  let playing = false;          // 순차 재생 중
  let currentIdx = -1;
  let segEnd = 0;
  let rafId = null;
  let repeatOn = false;
  const reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;

  function setPlaying(on) {
    playing = on;
    const btn = el('playAllBtn');
    btn.classList.toggle('is-playing', on);
    el('playAllText').textContent = on ? '멈춤' : '전체 듣기';
    btn.querySelector('.play-icon').textContent = on ? '■' : '▶';
  }

  function markActive(i) {
    currentIdx = i;
    document.querySelectorAll('.sentence').forEach((row) => {
      row.classList.toggle('is-active', Number(row.dataset.idx) === i);
    });
  }

  /* 전체 듣기 중 지금 읽는 문장이 화면 가운데 오도록 스크롤 (문장이 바뀔 때만) */
  function scrollActiveIntoView(i) {
    if (i < 0) return;
    const row = el('sentenceList').querySelector('.sentence[data-idx="' + i + '"]');
    if (!row) return;
    const reduce = !!(reduceMotion && reduceMotion.matches);
    try {
      row.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
    } catch (e) {
      row.scrollIntoView();
    }
  }

  function tick() {
    if (!playing && currentIdx < 0) { rafId = null; return; }
    if (audio.currentTime >= segEnd - 0.015) {
      if (playing) {
        const next = currentIdx + 1;
        if (next < currentSet.items.length) {
          playCue(next, true);
          rafId = requestAnimationFrame(tick);
          return;
        }
        if (repeatOn) { playCue(0, true); rafId = requestAnimationFrame(tick); return; }
        stopPlayback();
        setPlaying(false);
        markActive(-1);
        return;
      }
      audio.pause();
      rafId = null;
      return;
    }
    rafId = requestAnimationFrame(tick);
  }

  function stopPlayback() {
    playing = false;
    if (rafId) cancelAnimationFrame(rafId);
    rafId = null;
    audio.pause();
    markActive(-1);
  }

  function playCue(i, sequential) {
    if (!currentSet || !currentSet.cues || !currentSet.cues[i]) return;
    const cue = currentSet.cues[i];
    segEnd = cue[1];
    if (rafId) cancelAnimationFrame(rafId);
    const idxChanged = currentIdx !== i;
    markActive(i);
    if (sequential && idxChanged) scrollActiveIntoView(i);
    audio.playbackRate = Number(state.speed) || 1;
    const start = () => {
      try { audio.currentTime = cue[0]; } catch (e) { /* metadata 전 */ }
      const p = audio.play();
      if (p && p.catch) p.catch(() => { if (!sequential) toast('음성을 재생할 수 없습니다'); });
      rafId = requestAnimationFrame(tick);
    };
    if (audio.readyState >= 1) start();
    else {
      audio.addEventListener('loadedmetadata', start, { once: true });
      audio.load();
    }
  }

  function playAll() {
    if (!currentSet || !currentSet.cues) return;
    if (playing || !audio.paused) { stopPlayback(); setPlaying(false); return; }
    setPlaying(true);
    playCue(0, true);
  }

  /* ---------------- 학습 화면 이벤트 ---------------- */
  el('sentenceList').addEventListener('click', (e) => {
    const starBtn = e.target.closest('.star-btn');
    if (starBtn) {
      const i = Number(starBtn.dataset.star);
      const key = currentSet.id + '#' + i;
      if (state.stars[key]) delete state.stars[key]; else state.stars[key] = true;
      starBtn.classList.toggle('on', !!state.stars[key]);
      starBtn.setAttribute('aria-pressed', state.stars[key] ? 'true' : 'false');
      saveState();
      toast(state.stars[key] ? '⭐ 별표 복습에 담았어요' : '별표를 해제했어요');
      return;
    }
    const row = e.target.closest('.sentence');
    if (!row) return;
    const i = Number(row.dataset.idx);
    const hiddenTarget = e.target.closest('.en, .ko');
    if (hiddenTarget && state.mode !== 'all' && !row.classList.contains('revealed')) {
      row.classList.add('revealed');
      applyMode();
      return;
    }
    playCue(i, false);
    setPlaying(false);
  });

  el('playAllBtn').addEventListener('click', playAll);

  el('repeatBtn').addEventListener('click', () => {
    repeatOn = !repeatOn;
    el('repeatBtn').setAttribute('aria-pressed', repeatOn ? 'true' : 'false');
    toast(repeatOn ? '🔁 반복 재생 켜짐' : '반복 재생 꺼짐');
  });

  el('speedGroup').addEventListener('click', (e) => {
    const b = e.target.closest('.speed-btn');
    if (!b) return;
    state.speed = Number(b.dataset.speed);
    saveState();
    audio.playbackRate = state.speed;
    document.querySelectorAll('.speed-btn').forEach((x) => x.classList.toggle('is-active', x === b));
    toast('속도 ' + state.speed + 'x');
  });

  el('modeGroup').addEventListener('click', (e) => {
    const b = e.target.closest('.mode-btn');
    if (!b) return;
    state.mode = b.dataset.mode;
    saveState();
    document.querySelectorAll('.sentence').forEach((r) => r.classList.remove('revealed'));
    applyMode();
    if (state.mode === 'ko') toast('한국어만 보고 말해 보세요');
    else if (state.mode === 'en') toast('영어만 보고 말해 보세요');
  });

  el('doneBtn').addEventListener('click', () => {
    if (!currentSet) return;
    if (state.done[currentSet.id]) delete state.done[currentSet.id];
    else {
      state.done[currentSet.id] = true;
      state.lastSet = currentSet.id;
    }
    saveState();
    renderSet();
    renderHome();
    toast(state.done[currentSet.id] ? '✅ 완료! 다음 묶음으로 가 볼까요' : '완료 표시를 해제했어요');
  });

  el('nextBtn').addEventListener('click', async () => {
    if (!currentSet) return;
    await buildAllSets();
    const id = neighborIds().next;
    if (!id) { toast('마지막 묶음이에요!'); return; }
    goToSet(id);
  });

  el('prevBtn').addEventListener('click', async () => {
    if (!currentSet) return;
    await buildAllSets();
    const id = neighborIds().prev;
    if (!id) { toast('첫 번째 묶음이에요!'); return; }
    goToSet(id);
  });

  el('backBtn').addEventListener('click', () => {
    stopPlayback(); setPlaying(false);
    tab = String(currentLevel ? currentLevel.level : Number(tab) || 1);
    renderTabs();
    renderList();
    renderHome();
    showScreen('home');
    history.replaceState(null, '', '#/');
  });

  /* ---------------- 탭 / 목록 이벤트 ---------------- */
  el('tabs').addEventListener('click', (e) => {
    const b = e.target.closest('.tab');
    if (!b) return;
    tab = b.dataset.tab;
    el('searchInput').value = '';
    renderTabs();
    renderList();
  });

  el('setList').addEventListener('click', (e) => {
    const card = e.target.closest('[data-set]');
    if (card) openSet(card.dataset.set);
  });
  el('searchResults').addEventListener('click', (e) => {
    const card = e.target.closest('[data-set]');
    if (card) openSet(card.dataset.set, { idx: Number(card.dataset.idx), play: true });
  });
  el('searchInput').addEventListener('input', onSearchInput);

  el('resumeBtn').addEventListener('click', async () => {
    await buildAllSets();
    const target = allSets.find((x) => x.set.id === state.lastSet) ||
      allSets.find((x) => !state.done[x.set.id]) || allSets[0];
    tab = String(target.level.level);
    renderTabs();
    openSet(target.set.id);
  });

  /* ---------------- 설정 ---------------- */
  el('settingsBtn').addEventListener('click', () => { el('settingsModal').hidden = false; });
  el('closeSettings').addEventListener('click', () => { el('settingsModal').hidden = true; });
  el('settingsModal').addEventListener('click', (e) => {
    if (e.target === el('settingsModal')) el('settingsModal').hidden = true;
  });

  el('exportBtn').addEventListener('click', () => {
    const payload = {
      app: 'english-step',
      version: 1,
      exportedAt: new Date().toISOString(),
      done: state.done,
      stars: state.stars,
      lastSet: state.lastSet
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    const d = new Date();
    const stamp = d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0');
    a.href = URL.createObjectURL(blob);
    a.download = 'english-step-progress-' + stamp + '.json';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    toast('학습 기록 파일을 만들었어요');
  });

  el('importFile').addEventListener('change', (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const d = JSON.parse(String(reader.result));
        if (!d || typeof d !== 'object' || (!d.done && !d.stars)) throw new Error('형식 오류');
        state.done = d.done && typeof d.done === 'object' ? d.done : {};
        state.stars = d.stars && typeof d.stars === 'object' ? d.stars : {};
        state.lastSet = d.lastSet || null;
        saveState();
        el('settingsModal').hidden = true;
        renderHome(); renderList(); renderTabs();
        toast('학습 기록을 복원했어요 (' + Object.keys(state.done).length + '묶음 완료)');
      } catch (err) {
        toast('복원 실패: JSON 파일을 확인해 주세요');
      }
      e.target.value = '';
    };
    reader.readAsText(f);
  });

  el('resetBtn').addEventListener('click', () => {
    if (!confirm('완료 표시와 별표를 모두 지울까요?')) return;
    state = defaultState();
    saveState();
    el('settingsModal').hidden = true;
    renderHome(); renderList(); renderTabs();
    toast('학습 기록을 지웠어요');
  });

  /* ---------------- 시작 ---------------- */
  async function boot() {
    try {
      await buildAllSets();
    } catch (e) {
      el('listNote').textContent = '데이터를 불러오지 못했습니다. 새로고침해 주세요.';
      return;
    }
    el('appInfo').textContent = '1~4단계 · 320묶음 · 3,200문장 · Jenny 음성 · 오프라인 지원';
    const speedBtns = document.querySelectorAll('.speed-btn');
    speedBtns.forEach((b) => b.classList.toggle('is-active', Number(b.dataset.speed) === (Number(state.speed) || 1)));
    renderTabs();
    await renderList();
    renderHome();

    const m = location.hash.match(/#\/set\/(L[1-4]-\d\d)/);
    if (m) { tab = m[1].slice(1, 2); renderTabs(); openSet(m[1]); }

    if ('serviceWorker' in navigator && location.protocol !== 'file:') {
      navigator.serviceWorker.register('sw.js').catch(() => {});
    }
  }

  window.addEventListener('hashchange', () => {
    const m = location.hash.match(/#\/set\/(L[1-4]-\d\d)/);
    if (!m && !el('study').hidden) {
      stopPlayback(); setPlaying(false);
      renderTabs(); renderList(); renderHome(); showScreen('home');
    }
  });

  audio.addEventListener('ended', () => { if (!playing) { setPlaying(false); markActive(-1); } });

  boot();
})();
