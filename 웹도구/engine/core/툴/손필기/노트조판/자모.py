# -*- coding: utf-8 -*-
r"""한글 음절 표본을 초성·중성·종성 획으로 나누고(자모 부품표), 표본에 없는 음절을 자모로 조립한다."""
from __future__ import annotations

import collections
import functools
import math
import random
import statistics

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ",
        "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
VCLASS = {i: ("V" if v in "ㅏㅐㅑㅒㅓㅔㅕㅖㅣ" else "H" if v in "ㅗㅛㅜㅠㅡ" else "M") for i, v in enumerate(JUNG)}
# 받침 → 자음(겹받침은 둘)
JONG_CONS = {"ㄳ": "ㄱㅅ", "ㄵ": "ㄴㅈ", "ㄶ": "ㄴㅎ", "ㄺ": "ㄹㄱ", "ㄻ": "ㄹㅁ", "ㄼ": "ㄹㅂ", "ㄽ": "ㄹㅅ", "ㄾ": "ㄹㅌ",
             "ㄿ": "ㄹㅍ", "ㅀ": "ㄹㅎ", "ㅄ": "ㅂㅅ"}

# 홀로 쓸 때 꼴이 가장 바른 자리(글씨체 셋을 그려 보고 고름). 나머지 자음은 「홀자음」의 차례를 따른다
홀자리 = {"ㄴ": (("cho", "V"),), "ㄷ": (("cho", "VJ"),), "ㅂ": (("jong", "HJ"),), "ㅅ": (("cho", "V"),), "ㅇ": (("cho", "VJ"),),
        "ㅈ": (("jong", "VJ"), ("cho", "V")), "ㅊ": (("jong", "VJ"), ("cho", "V")), "ㅎ": (("jong", "VJ"), ("cho", "V"))}
겹자음 = dict(zip("ㄲㄸㅃㅆㅉ", "ㄱㄷㅂㅅㅈ"))

# 조립 글자의 꼴
ㅡ위틈 = (3.2, 3.4)   # 받침 없는 ㅡ 글자: 초성 아래끝 ↔ ㅡ. 낮은 초성(ㅁ·ㅍ)은 좁게, 높은 초성(ㅅ)은 넓게. 좁으면 「쓰·므」가 납작해 보인다
초성최대배 = 1.15    # 받침 없는 ㅡ 글자: 초성은 그 자음 제 크기의 이 배까지만(「므」의 ㅁ 이 두 배로 크던 것)
ㅡ위키최소 = 4.6     # 받침 없는 ㅡ 글자: 표본 ㄴ 은 「노·누」에서 눌린 것뿐이라 제 크기가 2.7 이다. 초성은 이만큼은 되게
ㅡ여유 = 1.1         # 받침 없는 ㅡ 글자: ㅡ 가 초성보다 양쪽으로 이만큼은 길게(넓은 ㅆ·ㅃ)
ㅡ폭최소 = 8.0       # 받침 없는 ㅡ 글자: 좁은 초성(ㅁ·ㅌ) 위에서도 ㅡ 는 이만큼
받침키최소 = {"ㅂ": 5.4, "ㅍ": 5.0, "ㄹ": 5.6}     # 이보다 눌리면 속 틈이 메워져 「급」이 「금」으로 보인다
기둥틈최소 = 3.2     # ㅔ·ㅐ 두 기둥. 붙으면 「테」가 「터」로 보인다
겹틈최소 = 2.6       # 겹자음(ㄲㄸㅃㅆㅉ) 두 짝
이은겹폭 = 2.3       # 이어 쓴 ㄸ·ㅃ 의 폭(겹틈의 몇 배): 세로획 셋이 나란히 들어갈 만큼
겹짝폭 = 0.62        # 겹자음 한 짝의 폭(홑자음의 몇 배)
섞임ㅎ고리 = (4.4, 3.9)     # 받침 없는 섞인 모음 위 ㅎ 의 ㅇ (폭, 키) 최소(「희」: 조판이 줄이면 속이 메워짐)
섞임받침ㅎ고리 = (4.0, 3.5)  # 받침이 있는 「환」: 기둥에 안 붙을 만큼만
# 켜가 많은 글자(「뿔·를」)의 높이 나누기: 자음이 차지하는 켜 사이 수. 켜 사이를 고르게 해 한 켜가 펜에 메워지지 않게 한다
켜몫 = {"ㄹ": 2.0, "ㅌ": 2.0, "ㅎ": 2.4, "ㅊ": 2.2, "ㅈ": 1.6, "ㅉ": 1.6, "ㅂ": 1.5, "ㅃ": 1.5, "ㅁ": 1.3, "ㅇ": 1.4, "ㅅ": 1.3, "ㅆ": 1.3,
      "ㅋ": 1.4, "ㅍ": 1.3, "ㄷ": 1.2, "ㄸ": 1.2}
