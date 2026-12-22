# -*- coding: utf-8 -*-
r"""그림 읽기: 해설지 그림 PNG → 그리기 명세 JSON."""
from __future__ import annotations

import ast
import hashlib
import io
import json
import math
import re
import time
from pathlib import Path

import 경로
import claude_api as API
from 작업 import 글읽기, 바꿔쓰기

설정열쇠 = "손필기_그림다시그리기"
작업열쇠 = "그림다시그리기"
기본켬 = True
신뢰문턱 = 0.6
요소최대 = 40
글최대 = 20
긴변 = 800                      # 보내는 그림 긴 변(px)
여유 = 0.1                      # 틀 범위를 양쪽으로 10%씩(= 1.2배) 넓혀 좌표를 본다
최대출력 = 16000
종류들 = ("좌표그래프", "도형", "수직선", "표", "벤", "기타")
꼴들 = ("곡선", "선분", "점", "원", "호", "다각형", "빗금", "직각", "글", "표", "극곡선", "매개곡선", "칠", "구간")
끝들 = ("없음", "열림", "닫힘")       # 수직선 구간 끝(평평 응답 `수` 셋째·넷째 칸은 0·1·2)
극변수 = ("t", "theta", "θ", "x")
매개변수 = ("t", "theta", "θ")
붙임들 = ("위", "아래", "왼", "오른", "왼위", "오른위", "왼아래", "오른아래")
글자리들 = ("끝", "처음", "가운데")
글자토큰배 = 0.72
지침토큰배 = 1.2
스키마토큰 = 962
그림출력어림 = {"claude-opus-5-5": 1650, "claude-sonnet-5-5": 750}
기본출력어림 = 1650

_수 = {"type": "number"}
_점 = {"type": "array", "items": _수}
_점들 = {"type": "array", "items": _점}
_글 = {"type": "string"}
_참 = {"type": "boolean"}
요소스키마 = {"type": "object", "properties": {
    "꼴": {"type": "string", "enum": list(꼴들)}, "점": _점들, "수": _점, "식": _글, "글": _글,
    "자리말": {"type": "string", "enum": list(dict.fromkeys(붙임들 + 글자리들))},
    "점선": _참, "화살": _참, "채움": _참, "닫힘": _참,
    "칸": {"type": "array", "items": {"type": "array", "items": _글}}, "머리행": _참},
    "required": ["꼴", "점", "수", "식", "글", "자리말", "점선", "화살", "채움", "닫힘", "칸", "머리행"],
    "additionalProperties": False}


def 펴기(v: dict) -> dict:
    if not isinstance(v, dict) or not any(k in v for k in ("수", "자리말")):
        return v
    꼴, 점, 수 = v.get("꼴"), v.get("점") if isinstance(v.get("점"), list) else [], v.get("수")
    수 = 수 if isinstance(수, list) else []
    if len(점) == 2 and all(_수인가(p) for p in 점):   # 점 하나를 `[x, y]` 로 평평하게 씀
        점 = [점]
    첫 = 점[0] if 점 else None
    글 = v.get("글") or None
    if 꼴 == "곡선":
        return {"꼴": 꼴, "식": v.get("식"), "구간": 수[:2] or None, "점선": v.get("점선"), "글": 글, "글자리": v.get("자리말")}
    if 꼴 == "선분":
        return {"꼴": 꼴, "점": 점, "점선": v.get("점선"), "화살": v.get("화살")}
    if 꼴 == "점":
        return {"꼴": 꼴, "자리": 첫, "채움": v.get("채움"), "글": 글, "붙임": v.get("자리말")}
    if 꼴 == "원":
        return {"꼴": 꼴, "중심": 첫, "반지름": 수[0] if 수 else None}
    if 꼴 == "호":
        return {"꼴": 꼴, "중심": 첫, "반지름": 수[0] if 수 else None, "각": 수[1:3] or None}
    if 꼴 == "다각형":
        return {"꼴": 꼴, "점": 점, "닫힘": v.get("닫힘")}
    if 꼴 == "빗금":
        return {"꼴": 꼴, "점": 점}
    if 꼴 == "직각":
        return {"꼴": 꼴, "꼭짓점": 첫, "변": 점[1:3]}
    if 꼴 == "글":
        return {"꼴": 꼴, "text": v.get("글"), "자리": 첫}
    if 꼴 == "표":
        return {"꼴": 꼴, "칸": v.get("칸"), "머리행": v.get("머리행")}
    식들 = [s.strip() for s in (v.get("식") or "").split(";")] if isinstance(v.get("식"), str) else []
    if 꼴 == "극곡선":
        return {"꼴": 꼴, "식": v.get("식"), "구간": 수[:2] or None, "점선": v.get("점선"), "글": 글, "글자리": v.get("자리말")}
    if 꼴 == "매개곡선":
        return {"꼴": 꼴, "x": 식들[0] if 식들 else None, "y": 식들[1] if len(식들) > 1 else None, "구간": 수[:2] or None,
                "점선": v.get("점선"), "글": 글, "글자리": v.get("자리말")}
    if 꼴 == "칠":
        큰, 작은 = {"y": ("오른", "왼"), "극": ("극", "안")}.get(_칠기준(식들), ("위", "아래"))
        return {"꼴": 꼴, 큰: 식들[0] if 식들 else None, 작은: 식들[1] if len(식들) > 1 and 식들[1] else None,
                "구간": 수[:2] or None}
    if 꼴 == "구간":
        끝 = [끝들[int(k)] if _수인가(k) and int(k) in (0, 1, 2) else "없음" for k in 수[2:4]]
        return {"꼴": 꼴, "구간": 수[:2] or None, "끝": (끝 + ["없음", "없음"])[:2], "글": 글}
    return v


