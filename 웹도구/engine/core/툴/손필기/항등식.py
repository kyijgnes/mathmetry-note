# -*- coding: utf-8 -*-
r"""설명 글의 식이 「늘 참인 식」인가: `\sin^{2}x+\cos^{2}x=1` · `a\ln b=\ln b^{a}` · `|\sin n|\le 1`."""
from __future__ import annotations

import math
import random
import re

값수, 최소값수 = 60, 12
_간격 = re.compile(r"\\(?:left|right|displaystyle|textstyle|limits|quad|qquad)(?![A-Za-z])|\\[,;:! ]|~")
_토큰 = re.compile(r"\s*(\\[A-Za-z]+|\d+(?:\.\d+)?|[A-Za-z]|[-+*/^=<>(){}\[\]|!'_,]|.)", re.S)
_관계 = {"=": "=", "<": "<", ">": ">", r"\le": "≤", r"\leq": "≤", r"\ge": "≥", r"\geq": "≥", "≤": "≤", "≥": "≥"}
_함수 = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
       "sec": lambda x: 1 / math.cos(x), "csc": lambda x: 1 / math.sin(x), "cot": lambda x: 1 / math.tan(x),
       "ln": math.log, "exp": math.exp}
_그리스 = {"alpha", "beta", "gamma", "theta", "phi", "varphi", "rho", "omega", "lambda", "mu", "tau"}
_곱 = {r"\cdot", r"\times", "*"}
_숨은 = "_숨은"                                  # `\sin^2+\cos^2=1` 처럼 안 적은 각


class 모름(Exception):
    pass


class _읽개:
    """재귀 하향으로 식을 읽어 `값(변수들) -> 수` 로. 못 읽는 꼴은 `모름`."""

    def __init__(self, 글: str):
        self.낱 = [t for t in _토큰.findall(_간격.sub(" ", 글)) if t.strip()]
        self.i, self.변수, self.막대 = 0, set(), 0

    def 봄(self) -> str:
        return self.낱[self.i] if self.i < len(self.낱) else ""

    def 받기(self, 바람: str = "") -> str:
        t = self.봄()
        if not t or (바람 and t != 바람):
            raise 모름(t)
        self.i += 1
        return t

    def 합(self):
        음 = False
        if self.봄() in ("-", "+"):
            음 = self.받기() == "-"
        첫 = self.곱()
        항들 = [(-1 if 음 else 1, 첫)]
        while self.봄() in ("+", "-"):
            부호 = 1 if self.받기() == "+" else -1
            항들.append((부호, self.곱()))
        return lambda v: sum(s * f(v) for s, f in 항들)

    def _인수시작(self) -> bool:
        t = self.봄()
        if t == "|":
            return self.막대 == 0
        return bool(t) and (t in ("(", "{") or t[0].isdigit() or (len(t) == 1 and t.isascii() and t.isalpha())
                            or (t[0] == "\\" and (t[1:] in _함수 or t[1:] in _그리스 or t[1:] in ("pi", "frac", "dfrac", "tfrac", "sqrt"))))

    def 곱(self, 함수앞까지: bool = False):
        인수 = [(1, self.거듭())]
        while True:
            t = self.봄()
            if 함수앞까지 and (t in _곱 or t in ("/", r"\div") or t[1:] in _함수):
                break
            if t in _곱:
                self.받기()
                인수.append((1, self.거듭()))
            elif t in ("/", r"\div"):
                self.받기()
                인수.append((-1, self.거듭()))
            elif self._인수시작():
                인수.append((1, self.거듭()))
            else:
                break

        def f(v):
            r = 1.0
            for s, g in 인수:
                r = r * g(v) if s > 0 else r / g(v)
            return r
        return f

    def _지수(self):
        if self.봄() != "^":
            return None
        self.받기()
        if self.봄() == "{":
            return self._묶음("{", "}")
        t = self.봄()
        if t.isdigit():                          # `x^23` 은 x²·3
            self.낱[self.i:self.i + 1] = list(t)
        return self.하나()

    def _묶음(self, 연: str, 닫: str):
        self.받기(연)
        막대, self.막대 = self.막대, 0
        f = self.합()
        self.막대 = 막대
        self.받기(닫)
        return f

    def 거듭(self):
        밑 = self.하나()
        위 = self._지수()
        if self.봄() in ("^", "!", "'", "_"):
            raise 모름(self.봄())
        return 밑 if 위 is None else lambda v: 밑(v) ** 위(v)

    def 하나(self):
        t = self.받기()
        if t in ("(", "{"):
            self.i -= 1
            return self._묶음(t, ")" if t == "(" else "}")
        if t == "|":
            self.막대 += 1
            f = self.합()
            self.막대 -= 1
            self.받기("|")
            return lambda v: abs(f(v))
        if t[0].isdigit():
            수 = float(t)
            return lambda v: 수
        이름 = t[1:] if t[0] == "\\" else t
        if t == r"\pi":
            return lambda v: math.pi
        if t in (r"\frac", r"\dfrac", r"\tfrac"):
            위, 아래 = self._묶음("{", "}"), self._묶음("{", "}")
            return lambda v: 위(v) / 아래(v)
        if t == r"\sqrt":
            if self.봄() == "[":
                raise 모름(t)
            속 = self._묶음("{", "}")
            return lambda v: math.sqrt(속(v))
        if t[0] == "\\" and 이름 in _함수:
            함, 위 = _함수[이름], None
            if self.봄() == "^":
                if self.낱[self.i + 1:self.i + 3] in (["{", "-"], ["-"]):       # \sin^{-1} 은 역함수
                    raise 모름(t)
                위 = self._지수()
            if self._인수시작():
                속 = self._묶음("(", ")") if self.봄() == "(" else self.곱(함수앞까지=True)
            else:
                속 = self._이름(_숨은)
            return (lambda v: 함(속(v))) if 위 is None else (lambda v: 함(속(v)) ** 위(v))
        if t == "e":
            return lambda v: math.e
        # d·i 는 미분소·허수일 수 있고, 큰 글자는 행렬·사건·함수일 수 있고, 바로 뒤 괄호는 함수일 수 있다
        if (t[0] == "\\" and 이름 in _그리스) or (len(t) == 1 and "a" <= t <= "z" and t not in "di"):
            if self.봄() == "(":
                raise 모름(t)
            return self._이름(이름)
        raise 모름(t)

    def _이름(self, 이름: str):
        self.변수.add(이름)
        return lambda v: v[이름]