켜몫기본 = 1.2       # ㄱ·ㄴ·ㄲ
꼭지몫 = 1.4         # 가로대와 자음 사이 켜(꼭지가 있는 쪽). 없는 쪽은 1
고를켜 = 5.0         # 가로 모음 + 받침 조립 글자의 켜 합이 이보다 많으면 고르게
조판키 = 13.2        # 조판이 글자 키를 이쯤(꼴별 목표 키)으로 줄인다: 키 큰 조립 글자는 틈을 그만큼 더 벌려 둔다


def 음절나누기(ch):
    k = ord(ch) - 0xAC00
    return k // 588, (k % 588) // 28, k % 28


def sbb(st):
    xs = [x for pc in st["pts"] for x, y in pc]
    ys = [y for pc in st["pts"] for x, y in pc]
    return min(xs), min(ys), max(xs), max(ys)


def ubb(sts):
    b = [sbb(s) for s in sts]
    return min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b)


def _옮김(st, fx):
    return dict(st, pts=[[(fx(x), y) for x, y in pc] for pc in st["pts"]])


def 기둥둘(sts):
    """모음 획 묶음에서 나란한 두 기둥(ㅐㅒㅔㅖㅙㅞ)의 가운데 x (왼쪽, 오른쪽). 둘이 아니면 None"""
    x0, y0, x1, y1 = ubb(sts)
    상 = [sbb(s) for s in sts]
    xs = sorted((b[0] + b[2]) / 2 for b in 상 if b[3] - b[1] >= 0.5 * (y1 - y0) and b[2] - b[0] <= 0.35 * (b[3] - b[1]))
    return (xs[-2], xs[-1]) if len(xs) >= 2 else None


def 기둥벌리기(sts, 틈):
    """두 기둥 사이를 `틈` 까지 벌린다: 왼쪽 기둥은 그대로, 사이의 곁줄기(ㅐ)는 같이 늘어난다"""
    짝 = 기둥둘(sts)
    if not 짝 or 짝[1] - 짝[0] >= 틈:
        return sts
    a, b = 짝
    틈 += 0.02                                          # 기운 기둥은 벌린 뒤 가운데가 조금 달라진다
    k = 틈 / max(b - a, 0.1)
    return [_옮김(s, lambda x: x if x <= a else a + (x - a) * k if x < b else x - b + a + 틈) for s in sts]