def _변수들(식: str) -> set[str]:
    try:
        트리 = ast.parse(식.replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError):
        return set()
    부름 = {n.func.id for n in ast.walk(트리) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return {n.id for n in ast.walk(트리) if isinstance(n, ast.Name)} - 부름 - set(_상수)


def _칠기준(식들: list[str]) -> str:
    """평평 칠의 식에 든 변수로 기준을 가른다: y 만 → "y", θ·t → "극", 그 밖 → "x" """
    이름 = set().union(*(_변수들(s) for s in 식들 if s)) if 식들 else set()
    if 이름 == {"y"}:
        return "y"
    if 이름 and 이름 <= {"t", "theta", "θ"}:
        return "극"
    return "x"


명세스키마 = {
    "type": "object",
    "properties": {
        "종류": {"type": "string", "enum": list(종류들)},
        "신뢰": _수,
        "틀": {"type": "object", "properties": {"x": _점, "y": _점, "폭비": _수},
              "required": ["x", "y", "폭비"], "additionalProperties": False},
        "축": {"type": "object", "properties": {
            "x이름": _글, "y이름": _글, "원점": _글,
            "눈금": {"type": "array", "items": {"type": "object", "properties": {
                "축": {"type": "string", "enum": ["x", "y"]}, "값": _수, "글": _글},
                "required": ["축", "값", "글"], "additionalProperties": False}}},
            "required": ["x이름", "y이름", "원점", "눈금"], "additionalProperties": False},
        "요소": {"type": "array", "items": 요소스키마},
    },
    "required": ["종류", "신뢰", "틀", "축", "요소"],
    "additionalProperties": False,
}


def _S():
    from 툴.손필기 import 손풀이 as S
    return S


def _P():
    from 툴.손필기 import 파이프라인 as P
    return P


# ───────────────────────────────────────────── 지침 · 옵션
def 지침() -> str:
    return Path(경로.자료("core", "툴", "손필기", "지침", "그림읽기.md")).read_text("utf-8")


def 지침열쇠() -> str:
    return hashlib.sha1(지침().encode("utf-8")).hexdigest()


def 켜짐(w) -> bool:
    """해설지 작업이고 옵션이 켜졌나. 작업.json 「그림다시그리기」 가 있으면 그것, 없으면 설정, 없으면 기본 켬."""
    if w is None or not _S().해설지(w):
        return False
    i = getattr(w, "정보", None) or {}
    if isinstance(i.get(작업열쇠), bool):
        return i[작업열쇠]
    v = _P()._앱설정().get(설정열쇠)
    return v if isinstance(v, bool) else 기본켬


# ───────────────────────────────────────────── 식 평가기
_함수 = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "exp": math.exp, "log": math.log, "sqrt": math.sqrt,
        "abs": abs}
_상수 = {"pi": math.pi, "e": math.e}
_연산 = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a ** b}


