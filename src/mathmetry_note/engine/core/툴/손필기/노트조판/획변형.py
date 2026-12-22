# -*- coding: utf-8 -*-
r"""같은 글자도 쓸 때마다 획 모양이 조금씩 다르게."""
from __future__ import annotations

import math

꺾임 = 0.22        # 꺾은선에서 꺾인 자리를 찾는 허용 벗어남(pt): 이 안이면 곧은 것으로 봄
고리틈 = 1.2       # 처음·끝이 이만큼 가까우면 닫힌 고리(펜 반지름 1.04 + 여유)
닿는틈 = 1.3       # 획 끝에서 다른 획까지 이보다 가까우면 닿은 끝(펜 반지름 1.04 + 여유)
떼는틈 = 2.6       # 떨어진 끝은 다른 획과 이만큼(펜 굵기 2.08 + 여유) 안으로 늘이지 않음
가까운틈 = 3.4     # 끝이 다른 획과 이보다 가까우면(ㅔ·ㅐ 의 나란한 기둥) 붙지 않게 같이 움직임
닿음몫 = 0.3       # 닿거나 가까운 끝·획이 따로 움직이는 몫
곧은기욺 = 0.65   # 곧은 획의 두 끝이 서로 다르게 움직이는 몫
자름 = 2.0         # 튀는 글자 막기: ±2σ 에서 자름
최대옮김 = 0.3     # 긴 획(분수선·근호)의 길이·기울기·휨 σ 가 끝에서 내는 옮김의 위 한계(pt)
너울 = 1.6         # 글자 전체에 걸친 느린 일그러짐의 물결 수(글자 반폭마다 라디안)


# 사용자가 고르는 「글씨 흔들림」: 꾸러미 「획변형」 에 곱한다. 「보통」 은 꾸러미 값 그대로
흔들림배 = {"반듯하게": 0.35, "보통": 1.0, "자유롭게": 1.7}
기본흔들림 = "보통"


def 흔들림(값) -> str:
    """설정·저장에서 읽은 값 → 아는 이름(모르면 「보통」)"""
    return 값 if 값 in 흔들림배 else 기본흔들림


# 획 휨만으로는 세 값이 눈에 안 갈려, 「보통」 이 아닐 때만 글자 단위로 한 번 더 손댄다
흩기울기 = 4.5      # 「자유롭게」 글자 기울기 σ(도) · 2σ 에서 자름
흩자리 = 1.5        # 글자 위아래 자리 ±(pt)
흩크기 = 0.10       # 글자 크기 ±(배)
펴는틈 = 0.7        # 「반듯하게」: 현에서 이만큼 안에서 떨리는 마디는 곧게
가로붙임, 세로붙임 = math.radians(13), math.radians(10)      # 이 안으로 기운 곧은 마디는 가로·세로로 세움
바로폭 = math.tan(math.radians(25))                        # 가로·세로에서 이 안으로 기운 마디로 글자 기움을 잼


def 흩기(strokes, rng, 크기=1.0, 곧은=False):
    """글자 하나를 통째로 조금 기울이고 키우고 위아래로 옮긴다(획 꼴·획 수·점 수는 그대로). 곧은 = 숫자 1 처럼 기울면 `/` 로 보이는 글자"""
    pts = [p for s in strokes for pc in s["pts"] for p in pc]
    if not pts:
        return strokes
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    th = math.radians(max(-2.0, min(2.0, rng.gauss(0.0, 1.0))) * 흩기울기 * (0.4 if 곧은 else 1.0))
    k, dy = 1 + rng.uniform(-흩크기, 흩크기), rng.uniform(-흩자리, 흩자리) * 크기
    c, d = math.cos(th) * k, math.sin(th) * k
    return [s if s.get("color") == "고정" or s.get("kind") == "rect" else
            dict(s, pts=[[(cx + (x - cx) * c - (y - cy) * d, cy + dy + (x - cx) * d + (y - cy) * c) for x, y in pc]
                         for pc in s["pts"]]) for s in strokes]


