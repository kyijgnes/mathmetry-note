# -*- coding: utf-8 -*-
r"""그림 다시 그리기 엔진."""
from __future__ import annotations

import ast
import math

# ── 상수(pt) ────────────────────────────────────────
화살길이 = 5.0      # 축·선분 화살촉 날개 길이
화살각 = 0.45       # 화살촉 날개 벌림(라디안)
눈금길이 = 3.0      # 축 눈금 반 길이
점반지름 = 1.8      # 점 원 반지름
직각크기 = 5.0      # 직각 표시 한 변
점선칠 = 3.0        # 점선 칠한 길이
점선틈 = 2.5        # 점선 빈 길이
빗금틈 = 4.0        # 빗금 선 간격
곡선걸음 = 5.0      # 곡선 표본 간격(가로 pt): 13점 2차 곡선 하나가 두 걸음
표칸여백 = 6.0      # 표 칸 글 ↔ 칸 선(가로)
표줄여백 = 6.0      # 표 칸 글 ↔ 칸 선(세로, 위아래 따로)
기본폭비 = 1.3
선굵기 = 1.0        # 본문 펜 대비
보조굵기 = 0.8      # 점선·빗금·눈금
요소상한 = 40
글상한 = 20

# ── 식 평가기(eval 금지, 허용 이름만) ──────────────────
_함수 = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "log": math.log,
        "sqrt": math.sqrt, "abs": abs, "ln": math.log}
_상수 = {"pi": math.pi, "e": math.e}
_이항 = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a ** b}


극변수 = ("t", "theta", "θ", "x")     # 극곡선·극 칠의 변수 이름(어느 것을 써도 같은 한 변수)
매개변수 = ("t", "theta", "θ")
세로변수 = ("y",)                     # 칠 오른·왼(x = g(y)) 식의 변수


def _검사(n, 이름들=("x",)):
    if isinstance(n, ast.Expression):
        return _검사(n.body, 이름들)
    if isinstance(n, ast.Constant):
        return isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
    if isinstance(n, ast.Name):
        return n.id in 이름들 or n.id in _상수
    if isinstance(n, ast.BinOp):
        return type(n.op) in _이항 and _검사(n.left, 이름들) and _검사(n.right, 이름들)
    if isinstance(n, ast.UnaryOp):
        return isinstance(n.op, (ast.USub, ast.UAdd)) and _검사(n.operand, 이름들)
    if isinstance(n, ast.Call):
        return (isinstance(n.func, ast.Name) and n.func.id in _함수 and not n.keywords
                and len(n.args) == 1 and _검사(n.args[0], 이름들))
    return False


def _값(n, x):
    if isinstance(n, ast.Expression):
        return _값(n.body, x)
    if isinstance(n, ast.Constant):
        return float(n.value)
    if isinstance(n, ast.Name):
        return _상수[n.id] if n.id in _상수 else x
    if isinstance(n, ast.BinOp):
        return _이항[type(n.op)](_값(n.left, x), _값(n.right, x))
    if isinstance(n, ast.UnaryOp):
        v = _값(n.operand, x)
        return -v if isinstance(n.op, ast.USub) else v
    return _함수[n.func.id](_값(n.args[0], x))


def 식함수(식, 이름들=("x",)):
    """한 변수 식 글 → f(v)(정의역 밖·복소수는 None 을 돌려줌). 허용 밖 이름·문법이면 None.
    변수 이름은 `이름들` 가운데 아무것(극곡선은 `극변수`: t·theta·θ·x 모두 같은 한 변수)"""
    if not isinstance(식, str) or not 식.strip() or len(식) > 200:
        return None
    try:
        트리 = ast.parse(식.strip().replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError):
        return None
    if not _검사(트리, tuple(이름들)):
        return None

    def f(x):
        try:
            v = _값(트리, float(x))
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            return None
        if isinstance(v, complex) or not math.isfinite(v):
            return None
        return v
    return f