def _짓기(n, 이름들=("x",)):
    """ast 노드 → (x → 값) 함수. 허용하지 않는 노드면 ValueError. 변수 이름은 `이름들` 가운데 아무것."""
    if isinstance(n, ast.Expression):
        return _짓기(n.body, 이름들)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
        v = float(n.value)
        return lambda x: v
    if isinstance(n, ast.Name):
        if n.id in 이름들:
            return lambda x: x
        if n.id in _상수:
            v = _상수[n.id]
            return lambda x: v
        raise ValueError(n.id)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        f = _짓기(n.operand, 이름들)
        return (lambda x: -f(x)) if isinstance(n.op, ast.USub) else f
    if isinstance(n, ast.BinOp) and type(n.op) in _연산:
        a, b, op = _짓기(n.left, 이름들), _짓기(n.right, 이름들), _연산[type(n.op)]
        return lambda x: op(a(x), b(x))
    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _함수 and len(n.args) == 1
            and not n.keywords):
        f, a = _함수[n.func.id], _짓기(n.args[0], 이름들)
        return lambda x: f(a(x))
    raise ValueError(type(n).__name__)


def 식함수(식: str, 이름들=("x",)):
    """명세 `식`(x 하나의 파이썬 식) → 실수 함수(정의 밖·복소수·넘침은 nan). `^` 는 거듭제곱으로 읽는다.
    허용: 수, x, pi, e, + - * / **, 단항 ±, sin cos tan exp log sqrt abs(인자 하나). 그 밖이면 None.
    극곡선·매개곡선·칠은 변수 이름이 다르다(`이름들` = 극변수·매개변수·("y",))."""
    if not isinstance(식, str) or not 식.strip() or len(식) > 300:
        return None
    try:
        f = _짓기(ast.parse(식.replace("^", "**"), mode="eval"), tuple(이름들))
    except (SyntaxError, ValueError, RecursionError):
        return None

    def 값(x: float) -> float:
        try:
            v = f(float(x))
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            return math.nan
        return v if isinstance(v, float) and math.isfinite(v) else (float(v) if isinstance(v, int) else math.nan)
    return 값


# ───────────────────────────────────────────── 글 대조
_식 = re.compile(r"\$([^$]*)\$")
_수명령 = re.compile(r"\\(?:frac|sqrt|pi|infty|cdot)(?![A-Za-z])")


def _수글(k: str) -> bool:
    """수만으로 된 글인가(`3`·`-2`·`\\frac{1}{2}`·`2\\pi`·`(0,1)`·`\\sqrt{3}`). 지어낼 뜻이 없어 대조하지 않는다."""
    return bool(k) and not re.sub(r"[-+0-9.,()/{}\s]", "", _수명령.sub("", k))


_한글자 = re.compile(r"^(?:\\overline)?[A-Za-z](?:'{1,2}|_[A-Za-z0-9]{1,2}|_\{?[A-Za-z0-9]{1,3}\}?)?$")


def _근거(설명: str, 식들: list[str]) -> tuple[str, str]:
    """(식 열쇠를 이어 붙인 글, 날 글). 그림 설명 글과 해설 식 목록 전체."""
    S = _S()
    날 = " ".join([설명 or ""] + list(식들 or []))
    열쇠 = "".join(S.식열쇠(m.group(1)) for m in _식.finditer(날))
    열쇠 += S.식열쇠(_식.sub(" ", 설명 or ""))           # 설명 글은 `$` 없이 식을 쓰기도 한다(y=2^x)
    return 열쇠, 날


_이름식 = re.compile(r"^(?:[A-Za-z](?:_\{?[A-Za-z0-9]{1,2}\}?)?(?:\([A-Za-z]\))?|\\[a-z]+)$")


def _곡선이름(k: str, 열쇠: str) -> bool:
    """곡선 라벨 `r=4\\cos^2\\theta`·`y=f(x)` 꼴: 등호 하나에 왼쪽이 이름 하나(`r`·`y`·`f(x)`·`\\theta`)이고 오른쪽 식이
    근거에 있으면 둔다. 해설은 그 식을 `1+\\tan\\theta=4\\cos^2\\theta` 처럼 다른 식과 이어서만 쓰기도 한다"""
    if k.count("=") != 1:
        return False
    앞, 뒤 = k.split("=")
    if not _이름식.match(앞) or len(뒤) < 3 or _수글(뒤):
        return False
    return 뒤 in 열쇠 or _느슨(뒤) in _느슨(열쇠)


def _느슨(k: str) -> str:
    return re.sub(r"[\\_^]", "", k)


