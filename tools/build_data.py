#!/usr/bin/env python3
"""english-step 데이터 빌더

- 데이터/level1.json : /workspace/english-daily-season1 (Day 0..79) → 기초 1..기초 80
  (audio/L1-01.mp3 .. L1-80.mp3 로 복사, cues 그대로)
- 데이터/level2.json..level4.json : /workspace/english-step/src/L2-*.json 청크 병합
  (audio 는 tools/build_audio.py 가 나중에 채운다)

src 청크 형식: [{"theme": "은행에서", "items": [{"en":..,"ko":..,"pron":..} x10]}, ...]
"""
import json, os, glob, shutil, sys

ROOT = "/workspace/english-step"
SRC = os.path.join(ROOT, "src")
SEASON1 = "/workspace/english-daily-season1"

LEVELS = {
    1: "1단계 영어 기초",
    2: "2단계 영어 기초 확장",
    3: "3단계 중급 영어",
    4: "4단계 고급 영어",
}
PREFIX = {1: "기초", 2: "기초확장", 3: "중급", 4: "고급"}


def set_obj(level, no, theme, items, audio, cues):
    sid = "L%d-%02d" % (level, no)
    return {
        "id": sid,
        "level": level,
        "no": no,
        "label": "%s %d" % (PREFIX[level], no),
        "theme": theme,
        "audio": audio,
        "cues": cues,
        "items": items,
    }


def build_level1():
    files = sorted(glob.glob(os.path.join(SEASON1, "data", "*.json")))
    if len(files) != 80:
        sys.exit("season1 데이터가 80개가 아님: %d" % len(files))
    sets = []
    for i, f in enumerate(files):
        d = json.load(open(f, encoding="utf-8"))
        no = i + 1
        sid = "L1-%02d" % no
        src_mp3 = os.path.join(SEASON1, "audio", os.path.basename(d["audio"]))
        dst_mp3 = os.path.join(ROOT, "audio", sid + ".mp3")
        if not os.path.exists(dst_mp3) or os.path.getsize(dst_mp3) != os.path.getsize(src_mp3):
            shutil.copyfile(src_mp3, dst_mp3)
        items = [{"en": it["en"], "ko": it["ko"], "pron": it["pron"]} for it in d["items"]]
        sets.append(set_obj(1, no, d["theme"], items, "audio/%s.mp3" % sid, d["cues"]))
    out = {"level": 1, "name": LEVELS[1], "count": len(sets), "sets": sets}
    with open(os.path.join(ROOT, "data", "level1.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("L1: %d묶음 / %d문장" % (len(sets), sum(len(s["items"]) for s in sets)))


def build_from_src(level):
    chunks = sorted(glob.glob(os.path.join(SRC, "L%d-*.json" % level)))
    themes = []
    for c in chunks:
        data = json.load(open(c, encoding="utf-8"))
        themes.extend(data)
    if len(themes) != 80:
        sys.exit("L%d 테마가 80개가 아님: %d (%s)" % (level, len(themes), ", ".join(os.path.basename(c) for c in chunks)))
    sets = []
    for i, t in enumerate(themes):
        items = t["items"]
        if len(items) != 10:
            sys.exit("L%d %d번째 테마 문장 수 %d" % (level, i + 1, len(items)))
        no = i + 1
        sid = "L%d-%02d" % (level, no)
        sets.append(set_obj(level, no, t["theme"], items, "audio/%s.mp3" % sid, None))
    out = {"level": level, "name": LEVELS[level], "count": len(sets), "sets": sets}
    with open(os.path.join(ROOT, "data", "level%d.json" % level), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("L%d: %d묶음 / %d문장" % (level, len(sets), sum(len(s["items"]) for s in sets)))


if __name__ == "__main__":
    which = sys.argv[1:] or ["1", "2", "3", "4"]
    for w in which:
        lv = int(w)
        if lv == 1:
            build_level1()
        else:
            try:
                build_from_src(lv)
            except SystemExit as e:
                print(str(e))