# ── 작은 도구 ─────────────────────────────────────────
def _수(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _점(p):
    return isinstance(p, (list, tuple)) and len(p) >= 2 and _수(p[0]) and _수(p[1])


def _범위(r, 기본):
    if isinstance(r, (list, tuple)) and len(r) == 2 and _수(r[0]) and _수(r[1]) and r[1] > r[0]:
        return float(r[0]), float(r[1])
    return 기본


def _틀(명세):
    틀 = 명세.get("틀") if isinstance(명세.get("틀"), dict) else {}
    return _범위(틀.get("x"), (0.0, 100.0)), _범위(틀.get("y"), (0.0, 100.0)), 틀


def _표(명세):
    for z in 명세.get("요소") or []:
        if isinstance(z, dict) and z.get("꼴") == "표" and _칸들(z):
            return z
    return None


def _칸들(z):
    칸 = z.get("칸")
    if not isinstance(칸, list) or not 칸 or not all(isinstance(r, list) and r for r in 칸):
        return None
    n = max(len(r) for r in 칸)
    return [[str(c) if c is not None else "" for c in r] + [""] * (n - len(r)) for r in 칸]


def _기본글폭(t):
    """글씨체 없이 어림한 글 폭·높이(pt): 시험·조판 밖에서 쓸 때"""
    t = t.replace("$", "")
    return 5.5 * max(1, len(t)), 11.0


def 크기(명세, 폭, 글폭=None):
    """노트에 놓을 그림 (폭pt, 높이pt). 표는 칸 글 폭으로 정하고 `폭` 을 넘지 않게, 나머지는 폭 ÷ 폭비.
    그래프는 라벨이 들어갈 만큼(`_내용폭`) 받은 폭의 `최대키움` 배까지 키운다"""
    글폭 = 글폭 or _기본글폭
    표 = _표(명세) if isinstance(명세, dict) else None
    if 표:
        칸 = _칸들(표)
        열폭, 줄높이 = _표치수(칸, 글폭)
        w = sum(열폭)
        h = 줄높이 * len(칸)
        if w > 폭 > 0:
            h, w = h, 폭
        return w + 2.0, h + 2.0
    if _구간수직선(명세):
        w = max(폭, min(폭 * 최대키움, _구간폭(명세, 글폭)))
        위, 아래 = _수직선몫(명세, 글폭)
        return w, 2 * _수직선여백 + 위 + 아래
    (x0, x1), (y0, y1), 틀 = _틀(명세 if isinstance(명세, dict) else {})
    비 = 틀.get("폭비")
    if not _수(비) or 비 <= 0:
        비 = (x1 - x0) / (y1 - y0) if 틀.get("x") and 틀.get("y") else 기본폭비
    비 = min(2.5, max(0.5, 비))
    w = max(폭, min(폭 * 최대키움, _내용폭(명세 if isinstance(명세, dict) else {}, 비, 글폭)))
    return w, w / 비


최대키움 = 1.8      # 내용(라벨) 때문에 그림을 키울 때 받은 폭의 몇 배까지
라벨폭비 = 0.3      # 가장 넓은 라벨(축 이름 빼고) ≤ 그림 폭 × 이것
라벨면적비 = 0.08   # 라벨 상자 넓이 합 ≤ 그림 넓이 × 이것
최소줄수 = 7        # 그림 높이 ≥ 라벨 높이 × 이것


def _라벨글들(명세):
    """(축 이름 글들, 나머지 라벨 글들): 그림 크기를 내용에 맞출 때 쓴다"""
    축 = 명세.get("축") if isinstance(명세.get("축"), dict) else {}
    이름 = [축.get(k) for k in ("x이름", "y이름", "원점")]
    나머지 = [t.get("글") for t in 축.get("눈금") or [] if isinstance(t, dict)]
    for z in (명세.get("요소") or [])[:요소상한]:
        if isinstance(z, dict) and z.get("꼴") != "표":
            나머지.append(z.get("text") or z.get("글") if z.get("꼴") == "글" else z.get("글"))
    고름 = lambda v: [t.strip() for t in v if isinstance(t, str) and t.strip()]  # noqa: E731
    return 고름(이름), 고름(나머지)[:글상한]


def _내용폭(명세, 비, 글폭):
    """라벨이 그림 안에 겹치지 않고 들어갈 만한 폭(pt): 가장 넓은 라벨·라벨 넓이 합·라벨 높이 셋 중 큰 것"""
    이름, 나머지 = _라벨글들(명세)
    치수 = [글폭(t) for t in 이름 + 나머지]
    if not 치수:
        return 0.0
    넓음 = max((글폭(t)[0] for t in 나머지), default=0.0) / 라벨폭비
    넓이 = sum((bw + 2 * 글틈) * (bh + 2 * 글틈) for bw, bh in 치수)
    면적 = math.sqrt(넓이 * 비 / 라벨면적비)
    높이 = 비 * 최소줄수 * max(bh for _, bh in 치수)
    return max(넓음, 면적, 높이, _눈금폭(명세, 비, 글폭))


def _눈금폭(명세, 비, 글폭):
    """한 축의 이웃 눈금 글이 안 닿을 폭(pt): 눈금 사이 거리 ≥ 두 글 크기 반씩 + 3pt(15번 y 축 3/4·1 이 0.25 간격)"""
    축 = 명세.get("축") if isinstance(명세.get("축"), dict) else {}
    (x0, x1), (y0, y1), _ = _틀(명세)
    out = 0.0
    for 이름, 범위, 차 in (("x", x1 - x0, 0), ("y", y1 - y0, 1)):
        눈 = sorted((float(t["값"]), 글폭(t["글"])[차]) for t in 축.get("눈금") or []
                   if isinstance(t, dict) and (t.get("축") == "y") == (이름 == "y") and _수(t.get("값"))
                   and isinstance(t.get("글"), str) and t["글"].strip())
        for (a, ka), (b, kb) in zip(눈, 눈[1:]):
            if b - a <= 0:
                continue
            길이 = 24.0 + 범위 * ((ka + kb) / 2 + 3.0) / (b - a)        # 24 = 축 있을 때 여백 둘
            out = max(out, 길이 if 이름 == "x" else 길이 * 비)
    return out


구간높이 = 7.0      # 구간 선이 축 위로 뜨는 높이
구간글틈 = 2.5      # 구간 선(없으면 축) ↔ 구간 글 아래끝
부호크기 = 9.0      # 부호 획 한 변
열린반지름 = 3.6    # 열린 끝 빈 원
닫힌반지름 = 2.8    # 닫힌 끝 속 찬 점(겹친 원으로 메움)
_수직선여백 = 12.0
_부호표 = {"+": "+", "-": "-", "−": "-", "\\pm": "±", "±": "±", "\\mp": "∓", "∓": "∓"}


def _구간수직선(명세):
    return (isinstance(명세, dict) and 명세.get("종류") == "수직선"
            and any(isinstance(z, dict) and z.get("꼴") == "구간" for z in (명세.get("요소") or [])[:요소상한]))


def _부호(t):
    """구간 글이 부호 하나면 그 부호(+ - ± ∓), 아니면 None"""
    if not isinstance(t, str):
        return None
    k = t.strip().strip("$").strip()
    return _부호표.get(k)


def _구간들(명세):
    return [z for z in (명세.get("요소") or [])[:요소상한] if isinstance(z, dict) and z.get("꼴") == "구간"]


def _수직선몫(명세, 글폭):
    """(축 위 몫, 축 아래 몫) pt"""
    위 = 0.0
    for z in _구간들(명세):
        글 = z.get("글")
        h = 부호크기 if _부호(글) else (글폭(글)[1] if isinstance(글, str) and 글.strip() else 0.0)
        선 = 구간높이 if _끝들(z) != ("없음", "없음") else 0.0
        위 = max(위, 선 + (구간글틈 + h if h else 열린반지름))
    축 = 명세.get("축") if isinstance(명세.get("축"), dict) else {}
    눈 = [글폭(t["글"])[1] for t in 축.get("눈금") or [] if isinstance(t, dict) and isinstance(t.get("글"), str) and t["글"].strip()]
    아래 = 눈금길이 + (글틈 + max(눈) if 눈 else 0.0)
    return 위 + 2.0, 아래 + 2.0


def _구간폭(명세, 글폭):
    """구간 글이 그 구간 안에 들어갈 폭과 눈금 글이 안 닿을 폭 가운데 큰 것"""
    (x0, x1), _, _ = _틀(명세)
    out = _눈금폭(명세, 1.0, 글폭)
    for z in _구간들(명세):
        a, b = _범위(z.get("구간"), (x0, x1))
        a, b = max(a, x0), min(b, x1)
        글 = z.get("글")
        if b <= a or _부호(글) or not (isinstance(글, str) and 글.strip()):
            continue
        out = max(out, 2 * _수직선여백 + (x1 - x0) * (글폭(글)[0] + 4.0) / (b - a))
    return out


def _끝들(z):
    끝 = z.get("끝")
    if isinstance(끝, str):
        끝 = [끝, 끝]
    if not isinstance(끝, (list, tuple)) or len(끝) != 2:
        끝 = ["없음", "없음"]
    return tuple(v if v in ("열림", "닫힘") else "없음" for v in 끝)


def _부호획(기호, cx, cy):
    """부호 하나를 (cx, cy) 가운데로 긋는 선 획"""
    r = 부호크기 / 2
    가로 = _획("polyline", [(cx - r, cy), (cx + r, cy)], 1.2)
    세로 = _획("polyline", [(cx, cy - r), (cx, cy + r)], 1.2)
    if 기호 == "-":
        return [가로]
    if 기호 == "+":
        return [가로, 세로]
    # ± 는 위에 작은 +, 아래에 가로줄. ∓ 는 거꾸로
    s = r * 0.6
    더함y, 줄y = (cy - s * 0.5, cy + r) if 기호 == "±" else (cy + s * 0.5, cy - r)
    return [_획("polyline", [(cx - s, 더함y), (cx + s, 더함y)], 1.2),
            _획("polyline", [(cx, 더함y - s), (cx, 더함y + s)], 1.2),
            _획("polyline", [(cx - s, 줄y), (cx + s, 줄y)], 1.2)]


def _구간그리기(z, P, xr, ay, 선, 글):
    a, b = _범위(z.get("구간"), None) or (None, None)
    if a is None:
        return
    x0, x1 = xr
    끝 = list(_끝들(z))
    잘림 = [a < x0, b > x1]
    a, b = max(a, x0), min(b, x1)
    if b <= a:
        return
    A, B = P((a, ay)), P((b, ay))
    축y = A[1]
    for i, (p, 잘) in enumerate(((A, 잘림[0]), (B, 잘림[1]))):
        if 잘:
            끝[i] = "없음"
    선있음 = any(v != "없음" for v in 끝) or any(잘림)
    top = 축y
    if 선있음:
        top = 축y - 구간높이
        선.append(_획("polyline", [(A[0], top), (B[0], top)]))
        for p, v, 잘, 앞x in ((A, 끝[0], 잘림[0], B[0]), (B, 끝[1], 잘림[1], A[0])):
            if 잘:
                선.append(_화살촉((p[0], top), (앞x, top)))
                continue
            if v == "없음":
                continue
            아래끝 = 축y - (열린반지름 if v == "열림" else 닫힌반지름)
            선.append(_획("polyline", [(p[0], top), (p[0], 아래끝)], 보조굵기))
            if v == "열림":
                선.append(_타원(p[0], 축y, 열린반지름, 열린반지름))
            else:
                선.extend(_타원(p[0], 축y, r, r, 1.2) for r in (닫힌반지름, 닫힌반지름 * 0.6, 닫힌반지름 * 0.2))
    m = (A[0] + B[0]) / 2
    기호 = _부호(z.get("글"))
    if 기호:
        선.extend(_부호획(기호, m, top - 구간글틈 - 부호크기 / 2))
    elif isinstance(z.get("글"), str) and z["글"].strip():
        q = (m, top - 구간글틈 + 글틈)          # 「위」 붙임은 자리에서 `글틈` 띄우므로 그만큼 내려 둠
        _글(글, z["글"], q, "위", [(q, "위")] + [((m + d, q[1]), "위") for d in (-8, 8, -16, 16)], "구간")


def _표치수(칸, 글폭):
    n = len(칸[0])
    열폭 = [max(글폭(r[j])[0] for r in 칸) + 2 * 표칸여백 for j in range(n)]
    줄높이 = max(글폭(c)[1] for r in 칸 for c in r) + 2 * 표줄여백
    return 열폭, 줄높이


def _획(kind, pts, 굵기=선굵기):
    return {"kind": kind, "color": None, "w": 굵기, "pts": [list(pts)]}


def _quad(a, m, b):
    """a → b 를 지나며 가운데에서 m 을 지나는 2차 곡선 13점(굿노트쓰기가 p[6] 으로 조절점을 되찾음)"""
    c = (2 * m[0] - (a[0] + b[0]) / 2, 2 * m[1] - (a[1] + b[1]) / 2)
    pts = []
    for i in range(13):
        t = i / 12
        pts.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
                    (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]))
    return _획("quad", pts)