def _펴기(s, 크기):
    P = [p for pc in s["pts"] for p in pc]
    if s.get("kind") in ("ellipse", "rect") or s.get("color") == "고정" or len(P) < 2:
        return s
    꺾 = _꺾인자리(P, 펴는틈 * 크기)
    if len(꺾) > 3:                                  # 둥근 획(괄호 · 2 · ㅅ 삐침)은 그대로: 곧게 펴면 각이 짐
        return s
    V = [P[i] for i in 꺾]
    if len(V) == 3:                                  # 두 마디는 ㄱ·ㄴ 꼴(둘 다 가로·세로에 가까움)만: 2 의 밑동은 눕지 않게
        for (x0, y0), (x1, y1) in zip(V, V[1:]):
            각 = math.atan2(abs(y1 - y0), abs(x1 - x0))
            if 가로붙임 <= 각 <= math.pi / 2 - 세로붙임:
                return s
    W = [list(p) for p in V]
    for j in range(len(V) - 1):
        dx, dy = V[j + 1][0] - V[j][0], V[j + 1][1] - V[j][1]
        각 = math.atan2(abs(dy), abs(dx))
        for 축, 맞음 in ((1, 각 < 가로붙임), (0, 각 > math.pi / 2 - 세로붙임)):
            if 맞음:
                m = (W[j][축] + W[j + 1][축]) / 2
                W[j][축] = W[j + 1][축] = m
    Q = []
    for j in range(len(꺾) - 1):
        a, b = 꺾[j], 꺾[j + 1]
        길 = [0.0]
        for p, q in zip(P[a:b], P[a + 1:b + 1]):
            길.append(길[-1] + math.dist(p, q))
        for i in range(0 if j == 0 else 1, b - a + 1):
            t = 길[i] / 길[-1] if 길[-1] else 0.0
            Q.append((W[j][0] + (W[j + 1][0] - W[j][0]) * t, W[j][1] + (W[j + 1][1] - W[j][1]) * t))
    새, i = [], 0
    for pc in s["pts"]:
        새.append(Q[i:i + len(pc)])
        i += len(pc)
    return dict(s, pts=새)


def _바로(strokes, 크기):
    """글자 안 가로획이 오른쪽으로 올라간 만큼 · 세로획이 누운 만큼을 길이 가중 평균으로 재서 통째로 바로 세운다"""
    가로, 세로 = [0.0, 0.0], [0.0, 0.0]          # [기울기 × 길이 합, 길이 합]
    for s in strokes:
        P = [p for pc in s["pts"] for p in pc]
        if s.get("kind") in ("ellipse", "rect") or len(P) < 2:
            continue
        V = [P[i] for i in _꺾인자리(P, 펴는틈 * 크기)]
        for (x0, y0), (x1, y1) in zip(V, V[1:]):
            dx, dy = x1 - x0, y1 - y0
            L = math.hypot(dx, dy)
            if L < 2.0 * 크기:
                continue
            for 합, a, b in ((가로, dy, dx), (세로, dx, dy)):
                if abs(a) < abs(b) * 바로폭:
                    합[0] += a / b * L
                    합[1] += L
    눕 = max(-0.25, min(0.25, 가로[0] / 가로[1])) if 가로[1] else 0.0
    기 = max(-0.25, min(0.25, 세로[0] / 세로[1])) if 세로[1] else 0.0
    pts = [p for s in strokes for pc in s["pts"] for p in pc]
    if not pts or not (눕 or 기):
        return strokes
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    return [s if s.get("kind") in ("ellipse", "rect") or s.get("color") == "고정" else
            dict(s, pts=[[(x - 기 * (y - cy), y - 눕 * (x - cx)) for x, y in pc] for pc in s["pts"]]) for s in strokes]


def 펴기(strokes, 크기=1.0):
    """「반듯하게」: 글자를 바로 세우고, 곧은 마디의 떨림을 없애고, 조금 남은 가로·세로 기움을 맞춘다"""
    return [_펴기(s, 크기) for s in _바로(strokes, 크기)]


def 폭들(수치):
    """꾸러미 수치 → (휨, 끝, 길이, 간격, 고리, 기울기 라디안) σ. 안 흔드는 꾸러미면 None"""
    k = 수치["획변형"]
    if k <= 0:
        return None
    return (수치["획휨"] * k, 수치["획끝"] * k, 수치["획길이"] * k, 수치["획간격"] * k, 수치["획고리"] * k,
            math.radians(수치["획기울기"]) * k)


def 달기(strokes, 부품=False):
    """획마다 짜임을 적어 둘 `_모` 칸을 단 새 목록(점 목록은 같이 씀). 부품 = 자모(놓이는 자리가 글자마다 달라 닿은 끝은 안 적음)"""
    return [dict(s, _모={"부품": True} if 부품 else {}) for s in strokes]