def 겹짝(sts):
    """겹자음 획을 왼짝·오른짝으로. 획이 반으로 안 나뉘면(이어 쓴 것) None"""
    if len(sts) < 2 or len(sts) % 2:
        return None
    L = sorted(sts, key=lambda s: (sbb(s)[0] + sbb(s)[2]))
    return L[:len(L) // 2], L[len(L) // 2:]


def 짝틈(왼, 오):
    """두 획 묶음이 가장 가까운 거리(점은 성기게 추려 빨리 잰다)"""
    a, b = [[pc[:-1][::4] + [pc[-1]] for s in L for pc in s["pts"]] for L in (왼, 오)]
    return min(min(맞대기(p, pc) for x, y in ((a, b), (b, a)) for q in x for p in q for pc in y), 99.0)


def 겹벌리기(sts, 틈, 붙임):
    """겹자음 두 짝이 `틈` 만큼 떨어지게 벌린다. 붙임 = "가운데"(양쪽으로) | "오른쪽"(기둥 옆이라 왼짝만 밀기)"""
    짝 = 겹짝(sts)
    if not 짝:
        x0, _, x1, _ = ubb(sts)
        k, 축 = max(1.0, 이은겹폭 * 틈 / max(x1 - x0, 0.3)), x1 if 붙임 == "오른쪽" else (x0 + x1) / 2
        return [_옮김(s, lambda x: 축 + (x - 축) * k) for s in sts]
    왼, 오 = 짝
    밈 = 0.0
    for _ in range(20):                                # 민 만큼보다 더 멀어질 수는 없으니 모자란 만큼씩 밀면 넘치지 않는다
        모자람 = 틈 - 짝틈([_shift(s, -밈, 0) for s in 왼], 오)
        if 모자람 <= 0:
            break
        밈 += 모자람 + 0.02
    if not 밈:
        return sts
    왼밈 = 밈 if 붙임 == "오른쪽" else 밈 / 2
    return [_shift(s, -왼밈, 0) for s in 왼] + [_shift(s, 밈 - 왼밈, 0) for s in 오]


def ㅎ고리키우기(sts, 폭, 키):
    """ㅎ 의 ㅇ 을 (폭, 키) 까지 키운다. 아래끝·가운데는 그대로, 위 획 둘은 자란 만큼 올라간다"""
    i = max(range(len(sts)), key=lambda n: sbb(sts[n])[3])
    x0, y0, x1, y1 = sbb(sts[i])
    if len(sts) < 3 or y1 - y0 < 1.2 or x1 - x0 < 1.2:
        return sts
    cx, kx, ky = (x0 + x1) / 2, max(1.0, 폭 / (x1 - x0)), max(1.0, 키 / (y1 - y0))
    고리 = dict(sts[i], pts=[[(cx + (x - cx) * kx, y1 + (y - y1) * ky) for x, y in pc] for pc in sts[i]["pts"]])
    return [고리 if n == i else _shift(s, 0, (y1 - y0) * (1 - ky)) for n, s in enumerate(sts)]


@functools.lru_cache(maxsize=None)
def 글자켜(ch, 전부=False):
    """글자의 가로 켜 사이 수(키를 얼마나 더 줘야 안 뭉치나). 세로 모음은 초성 + 받침, 가로 모음은 가로대·꼭지까지.
    켜 많은 자음(ㄹㅌㅎㅊ·ㅃ)이 하나도 없으면 0: 「문·종·용」은 지금 키로도 안 뭉친다(전부 = 그래도 셈)"""
    c, j, k = 음절나누기(ch)
    if not 전부 and not any(켜몫.get(x, 0) >= 2 or x == "ㅃ" for x in CHO[c] + JONG_CONS.get(JONG[k], JONG[k])):
        return 0.0
    v = JUNG[j]
    종 = max((켜몫.get(x, 켜몫기본) for x in JONG_CONS.get(JONG[k], JONG[k])), default=0.0)
    가운데 = 1.0 + (1.0 if k else 0.0) + (꼭지몫 - 1 if v not in "ㅡㅢ" else 0.0) if VCLASS[j] != "V" else 1.0 if k else 0.0
    return 켜몫.get(CHO[c], 켜몫기본) + 가운데 + 종


def 켜고르게(v, 초, 종, 모음, 초성, 받침):
    """가로 모음 + 받침 글자의 켜 사이를 고르게(전체 키는 그대로, 받침이 `받침키최소` 보다 눌리면 그만큼 크게). 켜가 적으면 그대로"""
    가, 나 = 켜몫.get(초, 켜몫기본), max(켜몫.get(x, 켜몫기본) for x in JONG_CONS.get(종, 종))
    위, 아래 = (꼭지몫, 1.0) if v in "ㅗㅛ" else (1.0, 꼭지몫) if v in "ㅜㅠ" else (1.0, 1.0)
    if 가 + 위 + 아래 + 나 < 고를켜:
        return 모음, 초성, 받침
    모 = ubb(모음 + 초성 + 받침)
    합 = 가 + 위 + 아래 + 나
    켜 = max((모[3] - 모[1]) / 합, 받침키최소.get(종, 0) / 나)
    끝 = 모[1] + 켜 * 합

    def 맞춤(sts, y0, y1):
        b = ubb(sts)
        k = (y1 - y0) / max(b[3] - b[1], 0.3)
        return [dict(s, pts=[[(x, y0 + (y - b[1]) * k) for x, y in pc] for pc in s["pts"]]) for s in sts]
    대 = max(모음, key=lambda s: sbb(s)[2] - sbb(s)[0])
    옛, 새 = (sbb(대)[1] + sbb(대)[3]) / 2, 모[1] + 켜 * (가 + 위)
    길 = max(옛 - ubb(모음)[1] if 위 > 1 else ubb(모음)[3] - 옛, 0.3)
    k = min(1.0, 0.6 * 꼭지몫 * 켜 / 길)                  # 꼭지가 건너 자음에 파묻히지 않게
    모음 = [dict(s, pts=[[(x, 새 + (y - 옛) * k) for x, y in pc] for pc in s["pts"]]) for s in 모음]
    return 모음, 맞춤(초성, 모[1], 모[1] + 켜 * 가), 맞춤(받침, 끝 - 켜 * 나, 끝)


def ㅡ가르기(획들):
    """받침 없는 ㅡ 글자의 획 번호 (ㅡ, [초성…]). 가장 길고 납작한 획이 ㅡ"""
    if len(획들) < 2:
        return None
    상 = [sbb(s) for s in 획들]
    i = max(range(len(상)), key=lambda n: 상[n][2] - 상[n][0] - 2 * (상[n][3] - 상[n][1]))
    return i, [n for n in range(len(상)) if n != i]


def ㅡ치우침(획들):
    """받침 없는 ㅡ 글자: 초성 가로 가운데 − ㅡ 가로 가운데"""
    가 = ㅡ가르기(획들)
    if not 가:
        return 0.0
    a, b = sbb(획들[가[0]]), ubb([획들[n] for n in 가[1]])
    return (b[0] + b[2] - a[0] - a[2]) / 2


def ㅡ맞춤(획들, 치우침):
    """초성을 옮겨 ㅡ 와의 가로 어긋남을 `치우침` 으로"""
    가 = ㅡ가르기(획들)
    d = 치우침 - ㅡ치우침(획들)
    return [_shift(s, d, 0) if 가 and n in 가[1] else s for n, s in enumerate(획들)]


def 눈가운데(sts):
    """글자가 가운데로 보이는 x: 상자 가운데에서 잉크가 몰린 쪽으로 반만(0.2pt 안). ㅅ·ㄱ·ㅋ 처럼 기운 글자용"""
    x0, _, x1, _ = ubb(sts)
    합 = 길 = 0.0
    for s in sts:
        for pc in s["pts"]:
            for p, q in zip(pc, pc[1:]):
                L = math.dist(p, q)
                합, 길 = 합 + L * (p[0] + q[0]) / 2, 길 + L
    c = (x0 + x1) / 2
    return c + max(-0.2, min(0.2, 0.5 * (합 / 길 - c))) if 길 else c


꼭지최소 = 2.6       # ㅎ·ㅊ 꼭지 끝 ↔ 아래 획(pt, 획 가운데 선끼리). 펜이 2.08 이라 이보다 짧으면 묻혀서 꼭지 빠진 글자로 보인다

ㅎ틈최소 = 2.45      # ㅎ 가로획 ↔ ㅇ. 이보다 좁으면 둘이 붙어 한 덩어리로 보인다


def 맞대기(p, pc):
    """점 p 에서 꺾은선 pc 까지 거리"""
    d = min(math.dist(p, q) for q in pc)
    for a, b in zip(pc, pc[1:]):
        L = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        if L:
            t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L))
            d = min(d, math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))))
    return d