def _타원(cx, cy, rx, ry, 굵기=선굵기):
    return _획("ellipse", [(cx + rx * math.cos(2 * math.pi * i / 40), cy + ry * math.sin(2 * math.pi * i / 40))
                         for i in range(41)], 굵기)


def _점선(pts, 굵기=보조굵기):
    """꺾은선 → 짧은 선분 열(칠 `점선칠`, 빔 `점선틈` 을 길이 따라 번갈아)"""
    길이 = [0.0]
    for a, b in zip(pts, pts[1:]):
        길이.append(길이[-1] + math.dist(a, b))

    def 자리(t):
        for i in range(1, len(길이)):
            if t <= 길이[i] or i == len(길이) - 1:
                d = 길이[i] - 길이[i - 1]
                u = 0.0 if d <= 0 else min(1.0, (t - 길이[i - 1]) / d)
                a, b = pts[i - 1], pts[i]
                return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u), i
        return pts[-1], len(pts) - 1

    out, t, 끝 = [], 0.0, 길이[-1]
    while t < 끝 - 0.3:
        e = min(끝, t + 점선칠)
        p, i = 자리(t)
        q, j = 자리(e)
        조각 = [p] + [pts[k] for k in range(i, j)] + [q]
        out.append(_획("polyline", 조각, 굵기))
        t = e + 점선틈
    return out


