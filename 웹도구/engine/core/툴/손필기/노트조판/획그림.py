# -*- coding: utf-8 -*-
r"""획을 매끄럽게 그리기(미리보기 그림). 조판 미리보기(`조판.획그리기`)와 .goodnotes 읽기(`goodnotes.그리기`)가 같이 쓴다."""
from __future__ import annotations

import math

배수 = 4          # 가면을 몇 배로 그려 줄이나(4 = 가장자리 16단계)


def 곡선채우기(점들, 상한):
    """성긴 꺾은선 → 원래 점을 모두 지나는 매끈한 곡선(centripetal Catmull-Rom, 고리·튐 없음).
    이웃 점 간격이 `상한` 을 넘는 마디만 그 아래가 되게 채운다. 모양(지나는 점)은 그대로."""
    P = [tuple(p) for p in 점들]
    if len(P) < 3:
        return P

    def t다음(t, a, b):
        return t + max(math.dist(a, b), 1e-9) ** 0.5

    out = [P[0]]
    for i in range(len(P) - 1):
        p1, p2 = P[i], P[i + 1]
        n = int(math.ceil(math.dist(p1, p2) / 상한))
        if n <= 1:
            out.append(p2)
            continue
        p0 = P[i - 1] if i > 0 else (2 * p1[0] - p2[0], 2 * p1[1] - p2[1])
        p3 = P[i + 2] if i + 2 < len(P) else (2 * p2[0] - p1[0], 2 * p2[1] - p1[1])
        t0 = 0.0
        t1 = t다음(t0, p0, p1)
        t2 = t다음(t1, p1, p2)
        t3 = t다음(t2, p2, p3)

        def 점(t):
            def 섞(a, b, ta, tb):
                u = (t - ta) / (tb - ta)
                return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            A1, A2, A3 = 섞(p0, p1, t0, t1), 섞(p1, p2, t1, t2), 섞(p2, p3, t2, t3)
            return 섞(섞(A1, A2, t0, t2), 섞(A2, A3, t1, t3), t1, t2)

        while True:                      # 곡선은 현보다 길다: 간격이 상한을 넘으면 더 잘게
            마디 = [p1] + [점(t1 + (t2 - t1) * k / n) for k in range(1, n)] + [p2]
            if max(math.dist(a, b) for a, b in zip(마디, 마디[1:])) <= 상한 or n > 4096:
                break
            n *= 2
        out.extend(마디[1:])
    return out


def 가면그리기(조각들, 배율, 크기, 배수=배수):
    """조각들(점 = (x, y, 굵기 pt)) → (L 가면, 왼쪽 위 px) 또는 (None, None). 가면은 획이 닿는 상자만큼만."""
    from PIL import Image, ImageDraw
    W, H = 크기
    xs, ys, 굵 = [], [], 0.0
    for p in 조각들:
        for x, y, w in p:
            xs.append(x)
            ys.append(y)
            굵 = max(굵, w)
    if not xs:
        return None, None
    여유 = 굵 * 배율 / 2 + 2
    x0 = max(0, int(math.floor(min(xs) * 배율 - 여유)))
    y0 = max(0, int(math.floor(min(ys) * 배율 - 여유)))
    x1 = min(W, int(math.ceil(max(xs) * 배율 + 여유)))
    y1 = min(H, int(math.ceil(max(ys) * 배율 + 여유)))
    if x1 <= x0 or y1 <= y0:
        return None, None
    k = 배율 * 배수
    m = Image.new("L", ((x1 - x0) * 배수, (y1 - y0) * 배수), 0)
    d = ImageDraw.Draw(m)
    ox, oy = x0 * 배수, y0 * 배수

    def 원(x, y, r):
        d.ellipse([x - r, y - r, x + r - 1, y + r - 1], fill=255)    # PIL 상자는 끝을 포함: 지름 = 2r

    for p in 조각들:
        if not p:
            continue
        q = [(x * k - ox, y * k - oy, max(1.0, w * k)) for x, y, w in p]
        같은굵기 = all(abs(w - q[0][2]) < 0.5 for _, _, w in q)
        if 같은굵기 and len(q) > 1:
            ww = max(1, int(round(q[0][2])))
            d.line([(x, y) for x, y, _ in q], fill=255, width=ww, joint="curve")
            for x, y, _ in (q[0], q[-1]):
                원(x, y, ww / 2)
        else:                                    # 굵기가 변하는 획: 마디마다 그 굵기의 선 + 이음 원
            for (xa, ya, wa), (xb, yb, wb) in zip(q, q[1:]):
                d.line([(xa, ya), (xb, yb)], fill=255, width=max(1, int(round((wa + wb) / 2))))
            for x, y, w in q:
                원(x, y, max(1, int(round(w))) / 2)
    return m.reduce(배수), (x0, y0)


def 칠하기(img, 획들, 배율, 배수=배수):
    """RGBA 그림 위에 [(rgba, 조각들), …] 를 칠한다(제자리). 같은 색이 이어지면 가면 하나로 묶는다."""
    from PIL import Image
    묶음 = []
    for rgba, 조각들 in 획들:
        if 묶음 and 묶음[-1][0] == rgba:
            묶음[-1][1].extend(조각들)
        else:
            묶음.append((rgba, list(조각들)))
    for rgba, 조각들 in 묶음:
        m, 자리 = 가면그리기(조각들, 배율, img.size, 배수)
        if m is None:
            continue
        if len(rgba) == 4 and rgba[3] < 255:
            m = m.point(lambda v, a=rgba[3]: v * a // 255)
        조각 = Image.new("RGBA", m.size, tuple(rgba[:3]) + (255,))
        조각.putalpha(m)
        img.alpha_composite(조각, 자리)        # 투명 층에도 가장자리 색이 어두워지지 않게(paste 는 RGB 도 섞음)
    return img
