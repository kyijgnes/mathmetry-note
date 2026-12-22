# -*- coding: utf-8 -*-
r"""사진 속 글씨 → 흑백 → 뼈대(1px 중심선) → 획 조각 꺾은선."""
from __future__ import annotations

import numpy as np


# ── 연결 덩이(줄 단위 run 합치기, 8 이웃) ─────────────────────
def 덩이(b: np.ndarray):
    """bool 배열 → (라벨 배열 int32, 덩이 수). 0 = 바탕"""
    H, W = b.shape
    부모 = [0]

    def 뿌리(i):
        while 부모[i] != i:
            부모[i] = 부모[부모[i]]
            i = 부모[i]
        return i

    runs = []          # (y, x0, x1, 라벨)
    앞줄 = []
    for y in range(H):
        row = b[y]
        if not row.any():
            앞줄 = []
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        이줄 = []
        for x0, x1 in zip(s.tolist(), e.tolist()):
            lab = 0
            for px0, px1, pl in 앞줄:
                if px0 <= x1 and x0 <= px1:          # 8 이웃: 한 칸 비껴도 닿음
                    if lab == 0:
                        lab = 뿌리(pl)
                    else:
                        a, c = 뿌리(lab), 뿌리(pl)
                        if a != c:
                            부모[max(a, c)] = min(a, c)
                            lab = min(a, c)
            if lab == 0:
                lab = len(부모)
                부모.append(lab)
            이줄.append((x0, x1, lab))
            runs.append((y, x0, x1, lab))
        앞줄 = 이줄
    라벨 = np.zeros((H, W), np.int32)
    번호 = {}
    for y, x0, x1, lab in runs:
        r = 뿌리(lab)
        if r not in 번호:
            번호[r] = len(번호) + 1
        라벨[y, x0:x1] = 번호[r]
    return 라벨, len(번호)


def 작은덩이지우기(b, 최소):
    라벨, n = 덩이(b)
    if not n:
        return b
    크기 = np.bincount(라벨.ravel(), minlength=n + 1)
    작은 = 크기 < 최소
    작은[0] = False
    return b & ~작은[라벨]
