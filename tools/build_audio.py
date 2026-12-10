#!/usr/bin/env python3
"""english-step 오디오 빌더

2~4단계 240묶음(2,400문장)의 edge-tts(en-US-JennyNeural) 음성을 만들어
묶음당 MP3 하나로 합치고, 문장별 [start, end] cues 를 측정해 데이터에 넣는다.

  python3 english-step/tools/build_audio.py --level 2 --from 1 --to 20

- 문장 클립은 .tts-cache/<sha1>.mp3 에 캐시되어 다시 만들지 않는다.
- 합치기/큐 측정은 english-daily/tools/build_day_audio.py 의 함수를 그대로 쓴다.
"""
import argparse
import hashlib
import json
import os
import sys
import asyncio
import importlib.util

import numpy as np

ROOT = "/workspace/english-step"
CACHE = os.path.join(ROOT, ".tts-cache")
GAP = 0.35
VOICE = "en-US-JennyNeural"
SR = 24000
BITRATE = "48k"


def load_pipeline():
    path = "/workspace/english-daily/tools/build_day_audio.py"
    spec = importlib.util.spec_from_file_location("bda", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["bda"] = mod
    spec.loader.exec_module(mod)
    return mod


BDA = load_pipeline()


def clip_path(text):
    key = hashlib.sha1((VOICE + "\n" + text).encode("utf-8")).hexdigest()[:24]
    return os.path.join(CACHE, key + ".mp3")


async def ensure_clip(text, sem, stats):
    p = clip_path(text)
    if os.path.exists(p) and os.path.getsize(p) > 800:
        stats["cached"] += 1
        return
    import edge_tts
    async with sem:
        for attempt in range(4):
            tmp = p + ".part"
            try:
                comm = edge_tts.Communicate(text, VOICE)
                await comm.save(tmp)
                if os.path.exists(tmp) and os.path.getsize(tmp) > 800:
                    os.replace(tmp, p)
                    stats["made"] += 1
                    return
            except Exception as e:  # noqa: BLE001
                stats["errors"].append("%s: %r" % (text[:40], e))
            finally:
                if os.path.exists(tmp) and os.path.getsize(tmp) <= 800:
                    os.remove(tmp)
            await asyncio.sleep(1.0 + attempt)
    raise RuntimeError("TTS failed: %s" % text)


def merge_set(items, out_mp3):
    pcms = []
    for it in items:
        pcm = BDA.decode_to_pcm(clip_path(it["en"]))
        if len(pcm) < SR * 0.15:
            raise RuntimeError("clip too short: %s" % it["en"])
        pcms.append(pcm)
    gap_n = int(round(GAP * SR))
    tail_n = int(round(0.30 * SR))
    silence = np.zeros(gap_n, dtype=np.float32)
    parts = []
    starts, ends = [], []
    cur = 0
    for i, pcm in enumerate(pcms):
        starts.append(cur / SR)
        parts.append(pcm)
        cur += len(pcm)
        ends.append(cur / SR)
        if i < len(pcms) - 1:
            parts.append(silence)
            cur += gap_n
    parts.append(np.zeros(tail_n, dtype=np.float32))
    merged = np.concatenate(parts)
    tmp = out_mp3 + ".tmp.mp3"
    BDA.encode_pcm_to_mp3(merged, tmp)
    decoded = BDA.decode_to_pcm(tmp)
    cues = BDA.refine_boundaries(decoded, starts, ends)
    dur = len(decoded) / SR
    for k, (s, e) in enumerate(cues):
        if not (0 <= s < e <= dur + 0.05):
            raise RuntimeError("bad cue %d in %s" % (k, out_mp3))
    os.replace(tmp, out_mp3)
    return cues, dur, os.path.getsize(out_mp3)


async def run(level, i_from, i_to, conc):
    os.makedirs(CACHE, exist_ok=True)
    dpath = os.path.join(ROOT, "data", "level%d.json" % level)
    data = json.load(open(dpath, encoding="utf-8"))
    sets = [s for s in data["sets"] if i_from <= s["no"] <= i_to]
    todo = [it["en"] for s in sets for it in s["items"]]
    sem = asyncio.Semaphore(conc)
    stats = {"made": 0, "cached": 0, "errors": []}
    await asyncio.gather(*[ensure_clip(t, sem, stats) for t in todo])
    print("clips: made=%d cached=%d errors=%d" % (stats["made"], stats["cached"], len(stats["errors"])))
    if stats["errors"]:
        print(stats["errors"][:3])
    total = 0
    for s in sets:
        out = os.path.join(ROOT, "audio", s["id"] + ".mp3")
        cues, dur, size = merge_set(s["items"], out)
        s["cues"] = cues
        total += size
        print("%s %-14s %5.1fs %6d B" % (s["id"], s["theme"][:14], dur, size), flush=True)
    json.dump(data, open(dpath, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("wrote %d sets, %.1f MB" % (len(sets), total / 1e6))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, required=True)
    ap.add_argument("--from", dest="i_from", type=int, default=1)
    ap.add_argument("--to", dest="i_to", type=int, default=80)
    ap.add_argument("--conc", type=int, default=8)
    a = ap.parse_args()
    asyncio.run(run(a.level, a.i_from, a.i_to, a.conc))