def 글맞나(글: str, 근거: tuple[str, str]) -> bool:
    """그림 글이 근거(설명·해설 식)에 있나. 점 이름 한 글자(`A`·`A_n`·`P'`)와 수(`3`·`\\frac{1}{2}`·`-\\pi`)는 둔다.
    `$…$` 조각마다 식 열쇠로 본다. `$` 밖 글(한글 낱말)은 근거 날 글에 그대로 있어야 한다."""
    S = _S()
    열쇠, 날 = 근거
    for m in _식.finditer(글):
        k = S.식열쇠(m.group(1))
        if not k or _한글자.match(k) or _수글(k):
            continue
        # `y=f(x)` 처럼 식 둘을 이은 글은 등호 조각이 저마다 있으면 둔다(`손풀이.실렸나` 와 같은 규칙).
        # 설명 글은 `$` 없이 `log_2 x` 처럼 쓰기도 해서 `\`·`_`·`^` 를 뺀 느슨한 열쇠로 한 번 더 본다
        if not (S.실렸나(k, 열쇠) or S.실렸나(_느슨(k), _느슨(열쇠)) or _곡선이름(k, 열쇠)):
            return False
    밖 = _식.sub(" ", 글).strip()
    for 낱 in re.findall(r"[가-힣]+", 밖):
        if 낱 not in 날:
            return False
    남 = re.sub(r"[가-힣\s]+", "", 밖)
    if 남 and not (_한글자.match(남) or _수글(S.식열쇠(남)) or S.식열쇠(남) in 열쇠):
        return False
    return True