def _읽기(글: str) -> tuple[list, list[str], set]:
    """관계 사슬 → (마디 함수들, 사이 관계들, 변수)."""
    p = _읽개(글)
    마디, 관계 = [p.합()], []
    while p.봄() in _관계:
        관계.append(_관계[p.받기()])
        마디.append(p.합())
    if p.봄():
        raise 모름(p.봄())
    return 마디, 관계, p.변수


def _같음(a: float, b: float, 오차: float = 1e-8) -> bool:
    return abs(a - b) <= 오차 * max(1.0, abs(a), abs(b))


_맞나 = {"=": _같음, "<": lambda a, b: a < b, ">": lambda a, b: a > b,
       "≤": lambda a, b: a <= b or _같음(a, b), "≥": lambda a, b: a >= b or _같음(a, b)}


def _값마다(검사, 변수: set, 넓게: bool = False) -> bool:
    """값을 여러 벌 넣어 다 맞나. 한쪽이라도 정의되지 않는 값은 건너뛰고, 넣어 본 값이 너무 적으면 거짓.
    넓게 = 큰 값도 넣음(`x\\le 5` 같은 범위 말이 참이 되지 않게). 등식은 큰 값에서 셈 오차가 커져 좁게만 본다."""
    뽑기, 센 = random.Random(7), 0
    for k in range(값수):
        v = {n: 뽑기.uniform(-3, 3) if k % 3 or not 넓게 else 뽑기.uniform(-40, 40) for n in sorted(변수)}
        try:
            if not 검사(v):
                return False
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):     # 로그·제곱근 밖, 음수의 분수 제곱(복소수)
            continue
        센 += 1
        if not 변수:
            return True
    return 센 >= 최소값수


def _기울기(f, v: dict, x: str) -> float:
    h = 1e-5
    return (f({**v, x: v[x] + h}) - f({**v, x: v[x] - h})) / (2 * h)


_미분 = re.compile(r"\((.+)\)'=(.+)")
_적분 = re.compile(r"\\int(?![A-Za-z_^])\s*(.+?)\s*d\s*(\\[a-z]+|[a-z])\s*=(.+?)(?:\+\s*C)?")


def _미적분(글: str) -> bool:
    """`(\\sec x)'=\\sec x\\tan x` · `\\int\\tan\\theta d\\theta=\\ln(\\sec\\theta)`: 기울기로 맞춰 본다."""
    if m := _미분.fullmatch(글):
        원, 도, x = m.group(1), m.group(2), ""
    elif m := _적분.fullmatch(글):
        원, 도, x = m.group(3), m.group(1), m.group(2).lstrip("\\")
    else:
        return False
    (원들, 관1, 변1), (도들, 관2, 변2) = _읽기(원), _읽기(도)
    변수 = 변1 | 변2
    if 관1 or 관2 or len(변수) != 1 or (x and x not in 변수):
        return False
    x = next(iter(변수))
    return _값마다(lambda v: _같음(_기울기(원들[0], v, x), 도들[0](v), 1e-3), 변수)


_각 = r"(?:\\theta|t)"
공식들 = tuple(re.compile(r) for r in (
    rf"x=r\\cos{_각}", rf"y=r\\sin{_각}", r"x\^2\+y\^2=r\^2", r"r\^2=x\^2\+y\^2",      # 극좌표·원기둥좌표
    r"dA=rdrd\\theta", r"dxdy=rdrd\\theta", r"d[Ss]=\|r'\(t\)\|dt",
    r"\\lim_([a-z]|\\theta)(?:\\to|\\rightarrow)0\\frac(?:\\sin\1)\1=1",
    r"\|A\^-1\|=\\frac1\|A\|", r"\|A\^[tT]\|=\|A\|",
    r"y=y_[ch]\+y_p",
    r"_n(?:\\mathrm)?H_r=_n\+r-1(?:\\mathrm)?C_r",
))


def 참인가(식: str) -> bool:
    """LaTeX 식이 늘 참인가. 못 읽거나 한 값이라도 어긋나면 거짓."""
    글 = _간격.sub(" ", 식 or "").strip().rstrip(",.")
    열쇠 = re.sub(r"[\s{}]+", "", 글)
    if any(r.fullmatch(열쇠) for r in 공식들):
        return True
    try:
        if "'" in 글 or r"\int" in 글:
            return _미적분(글)
        마디, 관계, 변수 = _읽기(글)
        return bool(관계) and _값마다(lambda v: all(_맞나[r](마디[k](v), 마디[k + 1](v)) for k, r in enumerate(관계)), 변수,
                                   넓게=any(r != "=" for r in 관계))
    except (모름, RecursionError):
        return False
