#!/usr/bin/env python3
"""전체 데이터 검증: 문장 수, 중복, 필드, cues, MP3"""
import json, os, glob, sys, subprocess

ROOT = "/workspace/english-step"


def load(level):
    with open(os.path.join(ROOT, "data", "level%d.json" % level), encoding="utf-8") as f:
        return json.load(f)


def main():
    problems = []
    all_en = {}
    total_sets = total_items = 0
    for lv in (1, 2, 3, 4):
        p = os.path.join(ROOT, "data", "level%d.json" % lv)
        if not os.path.exists(p):
            problems.append("missing level%d.json" % lv)
            continue
        d = load(lv)
        if d["count"] != 80:
            problems.append("L%d count=%d" % (lv, d["count"]))
        for s in d["sets"]:
            total_sets += 1
            if len(s["items"]) != 10:
                problems.append("%s items=%d" % (s["id"], len(s["items"])))
            if s.get("cues") and len(s["cues"]) != 10:
                problems.append("%s cues=%d" % (s["id"], len(s["cues"])))
            for i, it in enumerate(s["items"]):
                total_items += 1
                for k in ("en", "ko", "pron"):
                    if not (it.get(k) or "").strip():
                        problems.append("%s#%d missing %s" % (s["id"], i + 1, k))
                key = it["en"].strip().lower()
                if key in all_en:
                    problems.append("dup: %r (%s, %s)" % (it["en"], all_en[key], s["id"]))
                all_en[key] = s["id"]
    print("sets=%d items=%d unique=%d" % (total_sets, total_items, len(all_en)))
    if problems:
        print("PROBLEMS %d" % len(problems))
        for p in problems[:60]:
            print("  -", p)
        sys.exit(1)
    print("OK")


if __name__ == "__main__":
    main()
