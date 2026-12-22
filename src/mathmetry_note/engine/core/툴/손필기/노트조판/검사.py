# -*- coding: utf-8 -*-
r"""노트 조판 흠 세기."""
from __future__ import annotations

import collections
import math
import re

_칸 = 3.0                  # 줄겹침: 잉크 칸 크기(pt)
_겹침칸수 = 3              # 공유 칸이 이만큼 이상이면 겹침(맞닿기만 한 획은 1~2칸)
_쪽밖틈 = 0.5              # 쪽 가장자리 반올림 오차(pt)
_되풀이창 = 3              # 같은 글을 찾을 앞 줄 수
_자리표색 = (0.8, 0.8, 0.8, 1.0)   # `조판기.placeholder` 가 `_마무리` 를 거치면 되는 색

# 한글 수식 원문 낱말이 LaTeX 로 바뀌지 않고 남은 것: 백슬래시 없는 영문 4자 이상 덩이(`costheta` `piover3` `LRARROW`).
# text·mathrm 글 안과 begin 환경 이름은 보지 않는다
_원문낱말 = re.compile(r"(?<![\\A-Za-z])([a-z]{4,}|[A-Z]{4,})(?![A-Za-z])")
_글안 = re.compile(r"\\(?:text|mathrm|mbox|operatorname)\{[^{}]*\}")
_환경 = re.compile(r"\\(begin|end)\{([A-Za-z*]+)\}")
_명령 = re.compile(r"\\([A-Za-z]+)")


def _흠(종류, 쪽, 줄, 설명):
    return {"종류": 종류, "쪽": 쪽, "줄": 줄, "설명": 설명}


def _줄들(풀이줄):
    if 풀이줄 is None:
        return []
    return list(풀이줄.get("줄", [])) if isinstance(풀이줄, dict) else list(풀이줄)


def _수식들(글):
    """`$…$` 안 글 목록과, 수식 밖 글(수식 자리는 비움)"""
    안, 밖 = [], []
    for i, 조각 in enumerate(글.split("$")):
        (안 if i % 2 else 밖).append(조각)
    return 안, "".join(밖)


# ── 없는 글자 ────────────────────────────────────────────────
def _없는글자(배치, 줄들):
    흠 = []
    자리표 = collections.defaultdict(lambda: [0, None])        # 줄 id → [개수, 쪽]
    for 쪽 in 배치.get("쪽들", []):
        for s in 쪽["획"]:
            if s.get("kind") == "rect" and not s.get("highlighter") and tuple(s.get("color") or ()) == _자리표색:
                a = 자리표[s.get("줄")]
                a[0] += 1
                a[1] = a[1] or 쪽["번호"]
    for 줄id, (n, 쪽) in 자리표.items():
        흠.append(_흠("없는글자", 쪽, 줄id, f"빈 네모로 그려진 글자 {n}개"))
    본 = {f["줄"] for f in 흠}
    글자들 = set(배치.get("없는글자") or [])
    남음 = set(글자들)
    for l in 줄들:
        if l.get("id") in 본:
            continue
        있음 = sorted(c for c in 글자들 if c in (l.get("text") or ""))
        if 있음:
            남음 -= set(있음)
            흠.append(_흠("없는글자", (배치.get("줄자리", {}).get(l.get("id")) or {}).get("쪽"), l.get("id"),
                         "글씨체에 없는 글자 " + "".join(있음)))
    if not 줄들 and not 흠:             # 대본이 없으면 어느 줄인지 모르므로 글자만
        for c in sorted(남음):
            흠.append(_흠("없는글자", None, None, f"글씨체에 없는 글자 {c}"))
    return 흠


# ── 쪽 밖 ────────────────────────────────────────────────────
def _쪽밖(배치):
    W, H = 배치["쪽크기"]
    t = _쪽밖틈
    흠 = []
    for 쪽 in 배치.get("쪽들", []):
        나감 = collections.defaultdict(int)
        for s in 쪽["획"]:
            for pc in s["pts"]:
                if any(x < -t or yy < -t or x > W + t or yy > H + t for x, yy in pc):
                    나감[s.get("줄")] += 1
        for g in 쪽.get("그림") or []:
            if g["x"] < -t or g["y"] < -t or g["x"] + g["w"] > W + t or g["y"] + g["h"] > H + t:
                나감[g.get("줄")] += 1
        for 줄id, n in 나감.items():
            흠.append(_흠("쪽밖", 쪽["번호"], 줄id, f"쪽 크기 {W:g}x{H:g} 밖으로 나간 획·그림 {n}개"))
    return 흠