def _꺾은선(pts, 점선=False, 굵기=선굵기):
    if len(pts) < 2:
        return []
    return _점선(pts) if 점선 else [_획("polyline", pts, 굵기)]


def _화살촉(끝, 앞, 굵기=선굵기):
    a = math.atan2(끝[1] - 앞[1], 끝[0] - 앞[0])
    날개 = [(끝[0] - 화살길이 * math.cos(a + s * 화살각), 끝[1] - 화살길이 * math.sin(a + s * 화살각)) for s in (1, -1)]
    return _획("polyline", [날개[0], 끝, 날개[1]], 굵기)


def _빗금(poly):
    """닫힌 다각형(그림 pt) 안을 45° 빗금으로: 선 y = x + c 와 변의 교점을 짝지어 선분"""
    out = []
    if len(poly) < 3:
        return out
    cs = [p[1] - p[0] for p in poly]
    c = math.floor(min(cs) / 빗금틈) * 빗금틈
    n = list(poly) + [poly[0]]
    while c <= max(cs):
        xs = []
        for (ax, ay), (bx, by) in zip(n, n[1:]):
            fa, fb = ay - ax - c, by - bx - c
            if (fa < 0) != (fb < 0):
                t = fa / (fa - fb)
                xs.append(ax + (bx - ax) * t)
        xs.sort()
        for x0, x1 in zip(xs[0::2], xs[1::2]):
            if x1 - x0 > 0.8:
                out.append(_획("polyline", [(x0, x0 + c), (x1, x1 + c)], 보조굵기))
        c += 빗금틈 * math.sqrt(2)
    return out


# ── 본체 ───────────────────────────────────────────
def 획들(명세, 폭, 높이, 글폭=None):
    """명세 → (선 획 목록, [(text, x, y, 붙임)]). 못 읽는 요소는 건너뛴다"""
    if not isinstance(명세, dict) or 폭 <= 0 or 높이 <= 0:
        return [], []
    글폭 = 글폭 or _기본글폭
    선, 글 = [], []
    표 = _표(명세)
    if 표:
        선, 글 = _표그리기(_칸들(표), 폭, 높이, 글폭, bool(표.get("머리행", True)))
    (x0, x1), (y0, y1), _ = _틀(명세)
    축 = 명세.get("축") if isinstance(명세.get("축"), dict) else None
    여백 = max(8.0, 0.06 * min(폭, 높이))
    if 축:
        여백 = max(여백, 12.0)
    if _구간수직선(명세) and not 표:             # 높이를 내용으로 정한 수직선: y 는 축 위아래 pt 몫
        위, 아래 = _수직선몫(명세, 글폭)
        여백 = min(_수직선여백, max(2.0, (높이 - 위 - 아래) / 2), 폭 / 4)
        y0, y1 = -아래, 위
    sx = (폭 - 2 * 여백) / (x1 - x0)
    sy = (높이 - 2 * 여백) / (y1 - y0)

    def P(p):
        return (여백 + (p[0] - x0) * sx, 높이 - 여백 - (p[1] - y0) * sy)

    축자리, 축수 = None, None
    if 축 and not 표:
        축수 = _축그리기(명세, 축, (x0, x1), (y0, y1), P, 폭, 높이, 선, 글)
        축자리 = (P((x0, 축수[1]))[1] if 축수[1] is not None else None,
                 P((축수[0], y0))[0] if 축수[0] is not None else None)
    for z in (명세.get("요소") or [])[:요소상한]:
        if not isinstance(z, dict) or z.get("꼴") == "표":
            continue
        try:
            _요소(z, P, (x0, x1), (y0, y1), sx, sy, 선, 글, 축수)
        except (TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, OverflowError):
            continue
    if 표:
        return 선, [(g["text"], round(g["p"][0], 3), round(g["p"][1], 3), g["붙임"]) for g in 글]
    return 선, _자리잡기(글[:글상한], 선, 폭, 높이, 글폭, 축자리)


def _글(글, text, p, 붙임="가운데", 후보=None, 종류="점"):
    """라벨 하나를 자리 잡기 전 꼴로 쌓는다. 후보 = [(자리, 붙임)…](없으면 붙임 둘레 여덟 방향), 종류 = 점|눈금|축|곡선|자유"""
    if isinstance(text, str) and text.strip():
        붙임 = 붙임 if isinstance(붙임, str) and 붙임 in _상자붙임 else "가운데"
        글.append({"text": text.strip(), "p": (float(p[0]), float(p[1])), "붙임": 붙임, "후보": 후보, "종류": 종류})


# ── 라벨 자리 잡기 ─────────────────────────────────────
# 조판(`노트조판.조판._다시그림블록`)이 라벨을 놓는 규칙을 그대로 따라 상자를 어림한다: 붙임 쪽으로 `글틈` 띄우고,
# 가운데면 글 상자 가운데가 자리에. 라벨끼리·라벨과 선이 덜 겹치는 후보를 고른다
글틈 = 2.0          # 조판 `그림글틈` 과 같은 값
라벨틈 = 10.0       # 라벨 ↔ 라벨 가로 최소 틈(세로는 반)
_방향 = ["오른위", "위", "왼위", "왼", "왼아래", "아래", "오른아래", "오른"]
_상자붙임 = set(_방향) | {"가운데"}
_차례 = {"축": 0, "원점": 1, "눈금": 2, "구간": 3, "점": 3, "선분": 4, "곡선": 5, "자유": 6}


def _상자(gx, gy, 붙임, bw, bh):
    """조판이 쓰는 자리 규칙대로 (x0, y0, x1, y1)"""
    x = gx - bw / 2
    if "오른" in 붙임:
        x = gx + 글틈
    elif "왼" in 붙임:
        x = gx - 글틈 - bw
    y = gy - bh / 2
    if "위" in 붙임:
        y = gy - 글틈 - bh
    elif "아래" in 붙임:
        y = gy + 글틈
    return x, y, x + bw, y + bh