def 꼭지들(ch, strokes, h):
    """글자 ch 의 ㅎ·ㅊ 마다 (꼭지 획 번호, 아래 획 번호, 솟은 길이). 꼭지가 아예 없으면 (None, None, 0)"""
    c, _, k = 음절나누기(ch)
    상 = [sbb(t) for t in strokes]
    out = []
    for 있나, 위 in ((CHO[c] in "ㅎㅊ", True), (bool(k) and JONG[k] in "ㅎㅊㄶㅀ", False)):
        if not 있나:
            continue
        짝 = []
        for i, a in enumerate(상):
            if max(a[2] - a[0], a[3] - a[1]) > 3.6 or a[2] - a[0] > 1.6 or (not 위 and a[1] < 0.45 * h):
                continue
            x = (a[0] + a[2]) / 2
            밑 = [j for j, b in enumerate(상) if j != i and b[2] - b[0] >= 1.8 and b[0] - 0.8 <= x <= b[2] + 0.8
                 and a[1] < b[1] and b[1] - a[1] < 4.8]
            if 밑:
                짝.append((a[1], i, min(밑, key=lambda j: 상[j][1])))
        if not 짝:
            out.append((None, None, 0.0))
            continue
        _, i, j = min(짝)
        끝 = min((q for pc in strokes[i]["pts"] for q in pc), key=lambda q: q[1])
        out.append((i, j, min(맞대기(끝, pc) for pc in strokes[j]["pts"])))
    return out


def ㅎ틈(ch, strokes, i, j):
    """꼭지 i · 가로획 j 아래 ㅇ 까지 틈. ㅎ 이 아니면 None"""
    c, _, k = 음절나누기(ch)
    if CHO[c] != "ㅎ" and not (k and JONG[k] in "ㅎㄶㅀ"):
        return None
    a = sbb(strokes[j])
    if a[3] - a[1] > 0.8:
        return None
    밑 = [b[1] - a[3] for n, b in enumerate(map(sbb, strokes)) if n not in (i, j) and b[1] > a[1] and b[3] - b[1] >= 1.2
         and b[2] - b[0] >= 1.5 and b[0] - 0.8 <= (a[0] + a[2]) / 2 <= b[2] + 0.8]
    return min(밑) if 밑 else None


def 꼭지늘이기(꼭지, 몸획, 길이):
    """꼭지 획을 몸 획에서 `길이` 만큼 솟게 위로 늘임(아래끝은 그대로)"""
    점 = [q for pc in 꼭지["pts"] for q in pc]
    위, 밑 = min(점, key=lambda q: q[1]), max(점, key=lambda q: q[1])
    몸 = [q for pc in 몸획["pts"] for q in pc]
    몸위 = min(몸, key=lambda q: abs(q[0] - 위[0]))[1] if len(몸) > 4 else min(q[1] for q in 몸)
    아래 = (밑[0], max(min(밑[1], 몸위 - 0.5), 위[1]))
    끝 = [위[0] - 0.1, 아래[1] - 0.6]
    while min(맞대기(끝, pc) for pc in 몸획["pts"]) < 길이:
        끝[1] -= 0.05
    if 밑[1] - 위[1] >= 0.5:                              # 꼴이 있는 꼭지는 그 꼴대로 늘임
        k = (밑[1] - 끝[1]) / (밑[1] - 위[1])
        return dict(꼭지, pts=[[(x, 밑[1] - (밑[1] - y) * k) for x, y in pc] for pc in 꼭지["pts"]])
    # 점으로 찍힌 꼭지는 짧은 세로획으로
    if "_모" in 꼭지:                    # 점 수가 바뀌므로 짜임을 새로 잰다: 같이 쓰던 부품의 짜임에 적으면 그 부품이 깨짐
        꼭지 = dict(꼭지, _모={"부품": True})
    return dict(꼭지, pts=[[(끝[0] + (아래[0] - 끝[0]) * n / 8, 끝[1] + (아래[1] - 끝[1]) * n / 8) for n in range(9)]])