# ── 줄 겹침 ──────────────────────────────────────────────────
def _줄겹침(배치):
    흠 = []
    for 쪽 in 배치.get("쪽들", []):
        칸들 = collections.defaultdict(set)
        for s in 쪽["획"]:
            if s.get("줄") is None or s.get("highlighter"):
                continue
            for pc in s["pts"]:
                pts = pc if len(pc) > 1 else list(pc) * 2
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    n = max(1, int(math.hypot(x1 - x0, y1 - y0) / (_칸 / 2)))
                    for i in range(n + 1):
                        u = i / n
                        칸들[(int((x0 + (x1 - x0) * u) // _칸), int((y0 + (y1 - y0) * u) // _칸))].add(s["줄"])
        짝 = collections.Counter()
        for ls in 칸들.values():
            if len(ls) > 1:
                ls = sorted(ls, key=str)
                for i in range(len(ls)):
                    for j in range(i + 1, len(ls)):
                        짝[(ls[i], ls[j])] += 1
        for (a, b), n in sorted(짝.items(), key=lambda kv: -kv[1]):
            if n >= _겹침칸수:
                흠.append(_흠("줄겹침", 쪽["번호"], a, f"줄 {a} 와 줄 {b} 의 글씨가 겹침({n}칸)"))
    return 흠


# ── 화살표가 글을 가로지름 ─────────────────────────────────────
def _화살겹침(배치):
    from .조판 import 글띠들
    흠 = {}
    for 쪽 in 배치.get("쪽들", []):
        for s in 쪽["획"]:
            if not s.get("화살"):
                continue
            for pc in s["pts"]:
                for (x0, y0), (x1, y1) in zip(pc, pc[1:]):
                    띠 = 글띠들(쪽["획"], min(y0, y1), max(y0, y1), (s["줄"], s["화살"]))
                    if any(a <= max(x0, x1) and b >= min(x0, x1) for a, b in 띠):
                        흠[쪽["번호"], s["줄"]] = _흠("화살겹침", 쪽["번호"], s["줄"], f"줄 {s['줄']} 의 화살표가 다른 줄 글을 가로지름")
    return list(흠.values())


# ── 옆 칸 ────────────────────────────────────────────────────
def _옆칸(배치):
    흠 = []
    for 칸 in 배치.get("옆칸") or []:
        쪽 = next((p for p in 배치.get("쪽들", []) if p["번호"] == 칸["쪽"]), None)
        if 쪽 is None:
            continue
        ids, t = set(칸.get("줄") or []), _쪽밖틈
        나감 = collections.Counter()
        상자 = None                                  # 옆 칸에 놓은 것 전체 둘레
        for s in 쪽["획"]:
            if s.get("줄") not in ids:
                continue
            for pc in s["pts"]:
                for x, yy in pc:
                    if not s.get("highlighter") and (x < 칸["왼"] - t or x > 칸["오"] + t):
                        나감[s["줄"]] += 1
                    상자 = [x, yy, x, yy] if 상자 is None else [min(상자[0], x), min(상자[1], yy), max(상자[2], x), max(상자[3], yy)]
        for g in 쪽.get("그림") or []:
            if g.get("줄") in ids and (g["x"] < 칸["왼"] - t or g["x"] + g["w"] > 칸["오"] + t):
                나감[g["줄"]] += 1
        for 줄id, n in 나감.items():
            흠.append(_흠("옆칸", 쪽["번호"], 줄id, f"옆 칸 밖으로 나간 점 {n}개"))
        if 상자 is None:
            continue
        들어옴 = collections.Counter()
        for s in 쪽["획"]:
            if s.get("줄") is None or s.get("줄") in ids or s.get("highlighter"):
                continue
            for pc in s["pts"]:
                if any(상자[0] - t <= x <= 상자[2] + t and 상자[1] - t <= yy <= 상자[3] + t for x, yy in pc):
                    들어옴[s["줄"]] += 1
        for 줄id, n in 들어옴.items():
            흠.append(_흠("옆칸", 쪽["번호"], 줄id, f"본문 획 {n}개가 옆 칸에 놓은 것 위로 들어옴"))
    return 흠


# ── 글자 겹침 ────────────────────────────────────────────────
def _선분거리(a, b):
    """두 선분 사이 거리"""
    def 점선(p, q, r):
        dx, dy = r[0] - q[0], r[1] - q[1]
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((p[0] - q[0]) * dx + (p[1] - q[1]) * dy) / L))
        return math.hypot(p[0] - q[0] - t * dx, p[1] - q[1] - t * dy)

    def 쪽(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    (p, q), (r, s) = a, b
    if 쪽(p, q, r) * 쪽(p, q, s) < 0 and 쪽(r, s, p) * 쪽(r, s, q) < 0:
        return 0.0
    return min(점선(p, r, s), 점선(q, r, s), 점선(r, p, q), 점선(s, p, q))


def 글자겹침들(배치, 틈=0.0):
    """[(쪽, 줄, 글자 이름, 글자 이름, 펜 가장자리 거리)…] 같은 줄의 다른 두 글자의 펜 가장자리가 틈 이하로 닿거나 파고든 짝.
    획에 `글자`(글자 하나마다 다른 값, (번호, 이름) 꼴)가 달려 있어야 센다. 달린 획이 없으면 빈 목록."""
    out = []
    for 쪽 in 배치.get("쪽들", []):
        글 = collections.defaultdict(list)
        for s in 쪽["획"]:
            if s.get("글자") and not s.get("highlighter"):
                for pc in s["pts"]:
                    글[(s.get("줄"), s["글자"])] += [(a, b, s["w"]) for a, b in zip(pc, pc[1:] if len(pc) > 1 else pc)]
        상 = {}
        for k, L in 글.items():
            w = max(x[2] for x in L) / 2
            P = [p for x in L for p in x[:2]]
            상[k] = (min(p[0] for p in P) - w, min(p[1] for p in P) - w, max(p[0] for p in P) + w, max(p[1] for p in P) + w)
        줄별 = collections.defaultdict(list)
        for k in 글:
            줄별[k[0]].append(k)
        for 줄id, ks in 줄별.items():
            ks.sort(key=lambda k: 상[k][0])
            for i, a in enumerate(ks):
                A = 상[a]
                for b in ks[i + 1:]:
                    B = 상[b]
                    if B[0] > A[2] + 틈:
                        break
                    if B[1] > A[3] + 틈 or B[3] < A[1] - 틈:
                        continue
                    d = min(_선분거리(x[:2], y[:2]) - (x[2] + y[2]) / 2 for x in 글[a] for y in 글[b])
                    if d <= 틈:
                        out.append((쪽["번호"], 줄id, a[1][1], b[1][1], round(d, 2)))
    return out


def _글자겹침(배치):
    return [_흠("글자겹침", 쪽, 줄id, f"줄 {줄id} 의 글자 {a} 와 {b} 의 펜이 닿거나 겹침(간격 {d}pt)")
            for 쪽, 줄id, a, b, d in 글자겹침들(배치)]


# ── 수식 찌꺼기 ──────────────────────────────────────────────
def _수식찌꺼기(배치, 줄들):
    흠 = []
    모름 = set(배치.get("모르는명령") or [])
    for l in 줄들:
        글 = l.get("text") or ""
        if l.get("kind") == "그림":
            continue
        까닭 = []
        if 글.count("$") % 2:
            까닭.append("안 닫힌 $")
        안, 밖 = _수식들(글)
        if "~" in 밖 or "`" in 밖:
            까닭.append("수식 밖 ~·백틱")
        for 식 in 안:
            괄 = 식.replace("\\{", "").replace("\\}", "")
            if 괄.count("{") != 괄.count("}"):
                까닭.append("{ } 짝 안 맞음")
            if len(re.findall(r"\\left\b", 식)) != len(re.findall(r"\\right\b", 식)):
                까닭.append("\\left·\\right 짝 안 맞음")
            열 = collections.Counter()
            for 꼴, 이름 in _환경.findall(식):
                열[이름] += 1 if 꼴 == "begin" else -1
            if any(열.values()):
                까닭.append("\\begin·\\end 짝 안 맞음")
            순 = _환경.sub("", _글안.sub("", 식))
            낱말 = _원문낱말.findall(순)
            if 낱말:
                까닭.append("한글 수식 원문 낱말 " + ",".join(sorted(set(낱말))))
            for 명 in _명령.findall(순):
                if "\\" + 명 in 모름:
                    까닭.append("모르는 명령 \\" + 명)
        if 까닭:
            흠.append(_흠("수식찌꺼기", (배치.get("줄자리", {}).get(l.get("id")) or {}).get("쪽"), l.get("id"),
                         " · ".join(dict.fromkeys(까닭))))
    return 흠


# ── 같은 줄 되풀이 ───────────────────────────────────────────
def _정규(글):
    return re.sub(r"[\s$]|\\[,;:! ]|~|`", "", 글 or "")


def _줄되풀이(배치, 줄들):
    흠 = []
    정 = [(_정규(l.get("text")), l) for l in 줄들]
    for i, (g, l) in enumerate(정):
        if len(g) < 5 or l.get("kind") == "그림":
            continue
        for j in range(max(0, i - _되풀이창), i):
            h, m = 정[j]
            if h == g and m.get("kind") != "그림" and m.get("문항") == l.get("문항"):
                흠.append(_흠("줄되풀이", (배치.get("줄자리", {}).get(l.get("id")) or {}).get("쪽"), l.get("id"),
                             f"줄 {m.get('id')} 와 같은 글이 {i - j}줄 뒤에 또 나옴"))
                break
    return 흠


def 검사(배치, 풀이줄=None) -> list[dict]:
    """배치(+대본) → 흠 목록. 풀이줄을 안 주면 배치만으로 셀 수 있는 것(쪽밖·줄겹침·자리표)만"""
    줄들 = _줄들(풀이줄)
    return (_없는글자(배치, 줄들) + _쪽밖(배치) + _줄겹침(배치) + _수식찌꺼기(배치, 줄들) + _줄되풀이(배치, 줄들)
            + _옆칸(배치) + _글자겹침(배치) + _화살겹침(배치))