# ───────────────────────────────────────────── 정리(검증)
def _수인가(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _범위(v) -> tuple[float, float] | None:
    if isinstance(v, list) and len(v) == 2 and all(map(_수인가, v)) and v[0] < v[1]:
        return float(v[0]), float(v[1])
    return None


def _점(v) -> list[float] | None:
    return [float(v[0]), float(v[1])] if isinstance(v, list) and len(v) == 2 and all(map(_수인가, v)) else None


def _틀(d: dict, 종류: str) -> dict | None:
    t = d.get("틀") if isinstance(d.get("틀"), dict) else {}
    x, y = _범위(t.get("x")), _범위(t.get("y"))
    if not x or not y:
        if 종류 in ("좌표그래프", "수직선"):
            return None
        x, y = x or (0.0, 100.0), y or (0.0, 100.0)
    폭비 = t.get("폭비")
    if not _수인가(폭비) or not 0.2 <= 폭비 <= 5:
        폭비 = max(0.3, min(3.0, (x[1] - x[0]) / (y[1] - y[0])))
    return {"x": list(x), "y": list(y), "폭비": round(float(폭비), 4)}


def 정리(data, 설명: str = "", 식들: list[str] | None = None, 기록: dict | None = None) -> dict | None:
    """모델 응답 → 검증한 명세 또는 None. 기록(dict)을 주면 {"까닭", "뺀요소", "뺀글"} 을 채운다.
    1 종류 기타·신뢰 < 0.6 → None. 2 요소마다 좌표가 틀의 1.2배 안·식 평가 가능·점 개수·반지름 > 0, 어긋난 요소는 뺀다.
    3 글이 근거(설명·해설 식)에 없으면 그 글을 뺀다(점 이름 한 글자·수는 둔다). 요소 40·글 20 넘으면 None.
    남은 요소 2개 미만(표 하나는 됨)·곡선이 있었는데 다 빠짐 → None."""
    기록 = 기록 if 기록 is not None else {}
    기록.update(까닭="", 뺀요소=0, 뺀글=0)

    def 실패(까닭):
        기록["까닭"] = 까닭
        return None
    if not isinstance(data, dict):
        return 실패("응답이 JSON 개체가 아님")
    종류 = data.get("종류")
    if 종류 not in 종류들 or 종류 == "기타":
        return 실패("종류 기타")
    신뢰 = data.get("신뢰")
    if not _수인가(신뢰) or 신뢰 < 신뢰문턱:
        return 실패(f"신뢰 {신뢰}")
    틀 = _틀(data, 종류)
    if 틀 is None:
        return 실패("틀 범위 없음")
    날요소 = [펴기(v) for v in data.get("요소") or [] if isinstance(v, dict)]
    if len(날요소) > 요소최대:
        return 실패(f"요소 {len(날요소)}개")
    근거 = _근거(설명, 식들 or [])
    (x0, x1), (y0, y1) = 틀["x"], 틀["y"]
    dx, dy = (x1 - x0) * 여유, (y1 - y0) * 여유

    def 안(p) -> bool:
        return p is not None and x0 - dx <= p[0] <= x1 + dx and y0 - dy <= p[1] <= y1 + dy

    def 점들(v, 최소) -> list[list[float]] | None:
        ps = [_점(p) for p in v] if isinstance(v, list) else []
        return ps if len(ps) >= 최소 and all(안(p) for p in ps) else None

    글수 = [0]

    def 글거르기(t) -> str | None:
        if not isinstance(t, str) or not t.strip():
            return None
        t = t.strip()
        if not 글맞나(t, 근거):
            기록["뺀글"] += 1
            return None
        글수[0] += 1
        return t

    def 하나(v) -> dict | None:
        꼴 = v.get("꼴")
        if 꼴 == "곡선":
            f = 식함수(v.get("식"))
            구간 = _범위(v.get("구간")) or (x0, x1)
            구간 = (max(구간[0], x0 - dx), min(구간[1], x1 + dx))
            if f is None or 구간[0] >= 구간[1]:
                return None
            값들 = [f(구간[0] + (구간[1] - 구간[0]) * i / 40) for i in range(41)]
            if not any(math.isfinite(y) and y0 - dy <= y <= y1 + dy for y in 값들):
                return None
            return {"꼴": 꼴, "식": v["식"].replace("^", "**"), "구간": list(구간), "점선": bool(v.get("점선")),
                    "글": 글거르기(v.get("글")), "글자리": v.get("글자리") if v.get("글자리") in 글자리들 else "끝"}
        if 꼴 == "선분":
            ps = 점들(v.get("점"), 2)
            return ps and {"꼴": 꼴, "점": ps, "점선": bool(v.get("점선")), "화살": bool(v.get("화살"))}
        if 꼴 == "점":
            p = _점(v.get("자리"))
            return {"꼴": 꼴, "자리": p, "채움": bool(v.get("채움")), "글": 글거르기(v.get("글")),
                    "붙임": v.get("붙임") if v.get("붙임") in 붙임들 else "오른위"} if 안(p) else None
        if 꼴 in ("원", "호"):
            c, r = _점(v.get("중심")), v.get("반지름")
            if not 안(c) or not _수인가(r) or r <= 0 or r > 2 * max(x1 - x0, y1 - y0):
                return None
            out = {"꼴": 꼴, "중심": c, "반지름": float(r)}
            if 꼴 == "호":
                각 = _점(v.get("각"))
                if 각 is None or 각[0] == 각[1]:
                    return None
                out["각"] = 각
            return out
        if 꼴 in ("다각형", "빗금"):
            ps = 점들(v.get("점"), 3)
            return ps and dict({"꼴": 꼴, "점": ps}, **({"닫힘": v.get("닫힘") is not False} if 꼴 == "다각형" else {}))
        if 꼴 == "직각":
            p, 변 = _점(v.get("꼭짓점")), 점들(v.get("변"), 2)
            return {"꼴": 꼴, "꼭짓점": p, "변": 변[:2]} if 안(p) and 변 else None
        if 꼴 == "글":
            p, t = _점(v.get("자리")), 글거르기(v.get("text"))
            return {"꼴": 꼴, "text": t, "자리": p} if 안(p) and t else None
        if 꼴 == "표":
            칸 = v.get("칸")
            if not isinstance(칸, list) or not 칸 or not all(isinstance(r, list) and r for r in 칸):
                return None
            행들 = [[(t.strip() if isinstance(t, str) else "") for t in r] for r in 칸]
            for r in 행들:                         # 표 칸 글은 글 상한에 안 센다(칸 수가 많아도 표 하나)
                for i, t in enumerate(r):
                    if t and not 글맞나(t, 근거):
                        기록["뺀글"] += 1
                        r[i] = ""
            if not any(t for r in 행들 for t in r):
                return None
            return {"꼴": 꼴, "칸": 행들, "머리행": bool(v.get("머리행"))}
        if 꼴 in ("극곡선", "매개곡선"):
            구간 = _범위(v.get("구간")) or ((0.0, 2 * math.pi) if 꼴 == "극곡선" else None)
            if 구간 is None or 구간[1] - 구간[0] > 8 * math.pi:
                return None
            if 꼴 == "극곡선":
                r = 식함수(v.get("식"), 극변수)
                if r is None:
                    return None
                fx = lambda t: r(t) * math.cos(t)  # noqa: E731
                fy = lambda t: r(t) * math.sin(t)  # noqa: E731
                식칸 = {"식": v["식"].replace("^", "**")}
            else:
                fx, fy = 식함수(v.get("x"), 매개변수), 식함수(v.get("y"), 매개변수)
                if fx is None or fy is None:
                    return None
                식칸 = {"x": v["x"].replace("^", "**"), "y": v["y"].replace("^", "**")}
            ts = [구간[0] + (구간[1] - 구간[0]) * i / 80 for i in range(81)]
            if not any(안((fx(t), fy(t))) for t in ts if math.isfinite(fx(t)) and math.isfinite(fy(t))):
                return None
            return {"꼴": 꼴, **식칸, "구간": list(구간), "점선": bool(v.get("점선")), "글": 글거르기(v.get("글")),
                    "글자리": v.get("글자리") if v.get("글자리") in 글자리들 else "끝"}
        if 꼴 == "칠":
            if v.get("극"):
                쌍, 이름, lo, hi = ("극", "안"), 극변수, None, None
            elif v.get("오른"):
                쌍, 이름, lo, hi = ("오른", "왼"), ("y",), y0 - dy, y1 + dy
            else:
                쌍, 이름, lo, hi = ("위", "아래"), ("x",), x0 - dx, x1 + dx
            out = {"꼴": 꼴}
            for i, k in enumerate(쌍):
                s = v.get(k)
                if i and (s is None or s == ""):
                    continue
                if 식함수(s, 이름) is None:
                    return None
                out[k] = s.replace("^", "**")
            구간 = _범위(v.get("구간")) or ((0.0, 2 * math.pi) if lo is None else (lo, hi))
            if lo is not None:
                구간 = (max(구간[0], lo), min(구간[1], hi))
            if 구간[0] >= 구간[1]:
                return None
            out["구간"] = list(구간)
            return out
        if 꼴 == "구간":
            구간 = _범위(v.get("구간"))
            if 구간 is None or 구간[1] <= x0 or 구간[0] >= x1:
                return None
            끝 = v.get("끝") if isinstance(v.get("끝"), list) and len(v.get("끝")) == 2 else ["없음", "없음"]
            return {"꼴": 꼴, "구간": list(구간), "끝": [k if k in 끝들 else "없음" for k in 끝], "글": 글거르기(v.get("글"))}
        return None

    요소 = []
    for v in 날요소:
        z = 하나(v)
        if z:
            요소.append(z)
        else:
            기록["뺀요소"] += 1
    if 글수[0] > 글최대:
        return 실패(f"글 {글수[0]}개")
    곡선있었나 = any(v.get("꼴") == "곡선" for v in 날요소)
    if 곡선있었나 and not any(z["꼴"] == "곡선" for z in 요소):
        return 실패("곡선 식을 하나도 못 그림")
    # 표 하나, 수직선 구간 하나, 극곡선·매개곡선 하나는 혼자서도 그림이 된다
    if len(요소) < 2 and not any(z["꼴"] in ("표", "구간", "극곡선", "매개곡선") for z in 요소):
        return 실패(f"남은 요소 {len(요소)}개")
    축 = None
    if isinstance(data.get("축"), dict) and 종류 in ("좌표그래프", "수직선"):
        a = data["축"]
        눈금 = []
        for t in a.get("눈금") or []:
            if not isinstance(t, dict) or t.get("축") not in ("x", "y") or not _수인가(t.get("값")):
                continue
            lo, hi = (x0 - dx, x1 + dx) if t["축"] == "x" else (y0 - dy, y1 + dy)
            if not lo <= t["값"] <= hi:
                continue
            글 = 글거르기(t.get("글")) or ""
            눈금.append({"축": t["축"], "값": float(t["값"]), "글": 글})
        축 = {k: (a.get(k) if isinstance(a.get(k), str) else "") for k in ("x이름", "y이름", "원점")}
        축["눈금"] = 눈금
    return {"종류": 종류, "신뢰": round(float(신뢰), 3), "틀": 틀, "축": 축, "요소": 요소}


# ───────────────────────────────────────────── 그림 목록
def 해시(path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()[:16]


def 그림들(w) -> list[dict]:
    """해설지 원문의 그림 줄 가운데 `그림파일` 이 실제로 있는 것. 같은 파일은 한 번만.
    설명 = 그림 줄 text, 식들 = 그 문항 다른 줄의 `$…$` 식(점 이름·식 대조 근거)."""
    S = _S()
    out, 본 = [], set()
    for 번호, 원문 in S.문항들(w):
        식들 = [m.group(0) for x in 원문 if x.get("kind") != "그림" for m in _식.finditer(x.get("text") or "")]
        for x in 원문:
            f = x.get("그림파일") if x.get("kind") == "그림" else None
            p = (w.폴더 / f) if f else None
            if not p or not p.is_file() or f in 본:
                continue
            본.add(f)
            out.append({"파일": f, "해시": 해시(p), "설명": x.get("text") or "", "식들": 식들, "문항": 번호})
    return out


def 원문열쇠(g: dict) -> str:
    return hashlib.sha1(json.dumps([g["해시"], g["설명"], g["식들"]], ensure_ascii=False).encode("utf-8")).hexdigest()


def 명세경로(w, 해시값: str) -> Path:
    return w.폴더 / "그림" / f"명세_{해시값}.json"


def 기록(w, 해시값: str) -> dict | None:
    p = 명세경로(w, 해시값)
    try:
        return json.loads(글읽기(p)) if p.is_file() else None
    except ValueError:
        return None


def 남은그림(w) -> list[dict]:
    """읽을 그림: 기록이 없거나 원문(설명·식)이 바뀐 것. 옵션이 꺼졌으면 없음."""
    if not 켜짐(w):
        return []
    out = []
    for g in 그림들(w):
        d = 기록(w, g["해시"])
        if not d or d.get("원문열쇠") != 원문열쇠(g):
            out.append(g)
    return out


# ───────────────────────────────────────────── 요청 · 가짜
def 줄인png(path) -> tuple[bytes, tuple[int, int]]:
    """그림을 긴 변 `긴변` 이하로 줄인 png(투명은 흰 바탕에) 바이트와 크기."""
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            바탕 = Image.new("RGB", im.size, "white")
            바탕.paste(im, mask=im.split()[-1])
            im = 바탕
        else:
            im = im.convert("RGB")
        s = 긴변 / max(im.size)
        if s < 1:
            im = im.resize((max(1, round(im.size[0] * s)), max(1, round(im.size[1] * s))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue(), im.size


def 줄인크기(path) -> tuple[int, int]:
    try:
        from PIL import Image
        with Image.open(path) as im:
            w_, h_ = im.size
    except Exception:  # noqa: BLE001
        return 긴변, 긴변 * 3 // 4
    s = min(1.0, 긴변 / max(w_, h_))
    return max(1, round(w_ * s)), max(1, round(h_ * s))


def 글내용(g: dict) -> str:
    return ("그림 설명: " + (g.get("설명") or "(없음)") + "\n해설 식 목록: "
            + json.dumps(g.get("식들") or [], ensure_ascii=False))


def 요청(w, g: dict) -> dict:
    png, _ = 줄인png(w.폴더 / g["파일"])
    m, e = _S().모델(w)
    return {"지침": 지침(), "내용": [API.그림블록(png), {"type": "text", "text": 글내용(g)}], "모델": m, "effort": e}


def 시험응답경로(w, 해시값: str) -> Path:
    return w.폴더 / "시험응답" / f"그림_{해시값}.json"


# ───────────────────────────────────────────── 읽기
def 하나읽기(w, g: dict) -> dict | None:
    """그림 하나를 읽어 기록을 남기고 명세(또는 None)를 돌려준다. 시험 모드에 준비된 응답이 없으면 부르지 않고 None(기록 없음)."""
    준비 = 시험응답경로(w, g["해시"])
    if API.시험모드() and not 준비.is_file():
        return None
    r = 요청(w, g)
    응 = API.부르기(r["지침"], r["내용"], 모델=r["모델"], effort=r["effort"], 최대출력=최대출력, 스키마=명세스키마,
                  작업=w.이름, 용도="그림읽기", 가짜=lambda: 준비.read_text("utf-8"))
    if not 응.가짜:
        캐시적기(r["모델"])
    try:
        응답 = 응.json()
    except ValueError:
        응답 = None
    b = {}
    명세 = 정리(응답, g["설명"], g["식들"], b)
    d = {"해시": g["해시"], "파일": g["파일"], "원문열쇠": 원문열쇠(g), "_지침열쇠": 지침열쇠(), "모델": 응.모델,
         "가짜": 응.가짜, "달러": round(응.달러, 6), "사용": 응.사용, "응답": 응답, "명세": 명세, **b}
    p = 명세경로(w, g["해시"])
    p.parent.mkdir(exist_ok=True)
    바꿔쓰기(p, json.dumps(d, ensure_ascii=False, indent=1))
    return 명세


def 읽기(w, 진행=None, 일꾼: int = 0) -> list[str]:
    """안 읽은 그림을 읽는다(옵션 켜진 해설지만). 진행(끝난 수, 전체, None). 실패 까닭 목록(키 문제는 예외로 올림). 검증 실패는 기록에 남겨 다시 안 부른다(원본 그대로)."""
    from 툴.한글변환 import 파이프라인 as HP
    남은 = 남은그림(w)
    if not 남은:
        return []
    전체 = len(그림들(w))
    끝 = 전체 - len(남은)
    if 진행:
        진행(끝, 전체, 진행표)
    차례 = {i: g for i, g in enumerate(남은, 1)}
    return HP._쪽마다(lambda w_, i: 하나읽기(w_, 차례[i]), w, list(차례), 끝, 전체,
                    (lambda a, b, _p: 진행(a, b, 진행표)) if 진행 else None, 일꾼)


진행표 = "그림"        # 진행(끝, 전체, 진행표): 창이 「그림 다시 그리는 중」 으로 알아보는 표(손풀이 진행과 구별)


def _보류경로(w) -> Path:
    return w.폴더 / "그림" / "원본으로.json"


def 보류(w) -> set[str]:
    """확인 걸음에서 「원본으로」 고른 그림 파일 이름들(호출 없음, 명세 기록은 그대로)."""
    try:
        return set(json.loads(글읽기(_보류경로(w))))
    except (OSError, ValueError, TypeError):
        return set()


def 붙이기(w, 줄들: list[dict]) -> None:
    """그림 줄(`그림파일` 이 있는 것)에 읽은 명세가 있으면 `그림명세` 를 단다. 옵션이 꺼졌거나 실패면 떼어 둔다.
    `그림명세_보류`가 있는 줄은 건드리지 않는다."""
    켬 = 켜짐(w)
    원본 = 보류(w)
    for z in 줄들:
        if z.get("kind") != "그림" or "그림명세_보류" in z or not z.get("그림파일"):
            continue                    # 그림파일 없는 줄의 명세는 손풀이 모델이 낸 그림·표라 그대로 둔다
        if z.get("그림파일") in 원본:
            z.pop("그림명세", None)
            continue
        명세 = None
        f = z.get("그림파일")
        if 켬 and f and (w.폴더 / f).is_file():
            d = 기록(w, 해시(w.폴더 / f))
            명세 = (d or {}).get("명세")
        if 명세:
            z["그림명세"] = 명세
        else:
            z.pop("그림명세", None)


# ───────────────────────────────────────────── 예상
def _캐시열쇠(모델: str) -> str:
    return "그림:" + 모델


def 캐시적기(모델: str) -> None:
    try:
        p = Path(_P()._캐시기록경로())
        옛 = json.loads(글읽기(p)) if p.is_file() else {}
        옛[_캐시열쇠(모델)] = {"지침": 지침열쇠(), "때": time.time()}
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(옛, ensure_ascii=False), "utf-8")
    except (OSError, ValueError):
        pass


def 캐시살았나(모델: str) -> bool:
    try:
        r = json.loads(Path(_P()._캐시기록경로()).read_text("utf-8")).get(_캐시열쇠(모델)) or {}
    except (OSError, ValueError):
        return False
    return r.get("지침") == 지침열쇠() and 0 <= time.time() - float(r.get("때") or 0) < _P().캐시살이


def 그림토큰(path) -> int:
    w_, h_ = 줄인크기(path)
    return int(w_ * h_ / 750)


def 예상(w) -> float:
    남은 = 남은그림(w)
    if not 남은:
        return 0.0
    m, _ = _S().모델(w)
    p = API.가격.get(m) or API.가격[API.검수모델]
    지침토큰 = int(len(지침()) * 지침토큰배) + 스키마토큰
    살았나 = 캐시살았나(m)
    출력 = 그림출력어림.get(m, 기본출력어림)
    달러 = 0.0
    for n, g in enumerate(남은):
        입력 = 그림토큰(w.폴더 / g["파일"]) + int(len(글내용(g)) * 글자토큰배) + 30
        달러 += (입력 * p[0] + 지침토큰 * (p[2] if n or 살았나 else p[1]) + 출력 * p[3]) / 1e6
    return 달러