def rel(sts, ox, oy):
    return [dict(s, pts=[[(x - ox, y - oy) for x, y in pc] for pc in s["pts"]]) for s in sts]


class 한글:
    """음절 → 획. 표본이 있으면 그 표본(여러 벌 중 하나), 없으면 자모 조립."""

    def __init__(self, 음절목록, 부품, rng=None):
        self.rng = rng or random.Random()
        self.parts = [dict(p) for p in 부품]
        self.by_ch = collections.defaultdict(list)
        for s in 음절목록:
            self.by_ch[s["ch"]].append(s)
        굵기 = [s["w"] for p in self.parts for s in p["strokes"]]
        self.펜 = statistics.median_low(굵기) if 굵기 else None
        # 자리 상자: 맥락(모음 갈래+받침 유무)·역할별 중앙값
        boxes = collections.defaultdict(list)
        for p in self.parts:
            boxes[(p["ctx"], p["role"], p["jung"])].append(p["box"])
            boxes[(p["ctx"], p["role"], None)].append(p["box"])

        def med(L): return tuple(statistics.median(v[i] for v in L) for i in range(len(L[0])))
        self.box = {k: med(v) for k, v in boxes.items()}
        # 자음 모양 모음: 초성 부품과 홑받침 부품을 자음 글자로
        self.cons = collections.defaultdict(list)
        for p in self.parts:
            if p["role"] == "cho":
                self.cons[CHO[p["idx"]]].append(p)
            elif p["role"] == "jong" and JONG[p["idx"]] not in JONG_CONS:
                self.cons[JONG[p["idx"]]].append(p)
        # 자음마다 제 크기(모음 갈래·받침 유무별 중앙값): 자리 상자가 작은 자음(의 의 ㅇ)에서 나왔어도 ㅎ·ㅊ·ㅂ 이 안 뭉개지게
        크기 = collections.defaultdict(list)
        for p in self.parts:
            if p["role"] == "jung":
                continue
            이름 = CHO[p["idx"]] if p["role"] == "cho" else JONG[p["idx"]]
            b = p["box"]
            for c in (p["ctx"], p["ctx"][0], None):
                크기[(p["role"], 이름, c)].append((b[2] - b[0], b[3] - b[1]))
        self.크기 = {k: med(v) for k, v in 크기.items()}
        # 표본에 없는 모음: 있는 모음 부품의 곧은 획을 더하거나 빼서 만듦
        have = {p["idx"] for p in self.parts if p["role"] == "jung"}
        for v, (src, how) in {"ㅒ": ("ㅐ", "tick2"), "ㅖ": ("ㅔ", "tick2"), "ㅛ": ("ㅗ", "tick2x"), "ㅠ": ("ㅜ", "tick2x"),
                              "ㅙ": ("ㅘ", "stem2"), "ㅞ": ("ㅝ", "stem2"), "ㅟ": ("ㅝ", "notick"), "ㅑ": ("ㅏ", "tick2"),
                              "ㅕ": ("ㅓ", "tick2"), "ㅚ": ("ㅘ", "notick"), "ㅢ": ("ㅚ", "nobartick")}.items():
            vi = JUNG.index(v)
            if vi in have:
                continue
            # 만든 모음의 자리 상자는 바탕 모음 것(없으면 갈래 전체 중앙값으로 떨어져 「교」의 ㄱ·ㅛ 가 벌어졌다)
            si = JUNG.index(src)
            for (c, r, j), b in list(self.box.items()):
                if j == si and (c, r, vi) not in self.box:
                    self.box[(c, r, vi)] = b
            for p in [p for p in self.parts if p["role"] == "jung" and JUNG[p["idx"]] == src]:
                q = derive_vowel(p, how)
                if q:
                    q.update(idx=vi, synth=True)
                    self.parts.append(q)
        # 겹자음: 홑자음 둘을 좌우로
        for dbl, one in zip("ㄲㄸㅃㅆㅉ", "ㄱㄷㅂㅅㅈ"):
            if not self.cons.get(dbl) and self.cons.get(one):
                for p in self.cons[one][:6]:
                    self.cons[dbl].append(double_cons(p))

    def pick(self, L, pref):
        best = [p for p in L if pref(p)]
        return self.rng.choice(best or L) if L else None

    def 홀자음(self, ch):
        """홀로 쓸 자음 부품 하나(없으면 None). 글자 속 자리마다 꼴이 달라(「가」의 ㄱ 은 비스듬, 「구」의 초성에는 ㅜ 줄기가
        섞이기도 함) 홀로 섰을 때 꼴에 가까운 자리부터 찾고, 그 자리에서 폭·키 비가 가운데인 몇 벌 가운데 고른다."""
        L = self.cons.get(ch) or []
        for role, ctx in 홀자리.get(ch, ()) + (("jong", "VJ"), ("cho", "H"), ("cho", "V"), ("cho", "VJ"), ("jong", "HJ")):
            벌 = [p for p in L if p["role"] == role and p["ctx"] == ctx]
            if 벌:
                break
        else:
            벌 = L
        if not 벌:
            return None

        # 모음 꼭지가 섞여 든 벌(「너」의 ㄴ)은 획 수가 다르다: 가장 흔한 획 수인 것만
        흔한 = statistics.mode(sorted(len(p["strokes"]) for p in 벌))
        벌 = [p for p in 벌 if len(p["strokes"]) == 흔한]

        def 비(p):
            b = ubb(p["strokes"])
            return (b[2] - b[0]) / max(b[3] - b[1], 0.1)
        벌 = sorted(벌, key=비)
        i = max(0, len(벌) // 2 - 1)
        return self.rng.choice(벌[i:i + 3])

    def place(self, part, box):
        """부품 획을 상자에 맞춰 늘림(가로·세로 따로, 곧은 획은 곧은 채로)"""
        bx0, by0, bx1, by1 = part["box"]
        w, h = max(bx1 - bx0, 0.3), max(by1 - by0, 0.3)
        tx0, ty0, tx1, ty1 = box
        sx, sy = (tx1 - tx0) / w, (ty1 - ty0) / h
        if w < 1.0:
            sx = 1.0     # 세로 한 줄짜리는 가로로 늘리지 않음
        if h < 1.0:
            sy = 1.0
        return [dict(s, pts=[[(tx0 + x * sx, ty0 + y * sy) for x, y in pc] for pc in s["pts"]]) for s in part["strokes"]]

    def 제크기(self, role, 이름, ctx):
        """그 자음이 표본에서 갖는 (폭, 키) 중앙값. 그 구실로 쓴 표본이 없는 겹자음(초성 ㅆ)은 좁힌 홑자음 둘을 붙인 크기"""
        def 찾(이름):
            return next((self.크기[(role, 이름, c)] for c in (ctx, ctx[0], None) if (role, 이름, c) in self.크기), None)
        제 = 찾(이름)
        if 제 is None and 이름 in 겹자음:
            홑 = self.크기.get((role, 겹자음[이름], None))          # 벌어질 자리는 `겹벌리기` 가 더한다
            제 = 홑 and (2 * 겹짝폭 * 홑[0], 홑[1])
        return 제

    def 자음자리(self, role, 이름, ctx, box):
        """자리 상자를 그 자음의 제 크기에 맞춤. 모자라면 초성은 위·왼쪽으로, 종성은 아래로 키운다(모음은 안 건드림).
        넘치면 반만 줄인다(ㄴ 을 ㅎ 자리만큼 늘리면 길쭉해짐)."""
        제 = self.제크기(role, 이름, ctx)
        if 제 is None:
            return box
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        w2, h2 = max(제[0], (w + 제[0]) / 2), max(제[1], (h + 제[1]) / 2)
        if role == "jong":
            cx, h2 = (x0 + x1) / 2, max(h2, 받침키최소.get(이름, 0))
            return cx - w2 / 2, y0, cx + w2 / 2, y0 + h2
        if ctx[0] == "V":                       # 기둥 옆: 세로 가운데를 지킴
            cy = (y0 + y1) / 2
            return x1 - w2, cy - h2 / 2, x1, cy + h2 / 2
        cx = (x0 + x1) / 2 if ctx[0] == "H" else x1 - w2 / 2
        return cx - w2 / 2, y1 - h2, cx + w2 / 2, y1

    def _ㅡ위자리(self, 자리, 이름, vb):
        """받침 없는 ㅡ 위 초성(「므·스·드」): 제 크기에서 `초성최대배` 넘게 안 키우고 ㅡ 에 다가앉힌다"""
        x0, y0, x1, y1 = 자리
        제 = self.제크기("cho", 이름, "H") or (99.0, 99.0)
        cx, w, h = (x0 + x1) / 2, min(x1 - x0, 초성최대배 * 제[0]), max(ㅡ위키최소, min(y1 - y0, 초성최대배 * 제[1]))
        밑 = vb[1] - min(ㅡ위틈[1], max(ㅡ위틈[0], 0.64 * h))
        return cx - w / 2, 밑 - h, cx + w / 2, 밑

    def compose(self, ch):
        cho, jung, jong = 음절나누기(ch)
        ctx = VCLASS[jung] + ("J" if jong else "")
        jp = [p for p in self.parts if p["role"] == "jung" and p["idx"] == jung]
        if not jp:
            return None
        v = self.pick(jp, lambda p: p["ctx"] == ctx)
        vb = self.box.get((ctx, "jung", jung))
        if vb is None:
            vb = self.box.get((ctx, "jung", None))
            if vb is None:
                return None
            # 받침 든 표본이 없는 모음(ㅔ 의 「벡」)은 폭을 제 것으로: ㅓ·ㅣ 폭에 우겨 넣으면 기둥 둘이 붙어 「벅」이 된다
            vb = (vb[0], vb[1], max(vb[2], vb[0] + v["box"][2] - v["box"][0]), vb[3])
        모음 = self.place(v, vb)
        cp = self.cons.get(CHO[cho], [])
        if not cp:
            return None
        c = self.pick(cp, lambda p: p["role"] == "cho" and p["ctx"] == ctx)
        cb = self.box.get((ctx, "cho", jung)) or self.box.get((ctx, "cho", None))
        if cb is None:
            return None
        자리 = self.자음자리("cho", CHO[cho], ctx, cb)
        if ctx == "H" and JUNG[jung] == "ㅡ":
            자리 = self._ㅡ위자리(자리, CHO[cho], vb)
        초성, 받침 = self.place(c, 자리), []
        if ctx[0] == "M" and CHO[cho] == "ㅎ" and JUNG[jung] != "ㅟ":      # ㅟ 는 줄기가 길어 글자 키가 이미 크다
            초성 = ㅎ고리키우기(초성, *(섞임받침ㅎ고리 if jong else 섞임ㅎ고리))
        if jong:
            jb = self.box.get((ctx, "jong", jung)) or self.box.get((ctx, "jong", None))
            if jb is None:
                return None
            name = JONG[jong]
            if name in JONG_CONS:      # 겹받침: 종성 상자를 좌우로 나눔
                a, b = JONG_CONS[name]
                # 폭은 두 자음을 0.8 배로 나란히 놓을 만큼(「값」 표본의 비율), 높이는 큰 쪽에 맞춤
                (wa, ha), (wb, hb) = (self.크기.get(("jong", c, None)) or self.크기.get(("cho", c, None)) or (0, 0)
                                      for c in (a, b))
                cx, w = (jb[0] + jb[2]) / 2, max(jb[2] - jb[0], 0.8 * (wa + wb) + 2.4)
                jb = (cx - w / 2, jb[1], cx + w / 2, jb[1] + max(jb[3] - jb[1], ha, hb, 받침키최소.get(a, 0), 받침키최소.get(b, 0)))
                mid = (jb[0] + jb[2]) / 2
                for cons, bx in ((a, (jb[0], jb[1], mid - 1.2, jb[3])), (b, (mid + 1.2, jb[1], jb[2], jb[3]))):
                    L = self.cons.get(cons, [])
                    if not L:
                        return None
                    받침 += self.place(self.pick(L, lambda p: p["role"] == "jong"), bx)
            else:
                L = self.cons.get(name, [])
                if not L:
                    return None
                받침 = self.place(self.pick(L, lambda p: p["role"] == "jong"), self.자음자리("jong", name, ctx, jb))
        b = ubb(모음 + 초성 + 받침)
        배 = max(1.0, (b[3] - b[1]) / 조판키)            # 조판이 줄인 뒤에도 틈이 남게
        if JUNG[jung] in "ㅐㅒㅔㅖㅙㅞ":
            모음 = 기둥벌리기(모음, 기둥틈최소)
        if CHO[cho] in 겹자음:
            초성 = 겹벌리기(초성, 겹틈최소 * 배, "가운데" if ctx[0] == "H" else "오른쪽")
        if jong and JONG[jong] in 겹자음:
            받침 = 겹벌리기(받침, 겹틈최소 * 배, "가운데")
        if ctx == "H" and JUNG[jung] == "ㅡ":
            모음, 초성 = self._ㅡ가운데(모음, 초성)
        if ctx == "HJ":
            모음, 초성, 받침 = 켜고르게(JUNG[jung], CHO[cho], JONG[jong], 모음, 초성, 받침)
        return 모음 + 초성 + 받침

    @staticmethod
    def _ㅡ가운데(모음, 초성):
        """초성을 ㅡ 의 가로 가운데에 놓는다. ㅡ 가 초성보다 짧으면 양쪽으로 늘인다"""
        a, b, c = ubb(모음), ubb(초성), 눈가운데(초성)
        mid = (a[0] + a[2]) / 2
        k = max(1.0, max(ㅡ폭최소, b[2] - b[0] + 2 * ㅡ여유) / max(a[2] - a[0], 0.3))
        return [_옮김(s, lambda x: mid + (x - mid) * k) for s in 모음], [_shift(s, mid - c, 0) for s in 초성]

    def 음절(self, ch, 표본먼저=True):
        """돌려줌: (획 목록(음절 왼쪽 위 원점), 너비, 높이, '표본'|'조립') 또는 None"""
        if 표본먼저 and self.by_ch.get(ch):
            s = self.rng.choice(self.by_ch[ch])
            return [dict(st) for st in s["strokes"]], s["w"], s["h"], "표본"
        sts = self.compose(ch)
        if not sts:
            return None
        if self.펜:                       # 부품마다 굵기가 다른 표본에서 왔어도 한 글자는 한 굵기
            sts = [dict(s, w=self.펜) for s in sts]
        b = ubb(sts)
        for i, j, 솟 in 꼭지들(ch, rel(sts, 0, b[1]), b[3] - b[1]):     # 좁은 자리에 눌린 ㅎ·ㅊ(「휘·취」) 꼭지
            길이 = 꼭지최소 * max(1.0, (b[3] - b[1] + 3.6) / 12.6)        # 조판이 글자 높이를 12.6 으로 줄인 뒤에도 보이게
            if i is None:
                continue
            틈, 모자람 = ㅎ틈(ch, sts, i, j), 0.0
            if 틈 is not None:
                모자람 = ㅎ틈최소 * 길이 / 꼭지최소 - 틈
            if 모자람 > 0:                                              # 가로획을 꼭지째 들어 ㅇ 에서 뗀다
                sts[i], sts[j] = _shift(sts[i], 0, -모자람), _shift(sts[j], 0, -모자람)
            if 솟 < 길이:
                sts[i] = 꼭지늘이기(sts[i], sts[j], 길이)
        b = ubb(sts)
        return rel(sts, b[0], b[1]), b[2] - b[0], b[3] - b[1], "조립"


def _shift(st, dx, dy):
    return dict(st, pts=[[(x + dx, y + dy) for x, y in pc] for pc in st["pts"]])


def derive_vowel(p, how):
    """모음 부품 p 에서 비슷한 모음을 만든다. 곁줄기(짧은 획)·기둥(긴 세로)·가로대(긴 가로)를 골라 더하고 뺌."""
    x0, y0, x1, y1 = p["box"]
    W, H = x1 - x0, y1 - y0
    sts = p["strokes"]
    info = []
    for s in sts:
        b = sbb(s)
        info.append((s, b[2] - b[0], b[3] - b[1], b))
    stems = [t for t in info if t[2] >= 0.5 * H and t[1] < 0.3 * max(W, 1)]
    bars = [t for t in info if t[1] >= 0.5 * W and t[2] < 0.3 * H]
    ticks = [t for t in info if t not in stems and t not in bars]
    if how == "tick2" and ticks:          # 곁줄기 하나 → 둘(위아래로 벌림)
        t = ticks[0]
        new = [dict(s) for s in sts if s is not t[0]] + [_shift(t[0], 0, -0.14 * H), _shift(t[0], 0, 0.14 * H)]
    elif how == "tick2x":                 # 꼭지 하나 → 둘(좌우로 벌림)
        # ㅗ 부품 상자는 가로대 + 꼭지라 꼭지 높이가 곧 상자 높이 → 위 갈래로는 「기둥」에 들어간다.
        # 가로대가 아닌 좁은 획 가운데 가장 긴 것이 꼭지. 꼭지가 점만 남은 부품(받침 든 「홀」 따위)은 안 씀:
        # 그대로 두면 ㅛ 가 ㅡ 처럼 나와 「교」가 「고·그」로 보였다
        꼭지 = [t for t in info if t not in bars and t[1] < 0.3 * max(W, 1)]
        t = max(꼭지, key=lambda t: t[2]) if 꼭지 else None
        if t is None or t[2] < 1.5:
            return None
        new = [dict(s) for s in sts if s is not t[0]] + [_shift(t[0], -0.24 * W, 0), _shift(t[0], 0.24 * W, 0)]
    elif how == "stem2" and stems:        # 기둥 하나 더(오른쪽)
        st = max(stems, key=lambda t: t[3][0])
        new = [dict(s) for s in sts] + [_shift(st[0], 3.2, 0)]    # 펜 굵기 2.08 보다 넉넉히(ㅐ 기둥 틈)
    elif how == "notick":                 # 기둥 곁줄기 빼기(ㅝ→ㅟ, ㅘ→ㅚ): 기둥 옆 짧은 가로획
        st = max(stems, key=lambda t: t[3][0]) if stems else None
        if not st:
            return None
        side = [t for t in ticks if t[2] < 0.25 * H
                and abs(((t[3][1] + t[3][3]) / 2) - ((st[3][1] + st[3][3]) / 2)) < 0.35 * H]
        if not side:
            return None
        new = [dict(s) for s in sts if s is not side[0][0]]
    elif how == "nobartick":              # ㅚ → ㅢ: 가로대 꼭지 빼기
        vt = [t for t in ticks if t[1] < 0.25 * W]
        if not vt:
            return None
        new = [dict(s) for s in sts if s is not vt[0][0]]
    else:
        return None
    b = ubb(new)
    return dict(p, strokes=rel(new, b[0], b[1]), box=(x0 + b[0], y0 + b[1], x0 + b[2], y0 + b[3]))


def double_cons(p):
    """홑자음 부품 → 겹자음(같은 것 둘을 좌우로, 한 짝 폭 `겹짝폭` 배)"""
    x0, y0, x1, y1 = p["box"]
    W = x1 - x0
    sx, gap = 겹짝폭, 겹틈최소
    a = [dict(s, pts=[[(x * sx, y) for x, y in pc] for pc in s["pts"]]) for s in p["strokes"]]
    b = [_shift(s, W * sx + gap, 0) for s in a]
    return dict(p, strokes=a + b, box=(x0, y0, x0 + 2 * W * sx + gap, y1), synth=True)
