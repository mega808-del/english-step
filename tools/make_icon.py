#!/usr/bin/env python3
"""매일영어 연습 앱 아이콘 생성기 (512·192 + 미리보기)

- 배경: 기존 아이콘의 남색→보라 그라데이션을 2차 다항식으로 재현 (원본 배경 픽셀 최소제곱 적합)
- 말풍선: 흰색 광택 라운드 사각형 + 왼쪽 아래 꼬리 + 4단 상승 바(시안→인디고)
- 글자: '매일영어' 를 Pillow 로 직접 렌더 → 깨짐·오타 없음. 흰색 + 아주 옅은 그림자
- 모든 요소를 마스커블 아이콘 안전 영역(지름 80% 원) 안에 배치해 원·스퀴클 마스크에서 잘리지 않음

폰트: 나눔고딕 Bold/ExtraBold (OFL, Google Fonts) — 레포에 넣지 않고 경로로 받는다.
  curl -L -o /workspace/fonts-tmp/NanumGothic-ExtraBold.ttf \\
    https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-ExtraBold.ttf

  python3 english-step/tools/make_icon.py          # 아이콘 + 미리보기 생성
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = "/workspace/english-step"
DOWNLOADS = "/workspace/downloads"
FONT_CANDIDATES = [
    "/workspace/fonts-tmp/NanumGothic-ExtraBold.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic-ExtraBold.ttf",
]

S = 512          # 기준 좌표계
SS = 4           # 슈퍼샘플 배수
C = S * SS

# 기존 icons/icon-512.png 배경 픽셀에 적합한 2차 다항식 계수 (정규화 좌표)
COEF = [
    [-12.1602, 117.9109, 112.1820, -58.0437, 17.4388, -68.4449],
    [45.2573, 61.0832, 72.4735, -67.2141, -3.3213, -75.5566],
    [173.7994, 92.5622, 103.8233, -71.7430, 7.0524, -83.7675],
]

# 최종 디자인 파라미터 (512 좌표계)
BUBBLE = (122, 84, 390, 276)   # x0, y0, x1, y1 (몸통)
RADIUS = 46
TEXT = "매일영어"
TEXT_SIZE = 72
TEXT_BOTTOM = 392
TEXT_STROKE = 1.1     # 살짝 더 굵게 (작은 크기 가독성)


def sc(v):
    return int(round(v * SS))


def background():
    xs = np.linspace(0, 1, C)
    xn, yn = np.meshgrid(xs, xs)  # (row=y, col=x)
    basis = [np.ones_like(xn), xn, yn, xn * xn, xn * yn, yn * yn]
    chans = []
    for c in range(3):
        acc = np.zeros_like(xn)
        for b, k in zip(basis, COEF[c]):
            acc += b * k
        chans.append(np.clip(acc, 0, 255))
    return Image.fromarray(np.stack(chans, axis=-1).astype(np.uint8), "RGB")


def vgrad(w, h, stops):
    """세로 그라데이션 (stops: [(pos 0..1, (r,g,b)), ...])"""
    ys = np.linspace(0, 1, h)
    pos = [p for p, _ in stops]
    arr = np.zeros((h, w, 3), dtype=np.float64)
    for i in range(h):
        y = ys[i]
        for j in range(len(stops) - 1):
            if pos[j] <= y <= pos[j + 1] or j == len(stops) - 2:
                t = min(max((y - pos[j]) / max(pos[j + 1] - pos[j], 1e-6), 0.0), 1.0)
                a = np.array(stops[j][1], dtype=np.float64)
                b = np.array(stops[j + 1][1], dtype=np.float64)
                arr[i, :, :] = a + (b - a) * t
                break
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def bubble_mask(bx0, by0, bx1, by1, r):
    m = Image.new("L", (C, C), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([sc(bx0), sc(by0), sc(bx1), sc(by1)], radius=sc(r), fill=255)
    tail = [(bx0 + 36, by1 - 10), (bx0 + 36, by1 + 30), (bx0 + 104, by1 - 6)]
    d.polygon([(sc(x), sc(y)) for x, y in tail], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(6))
    return m.point(lambda v: 255 if v > 128 else 0)


def build(font_path=FONT_CANDIDATES[0]):
    bx0, by0, bx1, by1 = BUBBLE
    img = background()
    mask = bubble_mask(bx0, by0, bx1, by1, RADIUS)

    # 말풍선 그림자 (가까운 그림자 + 멀리 퍼지는 그림자)
    near = mask.filter(ImageFilter.GaussianBlur(sc(13))).point(lambda v: int(v * 0.42))
    far = mask.transform((C, C), Image.AFFINE, (1, 0, 0, 0, 1, sc(9)),
                         resample=Image.BILINEAR).filter(ImageFilter.GaussianBlur(sc(22)))
    shadow = Image.new("RGB", (C, C), (8, 10, 46))
    img = Image.composite(shadow, img, near)
    img = Image.composite(shadow, img, far.point(lambda v: int(v * 0.30)))

    # 말풍선 본체: 위 순백 → 아래 아주 옅은 라벤더
    body = vgrad(C, C, [(0.0, (255, 255, 255)), (0.72, (252, 252, 255)), (1.0, (238, 240, 253))])
    img = Image.composite(body, img, mask)

    # 4단 상승 바
    bar_w, gap = 28, 22
    x = 256 - (4 * bar_w + 3 * gap) / 2
    base, max_h = by1 - 40, 118
    for f in (0.42, 0.60, 0.78, 1.0):
        bw, bh = sc(bar_w), sc(max_h * f)
        g = vgrad(bw, bh, [(0.0, (58, 220, 247)), (0.52, (72, 84, 238)), (1.0, (60, 40, 212))])
        bm = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(bm).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=bw // 2, fill=255)
        img.paste(g, (sc(x), sc(base - max_h * f)), bm)
        x += bar_w + gap

    # '매일영어' — 흰색, 아주 옅은 그림자
    font = ImageFont.truetype(font_path, sc(TEXT_SIZE))
    bbox = font.getbbox(TEXT)
    tx = (C - (bbox[2] - bbox[0])) / 2 - bbox[0]
    ty = sc(TEXT_BOTTOM) - bbox[3]
    layer = Image.new("L", (C, C), 0)
    ImageDraw.Draw(layer).text((tx, ty), TEXT, font=font, fill=255,
                               stroke_width=sc(TEXT_STROKE), stroke_fill=255)
    ts = layer.filter(ImageFilter.GaussianBlur(sc(7)))
    ts = ts.transform((C, C), Image.AFFINE, (1, 0, 0, 0, 1, sc(4)), resample=Image.BILINEAR)
    img = Image.composite(Image.new("RGB", (C, C), (10, 8, 44)), img,
                          ts.point(lambda v: int(v * 0.18)))
    img = Image.composite(Image.new("RGB", (C, C), (255, 255, 255)), img, layer)
    return img


def circle_mask(sz, d=0.8):
    m = Image.new("L", (sz * 4, sz * 4), 0)
    r = sz * 4 * d / 2
    ImageDraw.Draw(m).ellipse([sz * 2 - r, sz * 2 - r, sz * 2 + r, sz * 2 + r], fill=255)
    return m.resize((sz, sz), Image.LANCZOS)


def squircle_mask(sz, rad=0.26):
    m = Image.new("L", (sz * 4, sz * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, sz * 4 - 1, sz * 4 - 1],
                                        radius=int(sz * 4 * rad), fill=255)
    return m.resize((sz, sz), Image.LANCZOS)


def preview(master, font_path):
    """사용자에게 보여줄 미리보기: 큰 이미지 + 홈화면 크기 + 원/스퀴클 마스크 + 작은 크기"""
    def label(sheet, txt, xy, size=22, color=(40, 44, 58)):
        f = ImageFont.truetype(font_path, size)
        ImageDraw.Draw(sheet).text(xy, txt, font=f, fill=color)

    sheet = Image.new("RGB", (940, 800), (244, 246, 250))
    label(sheet, "매일영어 연습 · 새 앱 아이콘", (30, 26), 30, (24, 28, 44))
    label(sheet, "512×512 (1024px 미리보기)", (30, 68), 20, (110, 116, 132))
    sheet.paste(master.resize((400, 400), Image.LANCZOS), (30, 96))

    big192 = master.resize((192, 192), Image.LANCZOS)
    label(sheet, "192×192", (470, 68), 20, (110, 116, 132))
    sheet.paste(big192, (470, 96))

    circ = big192.copy()
    circ.putalpha(circle_mask(192, 0.8))
    sq = big192.copy()
    sq.putalpha(squircle_mask(192))
    label(sheet, "원형 마스크", (690, 68), 20, (110, 116, 132))
    sheet.paste(circ, (690, 96), circ)

    label(sheet, "스퀴클 마스크", (690, 320), 20, (110, 116, 132))
    sheet.paste(sq, (690, 348), sq)

    label(sheet, "폰에서 실제로 보이는 크기", (30, 530), 20, (110, 116, 132))
    x, bottom = 30, 700
    for sz in (144, 96, 72, 48):
        sheet.paste(master.resize((sz, sz), Image.LANCZOS), (x, bottom - sz))
        label(sheet, f"{sz}px", (x, bottom + 10), 18, (110, 116, 132))
        x += sz + 30

    out = os.path.join(DOWNLOADS, "english-step-icon-preview.png")
    sheet.save(out, optimize=True)
    return out


def main():
    font = next((f for f in FONT_CANDIDATES if os.path.exists(f)), None)
    if not font:
        raise SystemExit("나눔고딕 폰트가 없습니다. 문서 상단의 curl 명령으로 받아 주세요.")
    master = build(font)
    os.makedirs(os.path.join(ROOT, "icons"), exist_ok=True)
    master.resize((512, 512), Image.LANCZOS).save(os.path.join(ROOT, "icons/icon-512.png"), optimize=True)
    master.resize((192, 192), Image.LANCZOS).save(os.path.join(ROOT, "icons/icon-192.png"), optimize=True)
    master.resize((1024, 1024), Image.LANCZOS).save("/workspace/fonts-tmp/icon-preview-1024.png", optimize=True)
    print("preview sheet:", preview(master, font))


if __name__ == "__main__":
    main()