def _둘레(붙임):
    """붙임에서 가까운 방향부터 여덟 방향"""
    if 붙임 not in _방향:
        return list(_방향)
    i = _방향.index(붙임)
    out = [붙임]
    for d in range(1, 5):
        for j in (i + d, i - d):
            b = _방향[j % 8]
            if b not in out:
                out.append(b)
    return out


def _선표본(선, 축자리):
    """선 획 → (장애 점, x 축 아래 연장 점, y 축 왼쪽 연장 점). 점은 약 1.5pt 간격. 축에 끝이 닿는 보조선은 축 너머로
    이어 본다: 세로선 끝 아래 눈금 글 「1」 이 선의 연장처럼 보였다"""
    점들, 아래, 왼 = [], [], []
    for s in 선:
        for pc in s["pts"]:
            for a, b in zip(pc, pc[1:]):
                n = max(1, int(math.dist(a, b) / 1.5))
                점들.extend((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1))
            if len(pc) < 2 or not 축자리 or s.get("kind") != "polyline":
                continue
            for 끝, 앞 in ((pc[-1], pc[-2]), (pc[0], pc[1])):
                dx, dy = 끝[0] - 앞[0], 끝[1] - 앞[1]
                d = math.hypot(dx, dy)
                if d <= 0:
                    continue
                # 점선 마지막 칠은 축 앞 `점선틈` 안에서 끝나므로 축 쪽으로 향하면서 그만큼 가까운 끝을 본다
                ax_y, ay_x = 축자리
                이음 = [(끝[0] + dx / d * t, 끝[1] + dy / d * t) for t in range(2, 20, 2)]
                if ax_y is not None and abs(dy) > abs(dx) and 0 <= (ax_y - 끝[1]) * dy / d < 점선틈 + 1.0:
                    아래.extend(이음)
                elif ay_x is not None and abs(dx) > abs(dy) and 0 <= (ay_x - 끝[0]) * dx / d < 점선틈 + 1.0:
                    왼.extend(이음)
    return 점들, 아래, 왼