# ── 획 짜임 ───────────────────────────────────────────────────
def _꺾인자리(P, 틈=꺾임):
    """꺾은선에서 남길 점 차례(Douglas-Peucker). 곧은 획이면 [0, 끝]"""
    n = len(P)
    남김 = {0, n - 1}
    더미 = [(0, n - 1)]
    while 더미:
        a, b = 더미.pop()
        if b - a < 2:
            continue
        (x0, y0), (x1, y1) = P[a], P[b]
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        먼, 자리 = 틈 * 틈, None
        for i in range(a + 1, b):
            px, py = P[i][0] - x0, P[i][1] - y0
            t = min(1.0, max(0.0, (px * dx + py * dy) / L2)) if L2 else 0.0
            d = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if d > 먼:
                먼, 자리 = d, i
        if 자리 is not None:
            남김.add(자리)
            더미 += [(a, 자리), (자리, b)]
    return sorted(남김)


def _짜임(s, 모):
    """획 하나의 짜임을 모 에 적는다: 꼴(타원·네모·곡선·선·점) · 선이면 꺾인 자리와 점마다 (마디, 몫)"""
    P = [p for pc in s["pts"] for p in pc]
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    폭 = max(max(xs) - min(xs), max(ys) - min(ys)) if P else 0.0
    k, 한조각 = s.get("kind"), len(s["pts"]) == 1
    if 폭 < 1.0:
        모["꼴"] = "점"
        return
    if k == "ellipse" and 한조각 and len(P) == 41:
        모["꼴"] = "타원"
        return
    if k == "rect" and 한조각 and len(P) == 5:
        모["꼴"] = "네모"
        return
    if k == "quad" and 한조각 and len(P) == 13:
        모.update(꼴="곡선", 닫힘=False)
        return
    꺾 = _꺾인자리(P)
    길 = [0.0]
    for a, b in zip(P, P[1:]):
        길.append(길[-1] + math.dist(a, b))
    마디 = []                                  # 점마다 (앞 꺾인 자리 차례, 뒤 몫)
    for j in range(len(꺾) - 1):
        a, b = 꺾[j], 꺾[j + 1]
        L = 길[b] - 길[a]
        마디 += [(j, (길[i] - 길[a]) / L if L else 0.0) for i in range(a, b)]
    마디.append((len(꺾) - 2, 1.0))
    모.update(꼴="선", 꺾=꺾, 마디=마디, 몫=[길[i] / 길[-1] for i in 꺾],
             닫힘=len(꺾) > 2 and math.dist(P[0], P[-1]) < 고리틈 and 길[-1] > 6.0)


def _뼈(s, 모):
    """닿음 재기용 성긴 점"""
    P = [p for pc in s["pts"] for p in pc]
    if 모["꼴"] == "선":
        return [P[i] for i in 모["꺾"]]
    if 모["꼴"] == "타원":
        return P[::4]
    return P[::3] if 모["꼴"] == "곡선" else P


def _점선(p, q, r):
    dx, dy = r[0] - q[0], r[1] - q[1]
    L = dx * dx + dy * dy
    t = min(1.0, max(0.0, ((p[0] - q[0]) * dx + (p[1] - q[1]) * dy) / L)) if L else 0.0
    return math.hypot(p[0] - q[0] - t * dx, p[1] - q[1] - t * dy)


def _끝틈들(뼈들, 모들):
    """획마다 (처음 끝, 나중 끝)에서 가장 가까운 다른 획까지 거리. 열린 선·곡선만, 나머지는 None"""
    out = []
    for i, (B, 모) in enumerate(zip(뼈들, 모들)):
        if 모["꼴"] not in ("선", "곡선") or 모["닫힘"]:
            out.append(None)
            continue
        out.append(tuple(min((_점선(p, a, b) for j, C in enumerate(뼈들) if j != i for a, b in zip(C, C[1:] or C)), default=99.0)
                         for p in (B[0], B[-1])))
    return out


# ── 변형 ─────────────────────────────────────────────────────
def 변형(strokes, rng, 폭, 크기=1.0, 적음=None):
    """획 목록 → 같은 글자를 한 번 더 쓴 획 목록. 폭 = `폭들(수치)`(None 이면 그대로). 적음 = 닿은 끝을 적어 둘 dict"""
    if not 폭 or not strokes:
        return strokes
    휨, 끝, 길이, 간격, 고리, 기울기 = 폭
    가우스 = rng.gauss

    def g(s):
        v = 가우스(0.0, s)
        return v if -자름 * s <= v <= 자름 * s else 가우스(0.0, s * 0.5)

    모들 = []
    적음열쇠 = []
    for s in strokes:
        모 = s.get("_모")
        if 모 is None or 모.get("부품"):
            적음열쇠 = None
        if 모 is None:
            모 = {}
        if "꼴" not in 모:
            _짜임(s, 모)
        모들.append(모)
        if 적음열쇠 is not None:
            적음열쇠.append(id(모))
    열쇠 = tuple(적음열쇠) if 적음열쇠 is not None and 적음 is not None else None
    묶 = 적음.get(열쇠) if 열쇠 is not None else None
    if 묶 is None:
        묶 = [None if t is None else (t[0] / 크기, t[1] / 크기) for t in _끝틈들([_뼈(s, m) for s, m in zip(strokes, 모들)], 모들)]
        if 열쇠 is not None:
            적음[열쇠] = 묶

    xs = [p[0] for s in strokes for pc in s["pts"] for p in (pc[0], pc[len(pc) // 2], pc[-1])]
    ys = [p[1] for s in strokes for pc in s["pts"] for p in (pc[0], pc[len(pc) // 2], pc[-1])]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    # 글자 전체의 느린 일그러짐: 맞닿은 획은 같이 움직여 이음이 안 벌어진다(반폭은 글자 높이의 반을 바닥으로)
    r = 너울 / max((max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2, 4.0 * 크기)
    A = 끝 * 크기
    a1, a2, b1, b2 = g(A), g(A), g(A), g(A)
    p1, p2, q1, q2 = (rng.random() * 6.2832 for _ in range(4))
    sin, cos = math.sin, math.cos
    z1, z2, w1, w2 = sin(p1), sin(p2), sin(q1), sin(q2)      # 글자 가운데는 제자리(자리 흔들기가 아님)

    def 밭(x, y):
        u, v = (x - cx) * r, (y - cy) * r
        return (a1 * (sin(u + p1) - z1) + a2 * (sin(v + p2) - z2), b1 * (sin(u + q1) - w1) + b2 * (sin(v + q2) - w2))

    out = []
    for s, 모, 틈 in zip(strokes, 모들, 묶):
        새 = dict(s)
        새.pop("_모", None)
        out.append(새)
        if s.get("color") == "고정":
            continue
        꼴 = 모["꼴"]
        pts = s["pts"]
        닿 = 틈 is not None and min(틈) < 가까운틈
        몫 = 닿음몫 if 닿 else 1.0
        sx, sy = g(간격 * 크기) * 몫, g(간격 * 크기) * 몫
        if 꼴 == "점":                                      # 점(i · ∴): 자리와 크기만
            x0, y0 = pts[0][0]
            dx, dy = 밭(x0, y0)
            k = 1 + g(고리)
            새["pts"] = [[(x0 + dx + sx + (x - x0) * k, y0 + dy + sy + (y - y0) * k) for x, y in pc] for pc in pts]
            continue
        if 꼴 in ("타원", "네모") or (꼴 == "선" and 모["닫힘"]):
            kx, ky = 1 + g(고리), 1 + g(고리)
            if 꼴 == "타원":
                P = pts[0]
                ex, ey = sum(p[0] for p in P[:40]) / 40, sum(p[1] for p in P[:40]) / 40
                dx, dy = 밭(ex, ey)
                (ax, ay), (bx, by) = P[0], P[10]             # 두 반지름(서로 직각)을 늘이고 같이 돌린다 → 그대로 타원
                ax, ay, bx, by = (ax - ex) * kx, (ay - ey) * kx, (bx - ex) * ky, (by - ey) * ky
                th = g(기울기 * 2)
                c, d = cos(th), sin(th)
                ax, ay, bx, by = ax * c - ay * d, ax * d + ay * c, bx * c - by * d, bx * d + by * c
                ex, ey = ex + dx + sx * 0.5, ey + dy + sy * 0.5
                새["pts"] = [[(ex + ax * C + bx * S, ey + ay * C + by * S) for C, S in _원]]
                continue
            if 꼴 == "네모":
                P = pts[0]
                ex, ey = (P[0][0] + P[2][0]) / 2, (P[0][1] + P[2][1]) / 2
                dx, dy = 밭(ex, ey)
                새["pts"] = [[(ex + dx + sx * 0.5 + (x - ex) * kx, ey + dy + sy * 0.5 + (y - ey) * ky) for x, y in P]]
                continue
            P = [p for pc in pts for p in pc]
            꺾 = 모["꺾"]
            V = [P[i] for i in 꺾]
            ex, ey = sum(p[0] for p in V) / len(V), sum(p[1] for p in V) / len(V)
            D = []
            for x, y in V:
                dx, dy = 밭(x, y)
                D.append((dx + sx * 0.5 + (x - ex) * (kx - 1), dy + sy * 0.5 + (y - ey) * (ky - 1)))
            D[-1] = (D[0][0], D[0][1])                        # 처음·끝이 같이: 닫힌 채
        else:                                               # 열린 획
            if 꼴 == "곡선":
                V, T = [pts[0][0], pts[0][6], pts[0][12]], (0.0, 0.5, 1.0)
                P = None
            else:
                P = [p for pc in pts for p in pc]
                V, T = [P[i] for i in 모["꺾"]], 모["몫"]
            (x0, y0), (x1, y1) = V[0], V[-1]
            L = math.dist(V[0], V[-1])
            한계 = 최대옮김 * 크기
            lx, ly = ((x1 - x0) / L, (y1 - y0) / L) if L > 0.5 else (0.0, 0.0)
            돌 = min(기울기 * L / 2, 한계)                       # 두 끝이 현에 직각으로 반대쪽에
            e = g(돌) if L > 0.5 else 0.0
            끝옮 = []
            for i, (방향, t) in enumerate(((-1.0, 틈[0]), (1.0, 틈[1]))):
                n = g(min(길이 * L / 1.4142, 한계))                # 두 끝 몫을 더하면 길이 σ
                if t < 닿는틈:
                    n, f = n * 닿음몫, 닿음몫
                else:
                    n, f = min(n, max(0.0, (t - 떼는틈) * 크기 * 0.5)), 닿음몫 if t < 가까운틈 else 1.0
                끝옮.append((lx * n * 방향 - ly * e * 방향 * f, ly * n * 방향 + lx * e * 방향 * f))
            # 휨: 원래 굽은 획의 가운데를 현에 직각으로 민다(두 점짜리 곧은 획·거의 곧은 곡선은 그대로)
            m = g(min(휨 * L, 한계)) if len(V) > 2 else 0.0
            if 꼴 == "곡선" and L > 0.5:
                if abs((V[1][0] - x0) * ly - (V[1][1] - y0) * lx) < max(0.03 * L, 꺾임):
                    m = None
            D = []
            (c0, d0), (c1, d1) = 끝옮
            for (x, y), t in zip(V, T):
                dx, dy = 밭(x, y)
                h = m * sin(math.pi * t) if m else 0.0
                D.append((dx + sx + c0 * (1 - t) + c1 * t - ly * h, dy + sy + d0 * (1 - t) + d1 * t + lx * h))
            if len(D) == 2:
                (c0, d0), (c1, d1) = D
                mx, my, k = (c0 + c1) / 2, (d0 + d1) / 2, 곧은기욺
                D = [(mx + (c0 - mx) * k, my + (d0 - my) * k), (mx + (c1 - mx) * k, my + (d1 - my) * k)]
            if 꼴 == "곡선":
                if m is None:                                   # 거의 곧은 곡선: 가운데는 두 끝 옮김의 평균만
                    D[1] = ((D[0][0] + D[2][0]) / 2, (D[0][1] + D[2][1]) / 2)
                (ax, ay), (mx, my), (bx, by) = ((x + dx, y + dy) for (x, y), (dx, dy) in zip(V, D))
                qx, qy = 2 * mx - (ax + bx) / 2, 2 * my - (ay + by) / 2
                새["pts"] = [[(i * ax + j * qx + k * bx, i * ay + j * qy + k * by) for i, j, k in _곡]]
                continue
        # 선: 꺾인 자리의 옮김을 그 사이 점에 고르게 나눈다
        W = []
        for (x, y), (j, t) in zip(P, 모["마디"]):
            (c0, d0), (c1, d1) = D[j], D[j + 1]
            W.append((x + c0 + (c1 - c0) * t, y + d0 + (d1 - d0) * t))
        if len(pts) == 1:
            새["pts"] = [W]
        else:
            새["pts"], i = [], 0
            for pc in pts:
                새["pts"].append(W[i:i + len(pc)])
                i += len(pc)
    return out


_원 = [(math.cos(2 * math.pi * i / 40), math.sin(2 * math.pi * i / 40)) for i in range(41)]
_곡 = [((1 - t) ** 2, 2 * (1 - t) * t, t * t) for t in (i / 12 for i in range(13))]