def _겹침(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _후보들(g, 글폭):
    """라벨 하나의 후보 [(자리, 붙임, 기본 값)]: 자유 글은 모델이 준 자리 둘레 격자, 나머지는 준 후보(없으면 여덟 방향) 차례"""
    bw, bh = 글폭(g["text"])
    if g["종류"] == "자유":
        sx, sy = 0.35 * bw + 4.0, 0.6 * bh + 2.0
        칸 = sorted(((i, j) for i in range(-4, 5) for j in range(-4, 5)), key=lambda t: math.hypot(t[0] * sx, t[1] * sy))
        return [((g["p"][0] + i * sx, g["p"][1] + j * sy), "가운데", math.hypot(i * sx, j * sy) * 0.15) for i, j in 칸]
    원 = g["후보"] or [(g["p"], b) for b in _둘레(g["붙임"])]
    return [(p, b, 1.2 * n) for n, (p, b) in enumerate(원)]


def _자리잡기(글들, 선, 폭, 높이, 글폭, 축자리):
    """쌓은 라벨 → [(text, x, y, 붙임)]. 축 이름·눈금·점·곡선·자유 글 차례로 앞서 놓은 라벨·선과 덜 겹치는 후보를
    고르고(욕심), 몇 바퀴 돌며 하나씩 나머지를 두고 다시 고른다(먼저 놓은 라벨이 뒤 라벨 자리를 막는 것 풀기)"""
    점들, 아래, 왼 = _선표본(선, 축자리)
    후보, 상자 = [], []
    for g in 글들:
        bw, bh = 글폭(g["text"])
        줄 = []
        for p, 붙임, 값 in _후보들(g, 글폭):
            r = _상자(p[0], p[1], 붙임, bw, bh)
            q = (r[0] - 0.8, r[1] - 0.8, r[2] + 0.8, r[3] + 0.8)
            안 = lambda pts: sum(1 for x, y in pts if q[0] < x < q[2] and q[1] < y < q[3])  # noqa: E731
            값 += 6.0 * 안(점들) + 3.0 * 안(아래) + 0.5 * 안(왼)
            # 그림 틀 밖: 위(앞 줄 침범)·오른(옆 풀이 침범)은 무겁게, 왼·아래는 조판이 밀어 주니 가볍게
            값 += 0.8 * max(0.0, -r[1]) * bw + 0.5 * max(0.0, r[2] - 폭) * bh
            값 += 0.15 * max(0.0, -r[0]) * bh + 0.1 * max(0.0, r[3] - 높이) * bw
            # 라벨끼리는 `라벨틈` 만큼 떨어져야 안 겹친 것으로 본다(나란히 붙으면 한 식처럼 읽힘)
            줄.append((값, p, 붙임, r, (r[0] - 라벨틈, r[1] - 라벨틈 / 2, r[2] + 라벨틈, r[3] + 라벨틈 / 2)))
        후보.append(줄)
    고름 = [None] * len(글들)

    def 고르기(k):
        놓음 = [후보[i][고름[i]][3] for i in range(len(글들)) if i != k and 고름[i] is not None]
        값들 = [c[0] + sum(4.0 * _겹침(c[4], o) for o in 놓음) for c in 후보[k]]
        return min(range(len(값들)), key=lambda j: (값들[j], j))

    차례 = sorted(range(len(글들)), key=lambda i: (_차례.get(글들[i]["종류"], 9), i))
    for k in 차례:
        고름[k] = 고르기(k)
    for _ in range(3):
        바뀜 = False
        for k in 차례:
            j = 고르기(k)
            바뀜 |= j != 고름[k]
            고름[k] = j
        if not 바뀜:
            break
    out = []
    for g, 줄, j in zip(글들, 후보, 고름):
        _, p, 붙임, _, _ = 줄[j]
        out.append((g["text"], round(p[0], 3), round(p[1], 3), 붙임))
    return out


def _축그리기(명세, 축, xr, yr, P, 폭, 높이, 선, 글):
    x0, x1 = xr
    y0, y1 = yr
    수직선 = 명세.get("종류") == "수직선"
    ay = 0.0 if y0 <= 0 <= y1 else y0          # x 축이 지나는 y
    ax = 0.0 if x0 <= 0 <= x1 else x0
    if 수직선:
        ay = (y0 + y1) / 2 if not (y0 <= 0 <= y1) else 0.0
    a, b = P((x0, ay)), P((x1, ay))
    b = (b[0] + 6.0, b[1])
    선.append(_획("polyline", [a, b]))
    선.append(_화살촉(b, a))
    if 수직선:
        위 = (b[0], b[1] - 화살길이 * math.sin(화살각) - 1.0)      # 글을 위로 돌릴 때 화살촉 날개에 안 닿게
        _글(글, 축.get("x이름"), b, "오른", [(b, "오른"), (위, "오른위"), (위, "위")], "축")
    else:
        _글(글, 축.get("x이름"), b, "오른아래", [(b, "오른아래"), (b, "아래"), (b, "오른위")], "축")
    if not 수직선:
        c, d = P((ax, y0)), P((ax, y1))
        d = (d[0], d[1] - 6.0)
        선.append(_획("polyline", [c, d]))
        선.append(_화살촉(d, c))
        _글(글, 축.get("y이름"), d, "오른", [(d, "오른"), (d, "왼"), (d, "오른아래")], "축")
        if 축.get("원점") and ax == 0.0 and ay == 0.0:
            o = P((0, 0))
            _글(글, 축.get("원점"), o, "왼아래", [(o, b) for b in ("왼아래", "아래", "왼", "오른아래")], "원점")
    for t in 축.get("눈금") or []:
        if not isinstance(t, dict) or not _수(t.get("값")):
            continue
        v = float(t["값"])
        if t.get("축") == "y" and not 수직선:
            if not (y0 <= v <= y1):
                continue
            p = P((ax, v))
            선.append(_획("polyline", [(p[0] - 눈금길이, p[1]), (p[0] + 눈금길이, p[1])], 보조굵기))
            q = (p[0] - 눈금길이, p[1])
            _글(글, t.get("글"), q, "왼", [(q, "왼"), (q, "왼위"), (q, "왼아래")] + [((q[0] - d, q[1]), "왼") for d in (6, 12)],
               "눈금")
        else:
            if not (x0 <= v <= x1):
                continue
            p = P((v, ay))
            선.append(_획("polyline", [(p[0], p[1] - 눈금길이), (p[0], p[1] + 눈금길이)], 보조굵기))
            q = (p[0], p[1] + 눈금길이)
            _글(글, t.get("글"), q, "아래", [(q, "아래"), (q, "오른아래"), (q, "왼아래")] + [((q[0], q[1] + d), "아래") for d in (6, 12)],
               "눈금")
    return ax if not 수직선 else None, ay


def _축에서멈춤(pts, 축수):
    """보조 점선 선분이 축을 조금 넘어가면(전체 길이의 15% 안) 축에서 자른다"""
    if not 축수 or len(pts) != 2:
        return pts
    (ax, ay), out = 축수, [list(p) for p in pts]
    for i, j in ((0, 1), (1, 0)):
        a, b = out[i], out[j]
        for k, v in ((1, ay), (0, ax)):
            if v is None or (a[k] - v) * (b[k] - v) >= 0:
                continue
            t = (v - b[k]) / (a[k] - b[k])          # b → a 에서 축을 만나는 비율
            if t > 0.85:
                out[i] = [b[0] + (a[0] - b[0]) * t, b[1] + (a[1] - b[1]) * t]
                out[i][k] = v
                a = out[i]
    return out


def _요소(z, P, xr, yr, sx, sy, 선, 글, 축수=None):
    꼴 = z.get("꼴")
    점선 = bool(z.get("점선"))
    if 꼴 == "곡선":
        f = 식함수(z.get("식"))
        if f is None:
            return
        a, b = _범위(z.get("구간"), xr)
        a, b = max(a, xr[0]), min(b, xr[1])
        if b <= a:
            return
        조각들 = _곡선표본(f, a, b, yr, sx)
        _곡선과글(z, 조각들, 점선, P, 선, 글)
    elif 꼴 in ("극곡선", "매개곡선"):
        if 꼴 == "극곡선":
            r = 식함수(z.get("식"), 극변수)
            if r is None:
                return
            fx = lambda t: (lambda v: None if v is None else v * math.cos(t))(r(t))  # noqa: E731
            fy = lambda t: (lambda v: None if v is None else v * math.sin(t))(r(t))  # noqa: E731
        else:
            fx, fy = 식함수(z.get("x"), 매개변수), 식함수(z.get("y"), 매개변수)
            if fx is None or fy is None:
                return
        a, b = _범위(z.get("구간"), (0.0, 2 * math.pi))
        _곡선과글(z, _매개표본(fx, fy, a, b, xr, yr, sx, sy), 점선, P, 선, 글)
    elif 꼴 == "칠":
        선.extend(_빗금([P(p) for p in _칠다각형(z, xr, yr, sx, sy)]))
    elif 꼴 == "구간":
        if 축수 and 축수[1] is not None:
            ay = 축수[1]
        else:
            ay = 0.0 if yr[0] <= 0 <= yr[1] else (yr[0] + yr[1]) / 2
        _구간그리기(z, P, xr, ay, 선, 글)
    elif 꼴 == "선분":
        원점들 = [p for p in z.get("점") or [] if _점(p)]
        if 점선:
            원점들 = _축에서멈춤(원점들, 축수)
        pts = [P(p) for p in 원점들]
        if len(pts) < 2:
            return
        선.extend(_꺾은선(pts, 점선))
        if z.get("화살"):
            선.append(_화살촉(pts[-1], pts[-2]))
        if z.get("글"):
            m = ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
            _글(글, z.get("글"), m, z.get("붙임") or "위", 종류="선분")
    elif 꼴 == "점":
        if not _점(z.get("자리")):
            return
        x, y = P(z["자리"])
        선.append(_타원(x, y, 점반지름, 점반지름))
        if z.get("채움", True):
            선.append(_타원(x, y, 점반지름 * 0.45, 점반지름 * 0.45, 1.6))
        _글(글, z.get("글"), (x, y), z.get("붙임") or "오른위")
    elif 꼴 == "원":
        if not _점(z.get("중심")) or not _수(z.get("반지름")) or z["반지름"] <= 0:
            return
        x, y = P(z["중심"])
        r = float(z["반지름"])
        if 점선:
            pts = [(x + r * sx * math.cos(2 * math.pi * i / 72), y - r * sy * math.sin(2 * math.pi * i / 72)) for i in range(73)]
            선.extend(_점선(pts))
        else:
            선.append(_타원(x, y, r * sx, r * sy))
        if z.get("글"):
            _글(글, z.get("글"), (x + r * sx * 0.71, y - r * sy * 0.71), z.get("붙임") or "오른위")
    elif 꼴 == "호":
        if not _점(z.get("중심")) or not _수(z.get("반지름")) or z["반지름"] <= 0:
            return
        각 = z.get("각")
        if not (isinstance(각, (list, tuple)) and len(각) == 2 and _수(각[0]) and _수(각[1])):
            return
        cx, cy = float(z["중심"][0]), float(z["중심"][1])
        r = float(z["반지름"])
        a0, a1 = float(각[0]), float(각[1])
        if abs(a1 - a0) > 2 * math.pi + 1e-6:      # 도로 적은 것으로 봄
            a0, a1 = math.radians(a0), math.radians(a1)
        n = max(1, math.ceil(abs(a1 - a0) / (math.pi / 4)))
        def Q(t):
            return P((cx + r * math.cos(t), cy + r * math.sin(t)))
        for i in range(n):
            t0 = a0 + (a1 - a0) * i / n
            t1 = a0 + (a1 - a0) * (i + 1) / n
            if 점선:
                선.extend(_점선([Q(t0 + (t1 - t0) * j / 8) for j in range(9)]))
            else:
                선.append(_quad(Q(t0), Q((t0 + t1) / 2), Q(t1)))
        if z.get("글"):
            _글(글, z.get("글"), Q((a0 + a1) / 2), z.get("붙임") or "오른위")
    elif 꼴 == "다각형":
        pts = [P(p) for p in z.get("점") or [] if _점(p)]
        if len(pts) < 2:
            return
        if z.get("닫힘", True) and len(pts) >= 3:
            pts = pts + [pts[0]]
        선.extend(_꺾은선(pts, 점선))
    elif 꼴 == "빗금":
        pts = [P(p) for p in z.get("점") or [] if _점(p)]
        선.extend(_빗금(pts))
    elif 꼴 == "직각":
        if not _점(z.get("꼭짓점")):
            return
        변 = [p for p in z.get("변") or [] if _점(p)]
        if len(변) < 2:
            return
        v = P(z["꼭짓점"])
        us = []
        for p in 변[:2]:
            q = P(p)
            d = math.dist(v, q)
            if d <= 0:
                return
            us.append(((q[0] - v[0]) / d * 직각크기, (q[1] - v[1]) / d * 직각크기))
        (ux, uy), (wx, wy) = us
        선.append(_획("polyline", [(v[0] + ux, v[1] + uy), (v[0] + ux + wx, v[1] + uy + wy), (v[0] + wx, v[1] + wy)],
                    보조굵기))
    elif 꼴 == "글":
        if _점(z.get("자리")):
            붙임 = z.get("붙임") or "가운데"
            _글(글, z.get("text") or z.get("글"), P(z["자리"]), 붙임, 종류="자유" if 붙임 == "가운데" else "점")


def _곡선표본(f, a, b, yr, sx):
    """[a, b] 를 가로 `곡선걸음`pt 간격(짝수 걸음)으로 표본, 틀 밖·정의 안 됨에서 끊은 조각들(수학 좌표)"""
    y0, y1 = yr
    여유 = 0.02 * (y1 - y0)
    n = max(2, math.ceil((b - a) * sx / 곡선걸음))
    n += n % 2
    조각들, cur = [], []
    for i in range(n + 1):
        x = a + (b - a) * i / n
        v = f(x)
        if v is None or v < y0 - 여유 or v > y1 + 여유:
            if len(cur) >= 2:
                조각들.append(cur)
            cur = []
            continue
        cur.append((x, v))
    if len(cur) >= 2:
        조각들.append(cur)
    return 조각들


def _곡선과글(z, 조각들, 점선, P, 선, 글):
    """곡선 조각들(수학 좌표) → 선 획, 곡선 글은 자리 후보와 함께 쌓음(y = f(x)·극곡선·매개곡선 같은 길)"""
    for 표본 in 조각들:
        if 점선:
            선.extend(_점선([P(p) for p in 표본]))
        else:
            선.extend(_곡선획(표본, P))
    if 조각들 and isinstance(z.get("글"), str) and z["글"].strip():
        자리 = z.get("글자리") or "끝"
        모두 = [q for c in 조각들 for q in c]
        # 명세가 고른 자리를 먼저, 그다음 곡선을 따라 끝 → 가운데 → 시작 쪽 자리들(방향 넷씩)
        if 자리 == "시작":
            첫 = [(P(조각들[0][0]), "왼위"), (P(조각들[0][0]), "왼")]
        elif 자리 == "가운데":
            첫 = [(P(모두[len(모두) // 2]), "오른위")]
        else:
            첫 = [(P(조각들[-1][-1]), "오른"), (P(조각들[-1][-1]), "오른위")]
        후보 = list(첫)
        for f in (0.85, 0.7, 0.55, 0.4, 0.25, 0.1, 1.0, 0.0):
            q = P(모두[min(len(모두) - 1, int(f * (len(모두) - 1) + 0.5))])
            후보.extend((q, b) for b in ("오른위", "오른", "오른아래", "왼위", "왼", "위", "아래", "왼아래"))
        _글(글, z["글"], 첫[0][0], 첫[0][1], 후보, "곡선")


꺾임각 = math.radians(50)   # 매개곡선 표본에서 이보다 크게 꺾이면(심장형 뾰족점) 조각을 나눠 2차 곡선이 둥글리지 않게


def _매개표본(fx, fy, a, b, xr, yr, sx, sy, n=720):
    """t ∈ [a, b] 를 잘게 표본해 틀 밖·정의 안 됨에서 끊고, 그림 위 호 길이 `곡선걸음`pt 마다 한 점으로 솎은 조각들"""
    (x0, x1), (y0, y1) = xr, yr
    ex, ey = 0.02 * (x1 - x0), 0.02 * (y1 - y0)
    날, cur = [], []
    for i in range(n + 1):
        t = a + (b - a) * i / n
        X, Y = fx(t), fy(t)
        if X is None or Y is None or not (x0 - ex <= X <= x1 + ex and y0 - ey <= Y <= y1 + ey):
            if len(cur) >= 2:
                날.append(cur)
            cur = []
            continue
        cur.append((X, Y))
    if len(cur) >= 2:
        날.append(cur)
    out = []
    for c in 날:
        조각, 쌓임 = [c[0]], 0.0
        for i in range(1, len(c)):
            p, q = c[i - 1], c[i]
            쌓임 += math.hypot((q[0] - p[0]) * sx, (q[1] - p[1]) * sy)
            if 쌓임 >= 곡선걸음 or i == len(c) - 1:
                조각.append(q)
                쌓임 = 0.0
        # 뾰족점에서 나눔: 이웃 두 걸음의 방향 차가 `꺾임각` 보다 크면 그 점에서 끊는다
        시작 = 0
        for i in range(1, len(조각) - 1):
            u = ((조각[i][0] - 조각[i - 1][0]) * sx, (조각[i][1] - 조각[i - 1][1]) * sy)
            v = ((조각[i + 1][0] - 조각[i][0]) * sx, (조각[i + 1][1] - 조각[i][1]) * sy)
            nu, nv = math.hypot(*u), math.hypot(*v)
            if nu > 0 and nv > 0 and math.acos(max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (nu * nv)))) > 꺾임각:
                if i - 시작 >= 1:
                    out.append(조각[시작:i + 1])
                시작 = i
        if len(조각) - 시작 >= 2:
            out.append(조각[시작:])
    return out


def _칠다각형(z, xr, yr, sx, sy):
    """칠 요소 → 닫힌 다각형(수학 좌표). 위·아래(x 의 식, 아래 없으면 x 축) · 오른·왼(y 의 식, 왼 없으면 y 축) ·
    극·안(θ 의 식, 안 없으면 원점). 틀 밖은 틀 끝으로 눌러 둔다. 못 그리면 []"""
    (x0, x1), (y0, y1) = xr, yr
    누름 = lambda v, lo, hi: min(hi, max(lo, v))  # noqa: E731
    if z.get("극"):
        R = 식함수(z.get("극"), 극변수)
        안 = 식함수(z.get("안"), 극변수) if z.get("안") else (lambda t: 0.0)
        if R is None or 안 is None:
            return []
        a, b = _범위(z.get("구간"), (0.0, 2 * math.pi))
        n = 96
        ts = [a + (b - a) * i / n for i in range(n + 1)]
        바깥 = [(R(t), t) for t in ts]
        속 = [(안(t), t) for t in reversed(ts)]
        pts = [(r * math.cos(t), r * math.sin(t)) for r, t in 바깥 + 속 if r is not None]
        return [(누름(x, x0, x1), 누름(y, y0, y1)) for x, y in pts]
    세로 = bool(z.get("오른"))
    큰, 작은 = ("오른", "왼") if 세로 else ("위", "아래")
    F = 식함수(z.get(큰), 세로변수 if 세로 else ("x",))
    G = 식함수(z.get(작은), 세로변수 if 세로 else ("x",)) if z.get(작은) is not None and z.get(작은) != "" else (lambda v: 0.0)
    if F is None or G is None:
        return []
    lo, hi = (y0, y1) if 세로 else (x0, x1)
    a, b = _범위(z.get("구간"), (lo, hi))
    a, b = max(a, lo), min(b, hi)
    if b <= a:
        return []
    n = max(8, math.ceil((b - a) * (sy if 세로 else sx) / 2.0))
    vs = [a + (b - a) * i / n for i in range(n + 1)]
    위쪽 = [(v, F(v)) for v in vs]
    아래쪽 = [(v, G(v)) for v in reversed(vs)]
    pts = [(v, w) for v, w in 위쪽 + 아래쪽 if w is not None]
    if 세로:
        return [(누름(w, x0, x1), v) for v, w in pts]
    return [(v, 누름(w, y0, y1)) for v, w in pts]


def _곡선획(표본, P):
    """표본 점 열 → 13점 2차 곡선 조각들(셋씩 묶어 가운데 점을 지나게). 남는 한 칸은 곧은 선"""
    q = [P(p) for p in 표본]
    out = []
    i = 0
    while i + 2 < len(q):
        out.append(_quad(q[i], q[i + 1], q[i + 2]))
        i += 2
    if i + 1 < len(q):
        out.append(_획("polyline", [q[i], q[i + 1]]))
    return out


def _표그리기(칸, 폭, 높이, 글폭, 머리행):
    열폭, _ = _표치수(칸, 글폭)
    합 = sum(열폭)
    w, h = 폭 - 2.0, 높이 - 2.0
    열폭 = [v * w / 합 for v in 열폭]
    줄높이 = h / len(칸)
    x0, y0 = 1.0, 1.0
    xs = [x0]
    for v in 열폭:
        xs.append(xs[-1] + v)
    ys = [y0 + 줄높이 * i for i in range(len(칸) + 1)]
    선 = [_획("polyline", [(x0, y0), (xs[-1], y0), (xs[-1], ys[-1]), (x0, ys[-1]), (x0, y0)])]
    for y in ys[1:-1]:
        선.append(_획("polyline", [(x0, y), (xs[-1], y)], 1.4 if 머리행 and y == ys[1] else 선굵기))
    for x in xs[1:-1]:
        선.append(_획("polyline", [(x, y0), (x, ys[-1])]))
    글 = []
    for i, r in enumerate(칸):
        for j, c in enumerate(r):
            _글(글, c, ((xs[j] + xs[j + 1]) / 2, (ys[i] + ys[i + 1]) / 2), "가운데")
    return 선, 글
