# -*- coding: utf-8 -*-
r"""풀이줄 → 손글씨 획 배치(조판기)."""
from __future__ import annotations

import copy
import math
import os
import random
import re
import unicodedata
import uuid

from . import 글씨체 as 글씨체모듈
from . import 메움, 양식꼴, 획변형
from .자모 import CHO, JONG, JONG_CONS, JUNG, VCLASS, rel, ubb, 겹자음, 글자켜, 음절나누기, 한글, ㅡ맞춤, ㅡ치우침

BIN_OPS = set("+-=×≤≥<>→:±≠")
WORDS = ["iii)", "ii)", "i)", "case", "lim", "log", "sin", "cos", "tan", "Max", "min", "dx"]
_대신 = {"−": "-", "–": "-", "∙": "·", "⋅": "·", "（": "(", "）": ")", "：": ":", "，": ",", "∼": "~", "∗": "*",
       "⟶": "→", "ϵ": "ε", "ϕ": "φ", "ℓ": "l", "∑": "Σ",
       # 글씨체에 없는 비슷한 글자
       "․": ".", "‧": "·", "•": "·", "‥": "…", "﹒": ".", "。": ".", "、": ",", "‘": "'", "’": "'", "′": "'",
       "“": '"', "”": '"', "″": '"', "―": "-", "—": "-", "‐": "-", "‑": "-", "‒": "-", "ː": ":", "＋": "+", "＝": "=",
       "＜": "<", "＞": ">", "／": "/", "×": "×", "⁄": "/", "∕": "/", "〔": "[", "〕": "]", "【": "[", "】": "]",
       "［": "[", "］": "]", "｛": "{", "｝": "}", " ": " ", " ": " ", "​": ""}
# 로마 숫자 한 글자 → 라틴 글자들(ⅰ~ⅻ · Ⅰ~Ⅻ)
_로마숫자 = {c: unicodedata.normalize("NFKC", c) for c in map(chr, range(0x2160, 0x2180))
         if unicodedata.normalize("NFKC", c).isascii()}


# 위·아래 첨자 글자(² ₁): 작은 숫자를 올리거나 내려 그린다 {글자: (숫자, 기준선에서 옮길 대문자 높이 비)}
_첨자글자 = {c: (unicodedata.normalize("NFKC", c), -0.5 if unicodedata.decomposition(c).startswith("<super>") else 0.2)
         for c in "²³¹⁰⁴⁵⁶⁷⁸⁹⁺⁻ⁿⁱ₀₁₂₃₄₅₆₇₈₉₊₋ₙ"}
첨자글자크기 = 0.62


def _풀린글자(ch):
    """표본도 짓는 법도 없는 글자를 같은 뜻의 흔한 글자들로 푼다(전각 `Ａ` → A, 반각·옛 자모 `ﾤ`·`ᄀ` → ㄴ·ㄱ, `㈁` → (ㄴ)). 없으면 빈 글"""
    t = "".join(_옛초성.get(c, c) for c in unicodedata.normalize("NFKC", ch))
    return "" if t == ch else t


_옛초성 = {chr(0x1100 + i): c for i, c in enumerate("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ")}
_원숫자 = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
동그라미글자 = {c: str(i + 1) for i, c in enumerate(_원숫자)}
동그라미글자.update({c: "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"[i] for i, c in enumerate("㉠㉡㉢㉣㉤㉥㉦㉧㉨㉩㉪㉫㉬㉭")})
동그라미글자.update({c: "가나다라마바사아자차카타파하"[i] for i, c in enumerate("㉮㉯㉰㉱㉲㉳㉴㉵㉶㉷㉸㉹㉺㉻")})
동그라미글자.update({c: chr(97 + i) for i, c in enumerate("ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ")})
홀자음키, 홀자음띄움 = 0.78, 0.8     # 홀로 쓰는 ㄱ~ㅎ: 키(한글높이 비), 기준선에서 띄울 거리(pt)
홀자음비 = (0.8, 1.15)        # 그 폭 ÷ 키의 한계
최소폭 = 0.3          # 낱자 상자 폭의 아래 한계(높이 비)
반듯폭 = (0.76, 0.7, 1.05)   # 「반듯하게」 한글: 목표 폭 ÷ 키, 늘이고 줄이는 한계
닿음틈 = 0.15         # 획변형 뒤 펜 가장자리가 이보다 가까우면 더 벌림(위끝↔아래끝, 위 표↔글자)
첨자최소 = 0.72       # 첨자 크기 아래 한계(밑 글자 비). 본문과 같은 펜이라 0.66 이면 3 의 속과 ∞ 가 메워진다
차수최소 = 0.66       # 거듭제곱근 차수 크기 아래 한계
작은넓힘 = 0.35       # 작은 글씨에서 펜이 글자보다 굵어진 만큼 폭을 넓히는 몫(속이 안 메워지게). ∞ 는 두 배
첨자틈 = 3.2          # 밑 글자 ↔ 첨자(pt × sz). 좁으면 H₂·4² 가 붙어 보인다
# 한글 글자의 목표 키 = 한글높이 × 배율. 전부 한 키로 맞추면 머리·바닥이 두 줄에 칼같이 맞는다
키배율 = {"세로": 1.00, "세로+받침": 1.03, "ㅗㅛ": 0.96, "ㅗㅛ+받침": 1.06, "ㅜㅠ": 1.02, "ㅜㅠ+받침": 1.03,
       "ㅡ": 0.88, "ㅡ+받침": 1.00, "섞임": 1.00, "섞임+받침": 1.04}
층받침 = set("ㄹㅂㅍㅎㅌㅊㅋ") | set(JONG_CONS)      # 가로 켜가 많은 받침(겹받침 포함): 키를 더 줘야 안 뭉친다
층받침더 = 0.07
켜더 = ((5.2, 0.16), (4.2, 0.12))            # 가로 켜 사이 수(`자모.글자켜`)가 이보다 많은 글자(「률·풀·름」)의 더할 키. 층받침더 와 큰 쪽만
그대로글자 = set("분넣")
빽빽켜 = 4.2                  # 이보다 빽빽한 글자는 키만 맞추고 폭은 아래 값까지 넓게 둔다(조립 글자는 키에 맞춰 줄면 폭이 6pt 로 홀쭉해져 뭉침)
빽빽켜세로 = 3.9              # 「점·접·법」: 켜 많은 자음은 없어도 폭은 넓힌다
빽빽폭 = {"H": 8.3, "V": 9.4, "M": 9.0}
겹자음폭 = 7.2               # 「또·꼬」: 두 짝이 한 덩어리로 안 보일 만큼
조립폭키움, 표본폭키움 = 1.15, 1.15
ㅡ어긋남폭 = (0.2, 0.15)       # 받침 없는 ㅡ 글자: 초성이 ㅡ 가운데에서 벗어나는 한계(놓을 때, 획변형이 더하는 몫)
표본키폭 = (0.98, 1.08)      # 표본은 제 키를 살리되 목표 키의 이 배 안
짧은키아래 = 0.94           # 받침 없는 ㅡ 글자(으·그) 표본의 아래 한계: 짧은 채로 둔다
표본배폭 = (0.90, 1.12)      # 표본을 줄이고 키우는 배의 한계
조립키움 = 1.15             # 조립 글자를 키우는 한계: 더 키우면 「므」 의 ㅁ 이 두 배가 된다
바닥몫 = 0.35               # 한글높이보다 크거나 작은 키 가운데 바닥 쪽이 맡는 몫(큰 글자는 내려가고 작은 글자는 뜬다)
바닥내림최대 = 0.55         # 키 큰 글자가 기준선 아래로 내려가는 한계(pt): 더 내려가면 줄에서 벗어나 보인다
짧은바닥몫 = 0.5            # 받침 없는 ㅡ 글자(으·그·므)는 더 띄운다. 바닥에 붙으면 「으」 만 낮아 보인다
동그라미반지름 = 9.0        # 번호 동그라미(pt × sz)
두자리반지름 = 10.4         # ⑩~⑳
동그라미안 = 0.78           # 동그라미 안 숫자·영문 크기. 본문 펜이라 0.62 면 2·3 속이 메워진다
두자리안 = 0.68
두자리틈 = 1.2              # ⑩~⑳ 두 숫자의 펜 가장자리 사이(pt × sz)
곧은글자 = set("1l|I")       # 한 획 곧은 글자: 휘면 `(` 로 보인다
맑은틈 = 1.4          # 옆 글자 펜 가장자리 ↔ 펜 가장자리 최소 틈(pt × sz). 상자 틈만 두면 펜 굵기(2pt)에 먹혀 dx·2n 이 붙는다
선맑 = 0.8            # 분수선·근호 윗선 ↔ 안 글자의 펜 가장자리 최소 틈(pt × sz)
한글맑 = 0.2          # 한글 음절끼리는 이보다 가까울 때만 민다(획변형으로 ㅡ 끝이 길어져 「므로」가 닿는 것)
부호틈 = 1.7          # 쉼표·마침표·프라임 앞뒤의 맑은 틈(pt × sz)
낱말틈 = 4.4          # 함수 이름(sin·log·lim) ↔ 옆 글자 상자 틈(pt × sz)
_면칸 = 0.5           # 글자 옆면(`_면`)을 재는 높이 칸(pt)
위첨자뒤 = 2.4       # 위 첨자 ↔ 다음 글자 틈 더함(pt × sz). 없으면 3²(1-a) 의 괄호가 2 에 붙어 보인다
적분기호 = set("∫∬∭∮")
적분끝틈 = 2.8       # 적분 기호 오른끝 ↔ 위끝·아래끝 왼끝(pt × sz). 위끝·아래끝은 같은 열
적분끝높이 = 1.0     # 위끝 머리가 기호 꼭대기보다, 아래끝 바닥이 기호 바닥보다 나가는 만큼(pt × sz)
괄호틈 = 2.4         # 괄호 ↔ 안 내용(pt × sz). 좁으면 f(5) 가 f(S) 로 읽힌다
늘인괄호 = 24.0      # 괄호 높이가 이보다 크면(pt × sz) 늘인 괄호로 보고 앞을 띄운다
묶음틈 = 6.0         # 묶음 `}` ↔ 결과 줄(쪽 pt)
왼괄호폭 = 4.0       # 왼묶음 괄호 폭(쪽 pt)
왼괄호틈 = 3.0       # 왼묶음 괄호 ↔ 묶인 줄·앞 줄 끝(쪽 pt)
옆메모틈 = 1.5       # 옆 메모 ↔ 가리킨 줄 끝(칸 배수, 사이에 가로 화살표)
_화살머리 = re.compile(r"\s*\$?\s*(?:\\to\b|\\rightarrow|\\leftarrow|\\longrightarrow|→|←)")   # 화살표로 시작하는 메모 글
옆메모끝 = 1.0     # 옆 메모가 가리킨 항 오른끝 ↔ 줄 끝이 이보다 멀면 옆에 안 둠(칸 배수)
상자틈 = 6.0         # 정리 상자(`상자줄`) 테두리 ↔ 안의 획(쪽 pt)
상자굵기 = 1.5       # 정리 상자 선 굵기 = 글씨 펜 굵기 × 이것
_아치 = set("nmr")    # 표본이 대문자만 하면 n 이 Π 로 읽히는 소문자: x 높이로 줄인다
x높이비 = 0.74        # x 높이 = 대문자 높이 × 이것
한글옆틈 = 3.4        # 한글 음절 ↔ 수식·영문 글자 틈(pt × sz). 수식 글자틈(1.8)이면 「점A」「x좌표」가 붙어 빽빽함
음절틈배 = 1.25       # 한글 음절 ↔ 음절 틈 = 글씨체 음절틈 × 이것
띄어쓰기배 = 1.4      # 수식 밖 띄어쓰기 = 글씨체 띄어쓰기 × 이것(본보기는 낱말 사이가 넓음)
그림여백 = 4.0        # 그림 블록 위아래 틈(쪽 pt, 획 그림과 같음)
그림글배 = 0.85       # 다시 그린 그림(`그림명세`)의 라벨 글 크기 = 본문 × 이것
그림글틈 = 2.0        # 라벨 ↔ 붙은 점·선(쪽 pt)
행렬칸틈 = 8.0        # 행렬 칸 ↔ 칸(pt × sz)
긴식줄임 = (0.92, 0.85, 0.78, 0.7)     # 끊을 자리가 없는 긴 식의 글씨 크기(차례로 해 본다)
_여는글, _닫는글 = {"[", "\\{", "\\lbrace", "\\lfloor", "\\lceil", "\\langle"}, {"]", "\\}", "\\rbrace", "\\rfloor", "\\rceil", "\\rangle"}
행렬분수틈 = 9.0      # 분수가 든 행렬 줄의 위아래 틈
행렬줄틈 = 4.0        # 행렬 줄 ↔ 줄(pt × sz)
_여닫이 = {"pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"), "vmatrix": ("|", "|"),
         "Vmatrix": ("‖", "‖"), "cases": ("{", "")}
_환경끝 = re.compile(r"\\(begin|end)\s*\{[^{}]*\}")


def _환경몸(s, i):
    """`\\begin{…}` 바로 뒤 자리 i 부터 짝 `\\end{…}` 까지의 몸 글, 그 `\\end{…}` 다음 자리. 짝이 없으면 끝까지"""
    d = 0
    for m in _환경끝.finditer(s, i):
        if m.group(1) == "begin":
            d += 1
        elif d == 0:
            return s[i:m.start()], m.end()
        else:
            d -= 1
    return s[i:], len(s)


def _칸나누기(s, 가름):
    """환경 몸을 맨 바깥(중괄호·안쪽 환경 밖) `가름`(`&` · `\\\\`)으로 나눈다"""
    out, d, k, i = [], 0, 0, 0
    while i < len(s):
        m = _환경끝.match(s, i)
        if m:
            d += 1 if m.group(1) == "begin" else -1
            i = m.end()
            continue
        if d == 0 and s.startswith(가름, i):
            out.append(s[k:i])
            i += len(가름)
            k = i
            continue
        if s[i] == "\\":                     # \{ · \& · \\ 같은 두 글자는 통째로 건넘
            i += 2
            continue
        if s[i] == "{":
            d += 1
        elif s[i] == "}":
            d -= 1
        i += 1
    out.append(s[k:])
    return out


def _가장자리공백(c):
    """칸 양끝의 한글 수식 공백 기호(`~` · 백틱)를 같은 길이의 빈칸으로(글 자리 `src` 는 그대로): 칸 맞춤이 어긋나지 않게"""
    m = re.match(r"^([\s~`]*)(.*?)([\s~`]*)$", c, re.S)
    return " " * len(m.group(1)) + m.group(2) + " " * len(m.group(3))


def _환경가림(t):
    """`\\begin{…} … \\end{…}` 을 같은 길이의 `#` 로 가린다: 행렬 칸 안 `=` 를 맨 바깥 등호로 보지 않게"""
    out, i = [], 0
    for m in re.finditer(r"\\begin\s*\{[^{}]*\}", t):
        if m.start() < i:
            continue
        _, 끝 = _환경몸(t, m.end())
        out.append(t[i:m.start()] + "#" * (끝 - m.start()))
        i = 끝
    return "".join(out) + t[i:]


def _찬쪽(cur):
    """쪽에 줄 글(또는 그림)이 이미 들었는가: 새 쪽을 열지 가른다"""
    return bool(cur.get("그림")) or any(s.get("줄") for s in cur["획"])


def _가운데값(L):
    L = sorted(L)
    return L[len(L) // 2] if L else None
_위표 = {"vec", "overrightarrow", "hat", "widehat", "bar", "overline", "tilde", "widetilde", "dot", "ddot", "underline"}
_갈래번호 = re.compile(r"^\s*((case\s*)?\(?(i{1,3}|iv|vi{0,3}|ix|x)\)|[①-⑳]|\(?\d{1,2}\)|\([가-하]\)|[ㄱ-ㅎ][.)])")
# 갈래 번호 앞에 올 수 있는 수식 조각(`$\Rightarrow$ ① …`): 화살·∴ 만 든 조각은 건너뛰고 번호를 찾는다(_17)
_번호앞수식 = re.compile(r"^\$\s*(\\(Rightarrow|Longrightarrow|implies|to|rightarrow|therefore|because)\s*)+\$$")
# 줄 가운데 어디든 갈래 이름(case I)·II)·ii)·①): 결론 줄이 갈래들을 묶는 줄인지 본다
_갈래이름 = re.compile(r"case\s*\(?[IVXivx]+\)|(?<![A-Za-z])(?:[IVX]{1,4}|i{1,3}|iv|vi{0,3})\)|[①-⑳]")


class Box:
    """기준선 원점 상자: 획 좌표는 (x, y) 로 y 는 아래가 +. asc = 기준선 위 높이, desc = 아래 깊이.
    brk = 이 상자 앞에서 줄을 끊어도 되는 정도(2 수식 밖 띄어쓰기, 1 수식 안 연산자, 0 안 됨)."""

    def __init__(self, w=0.0, asc=0.0, desc=0.0, strokes=None, kind="ord"):
        self.w, self.asc, self.desc, self.strokes, self.kind = w, asc, desc, strokes or [], kind
        self.brk = 0

    def add(self, other, dx, dy=0.0):
        for s in other.strokes:
            self.strokes.append(dict(s, pts=[[(x + dx, y + dy) for x, y in pc] for pc in s["pts"]]))


def tf(strokes, sx, sy, dx, dy):
    return [dict(s, pts=[[(dx + x * sx, dy + y * sy) for x, y in pc] for pc in s["pts"]]) for s in strokes]


def line_stroke(pts, w=2.0787):
    return dict(kind="polyline", color=None, w=w, pts=[pts])


def ellipse_pts(cx, cy, rx, ry, n=40):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]


def quad_pts(a, c, b, n=12):
    return [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
             (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]) for t in (i / n for i in range(n + 1))]


def _자리표(strokes, i):
    """아직 자리가 없는 획에 줄 글 자리 i 를 단다(안쪽 글자가 먼저 달고, 분수선·근호처럼 바깥이 그린 것은 바깥 자리)"""
    for s in strokes:
        s.setdefault("src", i)


def _명령자리(t):
    """줄 글에서 `\\명령` 이 차지하는 자리 [(시작, 끝)…]"""
    return [m.span() for m in re.finditer(r"\\[A-Za-z]+", t)]


_끝화살 = re.compile(r"(?:\s|~)*(?:\$\s*\\(?:to|rightarrow|longrightarrow|Rightarrow)\s*\$|[→⇒⟶])\s*$")
_끝화살속 = re.compile(r"(?:\s|~)*\\(?:to|rightarrow|longrightarrow|Rightarrow)\s*\$\s*$")   # 「$a \to$」처럼 수식 끝


def 끝화살떼기(줄들):
    """가리킬 것이 없는 줄 끝 화살표를 뗀다: 「일계선형방정식 →」 다음이 단계 제목·머리·다른 문항이거나 마지막 줄이면
    화살표 뒤가 빈 줄로 남는다. 같은 단계에 뒤 줄이 있으면 그대로. 뗀 줄은 사본"""
    out = list(줄들)
    for i, z in enumerate(줄들):
        if not isinstance(z, dict) or z.get("kind", "본문") != "본문" or z.get("역할") in 구조역할들:
            continue
        뒤 = next((y for y in 줄들[i + 1:] if isinstance(y, dict) and y.get("kind") != "주석"), None)
        if (뒤 is not None and 뒤.get("역할") not in 구조역할들
                and 뒤.get("문항", 뒤.get("쪽")) == z.get("문항", z.get("쪽"))):
            continue
        t = z.get("text") or ""
        새 = _끝화살.sub("", t)
        if 새 == t:
            새 = _끝화살속.sub("$", t)
        if 새 != t and 새.strip(" $~"):
            out[i] = dict(z, text=새)
    return out


_번째 = re.compile(r"^(.*\S)\s*#\s*(\d+)\s*$", re.S)


def 번째나누기(글, 찾을):
    """판독 `to`·`형광` 항 → (항 글, 몇 번째). 한 줄에 같은 항이 여럿이면 판독이 `항#2` 처럼 번째를 붙인다.
    `S#1` 처럼 `#` 까지 줄 글에 그대로 들었으면 번째가 아니라 글이다."""
    m = _번째.match(찾을 or "")
    if not m or int(m.group(2)) < 1:
        return 찾을, 1
    if "".join(c for c in 찾을 if c not in "$ ") in "".join(c for c in 글 or "" if c not in "$ "):
        return 찾을, 1
    return m.group(1), int(m.group(2))


def 찾기(글, 찾을):
    """줄 글에서 찾을 글(주석의 `to`)의 자리 (시작, 끝) 또는 None. `$`·띄어쓰기는 무시하고, `\\frac` 의 a 처럼
    명령 이름 한가운데서 시작하거나 끝나는 것은 건너뛴다. `항#2` 는 그 항의 두 번째 자리(모자라면 마지막 자리)."""
    if not 글 or not 찾을:
        return None
    찾을, 번째 = 번째나누기(글, 찾을)
    자 = [j for j, c in enumerate(글) if c not in "$ "]
    납작 = "".join(글[j] for j in 자)
    찾 = "".join(c for c in 찾을 if c not in "$ ")
    if not 찾:
        return None
    명령 = _명령자리(글)
    k, 찾은 = 납작.find(찾), None
    while k >= 0:
        a, e = 자[k], 자[k + len(찾) - 1] + 1
        if not any(s < a < t or s < e < t for s, t in 명령):
            찾은, 번째 = (a, e), 번째 - 1
            if not 번째:
                break
        k = 납작.find(찾, k + 1)
    return 찾은


def _문항번호(줄):
    """쪽 머리 동그라미에 쓸 문항 번호(짧은 글) 또는 None. 판독이 번호를 안 준 줄(`쪽` 만 있음)은 None"""
    v = 줄.get("문항")
    if v is None or isinstance(v, bool):
        return None
    v = str(v).strip()
    return v if 0 < len(v) <= 3 else None


def 들여쓰기들(줄들):
    """줄마다 그릴 들여쓰기 단계. 판독이 갈래의 결론 줄(∴…)을 0 으로 주면 갈래 머리보다 얕아 계층이 거꾸로
    보인다. 갈래 머리 뒤 결론 줄은 그 머리 + 1 단계(갈래 본문 높이)까지 올린다.
    `case I) ~ case IV)` 처럼 갈래 번호를 담은 결론은 갈래들을 묶는 줄이라 그대로 두고 갈래를 닫는다.
    결론이 아닌 줄이 머리보다 얕거나 같으면(갈래머리 아님) 갈래를 벗어난 것으로 본다.
    판독 `깊이` 가 있는 줄은 그 깊이를 그대로 쓴다(결론을 올리지 않음, 해설 hwpx 와 같은 계층). `이음`(앞 식을 `=` 로
    잇는 줄)·`묶음`(중괄호 결과 줄)·`왼묶음` 안 줄(왼쪽 괄호 자리)은 한 단 더 들인다."""
    out = _들여쓰기들(줄들)
    for a, n, _, _ in 왼묶음들(줄들):
        for i in range(a, a + n):
            out[i] += 1
    return out


def _들여쓰기들(줄들):
    out = []
    머리 = None                       # 지금 갈래 머리의 들여쓰기
    문항 = object()
    for 줄 in 줄들:
        깊이 = 줄.get("깊이")
        if isinstance(깊이, int) and not isinstance(깊이, bool) and 줄.get("kind") != "그림":
            out.append(max(0, 깊이) + (1 if 줄.get("이음") is True else 0) + (1 if _묶음수(줄) else 0))
            continue
        d = max(0, int(줄.get("들여쓰기") or 0))
        키 = 줄.get("문항", 줄.get("쪽"))
        if 키 != 문항:
            머리, 문항 = None, 키
        if 줄.get("kind") in ("주석", "그림"):
            out.append(d)
            continue
        역할 = 줄.get("역할")
        if _띄움(줄):                 # 대본이 띄운 줄은 새 덩어리: 앞 갈래는 끝남(결론을 갈래 안으로 올리지 않음)
            머리 = None
        if 역할 == "갈래머리":
            머리 = d
        elif 머리 is not None and d <= 머리:
            if 역할 == "결론" and not _갈래이름.search(re.sub(r"\$[^$]*\$", " ", 줄.get("text") or "")):
                d = 머리 + 1
            else:
                머리 = None
        out.append(d)
    return out


def _묶음수(줄):
    """이 줄이 중괄호로 묶는 바로 앞 줄 수(판독 `묶음`), 없으면 0"""
    v = 줄.get("묶음")
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 1 else 0


왼묶음꼴들 = ("(", "[", "{", "→")     # 「→」 = 갈래 괄호 화살(대본 `갈래` 가 바꿔 단 꼴, `갈래묶음들`)


def 왼묶음들(줄들):
    """줄 차례 → [(첫 줄 차례, 줄 수, 괄호 꼴, 앞 줄 옆인가)]: 판독 `왼묶음`(왼쪽 괄호로 묶은 첫 줄부터 줄 수).
    남은 줄·그림 줄·다음 묶음 앞에서 자르고 두 줄이 안 되면 뺀다(`파이프라인.왼묶음정리` 와 같은 규칙, 옛 풀이줄에도)."""
    out, 끝 = [], 0
    for i, 줄 in enumerate(줄들):
        v = 줄.get("왼묶음")
        if not isinstance(v, int) or isinstance(v, bool) or v < 2 or i < 끝 or 줄.get("kind") == "그림":
            continue
        m = 1
        while m < v and i + m < len(줄들) and 줄들[i + m].get("kind") != "그림" and not 줄들[i + m].get("왼묶음"):
            m += 1
        if m >= 2:
            꼴 = 줄.get("왼묶음꼴") if 줄.get("왼묶음꼴") in 왼묶음꼴들 else "{"
            out.append((i, m, 꼴, 줄.get("왼묶음옆") is True and i > 0))
            끝 = i + m
    return out


def 상자들(줄들):
    """줄 차례 → [(첫 줄 차례, 줄 수, 색 이름)]: 판독 `상자줄`(여러 줄을 두른 정리 상자, 첫 줄부터 줄 수)·`상자색`.
    남은 줄까지 자르고 두 줄이 안 되면 뺀다. 상자 안에서 다시 시작한 상자는 뺀다(겹친 상자는 바깥 것만).
    그림 줄은 끊지 않는다(정리 상자가 그림을 품음). `파이프라인.상자정리` 와 같은 규칙(옛 풀이줄에도)"""
    out, 끝 = [], 0
    for i, 줄 in enumerate(줄들):
        v = 줄.get("상자줄")
        if not isinstance(v, int) or isinstance(v, bool) or v < 2 or i < 끝:
            continue
        m = min(v, len(줄들) - i)
        if m >= 2:
            색 = 줄.get("상자색") if 줄.get("상자색") in (*양식꼴.색들, "회색") else "검정"
            out.append((i, m, 색))
            끝 = i + m
    return out


def _획옮김(sts, dy):
    """줄 조각 획을 세로로 dy 만큼 옮긴 새 목록"""
    return [dict(s, pts=[[(x, yy + dy) for x, yy in pc] for pc in s["pts"]]) for s in sts] if dy else sts


def _칠까지(sts):
    """줄 조각 획 → (위 y, 아래 y, 칠이 있나). 형광 항은 칠 굵기만큼(위아래 2), 답상자는 상자 틈(3)만큼 넓혀 잰다. 획 없으면 None"""
    위, 아래, 칠 = None, None, False
    for s in sts:
        ys = [yy for pc in s["pts"] for _, yy in pc]
        if not ys:
            continue
        p = 3.0 if s.get("ans") else (표시틈 if s["표시"][1] != "밑선" else 밑선틈) if s.get("표시") else 표시틈 + 네모굵기 / 2 if isinstance(s.get("네모"), tuple) else 2.0 if s.get("형광") is not None else 0.0
        칠 = 칠 or p > 0
        위 = min(ys) - p if 위 is None else min(위, min(ys) - p)
        아래 = max(ys) + p if 아래 is None else max(아래, max(ys) + p)
    return None if 위 is None else (위, 아래, 칠)


def _칸(줄):
    """나란한 칸 번호(판독 `칸`, 0 = 왼쪽) 또는 None"""
    v = 줄.get("칸")
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 3 else None


def 칸묶음들(줄들):
    """줄 차례 → [(시작, 끝, 칸 수)]: `칸` 이 달린 줄이 이어진 덩이가 나란한 칸 하나(끝은 안 듦).
    칸이 두 갈래 이상일 때만 나란히 둔다. 칸 번호가 줄면(오른쪽 칸 뒤 다시 왼쪽 칸) 새 덩이."""
    out = []
    i, n = 0, len(줄들)
    while i < n:
        if _칸(줄들[i]) is None:
            i += 1
            continue
        j, 앞 = i, -1
        while j < n and _칸(줄들[j]) is not None and _칸(줄들[j]) >= 앞:
            앞 = _칸(줄들[j])
            j += 1
        칸수 = len({_칸(z) for z in 줄들[i:j]})
        if 칸수 >= 2:
            out.append((i, j, max(_칸(z) for z in 줄들[i:j]) + 1))
        i = j
    return out


# 손풀이 대본 칸: `띄움`(앞 빈 줄 수)·`표시`(항 강조 꼴·뜻)
# 표시 꼴: 상자·동그라미·밑선 = 강조 모양. 글자 = 모양 없이 그 항 글자만 뜻 색(양식 `표시글자색`,
# 본보기: 상자 안 글은 검정, 뜻을 짚는 글은 색 글자). 갈래 = 갈래 결과 줄 표시(같은 깊이로 이어진 것을 앞 얕은 줄 끝에서
# `[→` 괄호 화살로 묶고 항은 갈래 색 글자). 이음 = `$\Rightarrow$` 로 시작하는 줄(앞 줄 끝 항 아래에서 시작, 뒤의 더 깊은
# 줄은 ⟹ 뒤 글 자리에 맞춤). 갈래·이음 표시는 모양을 긋지 않는다
표시꼴들 = ("상자", "동그라미", "밑선", "갈래", "이음", "글자")
모양꼴들 = ("상자", "동그라미", "밑선")
표시뜻들 = ("조건", "핵심", "작은값", "갈래", "답")
맞춤최대 = 3.0        # 세로 줄맞춤(`표시` 꼴 「맞춤」)으로 한 기호를 오른쪽으로 미는 한계(칸 배수). 넘으면 그 기호부터 안 맞춘다
네모굵기 = 3.4        # 원본 네모(`표시` 꼴 「네모」) 선 굵기(쪽 pt)
곧은메모틈 = 3.0      # 곧은 화살표가 메모 글 양 끝에서 이만큼 안쪽에 닿아야 한다(쪽 pt)
표시틈 = 3.0          # 표시 상자·동그라미 ↔ 항 획(쪽 pt)
밑선틈 = 2.0          # 밑선 ↔ 항 아래끝(쪽 pt)
밑선굵기 = 1.04
밑선진하기 = 0.7      # 밑선 색 = 표시색 × 이것(어둡게)
갈래줄수 = 3          # 자동 나란히: 갈래 하나의 본문 줄 수 한계(머리 줄 빼고)
손풀이오른쪽여백 = 58.66   # 손풀이 노트가 기본 노트 오른쪽 여백(236pt) 대신 쓰는 여백(두 칸, 본보기 쪽 오른끝과 비슷)
띄움칸 = 0.5          # 대본 `띄움` 하나 = 칸 × 이것. 한 칸 통째는 본보기보다 덩어리 사이가 너무 벌어짐
갈래화살폭 = 12.0     # 갈래 괄호 세로선 ↔ 갈래 첫 글(쪽 pt): 그 사이에 가로 화살
갈래머리틈 = 8.0      # 갈래 머리 글 끝 ↔ 괄호 세로선(쪽 pt). 좁으면 세로선이 머리 끝 글자(「주기」)에 붙어 보임
갈래화살머리 = 3.0    # 갈래 화살 머리 길이(쪽 pt)
# `$\Rightarrow$ …` 도, 식과 한 수식인 `$\Rightarrow l=…$` 도 화살 머리
_화살머리글 = re.compile(r"^\s*(?:\$\s*\\(?:Longrightarrow|Rightarrow|implies)(?![A-Za-z])\s*\$?|⟹|⇒)\s*")

# 손풀이 구조: 풀이줄 새 칸 `단계`·`까닭`·`덧`·`짝`·`짝앞`·`자리`,
# 역할 `머리`·`단계머리`. 이 칸이 하나도 없는 옛 풀이줄은 `_구조꼴` 이 그대로 돌려줘 전과 한 획도 안 다르다
구조칸들 = ("단계", "까닭", "덧", "짝", "짝앞", "자리")
구조역할들 = ("머리", "단계머리")
까닭크기 = 0.75       # 까닭 꼬리 글 크기
옆칸틈 = 0.5          # 본문 칸 오른끝 ↔ 옆 칸 왼끝(칸 배수)
옆쌓기틈 = 0.5        # 옆 칸에 쌓는 것 사이(칸 배수)
공식머리글 = "쓴 공식"
_단계자리 = re.compile(r"단계\s*(\d+)")


def 구조있음(줄들):
    """풀이줄에 손풀이 구조 칸이 하나라도 있나"""
    return any(isinstance(z, dict) and (any(z.get(c) not in (None, False, "") for c in 구조칸들)
                                        or z.get("역할") in 구조역할들) for z in 줄들)


def _옆자리(줄):
    """옆 칸에 놓을 줄이면 (쌓는 차례 0 공식·1 그림·2 수직선·표, 닻 단계 번호 또는 None), 아니면 None"""
    자리 = 줄.get("자리")
    if not isinstance(자리, str):
        return None
    자리 = 자리.strip()
    m = _단계자리.search(자리)
    if 자리 != "옆" and not (m and "뒤" in 자리):
        return None
    닻 = int(m.group(1)) if m else None
    if 줄.get("역할") == "머리":
        return (0, 닻) if 줄.get("kind", "본문") != "그림" else None
    if 줄.get("kind") != "그림":
        return None
    명세 = 줄.get("그림명세") if isinstance(줄.get("그림명세"), dict) else {}
    return (2 if 명세.get("종류") in ("수직선", "표") else 1), 닻


def 묶음다시(옛, 새):
    """`묶음` N 은 원래 줄로 센 수다. 사이에 까닭 줄이 끼었으면 그만큼 늘리고, 묶인 줄이 앞 단계에 있으면 뗀다. 새 줄을 제자리에서 고침"""
    자리 = {z.get("id"): i for i, z in enumerate(새)}
    for i, z in enumerate(옛):
        n, 끝 = _묶음수(z), 자리.get(z.get("id"))
        if not n or i < n or 끝 is None:
            continue
        첫 = 자리.get(옛[i - n].get("id"))
        if 첫 is None or 첫 >= 끝 or any(y.get("_단계머리") for y in 새[첫:끝]):
            새[끝].pop("묶음", None)
        else:
            새[끝]["묶음"] = 끝 - 첫


def _쌍점앞(t):
    """수식 밖 첫 `:` 앞 라벨(머리 띠 「구하는 것 : …」), 없으면 None"""
    안 = False
    for i, c in enumerate(t):
        if c == "$":
            안 = not 안
        elif c == ":" and not 안:
            return t[:i].strip() or None
    return None


def _꼴있음(줄, 꼴):
    return any(isinstance(d, dict) and d.get("꼴") == 꼴 for d in 줄.get("표시") or [])


def _갈래(줄):
    """조판 안쪽 갈래 번호(`_대본꼴` 이 단 `_갈래`, 같은 번호는 한 갈래의 이어 쓴 줄) 또는 None"""
    v = 줄.get("_갈래")
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 1 else None


def 갈래번호들(줄들):
    """대본 표시 → {줄 차례: 갈래 번호}. 갈래 표시가 붙은 본문 줄이 갈래 하나의 첫 줄이고, 그보다 깊고 갈래 표시가 없는
    뒤 줄은 그 갈래에 딸린 줄. 같은 깊이로 바로 이어진 갈래 둘 이상이 한 덩이.
    덩이 바로 앞 줄(머리)은 갈래 표시 없는 더 얕은 본문 줄이어야 한다(아니면 묶지 않음)"""
    out, n, i, 번호 = {}, len(줄들), 0, 0
    while i < n:
        if 줄들[i].get("kind") != "본문" or not _꼴있음(줄들[i], "갈래"):
            i += 1
            continue
        d, h, 덩이 = _날깊이(줄들[i]), i, {}
        k = 0
        while h < n and 줄들[h].get("kind") == "본문" and _꼴있음(줄들[h], "갈래") and _날깊이(줄들[h]) == d:
            k += 1
            덩이[h] = k
            j = h + 1
            while (j < n and 줄들[j].get("kind") == "본문" and not _꼴있음(줄들[j], "갈래")
                   and _날깊이(줄들[j]) > d and not _띄움(줄들[j])):
                덩이[j] = k
                j += 1
            h = j
        머리 = 줄들[i - 1] if i > 0 else None
        if (k >= 2 and 머리 is not None and 머리.get("kind") == "본문" and not _꼴있음(머리, "갈래")
                and _날깊이(머리) < d and 머리.get("문항", 머리.get("쪽")) == 줄들[h - 1].get("문항", 줄들[h - 1].get("쪽"))):
            out.update(덩이)
        i = max(h, i + 1)
    return out


def 갈래묶음들(줄들):
    """줄 차례 → [(첫 줄 차례, 줄 수)]: 갈래 번호(`_갈래`, `갈래번호들` 이 표시에서 셈)가 달린 본문 줄이 이어진 덩이
    (번호가 줄면 새 덩이). 갈래가 두 개 이상이고, 바로 앞 줄(머리)이 갈래 없는 본문일 때만.
    머리 끝 오른쪽에 `[→` 괄호 화살로 묶는다"""
    out, i, n = [], 0, len(줄들)
    while i < n:
        if _갈래(줄들[i]) is None or 줄들[i].get("kind") != "본문":
            i += 1
            continue
        j, 앞 = i, 0
        while j < n and 줄들[j].get("kind") == "본문" and _갈래(줄들[j]) is not None and _갈래(줄들[j]) >= 앞:
            앞 = _갈래(줄들[j])
            j += 1
        if (i > 0 and 줄들[i - 1].get("kind") == "본문" and _갈래(줄들[i - 1]) is None
                and len({_갈래(z) for z in 줄들[i:j]}) >= 2
                and 줄들[i - 1].get("문항", 줄들[i - 1].get("쪽")) == 줄들[j - 1].get("문항", 줄들[j - 1].get("쪽"))):
            out.append((i, j - i))
        i = j
    return out


def _끝항자리(t, 쌍점=False):
    """줄 글에서 수식 밖 마지막 쉼표 뒤 항의 첫 글자 자리(수식이면 `$` 다음), 없으면 None. ⟹ 계단이 그 아래에서 시작.
    쌍점=True 면 쉼표가 없을 때 수식 밖 마지막 쌍점(` : `) 뒤 항"""
    at, 쌍, 안 = None, None, False
    for i, c in enumerate(t):
        if c == "$":
            안 = not 안
        elif c == "," and not 안:
            at = i
        elif c == ":" and not 안:
            쌍 = i
    if at is None and 쌍점:
        at = 쌍
    if at is None:
        return None
    j = at + 1
    while j < len(t) and t[j] == " ":
        j += 1
    if j >= len(t):
        return None
    return j + 1 if t[j] == "$" else j


def _띄움(줄):
    """이 줄 앞에 띄울 빈 줄 수(대본 `띄움`, 0~2). 없거나 꼴이 어긋나면 0(옛 풀이줄)"""
    v = 줄.get("띄움")
    return max(0, min(2, v)) if isinstance(v, int) and not isinstance(v, bool) else 0


def _표시들(줄):
    """대본 `표시` → [(항, 꼴, 뜻)]. 항이 빈 것·모르는 꼴은 빼고, 모르는 뜻은 「핵심」"""
    out = []
    for d in 줄.get("표시") or []:
        if not isinstance(d, dict) or not isinstance(d.get("항"), str) or not d["항"].strip():
            continue
        if d.get("꼴") not in 표시꼴들:
            continue
        out.append((d["항"], d["꼴"], d.get("뜻") if d.get("뜻") in 표시뜻들 else "핵심"))
    return out


def _맞춤들(줄):
    """`표시` 의 꼴 「맞춤」 → [(줄 글 자리, 묶음 열쇠)] 왼쪽부터. 글이 바뀌어 자리가 어긋난 것부터는 뺀다(`그대로.배치달기` 가 단다)"""
    out = []
    for d in 줄.get("표시") or []:
        if isinstance(d, dict) and d.get("꼴") == "맞춤":
            a = d.get("자리")
            if not isinstance(a, int) or not d.get("항") or not (줄.get("text") or "").startswith(d["항"], a):
                break
            out.append((a, d.get("묶음")))
    return out


def 대본인가(줄들):
    """손풀이 대본 풀이줄인가(줄에 `띄움`·`원문` 칸이 있음). 자동 나란히는 대본에만: 손필기 판독 풀이줄은 원본 배치를
    판독이 `칸` 으로 이미 옮겼으므로 갈래를 새로 나란히 세우면 원본과 달라진다(옛 풀이줄은 전과 같은 노트)"""
    return any(isinstance(z, dict) and ("띄움" in z or "원문" in z) for z in 줄들)


def _날깊이(줄):
    """자동 나란히가 갈래를 가를 때 쓰는 줄 깊이: 판독 `깊이`, 없으면 `들여쓰기`(결론 올림 전 값)"""
    v = 줄.get("깊이")
    if isinstance(v, int) and not isinstance(v, bool):
        return max(0, v)
    return max(0, int(줄.get("들여쓰기") or 0))


def 갈래후보들(줄들):
    """줄 차례 → [[(머리, 끝)…]…]: 잇단 같은 깊이 갈래 2~3개 묶음(끝은 안 듦). 갈래 = `역할: 갈래머리` 줄 + 그보다 깊은 줄
    (메모 줄은 깊이와 상관없이 따라감). 다음 갈래 머리는 바로 앞 갈래 끝에 붙어 와야 한다.
    `칸`·그림·`묶음`·`왼묶음`·`상자줄` 이 든 갈래, 본문이 없거나 `갈래줄수` 를 넘는 갈래가 끼면 그 묶음은 뺀다"""
    n = len(줄들)

    def 갈래끝(h):
        d, j = _날깊이(줄들[h]), h + 1
        while j < n and 줄들[j].get("역할") != "갈래머리" and (
                줄들[j].get("kind") == "주석" or _날깊이(줄들[j]) > d) and (
                줄들[j].get("문항", 줄들[j].get("쪽")) == 줄들[h].get("문항", 줄들[h].get("쪽"))):
            j += 1
        return j

    def 쓸만(h, e):
        본 = [z for z in 줄들[h + 1:e] if z.get("kind") != "주석"]
        return (1 <= len(본) <= 갈래줄수 and not any(
            _칸(z) is not None or z.get("kind") == "그림" or _묶음수(z) or z.get("왼묶음") or z.get("상자줄")
            for z in 줄들[h:e]))

    out, i = [], 0
    while i < n:
        if 줄들[i].get("역할") != "갈래머리" or 줄들[i].get("kind") == "주석":
            i += 1
            continue
        d, 키 = _날깊이(줄들[i]), 줄들[i].get("문항", 줄들[i].get("쪽"))
        갈래, h = [], i
        while h < n and 줄들[h].get("역할") == "갈래머리" and 줄들[h].get("kind") != "주석" and _날깊이(줄들[h]) == d \
                and 줄들[h].get("문항", 줄들[h].get("쪽")) == 키:
            e = 갈래끝(h)
            갈래.append((h, e))
            h = e
        if 2 <= len(갈래) <= 3 and all(쓸만(a, e) for a, e in 갈래):
            out.append(갈래)
        i = max(h, i + 1)
    return out


def _첫등호(t):
    """줄 글에서 맨 바깥(괄호·중괄호 밖) 첫 `=` 의 자리, 없으면 아무 `=` 의 첫 자리, 그것도 없으면 None.
    `P(X=1) = …` 는 괄호 안 `=` 가 아니라 가운데 `=` 를 고른다"""
    d = 0
    for i, c in enumerate(_환경가림(t)):
        if c in "{([":
            d += 1
        elif c in "})]":
            d -= 1
        elif c == "=" and d <= 0:
            return i
    i = t.find("=")
    return i if i >= 0 else None


def _맨바깥_등호(s):
    d = 0
    at = -1
    for i, c in enumerate(_환경가림(s)):
        if c in "{([":
            d += 1
        elif c in "})]":
            d -= 1
        elif c == "=" and d == 0:
            at = i
    return at


# 답 상자 결론: `∴` 뒤 마지막 `=` 왼쪽이 이름 하나(`a`·`P`·`x_{1}`·`\alpha`)면 결론 전체를 감싼다(`∴ a = 1/2`).
# `∴ 4 × 6 = 24` 처럼 왼쪽이 셈이면 끝값만(옛 꼴)
_이름 = re.compile(r"\s*(?:[A-Za-z]|\\[A-Za-z]+|\\mathrm\{[A-Za-z]\})(?:\s*[_^]\s*(?:\{[^{}]*\}|\w))*\s*$")
_그러므로 = re.compile(r"\s*\\therefore\b")


def 결론통째(tex):
    """∴ 결론 수식(`\\therefore` 는 있어도 없어도)이 `이름 = 값` 꼴이면 참. 해설(`파이프라인.답나누기`)도 쓴다."""
    t = _그러므로.sub("", tex, count=1)
    at = _맨바깥_등호(t)
    return at > 0 and bool(_이름.match(t[:at])) and bool(t[at + 1:].strip())


_답기호끝 = re.compile(r"[\s$]*[①-⑳]?[\s$.]*$")
_이름값들 = re.compile(r"[\s$]*(?:,|또는|혹은|이고|그리고|과|와|및)[\s$]*")


def _나눈자리(글, a, b):
    """글[a:b] 를 맨 바깥(괄호 밖) 쉼표·「또는」 에서 나눈 조각 자리들"""
    out, d, i, 시작 = [], 0, a, a
    while i < b:
        c = 글[i]
        if c in "{([":
            d += 1
        elif c in "})]":
            d -= 1
        m = _이름값들.match(글, i, b) if d == 0 and (i == a or 글[i - 1] != "\\") else None
        if m and m.end() > i:
            out.append((시작, i))
            i = 시작 = m.end()
            continue
        i += 1
    return out + [(시작, b)]


def 답통째(글):
    """결론 줄에서 답이 줄 끝 식 하나로 안 끝나는 두 꼴의 답 자리 (시작, 끝) 또는 None:
    `∴ a=2/3, b=-1` 처럼 `이름=값` 이 둘 넘게 이어짐 → 이름부터 끝 값까지, `∴ 기본행 연산 이용` 처럼 ∴ 뒤가 글뿐임 → 그 글 전체."""
    m = re.match(r"[\s$]*(?:\\therefore(?![A-Za-z])|∴)[\s$~]*", 글 or "")
    if not m:
        return None
    a, b = m.end(), _답기호끝.search(글).start()
    쌍점 = max(글.rfind(" : ", a, b), 글.rfind(" :$", a, b))
    if 쌍점 >= 0:
        a = 쌍점 + 3
    while a < b and 글[a] in " $~":
        a += 1
    if a >= b or 글[a:b].rstrip(" $").endswith(":"):       # 「항상 참인 것 : ④」 는 기호가 곧 답
        return None
    if "$" not in 글[a:b] and "\\" not in 글[a:b] and re.search("[가-힣]", 글[a:b]):
        기호 = re.match(r"[①-⑳]", 글[a:b])                    # 「② 는 거짓」 은 기호가 곧 답
        return (a, a + 1) if 기호 else (a, b)
    조각 = _나눈자리(글, a, b)
    if len(조각) < 2:
        return None
    for s, e in 조각:
        t = 글[s:e].strip(" $")
        at = t.find("=")
        if at < 0 or not _이름.match(t[:at]) or not t[at + 1:].strip() or re.search("[가-힣→⇒]", t):
            return None
    return a, b


def _답찾기(글, 항):
    """대본이 「답」 이라 짚은 항의 자리. 같은 식이 앞에도 있으면(`=\\ln 2-\\ln 1=\\ln 2`) 답은 줄 끝 것이고, 앞에 붙은 `=` 은 답이 아니다."""
    if not isinstance(항, str) or "#" in 항:
        return 찾기(글, 항)
    m = re.match(r"[\s$]*=(?=[\s$]*\S)", 항)
    if m:
        항 = 항[m.end():]
    끝, n = None, 1
    while (z := 찾기(글, f"{항}#{n}")) and z != 끝:
        끝, n = z, n + 1
    return 끝


def _결론머리(덩이, i):
    """덩이[i](줄 끝 수식)가 감쌀 `∴` 결론(`결론통째`)이면 ∴ 가 든 덩이 차례, 아니면 None.
    `$\\therefore a = …$` 은 i, `$\\therefore$ $a = …$`·`∴ $a = …$` 은 앞 덩이."""
    if not 결론통째(덩이[i][0]):
        return None
    if _그러므로.match(덩이[i][0]):
        return i
    j = i - 1
    while j >= 0 and not 덩이[j][1] and not 덩이[j][0].strip():
        j -= 1
    if j < 0:
        return None
    t, 수식 = 덩이[j][0], 덩이[j][1]
    if (수식 and t.strip() == "\\therefore") or (not 수식 and t.rstrip().endswith("∴")):
        return j
    return None


# 판독 `형광`(답이 아닌 두른 항) 칠: 원본 노트의 회색 형광펜처럼 옅게(글씨 뒤)
형광색 = (0.8, 0.8, 0.8, 0.5)


글띠틈 = 12.0         # 한 줄에서 이보다 좁은 틈(글자·낱말 사이)은 글이 이어진 것으로 본다: 화살표가 그 사이로 못 지나감


def 글띠들(획들, 위, 아래, 뺄줄=()):
    """높이 위~아래에 걸친 줄 글의 가로 자리 [(왼, 오른)…]. 낱자가 아니라 이어진 글 덩이로. 화살표 획(`화살`)과 형광은 뺀다. `검사` 도 쓴다"""
    줄별 = {}
    for s in 획들:
        if s.get("줄") is None or s["줄"] in 뺄줄 or s.get("highlighter") or s.get("화살"):
            continue
        ps = [p for pc in s["pts"] for p in pc]
        if ps and max(p[1] for p in ps) >= 위 and min(p[1] for p in ps) <= 아래:
            줄별.setdefault(s["줄"], []).append((min(p[0] for p in ps), max(p[0] for p in ps)))
    out = []
    for 폭들 in 줄별.values():
        폭들.sort()
        띠 = [list(폭들[0])]
        for a, b in 폭들[1:]:
            if a - 띠[-1][1] <= 글띠틈:
                띠[-1][1] = max(띠[-1][1], b)
            else:
                띠.append([a, b])
        out += [tuple(t) for t in 띠]
    return out


def 빈그림빼기(줄들, 그림있나):
    """손풀이 대본에서 보여 줄 그림이 없는 그림 줄을 뺀다(빈 틀을 안 남김). 그 옆 칸 풀이만 남으면 `칸` 도 떼어 왼쪽에서 시작한다"""
    if not 대본인가(줄들):
        return 줄들
    뺄 = [i for i, z in enumerate(줄들) if isinstance(z, dict) and z.get("kind") == "그림" and not 그림있나(z)]
    if not 뺄:
        return 줄들
    새 = [dict(z) if isinstance(z, dict) else z for z in 줄들]
    for i in 뺄:
        if _칸(줄들[i]) is None:
            continue
        a, b = i, i + 1
        while a > 0 and _칸(줄들[a - 1]) is not None and 줄들[a - 1].get("문항") == 줄들[i].get("문항"):
            a -= 1
        while b < len(줄들) and _칸(줄들[b]) is not None and 줄들[b].get("문항") == 줄들[i].get("문항"):
            b += 1
        남 = [q for q in range(a, b) if q not in 뺄]
        if len({_칸(줄들[q]) for q in 남}) == 1:
            for q in 남:
                새[q]["칸"] = None
    for i in 뺄:                                    # 덩어리 사이 띄움은 바로 뒤 줄이 이어받는다
        if i + 1 < len(새) and i + 1 not in 뺄 and _띄움(새[i]) > _띄움(새[i + 1]) and 새[i + 1].get("문항") == 새[i].get("문항"):
            새[i + 1]["띄움"] = 새[i]["띄움"]
    return [z for i, z in enumerate(새) if i not in 뺄]


class 조판기:
    def __init__(self, 글씨체=None, 양식=None, seed=None, 폴더=None, 흔들림=None):
        self.폴더 = 폴더                     # 상대 `그림파일` 의 기준(작업 폴더)
        폴더 = 글씨체 if 글씨체 is not None else 글씨체모듈.기본()
        if 폴더 is None:
            raise 글씨체모듈.꼴오류("글씨체 꾸러미가 없음")
        self.f = 글씨체모듈.읽기(폴더)
        self.y = 양식꼴.읽기(양식)
        n = self.f.수치
        self.AXIS, self.FR_GAP = n["가운데줄"], n["분수틈"]
        self.GAP_SYL, self.GAP_ATOM, self.GAP_OP, self.SPACE = n["음절틈"], n["수식글자틈"], n["연산자틈"], n["띄어쓰기"]
        self.SUB = n["지수비율"]
        self.W0 = n["굵기"]
        # 획 굵기 1 이 글씨체 단위에서 실제로 차지하는 두께(양식 펜 굵기 ÷ 글자 확대): 글자 틈을 펜 가장자리로 재는 데 씀
        self.펜실 = self.y["펜"]["굵기"] / self.W0 / (self.y["글자"]["높이"] / n["한글높이"])
        self.seed = seed
        self.rng = random.Random(seed)
        self.han = 한글(self.f.쓸음절, self.f.쓸자모, random.Random(seed))
        self._지은꼴 = (글씨체, 양식, seed, self.폴더)
        self._칸적음 = None                  # {줄 조각: (칸 수, 기준선) · 줄: 끊는 자리}: 「보통」 으로 지을 때 적는 곳
        self._칸기준 = None                  # 흔들림이 다를 때 그대로 따를 「보통」 의 값(줄 자리가 안 밀리게)
        self.변rng = random.Random(repr(("변형", seed)) if seed is not None else None)   # 획 변형만의 난수: 표본 고르기·자리는 그대로
        self.흔들림 = 획변형.흔들림(흔들림)
        k = n["획변형"] * 획변형.흔들림배[self.흔들림]

        def 폭(배):
            return 획변형.폭들(dict(n, 획변형=배))
        self.획폭 = 폭(k)
        # 선폭 = 분수선·근호 · 곧은폭 = 숫자 1: 표본에 조금 굽은 것이 있어 휨을 더하면 1pt 까지 휘어 `(` 로 보인다. 휨은 끈다
        self.선폭 = 폭(min(1.0, k))     # 분수선·근호: 길어서 크게 흔들면 안 글자에 닿음
        self.곧은폭 = self.선폭 and (0.0,) + self.선폭[1:]
        # 첨자·적분 끝 같은 작은 글씨(행렬 칸도)는 「보통」까지만: 「자유롭게」 로 자라면 위아래가 서로 닿음
        self.작은폭 = 폭(min(k, n["획변형"]))
        self.튐rng = random.Random(repr(("튐", seed)) if seed is not None else None)   # 튀는 글자만의 난수: 켜고 꺼도 글자 꼴은 그대로
        self.앞튐 = False
        self.흩rng = random.Random(repr(("흩", seed)) if seed is not None else None)   # 「자유롭게」 글자 기울기·자리·크기만의 난수
        self._촘촘 = False                   # 행렬 칸을 짓는 중(글자를 안 흩음)
        self._끝적음 = {}                    # 표본 → 닿은 끝(획변형)
        self.idrng = random.Random(None if seed is None else ("항목", seed).__repr__())
        self.sym = self.f.쓸기호
        dig = sorted(u["h"] for d in "0123456789" for u in self.sym.get(d, []))
        self.k_lat = n["숫자높이"] / dig[len(dig) // 2] if dig else 1.0
        self.missing = set()
        self.모르는명령 = set()
        self._앞 = None
        # 지은 글자(`메움`)를 이 꾸러미 크기·폭에 맞추는 기준: 대문자·소문자 표본의 가운데 높이와 폭 비율
        대 = [u for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for u in self.sym.get(c, [])]
        소 = [u for c in "acemnorsuvwxz" for u in self.sym.get(c, [])]
        숫자 = [u for d in "0123456789" for u in self.sym.get(d, [])]
        cap = _가운데값([u["h"] for u in 대]) or _가운데값([u["h"] for u in 숫자]) or n["숫자높이"]
        self.지은높이 = {"cap": cap, "x": _가운데값([u["h"] for u in 소]) or 0.75 * cap}
        self.지은폭 = {"cap": min(1.3, max(0.7, (_가운데값([u["w"] / u["h"] for u in 대 if u["h"]]) or 0.5) / 0.5)),
                     "x": min(1.4, max(0.7, (_가운데값([u["w"] / u["h"] for u in 소 if u["h"]]) or 0.58) / 0.58))}

    # ── 펜 굵기와 글자 옆면 ────────────────────
    def _펜배(self, sz):
        return min(1.0, max(self.f.수치["작은펜"], sz))

    def 펜(self, sz):
        """크기 sz 글자의 획 굵기: 작은 글씨도 본문과 같은 펜(꾸러미 「작은펜」 이 1 보다 작으면 그만큼까지 가늘게)"""
        return self.W0 * self._펜배(sz)

    def _선틈(self, a, b, 맑=맑은틈):
        """크기 a 글자와 크기 b 글자의 획 가운데 줄 사이 거리: 펜 가장자리끼리 `맑` 만큼 비게"""
        return (self.펜(a) + self.펜(b)) / 2 * self.펜실 + 맑 * max(a, b)

    def _면(self, b, 오른):
        """상자의 오른(왼) 옆면: {(높이 칸, 펜 반지름): 가장 바깥 잉크 x}. 상자에 적어 두고 다시 쓴다"""
        이름 = "_오른면" if 오른 else "_왼면"
        저장 = getattr(b, 이름, None)
        if 저장 is not None and 저장[0] == len(b.strokes):
            return 저장[1]
        면 = {}
        for s in b.strokes:
            반 = s["w"] * self.펜실 / 2
            for pc in s["pts"]:
                x0 = y0 = None
                for x, yy in pc:
                    칸 = int(yy // _면칸)
                    점들 = ((x, 칸),)
                    if y0 is not None and not -_면칸 <= yy - y0 <= _면칸:      # 성긴 곧은 획: 사이 칸을 채운다
                        n = math.ceil(abs(yy - y0) / _면칸)
                        점들 = [(x0 + (x - x0) * i / n, int((y0 + (yy - y0) * i / n) // _면칸)) for i in range(1, n + 1)]
                    for x1, 칸 in 점들:
                        열쇠 = (칸, 반)
                        옛 = 면.get(열쇠)
                        if 옛 is None or (x1 > 옛 if 오른 else x1 < 옛):
                            면[열쇠] = x1
                    x0, y0 = x, yy
        setattr(b, 이름, (len(b.strokes), 면))
        return 면

    @staticmethod
    def _잉크끝(b):
        """상자 잉크의 (왼끝, 오른끝) x. 상자에 적어 두고 다시 쓴다"""
        저장 = getattr(b, "_끝", None)
        if 저장 is None or 저장[0] != len(b.strokes):
            xs = [x for s in b.strokes for pc in s["pts"] for x, _ in pc]
            저장 = b._끝 = (len(b.strokes), (min(xs), max(xs)) if xs else (1e9, -1e9))
        return 저장[1]

    def _비킴(self, 왼, 오, 맑, 지금=None):
        """왼 상자를 0 에 두었을 때, 펜 가장자리끼리 `맑` 만큼 비게 하는 오 상자의 가장 작은 x.
        지금 = 이미 정한 x: 높이를 안 따져도 넉넉하면 재지 않고 그대로 돌려준다"""
        if 지금 is not None and 지금 >= self._잉크끝(왼)[1] - self._잉크끝(오)[0] + self.W0 * self.펜실 * 1.1 + 맑:
            return 지금
        적음 = getattr(오, "_비킴값", None)               # 줄나누기·hbox 가 같은 짝을 또 물으면 잰 값 그대로
        if 적음 is not None and 적음[0] is 왼 and 적음[1] == 맑:
            return 적음[2]
        왼면, 오면 = self._면(왼, True), self._면(오, False)
        왼별, 오별 = {}, {}                              # 펜 반지름 → {높이 칸: x}
        for 면, 별 in ((왼면, 왼별), (오면, 오별)):
            for (i, 반), x in 면.items():
                별.setdefault(반, {})[i] = x
        out = -1e9
        for 반, 오칸 in 오별.items():
            for 반2, 왼칸 in 왼별.items():
                d = 반 + 반2 + 맑
                for k in range(int(d / _면칸 + 0.5) + 1):         # k = 두 잉크의 높이 칸 차이
                    h = max(0.0, k - 0.5) * _면칸
                    if h >= d:
                        break
                    옆 = math.sqrt(d * d - h * h)                 # 그 높이 차에서 비켜야 하는 가로 거리
                    for kk in ((k, -k) if k else (0,)):
                        for j, x in 오칸.items():
                            x2 = 왼칸.get(j + kk)
                            if x2 is not None and x2 + 옆 - x > out:
                                out = x2 + 옆 - x
        오._비킴값 = (왼, 맑, out)
        return out

    def _씨앗(self, 줄):
        """줄 글씨 난수를 (seed, 줄 id) 로 새로 심는다: 앞에 줄이 끼거나 다시 지어도 이 줄 글씨는 그대로"""
        self.rng.seed(repr(("줄", self.seed, 줄.get("id"))))
        self.han.rng.seed(repr(("한글", self.seed, 줄.get("id"))))
        self.변rng.seed(repr(("변형", self.seed, 줄.get("id"))))
        self.튐rng.seed(repr(("튐", self.seed, 줄.get("id"))))
        self.흩rng.seed(repr(("흩", self.seed, 줄.get("id"))))
        self.앞튐 = False

    def _손(self, strokes, sz, 긴선=False, 곧게=False):
        """획 꼴을 쓸 때마다 조금 다르게(`획변형`). 긴선 = 분수선·근호(폭은 「보통」까지만) · 곧게 = 숫자 1 처럼 한 획 곧은 글자"""
        폭 = self.곧은폭 if 곧게 else self.선폭 if 긴선 else self.작은폭 if sz < 1.0 else self.획폭
        return 획변형.변형(strokes, self.변rng, 폭, sz, self._끝적음)

    def _펜틈(self, 가, 나) -> float:
        """두 획 묶음의 펜 가장자리 사이 가장 가까운 거리(0 아래면 겹침). 상자 좌표"""
        from .검사 import _선분거리

        def 마디(sts):
            return [(a, b, s["w"] * self.펜실 / 2) for s in sts if not s.get("highlighter")
                    for pc in s["pts"] for a, b in zip(pc, pc[1:] or pc)]
        return min((_선분거리(x[:2], y[:2]) - x[2] - y[2] for x in 마디(가) for y in 마디(나)), default=99.0)

    # ── 낱자 ─────────────────────────────
    def jit(self):
        a, b = self.f.수치["흔들기자리"], self.f.수치["흔들기크기"]
        if self.흔들림 == "반듯하게":
            a = b = 0.0                      # 난수는 그대로 뽑아 표본 고르기가 안 달라지게
        return self.rng.uniform(-a, a), self.rng.uniform(-a, a), 1 + self.rng.uniform(-b, b)

    def _표본(self, 이름):
        L = self.sym.get(이름)
        return self.rng.choice(L) if L else None

    def unit_box(self, u, sz, kind=None, flip=False, scale=1.0, 넓힘=작은넓힘):
        jx, jy, js = self.jit()
        s = self.k_lat * sz * js * scale
        kind = kind or u["kind"]
        sx = s if kind in ("big", "paren") else s * (1 + 넓힘 * max(0.0, self._펜배(sz) / sz - 1))
        w, h = u["w"] * sx, u["h"] * s
        if kind in ("base", "word"):
            top = -h
        elif kind == "desc":
            top = -0.68 * h
        elif kind in ("mid", "big", "paren"):
            top = -self.AXIS * sz - h / 2
        elif kind == "low":
            top = 1.0 * sz - h
        else:
            top = -h
        st = tf(u["strokes"], -sx, -s, jx + w, jy + top + h) if flip else tf(u["strokes"], sx, s, jx, jy + top)
        for x in st:
            x["color"] = None
            x["w"] = x["w"] * self._펜배(sz)
        if kind != "paren" and w < 최소폭 * h:
            # 폭 0 인 세로획(숫자 1·l·|): 옆 글자에 붙으면 15 가 b, 14 가 H 로 읽힌다. 양옆을 띄운다
            pad = (최소폭 * h - w) / 2
            st = tf(st, 1, 1, pad, 0)
            w = 최소폭 * h
        return Box(w, -top, h + top, st, "op" if kind == "mid" else "ord")

    def _낱말상자(self, u, sz, **k):
        """낱말·Σ 표본처럼 `glyph` 를 안 거치고 바로 놓는 표본"""
        b = self.unit_box(u, sz, **k)
        b.strokes = self._손(b.strokes, sz)
        return b

    def glyph(self, ch, sz=1.0):
        b = self._glyph(_대신.get(ch, ch), sz)
        전 = ㅡ치우침(b.strokes) if self._ㅡ글자(ch) else None
        b.strokes = self._손(b.strokes, sz, 곧게=ch in 곧은글자)
        if 전 is not None:              # 초성과 ㅡ 가 따로 움직이면 한쪽으로 치우쳐 보인다: 가로로는 거의 같이
            폭 = ㅡ어긋남폭[1] * sz
            b.strokes = ㅡ맞춤(b.strokes, 전 + max(-폭, min(폭, ㅡ치우침(b.strokes) - 전)))
        if self.흔들림 == "반듯하게" and "가" <= ch <= "힣":       # 숫자·영문은 펴면 2 가 ㄴ 처럼 됨
            b.strokes = 획변형.펴기(b.strokes, sz)
        elif self.흔들림 == "자유롭게" and sz >= 1.0 and not self._촘촘:
            b.strokes = 획변형.흩기(b.strokes, self.흩rng, sz, ch in 곧은글자)
        for s in b.strokes:
            if s.get("color") != "고정":
                s["color"] = None        # 표본의 원래 색은 버리고 줄의 색을 따름
        if ch in 적분기호:
            b.적분 = True                # 위끝·아래끝을 같은 열에 쌓는다(`_적분끝`)
        return b

    def _ell(self, cx, cy, rx, ry, sz=1.0):
        return dict(kind="ellipse", color=None, w=self.펜(sz), pts=[ellipse_pts(cx, cy, rx, ry)])

    def _glyph(self, ch, sz=1.0):
        A = self.AXIS
        if ch == ",":      # 표본 쉼표가 너무 작아 직접 그림
            # 숫자 높이(12)의 0.45 쯤: 3pt 짜리는 펜 굵기에 묻혀 (A, B) 가 (AB) 로 읽혔다
            jx, jy, _ = self.jit()
            return Box(2.8 * sz, 2.6 * sz, 4.8 * sz, [line_stroke(
                quad_pts((1.4 * sz + jx, -2.6 * sz + jy), (2.8 * sz + jx, 1.0 * sz + jy), (0.0 * sz + jx, 4.8 * sz + jy), 8),
                self.펜(sz))])
        if ch == "'":      # 미분 기호(프라임): 글자 머리 위 빗금. 짧으면 h·f 기둥에 묻혀 h'(0) 이 h(0) 으로 읽힌다
            return Box(2.8 * sz, 16.0 * sz, 0, [line_stroke([(2.8 * sz, -16.0 * sz), (0.8 * sz, -10.0 * sz)], self.펜(sz))], "prime")
        if ch == '"':      # 큰따옴표: 빗금 둘
            return Box(5.6 * sz, 16.0 * sz, 0, [line_stroke([(x + 2.8 * sz, -16.0 * sz), (x + 0.8 * sz, -10.0 * sz)], self.펜(sz))
                                                  for x in (0.0, 2.8 * sz)], "prime")
        if "가" <= ch <= "힣":
            if self.흔들림 == "반듯하게":
                self.han.rng.seed(repr(("반듯", ch)))          # 같은 글자는 같은 표본(또박또박)
            r = self.han.음절(ch)
            if not r:
                self.missing.add(ch)
                return self.placeholder(sz)
            sts, w, h, src = r
            키, 내림 = self._한글키(ch, h, src)
            jx, jy, js = self.jit()
            if self.흔들림 == "반듯하게":
                키, 내림 = self.f.수치["한글높이"], 0.0          # 머리와 바닥을 두 줄에 맞춤
            s = sz * js * 키 / h
            if self._ㅡ글자(ch):
                d = ㅡ치우침(sts)
                폭 = ㅡ어긋남폭[0] * h / 키
                if abs(d) > 폭:
                    sts = ㅡ맞춤(sts, math.copysign(폭, d))
                    x0, x1 = ubb(sts)[::2]
                    sts, w = rel(sts, x0, 0), x1 - x0
            elif (넓이 := self._넓힐폭(ch)):
                한계 = 조립폭키움 * max(1.0, h / 키) if src == "조립" else 표본폭키움
                k = max(1.0, min(한계, 넓이 / (w * 키 / h)))
                sts, w = tf(sts, k, 1.0, 0, 0), w * k
            튐 = self._튐()
            if self.흔들림 == "반듯하게":
                k = max(반듯폭[1], min(반듯폭[2], 반듯폭[0] * 키 / (w * 키 / h)))       # 원고지처럼 글자 폭을 고르게
                sts, w, 튐 = tf(sts, k, 1.0, 0, 0), w * k, 0.0
            dy = (내림 + 튐) * sz
            return Box(w * s, h * s - dy, max(0.0, dy), [dict(q, w=q["w"] * self._펜배(sz)) for q in tf(sts, s, s, jx, jy + dy - h * s)], "kor")
        if "ㄱ" <= ch <= "ㅎ":
            b = self.홀자음(ch, sz)
            if b is not None:
                return b
        u = self._표본(ch)
        if u and ch == "t":
            return self._t꼬리(self.unit_box(u, sz), sz)
        if u:
            return self.unit_box(u, sz, scale=self._표본배율(ch, u), 넓힘=작은넓힘 * (2 if ch == "∞" else 1))
        # 표본에 없는 것: 비슷한 표본으로 대신 만들기
        if ch == "s" and self.sym.get("S"):
            return self.unit_box(self.sym["S"][0], sz, scale=0.78)
        if ch == "v" and self.sym.get("V"):
            u = self.sym["V"][0]
            return self.unit_box(u, sz, scale=x높이비 * self.지은높이["cap"] / u["h"] if u["h"] else 0.62)
        if ch == "u" and self.sym.get("n"):
            return self.unit_box(self.sym["n"][0], sz, flip=True)
        if ch == "o":
            r = 3.2 * sz
            return Box(2 * r, 2 * r, 0, [self._ell(r, -r, r, r, sz)])
        if ch == "i":
            return Box(1.6, 11 * sz, 0, [line_stroke([(0.8, -7.5 * sz), (0.8, 0)], self.펜(sz)), self._ell(0.8, -10.5 * sz, 0.2, 0.2, sz)])
        if ch == "<":
            return Box(6 * sz, A * sz + 3.5 * sz, 0, [line_stroke([(6 * sz, -A * sz - 3.5 * sz), (0, -A * sz), (6 * sz, -A * sz + 3.5 * sz)], self.펜(sz))], "op")
        if ch == ">":
            return Box(6 * sz, A * sz + 3.5 * sz, 0, [line_stroke([(0, -A * sz - 3.5 * sz), (6 * sz, -A * sz), (0, -A * sz + 3.5 * sz)], self.펜(sz))], "op")
        if ch == "→":
            return self.arrow(sz)
        if ch == "·":
            return Box(2 * sz, A * sz, 0, [self._ell(1 * sz, -A * sz, 0.3, 0.3, sz)])
        if ch == ".":
            return Box(1.5, 1, 0, [self._ell(0.7, -0.7, 0.3, 0.3, sz)])
        if ch == "…":
            return Box(9 * sz, A * sz, 0, [self._ell((1 + 3.5 * k) * sz, -1.0, 0.3, 0.3, sz) for k in range(3)])
        if ch == "≠" and self.sym.get("="):
            b = self.unit_box(self.sym["="][0], sz)
            b.strokes.append(line_stroke([(b.w * 0.75, -A * sz - 4.5 * sz), (b.w * 0.25, -A * sz + 4.5 * sz)], self.펜(sz)))
            b.asc = max(b.asc, A * sz + 4.5 * sz)
            return b
        if ch == "±" and self.sym.get("+"):
            b = self.unit_box(self.sym["+"][0], sz)
            y = -A * sz + b.w * 0.5 + 1.5 * sz
            b.strokes.append(line_stroke([(0, y), (b.w, y)], self.펜(sz)))
            return b
        if ch in 동그라미글자:
            b = self.동그라미(ch, sz)
            if b is not None:
                return b
        if ch in _로마숫자:
            return self.hbox([self._glyph(c, sz) for c in _로마숫자[ch]], sz)
        # 같은 꼴 대·소문자 표본을 키우거나 줄여 쓰기(C↔c, O↔o …): 그 글씨체 손맛이 남는다
        짝 = ch.lower() if ch.isupper() else ch.upper()
        if ch.upper() in 메움.같은꼴 and 짝 != ch and self.sym.get(짝):
            u = self._표본(짝)
            키 = self.지은높이["cap" if ch.isupper() else "x"]
            return self.unit_box(u, sz, scale=키 / u["h"] if u["h"] else 1.0)
        b = self.지은글자(ch, sz)
        if b is not None:
            return b
        if ch in _첨자글자:
            c, 옮김 = _첨자글자[ch]
            안 = self._glyph(_대신.get(c, c), sz * 첨자글자크기)
            b, dy = Box(안.w), 옮김 * self.지은높이["cap"] * sz
            b.add(안, 0, dy)
            b.asc, b.desc = max(0.0, 안.asc - dy), max(0.0, 안.desc + dy)
            return b
        풀림 = _풀린글자(ch)
        if 풀림:
            if not 풀림.strip():
                return Box(self.SPACE * sz, kind="space")
            return self.hbox([self._glyph(_대신.get(c, c), sz) for c in 풀림], sz)
        self.missing.add(ch)
        return self.placeholder(sz)

    @staticmethod
    def _한글꼴(ch):
        """글자 키를 정하는 꼴: 모음 자리(세로 · ㅗㅛ · ㅜㅠ · ㅡ · 섞임) × 받침"""
        _, j, k = 음절나누기(ch)
        v = JUNG[j]
        꼴 = {"V": "세로", "M": "섞임"}.get(VCLASS[j]) or ("ㅡ" if v == "ㅡ" else "ㅗㅛ" if v in "ㅗㅛ" else "ㅜㅠ")
        return 꼴 + ("+받침" if k else "")

    @staticmethod
    def _ㅡ글자(ch):
        return "가" <= ch <= "힣" and 조판기._한글꼴(ch) == "ㅡ"

    @staticmethod
    def 목표배(ch):
        """글자의 목표 키 ÷ 한글높이: 꼴 배율 + 켜가 많은 만큼"""
        켜 = 글자켜(ch)
        더 = max(층받침더 if JONG[음절나누기(ch)[2]] in 층받침 else 0.0,
                next((d for n, d in 켜더 if 켜 >= n), 0.0) if ch not in 그대로글자 else 0.0)
        return 키배율[조판기._한글꼴(ch)] + 더

    @staticmethod
    def _넓힐폭(ch):
        """빽빽한 글자를 넓혀 둘 폭(pt). 그냥 둘 글자는 0"""
        c, j, k = 음절나누기(ch)
        if ch in 그대로글자:
            return 0.0
        if 글자켜(ch) >= 빽빽켜 or VCLASS[j] == "V" and k and 글자켜(ch, True) >= 빽빽켜세로:
            return 빽빽폭[VCLASS[j]]
        return 겹자음폭 if CHO[c] in 겹자음 and VCLASS[j] == "H" and not k else 0.0

    def _한글키(self, ch, h, src):
        """(놓을 키 pt, 바닥을 기준선보다 내릴 거리 pt: 큰 글자 + · 작은 글자 −)"""
        hh = self.f.수치["한글높이"]
        꼴 = self._한글꼴(ch)
        목 = hh * self.목표배(ch)
        if src == "조립":
            키 = min(목, 조립키움 * h)
        else:
            키 = min(표본키폭[1] * 목, max((짧은키아래 if 꼴 == "ㅡ" else 표본키폭[0]) * 목, h))
        내림 = min(바닥내림최대, (짧은바닥몫 if 꼴 == "ㅡ" else 바닥몫) * (키 - hh))
        if src != "조립":          # 키 차이가 큰 글꼴 꾸러미(감자꽃)는 제 키에 가깝게만 두고, 줄에서 벗어나는 거리는 위 키로 정한 만큼만
            키 = min(표본배폭[1] * h, max(표본배폭[0] * h, 키))
        return 키, 내림

    def _튐(self):
        """이 글자가 줄에서 벗어나는 거리(pt, + 는 아래). 둘이 잇달아 튀면 줄이 기운 것처럼 보여 앞 글자가 튀었으면 건너뜀"""
        p = self.f.수치["튐"]
        if p <= 0:
            return 0.0
        self.앞튐 = not self.앞튐 and self.튐rng.random() < p
        return self.튐rng.choice((-1, 1)) * self.튐rng.uniform(*self.f.수치["튐폭"]) if self.앞튐 else 0.0

    def _중괄호(self, ch, sz):
        """집합 괄호(`\\{ \\}`): 허리가 펜에 묻히지 않게 깊게 꺾은 꼴. 표본이 없어 전에는 소괄호로 바꿔 그렸다"""
        jx, jy, js = self.jit()
        s = sz * js
        반, 목, 끝 = 7.4, 2.5, 4.8
        P = (quad_pts((끝, -반), (목, -반), (목, -반 + 2.8), 5) + quad_pts((목, -2.0), (목, 0.0), (0.0, 0.0), 5)
             + quad_pts((0.0, 0.0), (목, 0.0), (목, 2.0), 5)[1:] + quad_pts((목, 반 - 2.8), (목, 반), (끝, 반), 5))
        a = self.AXIS * sz
        st = [line_stroke([((끝 - x if ch == "}" else x) * s + jx, y * s - a + jy) for x, y in P], self.펜(sz))]
        return Box(끝 * s, a + 반 * s, 반 * s - a, self._손(st, sz, 긴선=True))

    def 동그라미(self, ch, sz):
        """①~⑳ ㉠~㉭ ㉮~㉻ ⓐ~ⓩ: 동그라미 획 + 안 글자(숫자·자음·음절·영문은 이 글씨체 글자). 안 글자가 없으면 None"""
        안 = 동그라미글자[ch]
        두자리 = len(안) == 2 and 안.isdigit()
        r = (두자리반지름 if 두자리 else 동그라미반지름) * sz
        if 두자리:
            ds = [self.unit_box(self._표본(c), sz * 두자리안) if self._표본(c) else None for c in 안]
            if None in ds:
                return None
            inner = Box(0, 0, 0, [], "ord")
            x = 0.0
            for k, d in enumerate(ds):
                if k:                       # 두 숫자의 펜이 붙으면 ⑬ 이 B 로 보인다
                    x = max(x + 0.4 * sz, self._비킴(ds[0], d, 두자리틈 * sz))
                inner.add(d, x, 0)
                x += d.w
            inner.w = x
            inner.asc, inner.desc = max(d.asc for d in ds), 0
        elif 안.isdigit() or ("a" <= 안 <= "z"):
            u = self._표본(안)
            if not u:
                return None
            inner = self.unit_box(u, sz * 동그라미안)
        elif "ㄱ" <= 안 <= "ㅎ":
            st = self.han.홀자음(안)
            if st is None:
                return None
            sts = [dict(x) for x in st["strokes"]]
            bb = ubb(sts)
            if bb[2] - bb[0] <= 0 or bb[3] - bb[1] <= 0:
                return None
            k = 1.2 * r / max(bb[2] - bb[0], bb[3] - bb[1])
            sts = rel(sts, bb[0], bb[1])
            sts = [dict(q, w=q["w"] * self._펜배(sz * 동그라미안)) for q in tf(sts, k, k, 0, -(bb[3] - bb[1]) * k)]
            inner = Box((bb[2] - bb[0]) * k, (bb[3] - bb[1]) * k, 0, sts, "ord")
        else:
            rr = self.han.음절(안)
            if not rr:
                return None
            sts, w, h, _ = rr
            k = 1.25 * r / max(w, h)
            inner = Box(w * k, h * k, 0, [dict(q, w=q["w"] * self._펜배(sz * 동그라미안)) for q in tf(sts, k, k, 0, -h * k)], "ord")
        b = Box(2 * r, self.AXIS * sz + r, max(0, r - self.AXIS * sz), [self._ell(r, -self.AXIS * sz, r, r, sz)], "ord")
        b.add(inner, r - inner.w / 2, -self.AXIS * sz + (inner.asc - inner.desc) / 2)
        return b

    def 홀자음(self, ch, sz):
        """홀로 쓰는 자음(보기 이름 「ㄱ. ㄴ. ㄷ.」): 이 글씨체 한글의 초성·받침 획을 제 크기로 키워 그린다. 획이 없으면 None"""
        부품 = self.han.홀자음(ch)
        if 부품 is None:
            return None
        x0, y0, x1, y1 = ubb(부품["strokes"])
        w, h = x1 - x0, y1 - y0
        if w <= 0 or h <= 0:
            return None
        jx, jy, js = self.jit()
        비 = max(홀자음비[0], min(홀자음비[1], w / h))          # 받침 자리에서 눌린 ㅁ·ㄹ 을 네모지게
        키 = self.f.수치["한글높이"] * 홀자음키 * sz * js * min(1.0, 1.1 / 비)
        폭 = 키 * 비
        st = [dict(q, w=q["w"] * self._펜배(sz)) for q in tf(rel(부품["strokes"], x0, y0), 폭 / w, 키 / h, jx, jy - 키 - 홀자음띄움 * sz)]
        return Box(폭, 키 + 홀자음띄움 * sz, 0, st, "ord")

    def _표본배율(self, ch, u):
        """나머지는 표본 그대로(1.0)."""
        if not u["h"]:
            return 1.0
        cap = self.지은높이["cap"]
        if "A" <= ch <= "Z" and not 0.8 <= u["h"] / cap <= 1.25:
            return cap / u["h"]
        if ch in _아치:
            return min(1.0, x높이비 * cap / u["h"])
        return 1.0

    def _t꼬리(self, b, sz):
        """세로획 아래 끝을 오른쪽으로 말아 올린다."""
        세로 = max(b.strokes, key=lambda s: (lambda ys: max(ys) - min(ys))([yy for pc in s["pts"] for _, yy in pc]), default=None)
        if 세로 is None:
            return b
        x, yb = max((q for pc in 세로["pts"] for q in pc), key=lambda q: q[1])
        h = b.asc + b.desc
        끝 = (x + 0.4 * h, yb - 0.18 * h)
        b.strokes.append(line_stroke(quad_pts((x, yb), (x + 0.16 * h, yb + 0.04 * h), 끝, 8), self.펜(sz)))
        b.w = max(b.w, 끝[0] + 0.3 * sz)
        return b

    def 지은글자(self, ch, sz=1.0):
        """`메움.글자표` 의 획으로 짓기(꾸러미 굵기·대문자 높이·폭 비율에 맞춤). 없는 글자면 None."""
        g = 메움.글자표.get(ch)
        if g is None:
            return None
        자리, 너비, 획들 = g
        jx, jy, js = self.jit()
        s = self.k_lat * sz * js * self.지은높이["x" if 자리 == "x" else "cap"]
        if 자리 == "big":
            s *= 1.5
        sx = s * self.지은폭.get(자리, 1.0)
        dy = -s if 자리 in ("cap", "x") else -self.AXIS * sz       # cap·x 는 기준선 1, 나머지는 가운데 줄 0
        sts = [line_stroke([(jx + x * sx, jy + dy + y * s) for x, y in p], self.펜(sz)) for p in 획들]
        ys = [q[1] for st in sts for q in st["pts"][0]]
        return Box(너비 * sx, max(0.0, -min(ys)), max(0.0, max(ys)), sts, "op" if 자리 == "op" else "ord")

    def placeholder(self, sz):
        return Box(7 * sz, 12 * sz, 0, [dict(kind="rect", color="고정", w=0.5,
                                             pts=[[(0, -12 * sz), (7 * sz, -12 * sz), (7 * sz, 0), (0, 0), (0, -12 * sz)]])])

    def arrow(self, sz, L=9.0):
        a = -self.AXIS * sz
        L *= sz
        return Box(L, self.AXIS * sz + 2.2 * sz, 0, [line_stroke([(0, a), (L, a)], self.펜(sz)),
                                                       line_stroke([(L - 2.6 * sz, a - 2.2 * sz), (L, a), (L - 2.6 * sz, a + 2.2 * sz)], self.펜(sz))], "op")

    def 기호상자(self, ch, sz):
        """LaTeX 명령이 바뀐 글자 하나(→ 는 늘 그리던 화살표)"""
        if ch == "→":
            b = self.arrow(sz)
            b.strokes = self._손(b.strokes, sz)
            return b
        b = self.glyph(ch, sz)
        if ch in BIN_OPS or 메움.글자표.get(ch, ("",))[0] == "op":
            b.kind = "op"
        return b

    def 위표(self, cmd, b, sz):
        """\\vec \\hat \\bar \\tilde \\dot \\underline: 안 내용 위(아래)에 표"""
        n = len(b.strokes)
        out = self._위표(cmd, b, sz)
        out.strokes[n:] = self._손(out.strokes[n:], sz)
        if cmd != "underline" and out.strokes[:n]:      # 획변형으로 안 글자가 자라 표에 닿으면 표만 그만큼 올림
            틈 = self._펜틈(out.strokes[:n], out.strokes[n:])
            if 틈 < 닿음틈:
                올림 = 닿음틈 - 틈
                out.strokes[n:] = [dict(s, pts=[[(x, y - 올림) for x, y in pc] for pc in s["pts"]]) for s in out.strokes[n:]]
                out.asc += 올림
        return out

    def _위표(self, cmd, b, sz):
        out = Box(b.w, b.asc, b.desc, list(b.strokes), b.kind)
        w, y = max(b.w, 3.0 * sz), -b.asc - self._선틈(sz, sz, 1.2)
        if cmd in ("vec", "overrightarrow"):
            y -= 1.2 * sz                       # 화살촉이 아래로도 벌어지는 만큼
            out.strokes += [line_stroke([(0, y), (w, y)], self.펜(sz)),
                            line_stroke([(w - 2.0 * sz, y - 1.4 * sz), (w, y), (w - 2.0 * sz, y + 1.4 * sz)], self.펜(sz))]
        elif cmd in ("hat", "widehat"):
            out.strokes.append(line_stroke([(w * 0.2, y + 0.6 * sz), (w * 0.5, y - 1.4 * sz), (w * 0.8, y + 0.6 * sz)], self.펜(sz)))
        elif cmd in ("tilde", "widetilde"):
            out.strokes.append(line_stroke([(w * (0.15 + 0.7 * t / 12), y - 0.8 * sz * math.sin(2 * math.pi * t / 12))
                                            for t in range(13)], self.펜(sz)))
        elif cmd in ("dot", "ddot"):
            for k in ((0.5,) if cmd == "dot" else (0.35, 0.65)):
                out.strokes.append(self._ell(w * k, y, 0.3, 0.3, sz))
        elif cmd == "underline":
            yy = b.desc + self._선틈(sz, sz, 1.2)
            out.strokes.append(line_stroke([(0, yy), (w, yy)], self.펜(sz)))
            out.desc = yy + 0.5 * sz
            return out
        else:                                   # bar · overline
            out.strokes.append(line_stroke([(0, y), (w, y)], self.펜(sz)))
        out.asc = -y + 1.6 * sz
        out.w = max(b.w, w)
        return out

    # ── 이어 놓기 ───────────────────────────
    def _자리(self, boxes, sz=1.0):
        """상자마다 x 시작 자리, 끝 x"""
        xs = []
        x = 0.0
        prev = None
        이름뒤 = 0.0                      # 연산자 이름(curl) 뒤 띄움 자리: 사이 공백 폭 합(없으면 0)
        이름있음 = False
        앞둘 = []
        for b in boxes:
            if b.kind == "space":
                xs.append(x)
                x += b.w
                if 이름있음:
                    이름뒤 += b.w
                prev = None
                continue
            이름 = getattr(b, "연산자이름", False)
            if 이름있음 or (이름 and prev is not None):
                # 연산자 이름 앞뒤는 연산자 틈만큼(`\,` 를 써도 손글씨 l·F 기둥이 붙어 보임). 사이 공백은 절반만 더함
                x += self.GAP_OP * sz - 이름뒤 * 0.5
                prev = None
            이름있음, 이름뒤 = 이름, 0.0
            if prev is not None:
                if b.kind == "op" or prev.kind == "op":
                    x += self.GAP_OP * sz
                elif b.kind == "kor" and prev.kind == "kor":
                    x += self.GAP_SYL * 음절틈배 * sz
                elif (b.kind == "kor") != (prev.kind == "kor") and "punct" not in (b.kind, prev.kind):
                    x += 한글옆틈 * sz
                elif b.kind == "punct":
                    x += 0.6 * sz
                elif b.kind == "prime" or prev.kind == "prime":
                    x += 1.2 * sz
                elif getattr(b, "낱말", False) or getattr(prev, "낱말", False):
                    x += 낱말틈 * sz
                elif prev.kind == "punct":
                    x += 4.4 * sz          # 쉼표 뒤: 수식 안 (A, B) 는 띄어쓰기가 없어 붙으면 (AB) 로 읽힌다
                elif getattr(prev, "위첨자", False):
                    x += (self.GAP_ATOM + 위첨자뒤) * sz      # 3²( : 높이 선 괄호 머리가 지수에 닿지 않게
                else:
                    x += self.GAP_ATOM * sz
            # 위 틈은 상자끼리라 펜 굵기를 모른다: 앞 글자 둘의 잉크와 펜 가장자리끼리 맑은 틈이 남게 더 민다(한글끼리는 닿을 때만)
            for a, ax in 앞둘:
                if a.kind == "kor" and b.kind == "kor":
                    if a is prev:
                        x = max(x, ax + self._비킴(a, b, 한글맑 * sz, x - ax))
                elif x - ax - a.w < 6.0 * sz:
                    맑 = 부호틈 if {a.kind, b.kind} & {"punct", "prime"} else 맑은틈
                    x = max(x, ax + self._비킴(a, b, 맑 * max(sz, 0.8), x - ax))
            x += getattr(b, "앞벌림", 0.0)          # 세로 줄맞춤(`_줄맞춤`)
            xs.append(x)
            앞둘 = 앞둘[-1:] + [(b, x)]
            x += b.w
            prev = b
        return xs, x

    def hbox(self, boxes, sz=1.0):
        boxes = [b for b in boxes if b is not None]
        xs, end = self._자리(boxes, sz)
        out = Box()
        for b, x in zip(boxes, xs):
            if b.kind == "space":
                continue
            out.add(b, x)
            out.asc = max(out.asc, b.asc)
            out.desc = max(out.desc, b.desc)
        out.w = end
        return out

    # ── 수식 읽기 ───────────────────────────
    def math_list(self, s, sz=1.0, 앞=None):
        """수식 → 맨 바깥 상자 목록(연산자 앞은 끊어도 되는 자리). 앞 = 이 수식이 줄 글에서 시작하는 자리
        (주면 획마다 `src` = 그 획을 낸 글자의 줄 글 자리)"""
        self.src, self.i, self._앞 = s, 0, 앞
        boxes = self.seq_list(sz, end=None)
        self._앞 = None
        self._끊는정도(boxes)
        return boxes

    @staticmethod
    def _끊는정도(boxes):
        """수식 맨 바깥 상자의 `brk`: 1.5 등호·관계 기호 앞, 1 덧셈·뺄셈 앞, 0.5 곱셈 앞(글씨를 줄여도 안 들 때만), 0.3 대괄호·절댓값
        안쪽 연산자(더 마지막). 앞이 연산자인 `-`(「=-2」)는 부호라 앞에서 안 끊는다"""
        글들 = [getattr(b, "글", "") for b in boxes]
        깊이, d, 막대 = [], 0, {c: 글들.count(c) // 2 * 2 for c in ("|", "\\|", "\\vert", "\\Vert")}
        본막대 = dict.fromkeys(막대, 0)
        여는 = sum(c in _여는글 for c in 글들) - sum(c in _닫는글 for c in 글들)
        for c in 글들:
            if c in _닫는글:
                d = max(0, d - 1)
            elif c in 막대 and 본막대[c] % 2:
                본막대[c] += 1
                d = max(0, d - 1)
            깊이.append(d)
            if c in _여는글:
                if 여는 > 0:                     # 짝 없이 열기만 한 괄호(「\\left\\{ … \\right.」)는 안 센다
                    여는 -= 1
                else:
                    d += 1
            elif c in 막대 and 본막대[c] < 막대[c] and 본막대[c] % 2 == 0:
                본막대[c] += 1
                d += 1
        앞 = None
        for b, c, d in zip(boxes, 글들, 깊이):
            if b.kind == "space":
                continue
            if b.kind == "op" and 앞 is not None and 앞.kind != "op":
                정도 = 1.0 if c in ("+", "-", "\\pm", "\\mp", "±") else 0.5 if c in ("\\times", "\\div", "×", "÷", "\\cdot", ":") else 1.5
                b.brk = 0.3 if d else 정도
            elif 앞 is not None and 앞.kind == "punct" and not d:
                b.brk = 1.2                      # `x=1,~y=2`: 쉼표 뒤
            앞 = b

    def peek(self):
        return self.src[self.i] if self.i < len(self.src) else ""

    def group(self, sz):
        """{…} 또는 낱자 하나"""
        while self.peek() == " ":
            self.i += 1
        if self.peek() == "{":
            self.i += 1
            b = self.seq(sz, end="}")
            self.i += 1
            return b
        if not self.peek():
            return Box()
        return self.atom(sz) or Box()

    def command(self):
        m = re.match(r"\\([A-Za-z]+)", self.src[self.i:])
        if not m:                         # \, \; \! \{ 같은 한 글자 명령
            c = self.src[self.i + 1:self.i + 2]
            self.i += 1 + len(c)
            return c
        self.i += len(m.group(0))
        return m.group(1)

    def atom(self, sz):
        i = self.i
        b = self._atom(sz)
        if b is not None:
            b.글 = self.src[i:self.i].strip()
        if b is not None and getattr(self, "_앞", None) is not None:
            _자리표(b.strokes, self._앞 + i)
        return b

    def _atom(self, sz):
        c = self.peek()
        if c == "\\":
            cmd = self.command()
            if cmd in ("{", "}", "lbrace", "rbrace"):
                return self._중괄호({"lbrace": "{", "rbrace": "}"}.get(cmd, cmd), sz)
            if cmd in 메움.명령기호:
                return self.기호상자(메움.명령기호[cmd], sz)
            if cmd in (",", ";", ":", "!", " ", "\\", "quad", "qquad"):
                return Box(self.SPACE * sz * (0.5 if cmd in ",;:! " else 1.0), kind="space")
            if cmd in ("left", "right", "middle"):
                if self.peek() == ".":           # \left. \right. : 보이지 않는 구분자
                    self.i += 1
                return None
            if cmd in ("displaystyle", "textstyle", "limits", "nolimits", "big", "Big", "bigg", "Bigg",
                       "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr"):
                return None
            if cmd == "begin":
                return self.환경(sz)
            if cmd == "end":                     # 짝 없는 \end{…}: 이름째 버림
                self._묶음글()
                return None
            if cmd == "hline":
                return None
            if cmd in _위표:
                return self.위표(cmd, self.group(sz), sz)
            if cmd == "not":
                b = self.group(sz)
                b.strokes.append(line_stroke([(b.w * 0.75, -self.AXIS * sz - 4.5 * sz),
                                              (b.w * 0.25, -self.AXIS * sz + 4.5 * sz)], self.펜(sz)))
                return b
            if cmd in ("boxed", "fbox"):          # 상자 친 수식(_02 `\boxed{??}`): 둘레에 네모
                b = self.group(sz)
                p = self._선틈(sz, sz)
                top, bot = -max(b.asc, 9.0 * sz) - p, max(b.desc, 2.0 * sz) + p
                m = 1.5 * sz                         # 앞뒤 글자(∬_A 의 A)와 네모 사이 틈
                w = b.w + 2 * p
                out = Box(w + 2 * m, -top, bot,
                          [line_stroke([(m, top), (m + w, top), (m + w, bot), (m, bot), (m, top)], self.펜(sz))])
                out.add(b, m + p)
                return out
            if cmd == "binom":
                n, r = self.group(sz), self.group(sz)
                return self.parens(self.frac(n, r, sz, 선=False), sz)
            if cmd in ("text", "mathrm", "mathbf", "operatorname", "textrm", "textbf", "textit", "mathit",
                       "mathsf", "mathbb", "mathcal", "mathscr", "boldsymbol", "bm", "mbox"):
                while self.peek() == " ":
                    self.i += 1
                if self.peek() == "{":
                    j = self.src.index("}", self.i) if "}" in self.src[self.i:] else len(self.src)
                    t = self.src[self.i + 1:j]
                    self.i = j + 1
                    out = self.hbox(self.text_run(t, sz), sz)
                    if cmd in ("mathrm", "operatorname") and re.fullmatch(r"[A-Za-z]{2,}", t):
                        out.연산자이름 = True            # curl·div·grad: 앞뒤 글자와 띄움
                    return out
                return None
            if cmd == "frac" or cmd == "dfrac" or cmd == "tfrac":
                return self.frac(self.group(sz), self.group(sz), sz)
            if cmd == "sqrt":
                차수 = None
                if self.peek() == "[":
                    j = self.src.find("]", self.i)
                    j = len(self.src) if j < 0 else j
                    차수 = self.math_box(self.src[self.i + 1:j], sz * max(self.SUB, 차수최소))
                    self.i = j + 1
                return self.sqrt(self.group(sz), sz, 차수)
            if cmd == "C":
                n = self.group(sz * 첨자최소)
                r = self.group(sz * 첨자최소)
                C = self.glyph("C", sz)
                b = Box()
                b.add(n, 0, 2.6 * sz)
                x = max(n.w + 0.6 * sz, self._비킴(b, C, 맑은틈 * sz))
                b.add(C, x)
                아래 = Box(r.w)
                아래.add(r, 0, 2.6 * sz)
                x += max(C.w + 0.4 * sz, self._비킴(C, 아래, 맑은틈 * sz))
                b.add(아래, x)
                b.w = x + r.w
                b.asc = C.asc
                b.desc = max(C.desc, 2.6 * sz + n.desc, 2.6 * sz + r.desc)
                return b
            if cmd in 메움.함수이름:
                u = self._표본(cmd)
                b = self._낱말상자(u, sz, kind="desc" if cmd == "log" else "word") if u else self.hbox(self.text_run(cmd, sz), sz)
                b.낱말 = True
                if cmd == "lim" and self.peek() == "_":
                    self.i += 1
                    sub = self.group(sz * 첨자최소)
                    out = Box()
                    out.낱말 = True
                    틈 = self._선틈(sz, sz * 첨자최소)
                    w = max(b.w, sub.w)
                    out.add(b, (w - b.w) / 2)
                    out.add(sub, (w - sub.w) / 2, b.desc + 틈 + sub.asc)
                    out.w, out.asc, out.desc = w, b.asc, b.desc + 틈 + sub.asc + sub.desc
                    return out
                return b
            if cmd == "sum":
                lo = hi = None
                for _ in range(2):
                    if self.peek() == "_":
                        self.i += 1
                        lo = self.group(sz * 첨자최소)
                    elif self.peek() == "^":
                        self.i += 1
                        hi = self.group(sz * 첨자최소)
                u = self.sym.get("Σ")
                sg = self._낱말상자(u[0], sz, kind="big", scale=0.85) if u else self.placeholder(sz)
                w = max(sg.w, lo.w if lo else 0, hi.w if hi else 0)
                틈 = self._선틈(sz, sz * 첨자최소)
                out = Box()
                out.add(sg, (w - sg.w) / 2)
                out.asc, out.desc = sg.asc, sg.desc
                if hi:
                    out.add(hi, (w - hi.w) / 2, -sg.asc - 틈 - hi.desc)
                    out.asc = sg.asc + 틈 + hi.asc + hi.desc
                if lo:
                    out.add(lo, (w - lo.w) / 2, sg.desc + 틈 + lo.asc)
                    out.desc = sg.desc + 틈 + lo.asc + lo.desc
                out.w = w
                return out
            # 모르는 명령: 빈 네모 대신 이름을 글자로 써 둔다(읽을 수 있게)
            self.모르는명령.add("\\" + cmd)
            return self.hbox(self.text_run(cmd, sz), sz)
        self.i += 1
        if c == "(" and self._닫는괄호있음():
            inner = self.seq(sz, end=")")
            self.i += 1
            return self.parens(inner, sz)
        if c == "{":
            b = self.seq(sz, end="}")
            self.i += 1
            return b
        if c in " }":
            return None
        if c in "~`":                      # 한글 수식의 공백 기호: 글자로 그리지 않고 틈으로(\, 와 같은 폭)
            return Box(self.SPACE * sz * 0.5, kind="space")
        b = self.glyph(c, sz)
        if _대신.get(c, c) in BIN_OPS:
            b.kind = "op"
        if c == ",":
            b.kind = "punct"
        return b

    def _닫는괄호있음(self):
        """읽는 자리 뒤에 이 `(` 의 짝 `)` 가 있는가. `$(\\because$ 조건 (가)$)$` 처럼 수식이 괄호 가운데서 끊기면
        짝이 없다. 그때 늘어나는 괄호 한 쌍을 그리면 뒤의 `)` 와 합쳐 두 겹이 된다."""
        d = 0
        for c in self.src[self.i:]:
            if c in "({":
                d += 1
            elif c == "}":
                if d == 0:
                    return False
                d -= 1
            elif c == ")":
                if d == 0:
                    return True
                d -= 1
        return False

    def seq_list(self, sz, end):
        boxes = []
        while self.i < len(self.src) and self.peek() != end:
            c = self.peek()
            if c in "^_" and boxes and (getattr(boxes[-1], "적분", False) or getattr(boxes[-1], "적분끝", None)):
                self.i += 1
                sc = self.group(sz * max(self.SUB, 첨자최소))
                앞 = boxes[-1]
                기호, 끝 = (앞, {}) if getattr(앞, "적분", False) else 앞.적분끝
                boxes[-1] = self._적분끝(기호, dict(끝, **{c: sc}), sz)
                continue
            if c in "^_" and boxes:
                self.i += 1
                sc = self.group(sz * max(self.SUB, 첨자최소))
                base = boxes[-1]
                b = Box()
                b.add(base, 0)
                b.asc, b.desc, b.kind = base.asc, base.desc, base.kind
                # 앞쪽 첨자({}_{3}H): 밑이 비었으니 첨자 뒤에 틈을 둔다. 보통 첨자는 밑 글자 뒤에 틈
                x = base.w + 첨자틈 * sz if base.w > 0 else 0.0
                if c == "^":
                    dy = -max(6.5 * sz, base.asc - 0.45 * (sc.asc + sc.desc))
                    b.asc = max(base.asc, sc.asc - dy)
                else:
                    dy = 3.2 * sz
                    b.desc = max(base.desc, dy + sc.desc)
                놓 = Box(sc.w)
                놓.add(sc, 0, dy)
                if base.w > 0:
                    x = max(x, self._비킴(base, 놓, 맑은틈 * sz))
                b.add(놓, x)
                b.w = x + sc.w + (0.0 if base.w > 0 else 첨자틈 * sz)
                b.위첨자 = c == "^" and base.w > 0
                b.글 = getattr(base, "글", "")
                boxes[-1] = b
                continue
            if c in "^_":            # 앞에 붙을 것이 없는 첨자({}_3C_1 의 앞쪽): 빈 밑에 붙임
                boxes.append(Box())
                continue
            b = self.atom(sz)
            if b is not None:
                boxes.append(b)
        return boxes

    def _적분끝(self, 기호, 끝, sz):
        """적분 기호 + 위끝(^)·아래끝(_): 둘 다 기호 오른쪽 같은 x 에서 시작, 위끝은 기호 꼭대기·아래끝은 바닥에 맞춤.
        보통 첨자처럼 차례로 감싸면 위끝이 아래끝 폭만큼 오른쪽으로 밀린다."""
        b = Box()
        b.add(기호, 0)
        b.asc, b.desc, b.kind = 기호.asc, 기호.desc, 기호.kind
        x = 기호.w + 적분끝틈 * sz
        w = 0.0
        hi, lo = 끝.get("^"), 끝.get("_")

        def 잉크왼(c):            # 상자 왼끝 ↔ 잉크 왼끝(「1」은 가운데 세로선이라 상자 왼끝보다 안쪽)
            xs = [q[0] for s in c.strokes for pc in s["pts"] for q in pc]
            return min(xs) if xs else 0.0

        벌림 = 0.0                # 위끝·아래끝이 둘 다 분수처럼 높으면 가운데서 만난다: 반씩 위아래로 벌린다
        if hi is not None and lo is not None:
            사이 = (기호.asc + 기호.desc + 2 * 적분끝높이 * sz) - (hi.asc + hi.desc) - (lo.asc + lo.desc)
            작은 = sz * 첨자최소
            벌림 = max(0.0, self._선틈(작은, 작은) - 사이) / 2

        # 획변형으로 기호 허리·꼬리가 끝 글자 쪽으로 자란 만큼 둘 다 같이 비킨다(같은 열 유지)
        위dy = hi.asc - 기호.asc - 적분끝높이 * sz - 벌림 if hi is not None else 0.0
        아래dy = 기호.desc + 적분끝높이 * sz - lo.desc + 벌림 if lo is not None else 0.0
        for c, dy in ((hi, 위dy), (lo, 아래dy)):
            if c is not None and c.strokes:
                놓 = Box()
                놓.add(c, -잉크왼(c), dy)
                x = max(x, self._비킴(기호, 놓, 선맑 * sz))

        if hi is not None and lo is not None:          # 획변형으로 자란 위끝·아래끝이 서로 닿으면 그만큼만 더 벌림
            위놓, 아래놓 = Box(), Box()
            위놓.add(hi, -잉크왼(hi), 위dy)
            아래놓.add(lo, -잉크왼(lo), 아래dy)
            틈 = self._펜틈(위놓.strokes, 아래놓.strokes)
            if 틈 < 닿음틈:
                위dy -= (닿음틈 - 틈) / 2
                아래dy += (닿음틈 - 틈) / 2

        if hi is not None:
            dy = 위dy                                        # 위끝 머리 = 기호 꼭대기보다 조금 위
            dx = x - 잉크왼(hi)
            b.add(hi, dx, dy)
            b.asc = max(b.asc, hi.asc - dy)
            w = max(w, dx + hi.w - x)
        if lo is not None:
            dy = 아래dy                                      # 아래끝 바닥 = 기호 바닥보다 조금 아래
            dx = x - 잉크왼(lo)
            b.add(lo, dx, dy)
            b.desc = max(b.desc, dy + lo.desc)
            w = max(w, dx + lo.w - x)
        b.w = x + w if w > 0 else 기호.w
        b.적분끝 = (기호, 끝)
        return b

    def seq(self, sz, end):
        return self.hbox(self.seq_list(sz, end), sz)

    def math_box(self, s, sz, 앞=None):
        """따로 떼어 읽은 수식 조각 하나(\\sqrt[n] 의 n, 행렬 칸): 읽던 자리는 그대로 둔다. 앞 = 그 조각의 줄 글 자리"""
        자리 = self.src, self.i, getattr(self, "_앞", None)
        self.src, self.i, self._앞 = s, 0, 앞
        b = self.seq(sz, end=None)
        self.src, self.i, self._앞 = 자리
        return b

    def _선비킴(self, c, 위, 지금, sz):
        """가로선과 c 의 기준선 사이 거리: 지금 값으로 펜 가장자리가 선맑 안이면(획변형으로 글자가 자람) 모자란 만큼 더. 위 = 선이 c 위에"""
        끝 = [(-y if 위 else y) + s["w"] / 2 for s in c.strokes if not s.get("highlighter") for pc in s["pts"] for _, y in pc]
        return max(지금, max(끝) + self.펜(sz) / 2 + 선맑 * sz) if 끝 else 지금

    def frac(self, num, den, sz, 선=True):
        L = max(num.w, den.w) + 3.0 * sz
        ax = self.AXIS * sz
        g = self.FR_GAP * sz
        위, 아래 = g + num.desc, g + den.asc                   # 분수선 ↔ 분자·분모 기준선
        if 선:
            위, 아래 = self._선비킴(num, False, 위, sz), self._선비킴(den, True, 아래, sz)
        b = Box(L, ax + 위 + num.asc, -ax + 아래 + den.desc)
        b.add(num, (L - num.w) / 2, -ax - 위)
        b.add(den, (L - den.w) / 2, -ax + 아래)
        if 선:
            b.strokes += self._손([line_stroke([(0, -ax), (L, -ax)], self.펜(sz))], sz, 긴선=True)
        b.desc = max(b.desc, 0)
        return b

    def sqrt(self, c, sz, 차수=None):
        top = -self._선비킴(c, True, c.asc + self._선틈(sz, sz), sz)
        bot = c.desc + 0.8 * sz
        mid = (top + bot) / 2 + 1.5 * sz
        x0 = 8.0 * sz
        갈고리 = [(0, mid), (1.6 * sz, mid - 1.0 * sz), (3.8 * sz, bot), (6.6 * sz, top)]
        x0 = max(x0, self._비킴(Box(strokes=[line_stroke(갈고리, self.펜(sz))]), c, 맑은틈 * sz))     # 안 글자가 빗금에 안 닿게
        st = self._손([line_stroke(갈고리 + [(x0 + c.w + 1.5 * sz, top)], self.펜(sz))], sz, 긴선=True)
        b = Box(x0 + c.w + 1.5 * sz, -top, bot, st)
        b.add(c, x0)
        if 차수 is None:
            return b
        dy = mid - self._선틈(sz, sz * max(self.SUB, 차수최소)) - 차수.desc      # 거듭제곱근 차수: 뿌리 갈고리 위 왼쪽
        놓 = Box()
        놓.add(차수, 0, dy)
        d = max(0.0, 차수.w - 3.5 * sz, self._비킴(놓, Box(strokes=[line_stroke(갈고리, self.펜(sz))]), 맑은틈 * sz))
        out = Box(b.w + d, max(b.asc, -dy + 차수.asc), b.desc)
        out.add(차수, 0, dy)
        out.add(b, d)
        return out

    def parens(self, inner, sz):
        top, bot = -inner.asc - 1.0 * sz, inner.desc + 1.0 * sz
        h = max(bot - top, 13.0 * sz)
        if h == 13.0 * sz:
            top = -self.AXIS * sz - h / 2
            bot = top + h
        # 분수처럼 높은 것을 감싸 늘인 괄호는 머리·꼬리가 앞 글자 쪽으로 휘어 `3\left(` 의 3 에 닿는다:
        # 앞에 괄호틈만큼 띄운다. 한 줄 글을 감싼 괄호(높이 14~18)는 그대로
        x = 괄호틈 * sz if h > 늘인괄호 * sz else 0
        return self._감싸기(inner, "(", ")", top, bot, x, sz)

    def _감싸기(self, inner, 왼, 오른, top, bot, x, sz):
        """inner 양옆에 top~bot 높이로 늘인 여닫이(빈 글이면 그쪽은 없음). x = 왼 여닫이 앞 틈"""
        out = Box()
        if 왼:
            pb = self._늘인(왼, top, bot, sz)
            out.add(pb, x)
            x += max(pb.w + 괄호틈 * sz, self._비킴(pb, inner, 맑은틈 * sz))
        out.add(inner, x)
        if not 오른:
            x += inner.w
        else:
            pb = self._늘인(오른, top, bot, sz)
            x += max(inner.w + 괄호틈 * sz, self._비킴(inner, pb, 맑은틈 * sz))
            out.add(pb, x)
            x += pb.w
        out.w, out.asc, out.desc = x, max(-top, inner.asc), max(bot, inner.desc)
        return out

    def _늘인(self, ch, top, bot, sz):
        b = self._늘인꼴(ch, top, bot, sz)
        b.strokes = self._손(b.strokes, sz)
        return b

    def _늘인꼴(self, ch, top, bot, sz):
        """top~bot 높이로 늘인 여닫이 하나: ( ) [ ] 는 표본, 없으면 지은 꼴. | ‖ 는 세로줄"""
        h = bot - top
        u = self._표본(ch) if ch in "()[]" else None
        if u:
            s = self.k_lat * sz * max(1.0, (h / (u["h"] * self.k_lat * sz)) ** 0.4)
            sy = h / u["h"]
            return Box(u["w"] * s, -top, bot, [dict(q, color=None, w=q["w"] * self._펜배(sz)) for q in tf(u["strokes"], s, sy, 0, top)])
        if ch in "()":                             # 괄호 표본이 없는 꾸러미: 2차 곡선 하나
            w = 0.22 * h
            a, b_ = (w, top), (w, bot)
            cc = (-w * 0.9, (top + bot) / 2) if ch == "(" else (w * 2.9, (top + bot) / 2)
            if ch == ")":
                a, b_ = (0, top), (0, bot)
                cc = (2 * w, (top + bot) / 2)
            return Box(w, -top, bot, [dict(kind="quad", color=None, w=self.펜(sz), pts=[quad_pts(a, cc, b_)])])
        if ch in ("|", "‖"):
            xs = (0.6 * sz,) if ch == "|" else (0.6 * sz, 2.8 * sz)
            return Box(xs[-1] + 0.6 * sz, -top, bot, [line_stroke([(x, top), (x, bot)], self.펜(sz)) for x in xs])
        _, 너비, 획들 = 메움.글자표[ch]               # [ ] { }: 지은 꼴(y -0.52~0.52)을 높이에 맞춰 늘임
        k = 13.0 * sz * max(1.0, (h / (13.0 * sz)) ** 0.4)
        return Box(너비 * k, -top, bot, [line_stroke([(x * k, top + (y + 0.52) / 1.04 * h) for x, y in p], self.펜(sz))
                                         for p in 획들])

    def 환경(self, sz):
        """`\\begin{이름} … \\end{이름}`: 행렬·cases·array 를 칸 맞춰 쌓고 여닫이를 행렬 높이만큼 늘인다"""
        이름 = self._묶음글().strip()
        if 이름 == "array":
            self._묶음글()                        # 칸 꼴 {cc|c}: 버림(가운데 맞춤)
        몸자리 = self.i
        몸, self.i = _환경몸(self.src, self.i)
        앞 = getattr(self, "_앞", None)
        줄들, r자리 = [], 몸자리
        앞폭, self.획폭 = self.획폭, self.작은폭         # 행렬 칸은 줄이 촘촘해 「보통」까지만
        앞촘촘, self._촘촘 = self._촘촘, True
        for r in _칸나누기(몸, "\\\\"):      # 칸마다 줄 글 자리(`src`)를 이어 단다: 칸 안 `색항`·`형광`·`to` 가 그 칸을 찾게
            z, c자리 = [], r자리
            for c in _칸나누기(r, "&"):
                z.append(self.math_box(_가장자리공백(c), sz, 앞=None if 앞 is None else 앞 + c자리))
                c자리 += len(c) + 1
            줄들.append(z)
            r자리 += len(r) + 2
        self.획폭, self._촘촘 = 앞폭, 앞촘촘
        if len(줄들) > 1 and not any(c.strip() for c in _칸나누기(_칸나누기(몸, "\\\\")[-1], "&")):
            줄들.pop()                            # 끝에 붙은 `\\`
        작게 = 이름 == "smallmatrix"
        칸틈, 줄틈 = (행렬칸틈 * (0.7 if 작게 else 1.0)) * sz, 행렬줄틈 * sz
        열수 = max(len(z) for z in 줄들)
        열폭 = [max((z[j].w for z in 줄들 if j < len(z)), default=0.0) for j in range(열수)]
        최소위 = 0.8 * self.f.수치["숫자높이"] * sz
        높이 = [(max([최소위] + [c.asc for c in z]), max([0.0] + [c.desc for c in z])) for z in 줄들]
        # 줄마다 앞 줄과의 틈. 두 줄에 다 분수(글자보다 훨씬 높은 칸)가 있으면 넓힌다
        높은 = ["frac" in r and a + d > 1.7 * 최소위 / 0.8 for r, (a, d) in zip(_칸나누기(몸, "\\\\"), 높이)]
        틈들 = [0.0] + [행렬분수틈 * sz if 높은[i - 1] and 높은[i] else 줄틈 for i in range(1, len(줄들))]
        전체 = sum(a + d for a, d in 높이) + sum(틈들)
        top = -self.AXIS * sz - 전체 / 2
        b = Box(sum(열폭) + 칸틈 * (열수 - 1), -top, top + 전체)
        y = top
        for z, (a, d), 틈 in zip(줄들, 높이, 틈들):
            y += 틈 + a
            x = 0.0
            for j, c in enumerate(z):
                b.add(c, x + (0 if 이름 in ("cases", "aligned") else (열폭[j] - c.w) / 2), y)
                x += 열폭[j] + 칸틈
            y += d
        여닫 = _여닫이.get(이름)
        if not 여닫:                             # 여닫이 없는 행렬: 옆 행렬·`=` 에 붙지 않게 양옆을 띄움
            out = Box(b.w + 2 * 괄호틈 * sz, b.asc, b.desc)
            out.add(b, 괄호틈 * sz)
            return out
        return self._감싸기(b, 여닫[0], 여닫[1], -b.asc - 1.0 * sz, b.desc + 1.0 * sz, 괄호틈 * sz, sz)

    def _묶음글(self):
        """읽는 자리의 `{…}` 안 글을 그대로 떼어 낸다(없으면 빈 글)"""
        while self.peek() == " ":
            self.i += 1
        if self.peek() != "{":
            return ""
        j = self.src.find("}", self.i)
        j = len(self.src) if j < 0 else j
        t = self.src[self.i + 1:j]
        self.i = j + 1
        return t

    # ── 글줄 ────────────────────────────────
    def text_run(self, t, sz=1.0, 앞=None):
        """수식 밖 글 → 상자 목록. 앞 = 이 글이 줄 글에서 시작하는 자리(주면 획마다 `src`)"""
        boxes = []
        i = 0
        while i < len(t):
            if 앞 is not None and boxes:
                _자리표(boxes[-1].strokes, 앞 + 시작)
            시작 = i
            m = re.match(r"\\([A-Za-z]+)", t[i:]) if t[i] == "\\" else None
            if m and m.group(1) in 메움.명령기호:        # $ 밖에 쓴 \therefore · \to 같은 것
                boxes.append(self.기호상자(메움.명령기호[m.group(1)], sz))
                i += len(m.group(0))
                continue
            hit = next((w for w in WORDS if t.startswith(w, i)), None)
            if hit and hit in self.sym:
                boxes.append(self._낱말상자(self.rng.choice(self.sym[hit]), sz))
                i += len(hit)
                continue
            c = t[i]
            i += 1
            if c in " \t":
                옆한글 = any("가" <= t[q] <= "힣" for q in (i - 2, i) if 0 <= q < len(t))   # 낱말 사이(한글 옆)만 넓힌다
                b = Box(self.SPACE * (띄어쓰기배 if 옆한글 else 1.0) * sz, kind="space")
                b.brk = 2
                boxes.append(b)
                continue
            b = self.glyph(c, sz)
            if _대신.get(c, c) in BIN_OPS:
                b.kind = "op"
            if c in ",.":
                b.kind = "punct"
            boxes.append(b)
        if 앞 is not None and boxes:
            _자리표(boxes[-1].strokes, 앞 + 시작)
        return boxes

    @staticmethod
    def _물들이기(boxes, color, ans):
        for b in boxes:
            for s in b.strokes:
                if s.get("color") is None:
                    s["color"] = color
                if ans:
                    s["ans"] = True
        return boxes

    def 줄상자들(self, 줄, sz=1.0, 색이름=None):
        """풀이줄 한 줄 → 맨 바깥 상자 목록(색·답 꼬리표 붙음)"""
        y = self.y
        색이름 = 색이름 or 줄.get("_색")         # 손풀이 구조(`_구조꼴`): 단계머리·덧 줄 전체 색
        text = 줄.get("text") or ""
        역할 = 줄.get("역할") or ("덧말" if 줄.get("kind") == "주석" else "본문")
        본문색 = 양식꼴.색값(색이름 or y["색"].get("본문", "검정"))
        줄색 = 양식꼴.색값(색이름 or y["색"].get(역할, "검정"))
        펜색 = None if 색이름 else 양식꼴.원본색값(y, 줄.get("색"))
        if 펜색:                     # 판독 펜 색이 이긴다: 줄 전체가 그 색(갈래머리 번호만 색 규칙은 역할 색일 때만)
            본문색 = 줄색 = 펜색
        조각 = []                    # (글, 수식인가, 줄 글에서 시작 자리)
        자리 = 0
        for p in re.split(r"(\$[^$]*\$)", text):
            if p:
                조각.append((p, p.startswith("$") and p.endswith("$") and len(p) >= 2, 자리))
            자리 += len(p)
        # 갈래머리는 줄 앞 번호만 그 색(번호가 없으면 줄 전체)
        k = 0
        while k < len(조각) and 조각[k][1] and _번호앞수식.match(조각[k][0]):
            k += 1
        m = _갈래번호.match(조각[k][0]) if 역할 == "갈래머리" and not 펜색 and k < len(조각) and not 조각[k][1] else None
        덩이 = []                    # (글, 수식인가, 색, 답, 시작 자리)
        if m:
            for p, _, a in 조각[:k]:
                덩이.append((p[1:-1], True, 본문색, False, a + 1))
            덩이.append((조각[k][0][:m.end()], False, 줄색, False, 조각[k][2]))
            조각 = [(조각[k][0][m.end():], False, 조각[k][2] + m.end())] + 조각[k + 1:]
        for p, 수식, a in 조각:
            if p:
                덩이.append((p[1:-1] if 수식 else p, 수식, 본문색 if m else 줄색, False, a + 1 if 수식 else a))
        if 줄.get("답상자") and y.get("답상자"):
            수식들 = [i for i, d in enumerate(덩이) if d[1]]
            if not 수식들:
                덩이 = [(t, m, c, True, a) for t, m, c, _, a in 덩이]
            else:
                i = 수식들[-1]
                t, m, c, _, a = 덩이[i]
                at = _맨바깥_등호(t)
                j = _결론머리(덩이, i)
                if j is not None:
                    # `∴` 결론은 ∴ 부터 통째(원본 네모 꼴). ∴ 가 앞 글 끝에 붙었으면 그 글을 ∴ 앞에서 가른다
                    t0, m0, c0, _, a0 = 덩이[j]
                    k = t0.rfind("∴") if not m0 else 0
                    앞 = [(t0[:k], m0, c0, False, a0)] if k > 0 else []
                    덩이[j:i + 1] = 앞 + [(t0[k:], m0, c0, True, a0 + k)] + [(*d[:3], True, d[4]) for d in 덩이[j + 1:i + 1]]
                elif at >= 0 and t[at + 1:].strip():
                    덩이[i:i + 1] = [(t[:at + 1], True, c, False, a), (t[at + 1:], True, c, True, a + at + 1)]
                else:
                    덩이[i] = (t, m, c, True, a)
        out = []
        for t, 수식, 색, 답, a in 덩이:
            bs = self.math_list(t, sz, 앞=a) if 수식 else self.text_run(t, sz, 앞=a)
            out += self._물들이기(bs, 색, 답)
        for n, 항 in enumerate(줄.get("형광") or []):      # 형광 항: 그 글 자리의 획에 항 번호(뒤에 항마다 옅은 상자)
            자리 = 찾기(text, 항)
            if 자리:
                for b in out:
                    for s in b.strokes:
                        if s.get("src") is not None and 자리[0] <= s["src"] < 자리[1]:
                            s["형광"] = n
        for n, (항, 꼴, 뜻) in enumerate(_표시들(줄)):     # 대본 `표시`: 그 글 자리 획에 (번호, 꼴, 뜻), `_마무리` 가 긋는다
            자리 = _답찾기(text, 항) if 뜻 == "답" else 찾기(text, 항)
            if 자리:
                for b in out:
                    for s in b.strokes:
                        if s.get("src") is not None and 자리[0] <= s["src"] < 자리[1] and "표시" not in s:
                            s["표시"] = (n, 꼴, 뜻)
        for n, d in enumerate(줄.get("표시") or []):       # 원본 네모(그대로 옮기기): `_네모긋기` 가 두른다. 묶음이 같으면 여러 줄을 한 네모로
            자리 = 찾기(text, d.get("항")) if isinstance(d, dict) and d.get("꼴") == "네모" else None
            for s in (s for b in out for s in b.strokes) if 자리 else ():
                if s.get("src") is not None and 자리[0] <= s["src"] < 자리[1]:
                    s["네모"] = d.get("묶음") or (줄.get("id"), n)
        for a, 벌림 in 줄.get("_벌림") or ():
            b = self._자리상자(out, a)
            if b is not None:
                b.앞벌림 = 벌림
        self._답칠넓히기(줄, text, out)
        for d in (줄.get("색항") or []) if not 색이름 else []:    # 줄 안에서 색이 갈린 항: 그 글 자리 획만 다시 물들인다
            색 = 양식꼴.원본색값(y, d.get("색")) if isinstance(d, dict) else None
            자리 = 찾기(text, d.get("항")) if 색 else None
            if 자리:
                for b in out:
                    for s in b.strokes:
                        if s.get("src") is not None and 자리[0] <= s["src"] < 자리[1] and s.get("color") != "고정":
                            s["color"] = 색
        for 항, 색 in 줄.get("_색항") or []:    # 손풀이 구조(`_구조꼴`): 머리 라벨·변형 짝 항 글자색
            자리 = 찾기(text, 항)
            if 자리:
                c = 양식꼴.색값(색)
                for b in out:
                    for s in b.strokes:
                        if s.get("src") is not None and 자리[0] <= s["src"] < 자리[1] and s.get("color") != "고정":
                            s["color"] = c
        return out

    @staticmethod
    def _자리상자(boxes, a):
        """줄 글 자리 a 의 글이 든 상자(맨 앞 상자는 빼고). 없으면 None"""
        for i, b in enumerate(boxes):
            if any(s.get("src") is not None and s["src"] >= a for s in b.strokes):
                return b if i else None
        return None

    def _줄맞춤(self, 줄들, x0s, 테두리, k, G):
        """원본에서 세로로 줄을 맞춘 기호(`표시` 꼴 「맞춤」)를 가장 오른쪽 줄에 맞춰 벌린다. 고친 줄만 `_벌림` [(자리, 폭)…] 을 단
        사본인 줄 목록. 줄이 꺾이게 되면 그 묶음은 안 맞춘다"""
        잰 = {}                                      # 줄 차례 → [(자리, 열쇠, x)], 줄 끝 x
        for i, 줄 in enumerate(줄들):
            맞 = _맞춤들(줄)
            if not 맞:
                continue
            if self.seed is not None:
                self._씨앗(줄)
            boxes = self.줄상자들(줄, 줄.get("_크기", 1.0))
            xs, 끝 = self._자리(boxes)
            자리x = {id(b): x for b, x in zip(boxes, xs)}
            상 = [(a, 열쇠, self._자리상자(boxes, a)) for a, 열쇠 in 맞]
            if x0s[i] + 끝 * k <= 테두리[i][1] and all(b is not None for _, _, b in 상):
                잰[i] = [(a, 열쇠, x0s[i] + 자리x[id(b)] * k) for a, 열쇠, b in 상], x0s[i] + 끝 * k
        뺀 = set()
        while True:
            벌림 = {i: [] for i in 잰}
            멈춤 = set()
            열쇠들 = list(dict.fromkeys(열쇠 for n in range(max((len(v[0]) for v in 잰.values()), default=0))
                                     for v in 잰.values() for _, 열쇠, _ in v[0][n:n + 1]))
            for 열쇠 in 열쇠들:
                줄별 = [(i, a, x + sum(w for _, w in 벌림[i])) for i, (맞, _) in 잰.items() if i not in 멈춤 and i not in 뺀
                      for a, z, x in 맞 if z == 열쇠]
                if len(줄별) < 2:
                    continue
                닿음 = max(x for _, _, x in 줄별)
                if 닿음 - min(x for _, _, x in 줄별) > 맞춤최대 * G:
                    멈춤 |= {i for i, _, _ in 줄별}
                    continue
                for i, a, x in 줄별:
                    if 닿음 - x > 0.05:
                        벌림[i].append((a, 닿음 - x))
            넘친 = {i for i, (_, 끝) in 잰.items() if i not in 뺀 and 끝 + sum(w for _, w in 벌림[i]) > 테두리[i][1]}
            if not 넘친:
                break
            뺀 |= {i for i, (맞, _) in 잰.items() if any(열쇠 == z for q in 넘친 for _, z, _ in 잰[q][0] for _, 열쇠, _ in 맞)}
        return [dict(줄, _벌림=[(a, w / k) for a, w in 벌림[i]]) if 벌림.get(i) else 줄 for i, 줄 in enumerate(줄들)]

    def _답칠넓히기(self, 줄, text, out):
        """답 형광은 줄 끝 수식 하나에만 붙어서 「∴ 옳은 것 : ㄴ, ㅁ」 은 ∴ 만, 「y=1/2 과 y=3/2」 는 뒤 값만 칠해졌다.
        대본이 `답` 이라고 짚은 항이 칠에서 빠졌으면 첫 답부터 끝 답까지 칠한다(칠이 답과 안 겹치면 그 칠은 뗀다)."""
        자리들 = [z for z in (_답찾기(text, 항) for 항, _, 뜻 in _표시들(줄) if 뜻 == "답") if z]
        획들 = [s for b in out for s in b.strokes if s.get("src") is not None]
        칠 = [s for s in 획들 if s.get("ans")]
        통째 = 답통째(text) if 칠 else None
        if 통째:
            꼬리 = next((s["표시"] for s in 획들 if s.get("표시") and s["표시"][1:] == ("글자", "답")), None)
            for s in 획들:
                s.pop("ans", None)
                if 통째[0] <= s["src"] < 통째[1]:
                    s["ans"] = True
                    if 꼬리:
                        s["표시"] = 꼬리             # 짚은 항만이 아니라 답 전체를 답 글자색으로
            return
        if not 자리들 or not 칠:
            return
        답획 = [s for s in 획들 if any(a <= s["src"] < b for a, b in 자리들)]
        if not 답획 or all(s.get("ans") for s in 답획):
            return
        a, b = min(z[0] for z in 자리들), max(z[1] for z in 자리들)
        if any(s.get("ans") for s in 답획):
            a, b = min([a] + [s["src"] for s in 칠]), max([b] + [s["src"] + 1 for s in 칠])
        for s in 획들:
            s.pop("ans", None)
            if a <= s["src"] < b:
                s["ans"] = True

    def _계단(self, 지은, 줄들, G, k, 단, 줄칸, 분수칸, A):
        """이음 ⟹ 줄(`_이음` ⟹): 앞 본문 줄의 수식 밖 마지막 쉼표 뒤 항 아래에서(없으면 앞 줄과 같은 x, 앞이 갈래 덩이면 그 머리 x)
        ⟹ 로 시작한다. 뒤의 더 깊은 줄(`_이음` 계단)은 ⟹ 뒤 글 자리에 맞춰 이어 쓴다. 지은 줄을 고쳐 둔다"""
        갈래줄 = {q for a, n in 갈래묶음들(줄들) for q in range(a, a + n)}
        계단x = None
        for i, (줄, x0, 블록, 테) in enumerate(지은):
            v = 줄.get("_이음")
            if 줄.get("kind") == "주석":
                continue
            if v not in ("⟹", "계단"):
                계단x = None
                continue
            if v == "⟹":
                p = i - 1
                while p >= 0 and 지은[p][0].get("kind") == "주석":
                    p -= 1
                if p < 0 or 지은[p][0].get("kind") == "그림" or _칸(지은[p][0]) != _칸(줄):
                    계단x = None
                    continue
                if p in 갈래줄:
                    while p > 0 and p in 갈래줄:
                        p -= 1
                    새x0 = 지은[p][1]
                else:
                    새x0 = 지은[p][1]
                    앞글 = 지은[p][0].get("text") or ""
                    자리 = _끝항자리(앞글)
                    쌍점 = 자리 is None and 대본인가(줄들)       # 쌍점 뒤 항은 손풀이 대본에서만(손필기 판독은 원본 자리)
                    if 쌍점:
                        자리 = _끝항자리(앞글, 쌍점=True)
                    hx = self._걸친x(지은[p][2], (자리, 자리 + 1)) if 자리 is not None else None
                    if hx:
                        새x0 += hx[0]
                    if 쌍점 and abs(새x0 - x0) >= 0.5:      # 쌍점 뒤로 옮겨 ⟹ 줄이 한 줄에 안 들면 앞 줄 x 그대로
                        if self.seed is not None:
                            self._씨앗(줄)
                        시험 = self._줄블록(줄, min(max(테[0], 새x0), 테[1] - 4 * G), 테[1], G, k, 단, 줄칸, 분수칸, A)
                        if len(시험) > len(블록):
                            새x0 = 지은[p][1]
            elif 계단x is None:
                continue
            else:
                새x0 = 계단x + 단 * 줄.get("_계단더", 0)
            새x0 = min(max(테[0], 새x0), 테[1] - 4 * G)
            if abs(새x0 - x0) >= 0.5:
                if self.seed is not None:
                    self._씨앗(줄)
                새x0, 블록 = self._당겨짓기(줄, 새x0, x0, 블록, 테, G, k, 단, 줄칸, 분수칸, A)
                지은[i] = [줄, 새x0, 블록, 테]
            if v == "⟹":
                t = 줄.get("text") or ""
                m = _화살머리글.match(t)
                j = m.end() if m else 0
                if j < len(t) and t[j] == "$":
                    j += 1
                hx = self._걸친x(블록, (j, j + 1)) if j < len(t) else None
                계단x = 새x0 + hx[0] if hx else None

    def _옆잇기(self, 지은, G, k, 단, 줄칸, 분수칸, A):
        """짧은 계단 식 둘을 한 줄에: 띄움 없이 잇단 `_이음` 계단 줄 둘이 같은 칸·같은 단에
        한 조각씩이고 칸 높이가 같으며, 저마다 칸 폭의 4할 안이고 둘이 쉼표·한 칸 틈을 두고 칸에 들면 앞 식 끝에 쉼표를 붙이고
        뒤 식을 그 오른쪽 같은 높이로 옮긴다(뒤 식이 「=」 로 시작하면 이어 푼 식이라 쉼표 없이). 셋째부터는 다음 줄(한 줄에 둘까지). 지은 줄을 고쳐 두고
        {뒤 줄 차례: (옛 x0, 옛 블록)}(앞 식이 다른 쪽으로 넘어가면 옛 자리로 되돌릴 것)"""
        out = {}

        def 오른끝(x0, 블록):
            xs = [x for s in 블록[0][0] for pc in s["pts"] for x, _ in pc]
            return x0 + max(xs) if xs else None

        def 다시(줄, x0, 테):
            if self.seed is not None:
                self._씨앗(줄)
            return self._줄블록(줄, x0, 테[1], G, k, 단, 줄칸, 분수칸, A)

        for j in range(1, len(지은)):
            (a줄, ax0, a블록, a테), (b줄, bx0, b블록, b테) = 지은[j - 1], 지은[j]
            if (j - 1 in out or a줄.get("kind") != "본문" or b줄.get("kind") != "본문"
                    or a줄.get("_이음") != "계단" or b줄.get("_이음") != "계단" or _띄움(b줄)
                    or a줄.get("_계단더", 0) != b줄.get("_계단더", 0) or _칸(a줄) != _칸(b줄) or a테 != b테
                    or abs(ax0 - bx0) >= 0.5 or len(a블록) != 1 or len(b블록) != 1 or a블록[0][1] != b블록[0][1]
                    or isinstance(a블록[0][0], dict) or isinstance(b블록[0][0], dict)):
                continue
            a끝, b끝 = 오른끝(ax0, a블록), 오른끝(bx0, b블록)
            칸폭 = a테[1] - a테[0]
            if a끝 is None or b끝 is None or max(a끝 - ax0, b끝 - bx0) > 0.4 * 칸폭:
                continue
            if (b줄.get("text") or "").lstrip(" $~").startswith("="):   # 「= …」 이어 푼 식: 사이에 쉼표 없음
                쉼줄, 쉼블록, 쉼끝 = a줄, a블록, a끝
            else:
                쉼줄 = dict(a줄, text=(a줄.get("text") or "").rstrip() + ",")
                쉼블록 = 다시(쉼줄, ax0, a테)
                쉼끝 = 오른끝(ax0, 쉼블록) if len(쉼블록) == 1 and 쉼블록[0][1] == a블록[0][1] else None
            if 쉼끝 is None:
                continue
            nx = 쉼끝 + G
            if nx + (b끝 - bx0) > b테[1]:
                continue
            새블록 = 다시(b줄, nx, b테)
            if len(새블록) != 1 or 새블록[0][1] != b블록[0][1]:
                continue
            지은[j - 1] = [쉼줄, ax0, 쉼블록, a테]
            out[j] = (bx0, b블록)
            지은[j] = [b줄, nx, 새블록, b테]
        return out

    @staticmethod
    def _그림옆칸잇기(줄들):
        """대본에서 그림 왼쪽·풀이 오른쪽 칸 덩이 바로 뒤에 `칸` 없이 이어진 본문·주석 줄 → {차례: 앞 줄 칸}.
        모델이 끝 결론 줄에만 칸을 빼먹으면 그림 아래 왼쪽 끝으로 떨어진다.
        그림이 칸 0 에 든 덩이이고 같은 문항일 때만, 그림 줄이 다시 나오면 멈춘다"""
        if not 대본인가(줄들):
            return {}
        out, 그림칸 = {}, False
        for i, z in enumerate(줄들):
            if not isinstance(z, dict):
                return {}
            if z.get("_단계머리") or z.get("_옆"):       # 새 단계와 옆 칸(공식)은 그림 옆 풀이가 아니다
                그림칸 = False
                continue
            c = out.get(i - 1, _칸(줄들[i - 1])) if i else None
            if z.get("kind") == "그림":
                그림칸 = _칸(z) == 0
                continue
            if _칸(z) is not None:
                continue
            앞 = 줄들[i - 1] if i else None
            if (그림칸 and c and 앞 is not None and z.get("kind") in ("본문", "주석")
                    and 앞.get("문항", 앞.get("쪽")) == z.get("문항", z.get("쪽"))):
                out[i] = c
            else:
                그림칸 = False
        return out

    def _구조꼴(self, 줄들):
        """손풀이 구조 칸을 그릴 꼴로 바꾼 줄 사본과 옆 칸 줄 {차례: (쌓는 차례, 닻 단계)}.
        구조 칸이 없으면 받은 그대로와 {}(옛 풀이줄은 전과 같은 노트).
        - 머리(`역할: 머리`): 수식 밖 첫 `:` 앞 라벨만 덧말 색, 깊이 0. 머리 뒤 첫 본문 앞은 빈 줄 하나(띄움 2).
          `자리: 옆` 인 머리 줄은 공식: 옆 칸 맨 위에 작은 머리글(`공식머리글`) + 핵심 상자
        - 단계머리(`단계: n`): 앞에 ①②…, 갈래머리 색, 깊이 0, 앞에 빈 줄 하나. 제목이 있는 단계의 줄은 한 단 더 들임
        - 까닭: 줄 뒤에 작은(`까닭크기`) 덧말 메모 줄 「← 글」. 옆 메모 길이 줄 끝 오른쪽에 붙이고, 안 들면 줄 아래 한 단 더
        - 덧: 줄 전체 덧말 색 · 짝앞·짝: 앞 본문 줄의 `짝앞` 항과 이 줄의 `짝` 항을 같은 글자색(양식 `짝색` 을 돌려 씀)
        - `자리: 옆`·`단계 N 뒤` 그림: 옆 칸. 옆 칸 줄은 그 문항 끝으로 옮긴다(본문 줄 사이 규칙에 안 끼게)"""
        if not 구조있음(줄들) or not all(isinstance(z, dict) for z in 줄들):
            return 줄들, {}
        y = self.y
        덧색 = y["색"].get("덧말", "분홍")
        머리색 = y["색"].get("갈래머리", "진파랑")
        짝색 = list(y.get("짝색") or 양식꼴.기본노트["짝색"])

        def 키(z):
            return z.get("문항", z.get("쪽"))

        def 정수(v):
            return isinstance(v, int) and not isinstance(v, bool)

        def 깊이(z):
            v = z.get("깊이")
            return max(0, v) if 정수(v) else max(0, int(z.get("들여쓰기") or 0))

        제목단계 = {(키(z), z.get("단계")) for z in 줄들 if z.get("역할") == "단계머리" and 정수(z.get("단계"))}
        out, 옆줄, 앞키 = [], [], object()
        짝수, 앞본문, 머리뒤 = {}, {}, set()
        묶음남음, 미룬까닭 = 0, []
        for z0 in 줄들:
            z = dict(z0)
            k = 키(z)
            if k != 앞키:
                out += 미룬까닭 + 옆줄
                옆줄, 미룬까닭, 묶음남음, 앞키 = [], [], 0, k
            옆 = _옆자리(z)
            if 옆:
                z["_옆"] = 옆
                if z.get("역할") == "머리":            # 공식: 작은 머리글 + 핵심 상자
                    식 = (z.get("text") or "").strip()
                    z.update(역할="본문", 깊이=0, 띄움=0,
                             표시=list(z.get("표시") or []) + [{"항": 식.strip("$").strip(), "꼴": "상자", "뜻": "핵심"}])
                    옆줄.append({"id": f"{z.get('id')}~머리글", "쪽": z.get("쪽"), "문항": z.get("문항"), "kind": "본문",
                               "text": 공식머리글, "역할": "본문", "to": None, "띄움": 0, "원문": [], "깊이": 0,
                               "_색": 덧색, "_크기": 까닭크기, "_옆": 옆, "_옆머리글": True})
                옆줄.append(z)
                continue
            역할 = z.get("역할")
            if 역할 == "머리":
                z.update(역할="본문", 깊이=0)
                라벨 = _쌍점앞(z.get("text") or "")
                if 라벨:
                    z["_색항"] = [(라벨, 덧색)]
                머리뒤.add(k)
                out.append(z)
                continue
            if 역할 == "단계머리":
                n = z.get("단계")
                글 = (z.get("text") or "").strip()
                if 정수(n) and 1 <= n <= len(_원숫자) and not 글.startswith(tuple(_원숫자)):
                    글 = f"{_원숫자[n - 1]} {글}"
                z.update(text=글, 역할="본문", 깊이=0, 띄움=max(2, _띄움(z)), _색=머리색,
                         _단계머리=n if 정수(n) else True)
                머리뒤.discard(k)
                out.append(z)
                continue
            if k in 머리뒤 and z.get("kind") != "주석":
                z["띄움"] = max(2, _띄움(z))
                머리뒤.discard(k)
            if (k, z.get("단계")) in 제목단계:
                z["깊이"] = 깊이(z) + 1
            if z.get("덧") is True:
                z["_색"] = 덧색
            짝앞, 짝 = z.get("짝앞"), z.get("짝")
            앞 = 앞본문.get(k)
            if (isinstance(짝앞, str) and isinstance(짝, str) and 짝앞.strip() and 짝.strip() and 앞 is not None
                    and 찾기(앞.get("text") or "", 짝앞) and 찾기(z.get("text") or "", 짝)):
                c = 짝색[짝수.get(k, 0) % len(짝색)]
                짝수[k] = 짝수.get(k, 0) + 1
                앞["_색항"] = list(앞.get("_색항") or []) + [(짝앞, c)]
                z["_색항"] = list(z.get("_색항") or []) + [(짝, c)]
            out.append(z)
            # 왼묶음(연립 괄호) 안 줄의 까닭은 묶음 끝 뒤로 미룬다. 줄로 끼우면 `왼묶음` N 줄 수에 까닭이 들어가
            # 마지막 식이 괄호 밖으로 밀림
            if 정수(z.get("왼묶음")) and z["왼묶음"] >= 2 and not 묶음남음:
                묶음남음 = z["왼묶음"]
            if 묶음남음:
                묶음남음 -= 1
            if z.get("kind", "본문") == "본문":
                앞본문[k] = z
                까닭 = z.get("까닭")
                if isinstance(까닭, str) and 까닭.strip():
                    미룬까닭.append({"id": f"{z.get('id')}~까닭", "쪽": z.get("쪽"), "문항": z.get("문항"), "kind": "주석",
                                  "text": "$\\leftarrow$ " + 까닭.strip(), "역할": "덧말", "to": None, "띄움": 0,
                                  "원문": [], "깊이": 깊이(z) + 1, "_크기": 까닭크기, "_까닭": True})
            if not 묶음남음:
                out += 미룬까닭
                미룬까닭 = []
        out += 미룬까닭
        out += 옆줄
        묶음다시(줄들, out)
        return out, {i: z["_옆"] for i, z in enumerate(out) if "_옆" in z}

    def _대본꼴(self, 줄들):
        """대본 표시 갈래·이음을 그릴 꼴로 바꾼 줄 사본(둘 다 없으면 그대로).
        갈래: `갈래번호들` 로 센 덩이 첫 줄에 `왼묶음`(덩이 줄 수)·`왼묶음꼴` 「→」·`왼묶음옆` 을 달아 머리 끝 오른쪽 `[→`
        괄호로 묶고, 같은 갈래에 딸린 줄은 `_갈래이어`(한 단 더 들임). 갈래 표시 항은 글자 꼴 뜻 갈래(파랑 글자)로.
        이음: 이음 표시 줄은 `_이음` ⟹(글 앞에 ⟹ 가 없으면 붙임), 그 뒤 띄움 없이 이어진 더 깊은 본문 줄은 `_이음` 계단.
        이음 표시 자체는 모양을 긋지 않으므로 표시 목록에서 뺀다"""
        번호 = 갈래번호들(줄들)
        이음 = {i for i, z in enumerate(줄들) if isinstance(z, dict) and z.get("kind") == "본문" and _꼴있음(z, "이음")}
        칸잇기 = self._그림옆칸잇기(줄들)
        if not 번호 and not 이음 and not 칸잇기 and not any(isinstance(z, dict) and _꼴있음(z, "갈래") for z in 줄들):
            return 줄들
        줄들 = [dict(z) for z in 줄들]
        for q, c in 칸잇기.items():
            줄들[q]["칸"] = c
        for q, k in 번호.items():
            줄들[q]["_갈래"] = k
        for a, n in 갈래묶음들(줄들):
            for q in range(a, a + n):
                z = 줄들[q]
                for 칸 in ("왼묶음", "왼묶음꼴", "왼묶음옆"):
                    z.pop(칸, None)
                z["띄움"] = 0
                if q > a and _갈래(z) == _갈래(줄들[q - 1]):
                    z["_갈래이어"] = True
            줄들[a].update(왼묶음=n, 왼묶음꼴="→", 왼묶음옆=True)
        for z in 줄들:
            if z.get("표시"):
                z["표시"] = [dict(d, 꼴="글자", 뜻="갈래") if isinstance(d, dict) and d.get("꼴") == "갈래" else d
                            for d in z["표시"] if not (isinstance(d, dict) and d.get("꼴") == "이음")]
        d0 = None
        for i, z in enumerate(줄들):
            if z.get("kind") == "주석":
                continue
            if i in 이음:
                z["_이음"], d0 = "⟹", _날깊이(z)
                if not _화살머리글.match(z.get("text") or ""):
                    z["text"] = "$\\Rightarrow$ " + (z.get("text") or "").lstrip()
            elif d0 is not None and z.get("kind") == "본문" and not _띄움(z) and _날깊이(z) > d0 and _갈래(z) is None:
                z["_이음"], z["_계단더"] = "계단", _날깊이(z) - d0 - 1
            else:
                d0 = None
        return 줄들

    def 줄나누기(self, boxes, 폭첫, 폭이음):
        """상자 목록 → 줄(상자 목록)들. 수식 밖 띄어쓰기·쉼표 뒤와 등호 앞, 덧셈·뺄셈 앞에서만 끊는다. 되도록 줄을 채우고
        (같은 만큼 차면 띄어쓰기·등호 먼저), 화살표나 ∴ 만 남는 자리는 피한다. 그런 자리가 없으면 곱셈 앞, 대괄호 안 연산자 앞,
        끝으로 아무 상자 앞(`dx` 는 안 가름)이고, 그때마다 `self.억지끊음` 에 센다(`_줄블록` 이 글씨를 줄여 다시 해 본다)."""
        rows = []
        self.억지끊음 = 0
        rest = list(boxes)
        while rest:
            while rest and rest[0].kind == "space":
                rest = rest[1:]
            if not rest:
                break
            폭 = 폭첫 if not rows else 폭이음
            xs, end = self._자리(rest)
            if end <= 폭:
                rows.append(rest)
                break
            j = next(i for i, b in enumerate(rest) if xs[i] + b.w > 폭)
            끝까지 = range(1, min(j, len(rest) - 1) + 1)

            def 머리뿐(b):
                """끊으면 앞줄에 화살표·∴·이름 한 글자만 남는가"""
                남 = [z for z in rest[:b] if z.kind != "space"]
                return len(남) < 2 or all(z.kind == "op" or getattr(z, "글", "") in ("\\therefore", "∴") for z in 남[:-1]) and len(남) <= 2

            def 점수(b):
                정도 = rest[b].brk
                덤 = 0.15 if 정도 >= 1.2 else 0.0
                if 정도 == 2:                    # 뒤 덩이(다음 띄어쓰기까지)가 다음 줄에 통째로 들면 식 가운데보다 먼저
                    e = next((i for i in range(b + 1, len(rest)) if rest[i].brk == 2), len(rest))
                    덤 = 1.0 if (xs[e] if e < len(rest) else end) - xs[b] <= 폭이음 and xs[b] >= 0.25 * 폭 else 0.25
                return xs[b] / 폭 + 덤 - (1.0 if 머리뿐(b) else 0.0)
            후보 = [b for b in 끝까지 if rest[b].brk >= 1]
            at = max(후보, key=점수) if 후보 else None
            if at is None or 머리뿐(at):
                self.억지끊음 += 1
            if at is None:
                for 정도 in (0.5, 0.3):
                    후보 = [b for b in 끝까지 if rest[b].brk == 정도]
                    if 후보:
                        at = max(후보)
                        break
            if at is None:
                at = next((b for b in range(max(j, 1), 0, -1) if getattr(rest[b - 1], "글", "") != "d"), max(j, 1))
            rows.append(rest[:at])
            rest = rest[at:]
        return rows

    # ── 쪽 배치 ─────────────────────────────
    def 배치(self, 풀이줄) -> dict:
        """풀이줄 → 노트 배치. 손풀이 대본이고 오른쪽 여백이 기본 노트 그대로(236pt)면 그 여백만 줄여 짓는다"""
        줄들 = 풀이줄.get("줄", []) if isinstance(풀이줄, dict) else list(풀이줄)
        원래 = self.y
        if 대본인가(줄들) and 원래["여백"]["오른쪽"] == 양식꼴.기본노트["여백"]["오른쪽"]:
            self.y = copy.deepcopy(원래)
            self.y["여백"]["오른쪽"] = 손풀이오른쪽여백
        if self.흔들림 != 획변형.기본흔들림 and self._칸기준 is None:
            보통 = 조판기(*self._지은꼴)
            보통._칸적음 = {}
            보통.배치(copy.deepcopy(풀이줄))
            self._칸기준 = 보통._칸적음
        try:
            return self._배치(풀이줄)
        finally:
            self.y = 원래

    def _배치(self, 풀이줄) -> dict:
        y = self.y
        줄들 = 풀이줄.get("줄", []) if isinstance(풀이줄, dict) else list(풀이줄)
        if isinstance(풀이줄, dict) and 풀이줄.get("폴더") and self.폴더 is None:
            self.폴더 = 풀이줄["폴더"]
        W, H = y["쪽"]["크기"]
        G = y["쪽"]["칸"]
        k = y["글자"]["높이"] / self.f.수치["한글높이"]
        왼, 위, 오, 아래 = (y["여백"][n] for n in ("왼쪽", "위", "오른쪽", "아래"))
        단 = y["들여쓰기칸"] * G
        줄칸, 분수칸 = y["글자"]["줄"], y["글자"]["분수줄"]
        펜비 = y["펜"]["굵기"] / self.W0
        A = self.AXIS * k
        쪽들 = []
        줄맵 = {}
        줄자리 = {}                 # 줄 id → {"쪽", "위", "끝쪽", "아래", "왼"}: 부분 갱신이 줄 자리가 그대로인지 본다
        문항키 = object()
        cur = None

        def 새쪽(번호):
            nonlocal cur
            cur = {"번호": len(쪽들) + 1, "획": [], "y": 위}
            쪽들.append(cur)
            번호자리 = (y.get("문항") or {}).get("번호자리") or ""
            if "동그라미" in 번호자리 and 번호:
                # 문항 번호가 있을 때만: 빈 원은 무엇인지 알 수 없다
                r = min(11.0, 왼 / 2 - 4)
                if r > 4:
                    cx, cy = 왼 / 2, 위 + G / 2
                    회색 = 양식꼴.색값("회색")
                    cur["획"].append(dict(kind="ellipse", color=회색, w=1.0, pts=[ellipse_pts(cx, cy, r, r)], 줄=None))
                    글 = self.hbox(self.text_run(번호, 1.0))
                    배 = min(1.0, 1.3 * r / max(글.w, 1.0), 1.3 * r / max(글.asc + 글.desc, 1.0))
                    gx, gy = cx - 글.w * 배 / 2, cy + (글.asc - 글.desc) * 배 / 2
                    for s in 글.strokes:
                        cur["획"].append(dict(s, color=회색, 줄=None, w=s["w"] * 펜비 * 0.7,
                                             pts=[[(gx + x * 배, gy + yy * 배) for x, yy in pc] for pc in s["pts"]]))

        def 넣기(sts, dx, dy, 줄id, 확대=1.0):
            for s in sts:
                cur["획"].append(dict(s, pts=[[(dx + x * 확대, dy + yy * 확대) for x, yy in pc] for pc in s["pts"]], 줄=줄id,
                                     w=s["w"] * (펜비 if not s.get("highlighter") else 1.0)))

        # ① 줄마다 블록 짓기(쪽 자리와 상관없음). 주석을 가리키는 글 옆에 놓으려면 그 글의 x 를 먼저 알아야 한다
        # 나란한 칸(판독 `칸`): 쪽 너비를 칸 수로 나눠 칸마다 왼끝·오른끝을 따로 둔다
        줄들 = 빈그림빼기(줄들, lambda z: isinstance(z.get("그림명세"), dict) or z.get("획") or self._그림자료(z))
        if 대본인가(줄들):
            줄들 = 끝화살떼기(줄들)
        줄들, 옆들 = self._구조꼴(줄들)              # 옆들: 옆 칸 줄 차례 → (쌓는 차례, 닻 단계)
        줄들 = self._대본꼴(줄들)
        if y.get("갈래나란히") and 대본인가(줄들):
            줄들 = self._갈래칸들(줄들, k, 단, W - 오 - 왼, G)
        들여s = 들여쓰기들(줄들)
        테두리 = [(왼, W - 오)] * len(줄들)         # 줄마다 (왼끝, 오른끝)
        x0s = [왼 + d * 단 for d in 들여s]
        묶음들 = 칸묶음들(줄들)
        덩이 = {}                                   # 시작 차례 → (끝, 칸 수)
        안폭 = W - 오 - 왼
        덩이칸 = {}                                 # 시작 차례 → (칸별 줄 차례, 칸별 바닥 들여쓰기, 칸별 필요 폭)
        for a, e, n in 묶음들:
            덩이[a] = (e, n)
            속들 = [[i for i in range(a, e) if _칸(줄들[i]) == c] for c in range(n)]
            바닥들 = [min((들여s[i] for i in 속), default=0) if c else 0 for c, 속 in enumerate(속들)]
            # 칸 폭 = 그 칸에서 가장 긴 줄(안 끊은 폭) + 한 칸. 남는 너비는 칸마다 나눠 주고, 모자라면 그 비율대로 줄인다
            # (반씩 나누면 긴 분수가 든 왼쪽 칸이 끊기고 오른쪽 칸은 빈다)
            덩이칸[a] = (속들, 바닥들, [max((self._자연폭(줄들[i]) * k + (들여s[i] - 바닥들[c]) * 단 for i in 속
                                          if 줄들[i].get("kind") != "주석"), default=안폭 / n / 2) + G
                                     for c, 속 in enumerate(속들)])
        # 같은 문항에서 칸 수가 같은 덩이끼리는 칸마다 가장 넓은 필요 폭을 같이 써서 칸 경계를 한 세로줄에 맞춘다
        같이 = {}
        for a, e, n in 묶음들:
            열쇠 = (줄들[a].get("문항", 줄들[a].get("쪽")), n)
            같이[열쇠] = [max(x, y) for x, y in zip(같이.get(열쇠, 덩이칸[a][2]), 덩이칸[a][2])]
        for a, e, n in 묶음들:
            속들, 바닥들, _ = 덩이칸[a]
            필요 = 같이[(줄들[a].get("문항", 줄들[a].get("쪽")), n)]
            합 = sum(필요)
            폭들 = ([p + (안폭 - 합) / n for p in 필요] if 합 <= 안폭
                   else [max(안폭 / n / 2, 안폭 * p / 합) for p in 필요])
            # 그림만 든 칸(그림 왼쪽·풀이 오른쪽)은 넘쳐도 그림 폭을 지키고 글 칸이 남은 폭에서 끊어 쓴다
            #
            고정 = [bool(속) and all(줄들[i].get("kind") == "그림" for i in 속) for 속 in 속들]
            남은 = 안폭 - sum(p for p, g in zip(필요, 고정) if g)
            글합 = sum(p for p, g in zip(필요, 고정) if not g)
            if 합 > 안폭 and any(고정) and not all(고정) and 남은 >= 0.4 * 안폭 and 글합 > 0:
                폭들 = [p if g else 남은 * p / 글합 for p, g in zip(필요, 고정)]
            폭들 = [w * 안폭 / sum(폭들) for w in 폭들]
            for c in range(n):
                속 = 속들[c]
                if not 속:
                    continue
                칸왼 = 왼 + sum(폭들[:c])
                칸오 = 칸왼 + 폭들[c] - (G / 2 if c < n - 1 else 0.0)
                바닥 = 바닥들[c]
                for i in 속:
                    테두리[i] = (칸왼, 칸오)
                    x0s[i] = min(칸왼 + (들여s[i] - 바닥) * 단, 칸오 - 4 * G)
        # 옆 칸: 옆에 놓을 것이 있는 문항은 안폭을 본문 칸(왼쪽)과 옆 칸(오른쪽 `옆칸비`)으로 나눈다
        옆왼 = None
        if 옆들:
            본문끝 = 왼 + 안폭 * (1 - float(y.get("옆칸비") or 양식꼴.기본노트["옆칸비"]))
            옆왼 = 본문끝 + 옆칸틈 * G
            옆문항 = {줄들[i].get("문항", 줄들[i].get("쪽")) for i in 옆들}
            r = (본문끝 - 왼) / 안폭
            for i, z in enumerate(줄들):
                if i in 옆들:
                    테두리[i], x0s[i] = (옆왼, W - 오), 옆왼
                elif z.get("문항", z.get("쪽")) in 옆문항:
                    a, b = 테두리[i]
                    if (a, b) == (왼, W - 오):
                        테두리[i] = (왼, 본문끝)
                    else:                        # 나란한 칸: 칸 경계를 본문 칸 안으로 줄인다
                        테두리[i] = (왼 + (a - 왼) * r, 왼 + (b - 왼) * r)
                        x0s[i] = 테두리[i][0] + (x0s[i] - a) * r
                    x0s[i] = min(x0s[i], 테두리[i][1] - 4 * G)
        줄들 = self._줄맞춤(줄들, x0s, 테두리, k, G)
        지은 = []                        # [(줄, x0, 블록, (왼끝, 오른끝))]
        for i, 줄 in enumerate(줄들):
            if self.seed is not None:
                # 줄마다 흔들기 난수를 (seed, 줄 id) 로 새로 심는다: 앞에 줄이 끼어도 이 줄 글씨·주석 자리가 그대로라
                # 부분 갱신이 다른 쪽 줄을 「밀린 줄」로 잘못 보지 않는다
                self._씨앗(줄)
            지은.append([줄, x0s[i], self._줄블록(줄, x0s[i], 테두리[i][1], G, k, 단, 줄칸, 분수칸, A), 테두리[i]])
        # `=` 이어 줄(판독 `이음`): 앞 줄 첫 `=` 아래에 제 첫 `=` 를 맞춘다(못 찾으면 한 단 들임 그대로).
        # 사이에 낀 메모(주석) 줄은 건너뛰고 그 앞 본문 줄의 `=` 를 찾는다
        for i in range(1, len(지은)):
            줄, x0, 블록, 테 = 지은[i]
            if 줄.get("이음") is not True:
                continue
            p = i - 1
            while p > 0 and 지은[p][0].get("kind") == "주석":
                p -= 1
            # 사슬 가운데 끼운 설명 식(덧, `y²-4y = …`)의 `=` 에 맞추면 다른 식이 이어지는 것처럼 읽히고 오른쪽으로 밀려 줄이 꺾인다
            #. 그 앞 줄도 `=` 이어 줄이면 원래 사슬의 `=` 에 맞춘다
            if not 줄.get("덧") and 지은[p][0].get("덧") and 지은[p][0].get("이음") is not True:
                r = p - 1
                while r > 0 and (지은[r][0].get("kind") == "주석" or 지은[r][0].get("덧") or 지은[r][0].get("_단계머리")):
                    r -= 1
                if (r >= 0 and 지은[r][0].get("이음") is True and 지은[r][0].get("kind") == "본문"
                        and 지은[r][0].get("문항") == 줄.get("문항") and _칸(지은[r][0]) == _칸(줄)):
                    p = r
            앞 = 지은[p]
            앞자리, 제자리 = _첫등호(앞[0].get("text") or ""), _첫등호(줄.get("text") or "")
            앞x = self._걸친x(앞[2], (앞자리, 앞자리 + 1)) if 앞자리 is not None else None
            제x = self._걸친x(블록, (제자리, 제자리 + 1)) if 제자리 is not None else None
            if not 앞x or not 제x:
                continue
            새x0 = min(max(테[0], 앞[1] + 앞x[0] - 제x[0]), 테[1] - 4 * G)
            if abs(새x0 - x0) < 0.5:
                continue
            if self.seed is not None:            # 같은 씨앗으로 다시 지어 글씨 흔들림은 그대로
                self._씨앗(줄)
            지은[i] = [줄, *self._당겨짓기(줄, 새x0, x0, 블록, 테, G, k, 단, 줄칸, 분수칸, A), 테]
        # 왼묶음 옆(판독 `왼묶음옆`): 묶인 줄들을 앞 줄 끝 오른쪽, 괄호 자리 뒤에 둔다. 한 줄씩 안 들면 들인 자리 그대로
        옆묶음 = {}                                  # 첫 줄 차례 → 끝 차례(안 듦)
        for a, n, 꼴, 옆 in 왼묶음들(줄들):
            # 머리와 묶인 줄이 같은 칸(나란한 칸이 아니거나, 그림 옆 풀이 칸처럼 모두 한 칸)일 때만
            if not 옆 or len({_칸(지은[q][0]) for q in range(a - 1, a + n)}) != 1:
                continue
            앞줄, 앞x0, 앞블록, _ = 지은[a - 1]
            if 앞줄.get("kind") == "그림" or len(앞블록) != 1 or not 앞블록[0][0]:
                continue
            새x0 = 앞x0 + max(x for s in 앞블록[0][0] for pc in s["pts"] for x, _ in pc) + (
                갈래머리틈 + 왼괄호틈 + 갈래화살폭 if 꼴 == "→" else 2 * 왼괄호틈 + 왼괄호폭)
            새것 = []
            for q in range(a, a + n):
                줄, _, _, 테 = 지은[q]
                x = 새x0 + (단 if 줄.get("_갈래이어") else 0.0)       # 같은 갈래 이어 쓴 줄은 한 단 더(본보기 「y좌표」)
                if self.seed is not None:
                    self._씨앗(줄)
                블록 = self._줄블록(줄, x, 테[1], G, k, 단, 줄칸, 분수칸, A) if x < 테[1] - 4 * G else []
                if len(블록) != 1 and x > 새x0:          # 이어 쓴 줄이 한 단 더 들여 안 들면 갈래 첫 줄 자리에
                    x = 새x0
                    블록 = self._줄블록(줄, x, 테[1], G, k, 단, 줄칸, 분수칸, A) if x < 테[1] - 4 * G else []
                if len(블록) != 1:
                    break
                새것.append([줄, x, 블록, 테])
            else:
                지은[a:a + n] = 새것
                옆묶음[a] = a + n
        self._계단(지은, 줄들, G, k, 단, 줄칸, 분수칸, A)
        옆잇기 = self._옆잇기(지은, G, k, 단, 줄칸, 분수칸, A)
        # 한 칸짜리 본문 줄 둘이 잇달고 앞이나 뒤에 형광·답상자가 있으면, 칠까지 쳐서 두 줄 사이가 좁을 때 칸 안에서 벌린다
        #
        묶인 = {q for a, n, _, _ in 왼묶음들(줄들) for q in range(a, a + n)} | {
            q for a, e in 옆묶음.items() for q in range(a - 1, e)} | {q for j in 옆잇기 for q in (j - 1, j)}
        대본 = 대본인가(줄들)
        for i in range(len(지은) - 1):
            (앞줄, _, 앞블록, _), (뒷줄, _, 뒷블록, _) = 지은[i], 지은[i + 1]
            if (i in 묶인 or i + 1 in 묶인 or _띄움(뒷줄) or 앞줄.get("kind") != "본문" or 뒷줄.get("kind") != "본문"
                    or _칸(앞줄) != _칸(뒷줄) or len(앞블록) != 1 or len(뒷블록) != 1
                    or 앞블록[0][1] != 줄칸 or 뒷블록[0][1] != 줄칸):
                continue
            앞틈, 뒷틈 = _칠까지(앞블록[0][0]), _칠까지(뒷블록[0][0])
            if not 앞틈 or not 뒷틈 or not (앞틈[2] or 뒷틈[2]):
                continue
            모자람 = 0.3 * G - ((줄칸 * G - 앞틈[1]) + 뒷틈[0])
            # 한 칸을 통째로 띄우면 다른 줄 사이의 두 배가 된다. 칸 안 빈 자리만큼 뒷줄은 내리고 앞줄은 올려
            # 틈을 채우고, 그래도 모자랄 때만 한 칸 띄운다
            내림 = min(max(0.0, 모자람), max(0.0, 줄칸 * G - 1 - 뒷틈[1]))
            올림 = min(max(0.0, 모자람) - 내림, max(0.0, 앞틈[0] - 1))
            더 = 내림 + 올림 < 모자람 - 0.01
            열쇠 = ("틈", 앞줄.get("id"), 뒷줄.get("id"))
            if self._칸적음 is not None:
                self._칸적음[열쇠] = 더
            elif self._칸기준:
                더 = self._칸기준.get(열쇠, 더)        # 띄울지도 「보통」 그대로(줄 자리가 안 밀리게)
            if 더:
                # 손풀이 대본은 반 칸만 더(모자람은 0.3 칸 안). 한 칸 통째면 본보기보다 아래로 길어짐
                지은[i][2] = [(앞블록[0][0], 줄칸 + (띄움칸 if 대본 else 1), 앞블록[0][2])]
                continue
            if 모자람 <= 0:
                continue
            지은[i][2] = [(_획옮김(앞블록[0][0], -올림), 줄칸, 앞블록[0][2])]
            지은[i + 1][2] = [(_획옮김(뒷블록[0][0], 내림), 줄칸, 뒷블록[0][2])]
        # ② 주석 자리: 가리키는 글 바로 아래(위) 오른쪽
        화살 = self._주석자리(지은)
        화살x = {h["주석"]: h["가운데"] for h in 화살}
        # 이어 쓴 메모 줄(to 없음, 바로 앞이 같은 칸의 옮긴 메모): 앞 메모와 같은 x 에서 시작한다
        #. 오른끝을 넘으면 넘는 만큼 왼쪽으로
        옮긴메모 = {h["주석"] for h in 화살}
        이은메모 = set()
        for i in range(1, len(지은)):
            줄, x0, 블록, 테 = 지은[i]
            앞 = 지은[i - 1]
            if (줄.get("kind") != "주석" or 줄.get("to") or 앞[0].get("kind") != "주석" or _칸(줄) != _칸(앞[0])
                    or (앞[0].get("id") not in 옮긴메모 and i - 1 not in 이은메모)
                    or len(블록) != 1 or not 블록[0][0] or isinstance(블록[0][0], dict)):
                continue
            폭 = max(x for s in 블록[0][0] for pc in s["pts"] for x, _ in pc)
            새x0 = max(x0, min(앞[1], 테[1] - 폭))
            if 새x0 > x0 + 0.5:
                지은[i][1] = 새x0
                이은메모.add(i)

        def 높이(블록):
            return sum(c for _, c, _ in 블록) * G

        def 가로(x0, 블록):
            xs = [x0 + 더 + x for sts, _, 더 in 블록 if not isinstance(sts, dict) for s in sts for pc in s["pts"] for x, _ in pc]
            return (min(xs), max(xs)) if xs else None

        # 메모 줄 뒤 본문 줄이 메모와 가로로 안 겹치고 높이가 같으면 메모와 한 줄에 나란히 둔다
        #
        메모나란 = set()
        for j in range(len(지은) - 1):
            (m줄, mx0, m블록, _), (b줄, bx0, b블록, _) = 지은[j], 지은[j + 1]
            if (m줄.get("kind") != "주석" or b줄.get("kind") in ("주석", "그림") or _칸(m줄) != _칸(b줄)
                    or len(m블록) != 1 or len(b블록) != 1 or m블록[0][1] != b블록[0][1] or m줄.get("_까닭")):
                continue
            mx, bx = 가로(mx0, m블록), 가로(bx0, b블록)
            if mx and bx and (bx[1] + G <= mx[0] or mx[1] + G <= bx[0]):
                메모나란.add(j)

        메모나란 -= 이은메모              # 옆으로 옮긴 이음 메모 뒤 본문은 옛 자리(아래)

        대상 = {h["주석"]: h["대상"] for h in 화살}
        화살자리 = {h["주석"]: h["자리"] for h in 화살}
        아래메모 = {h["주석"] for h in 화살 if h["아래"]}

        같은층 = set()
        for j in range(1, len(지은)):
            (m줄, mx0, m블록, _), (a줄, ax0, a블록, _) = 지은[j], 지은[j - 1]
            mi, ai = m줄.get("id"), a줄.get("id")
            if (m줄.get("kind") != "주석" or a줄.get("kind") != "주석" or mi not in 아래메모 or ai not in 아래메모
                    or 대상.get(mi) != 대상.get(ai) or _칸(m줄) != _칸(a줄)
                    or len(m블록) != 1 or len(a블록) != 1 or m블록[0][1] != a블록[0][1]):
                continue
            mx, ax = 가로(mx0, m블록), 가로(ax0, a블록)
            if not (mx and ax):
                continue
            밀기 = max(0.0, ax[1] + G / 2 - mx[0])      # 가리킨 항이 붙어 있으면(「같음/소거됨」) 앞 메모 오른쪽으로 민다
            if 밀기 <= 2 * G and mx[1] + 밀기 <= 지은[j][3][1]:
                지은[j][1] = mx0 + 밀기
                같은층.add(j)
        # 한 층에 나란한 메모가 저마다 가리킨 항 바로 아래에 들면 거기 두고 곧은 화살표로 잇는다. ↳ 로 꺾으면 둘째 화살표가 앞 메모
        # 글에 막혀 빠진다. 화살표가 설 만큼 반 칸 내린다
        for a in [j - 1 for j in 같은층 if j - 1 not in 같은층]:
            e = a + 1
            while e in 같은층:
                e += 1
            잉크 = [가로(0.0, 지은[j][2]) for j in range(a, e)]
            표적 = [화살x[지은[j][0]["id"]] for j in range(a, e)]
            왼들, 끝 = [], None
            for (p, q), cx in zip(잉크, 표적):
                왼들.append(max(cx - (q - p) / 2, 끝 + G / 2 if 끝 is not None else 지은[a][3][0]))
                끝 = 왼들[-1] + q - p
            밀림 = max(v - (cx - (q - p) / 2) for v, (p, q), cx in zip(왼들, 잉크, 표적))
            왼들 = [v - min(밀림 / 2, max(0.0, 왼들[0] - 지은[a][3][0])) for v in 왼들]
            if (any(h.get("화살글") for h in 화살 if h["주석"] in {지은[j][0]["id"] for j in range(a, e)})
                    or 왼들[-1] + 잉크[-1][1] - 잉크[-1][0] > 지은[a][3][1]
                    or not all(v + 곧은메모틈 <= cx <= v + q - p - 곧은메모틈 for v, (p, q), cx in zip(왼들, 잉크, 표적))):
                continue
            for j, v, (p, _) in zip(range(a, e), 왼들, 잉크):
                sts, 칸수, 더 = 지은[j][2][0]
                지은[j][1:3] = [v - p, [(_획옮김(sts, 띄움칸 * G), 칸수 + 띄움칸, 더)]]
        메모나란 -= {j for j in 메모나란 if j in 같은층 or j + 1 in 같은층}

        def 행렬(줄):
            return "matrix}" in (줄.get("text") or "")

        # 옆 메모: 줄 오른쪽에 두는 메모 차례 → 그 줄 차례. 안 들면(폭·쪽) 옛 자리
        # ① 본문 줄 바로 뒤 메모 하나(뒤에 메모가 더 없고, 가리키는 글이 그 줄이거나 없음): 그 줄 오른쪽 같은 높이
        #
        옆기준 = {}
        for j in range(1, len(지은)):
            (m줄, _, m블록, _), (b줄, _, b블록, _) = 지은[j], 지은[j - 1]
            if (m줄.get("kind") == "주석" and b줄.get("kind") not in ("주석", "그림") and _칸(m줄) == _칸(b줄)
                    and len(m블록) == 1 and len(b블록) == 1 and m블록[0][1] <= b블록[0][1]
                    and (j + 1 >= len(지은) or 지은[j + 1][0].get("kind") != "주석")
                    and 대상.get(m줄.get("id"), b줄.get("id")) == b줄.get("id")
                    and (not m줄.get("to") or m줄.get("id") in 대상)):
                옆기준[j] = j - 1
        # ② 키 큰 줄(행렬 등) 뒤 메모 여럿이 모두 그 줄을 가리키거나 가리킨 곳이 없으면: 그 줄 오른쪽에 위에서부터 차례로
        #
        for b in range(len(지은) - 1):
            b줄, _, b블록, _ = 지은[b]
            if b줄.get("kind") in ("주석", "그림") or len(b블록) != 1 or isinstance(b블록[0][0], dict):
                continue
            q = b + 1
            while (q < len(지은) and 지은[q][0].get("kind") == "주석" and _칸(지은[q][0]) == _칸(b줄)
                   and len(지은[q][2]) == 1 and 지은[q][2][0][1] < b블록[0][1]
                   and 대상.get(지은[q][0].get("id"), b줄.get("id")) == b줄.get("id")
                   and (not 지은[q][0].get("to") or 지은[q][0].get("id") in 대상)):
                q += 1
            if q - b > 2 and (q >= len(지은) or 지은[q][0].get("kind") != "주석"):
                for j in range(b + 1, q):
                    옆기준[j] = b
        # ③ 그림 바로 뒤 메모 하나(가리킨 곳 없음): 그림 오른쪽, 그림 높이 가운데
        for j in range(1, len(지은)):
            (m줄, _, m블록, _), (b줄, _, b블록, _) = 지은[j], 지은[j - 1]
            if (m줄.get("kind") == "주석" and b줄.get("kind") == "그림" and not m줄.get("to") and _칸(m줄) == _칸(b줄)
                    and len(m블록) == 1 and len(b블록) == 1 and isinstance(b블록[0][0], dict)
                    and (j + 1 >= len(지은) or 지은[j + 1][0].get("kind") != "주석")):
                옆기준[j] = j - 1
        for j in 메모나란:                 # 뒤 본문이 메모와 나란히 서는 꼴이 먼저
            옆기준.pop(j, None)
        옆바닥줄 = {}                      # 옆 줄 차례 → 앞서 옆에 놓은 메모 바닥 y(None = 하나가 안 들어 나머지도 옛 자리)

        def 옆메모놓기(j):
            """옆 메모 j 를 옆 줄 오른쪽에 놓았으면 True"""
            b = 옆기준[j]
            if b in 옆바닥줄 and 옆바닥줄[b] is None:
                return False
            if not 옆메모자리(j, b):
                옆바닥줄[b] = None
                return False
            return True

        def 옆메모자리(j, b):
            줄, x0, 블록, 테 = 지은[j]
            b줄, _, 앞블록, _ = 지은[b]
            앞자 = 줄자리.get(b줄.get("id")) or {}
            if not (앞자.get("쪽") == 앞자.get("끝쪽") == cur["번호"]):
                return False
            그림 = b줄.get("kind") == "그림"
            if 그림:
                sts, _, 더 = 앞블록[0]
                앞가로 = (앞자["왼"] + 더, 앞자["왼"] + 더 + sts["w"])
            else:
                앞가로 = 가로(앞자["왼"], 앞블록)
            내가로 = 가로(x0, 블록)
            if not (앞가로 and 내가로):
                return False
            nx = 앞가로[1] + (0.5 if 그림 else 옆메모틈) * G
            if nx + 내가로[1] - 내가로[0] > 테[1]:
                return False
            위y, 칸차 = 앞자["위"], 앞블록[0][1] - 블록[0][1]
            자리 = 화살자리.get(줄.get("id"))
            if 그림:
                k = round((그림여백 + 앞블록[0][0]["h"] / 2) / G - 블록[0][1] / 2)
                위y += max(0, min(칸차, k)) * G
            elif 자리:      # 가리킨 항이 줄 끝 가까이일 때만. 행렬 칸은 어디든
                걸침 = self._걸친x(앞블록, 자리)
                칸글 = 행렬(b줄) and "\\begin" not in (줄.get("to") or "")   # 행렬 칸 하나를 가리킴
                if not 걸침 or (not 칸글 and 앞가로[1] - (앞자["왼"] + 걸침[1]) > 옆메모끝 * G):
                    return False
                if 칸차 > 0:     # 키 큰 줄(행렬): 가리킨 항 높이에
                    ys = [yy for s in 앞블록[0][0] if s.get("src") is not None and 자리[0] <= s["src"] < 자리[1]
                          for pc in s["pts"] for _, yy in pc]
                    if ys:
                        k = round((min(ys) + max(ys)) / 2 / G - 블록[0][1] / 2)
                        위y += max(0, min(칸차, k)) * G
            elif 줄.get("_까닭") and 칸차 > 0:
                위y += 칸차 * G / 2         # 까닭 꼬리(`_구조꼴`)가 분수 줄 옆: 글 가운데를 분수선 높이에
            elif 칸차 > 0 and 옆기준.get(j - 1) != b:
                위y += (칸차 // 2) * G
            elif (옆바닥줄.get(b) is not None and 옆기준.get(j + 1) == b and 지은[j + 1][0].get("id") in 화살자리
                  and 지은[j - 1][0].get("id") in 줄자리):
                앞메모 = 줄자리[지은[j - 1][0].get("id")]
                앞메모가로 = 가로(앞메모["왼"], 지은[j - 1][2])
                mx = 앞메모가로[1] + 0.5 * G if 앞메모가로 else None
                if mx is not None and mx + 내가로[1] - 내가로[0] <= 테[1] and 앞메모["쪽"] == cur["번호"]:
                    끝 = cur["y"]
                    cur["y"] = 앞메모["위"]
                    줄놓기(줄, mx - (내가로[0] - x0), 블록, 테)
                    cur["y"] = max(끝, cur["y"])
                    return True
            if 옆바닥줄.get(b) is not None:
                위y = max(위y, 옆바닥줄[b])   # 앞서 옆에 놓은 메모 아래로
            끝 = cur["y"]
            cur["y"] = 위y
            줄놓기(줄, nx - (내가로[0] - x0), 블록, 테)
            옆바닥줄[b] = cur["y"]
            cur["y"] = max(끝, cur["y"])
            return True

        def 같은층놓기(j):
            """메모 j 를 앞 메모와 같은 높이에 놓았으면 True"""
            앞자 = 줄자리.get(지은[j - 1][0].get("id")) or {}
            if not (앞자.get("쪽") == 앞자.get("끝쪽") == cur["번호"]):
                return False
            끝 = cur["y"]
            cur["y"] = 앞자["위"]
            줄놓기(*지은[j])
            cur["y"] = max(끝, cur["y"])
            return True

        def 메모옆(j):
            """메모 j 를 놓은 뒤: 다음 줄이 메모와 나란하면 y 를 메모 위로 되돌린다(같은 쪽일 때만)"""
            if j not in 메모나란:
                return
            자 = 줄자리.get(지은[j][0].get("id")) or {}
            if 자.get("쪽") == 자.get("끝쪽") == cur["번호"]:
                cur["y"] = 자["위"]

        def 줄놓기(줄, x0, 블록, 테):
            줄id = 줄.get("id")
            줄맵[줄id] = {"쪽": cur["번호"], "획": []}
            자리 = {"쪽": cur["번호"], "위": round(cur["y"], 3)}
            for sts, cells, 더들여 in 블록:
                if cur["y"] + cells * G > H - 아래 and cur["y"] > 위 + 0.5:
                    새쪽(None)               # 한 쪽보다 긴 줄: 나머지를 다음 쪽에
                if isinstance(sts, dict):    # 원본에서 잘라 낸 그림(`_그림블록`): 획 대신 그림 항목 하나
                    그림들 = cur.setdefault("그림", [])
                    그림들.append({"id": self._그림id(줄id, sum(g["줄"] == 줄id for p in 쪽들 for g in p.get("그림", ()))),
                                "줄": 줄id, "파일": sts["그림"], "x": round(x0 + 더들여, 3),
                                "y": round(cur["y"] + 그림여백, 3), "w": round(sts["w"], 3), "h": round(sts["h"], 3)})
                else:
                    넣기(sts, x0 + 더들여, cur["y"], 줄id)
                cur["y"] += cells * G
            줄자리[줄id] = dict(자리, 끝쪽=cur["번호"], 아래=round(cur["y"], 3), 왼=round(x0, 3))
            if _칸(줄) is not None and 테 != (왼, W - 오):
                줄자리[줄id]["칸"] = [round(테[0], 3), round(테[1], 3)]     # 나란한 칸 줄만: 부분 갱신이 옆 칸과 가른다

        def 옆잇기놓기(j):
            """짧은 계단 식 j 를 앞 식 오른쪽 같은 높이에 놓았으면 True(앞 식이 다른 쪽이면 False, 옛 자리에)"""
            앞자 = 줄자리.get(지은[j - 1][0].get("id")) or {}
            if not (앞자.get("쪽") == 앞자.get("끝쪽") == cur["번호"]):
                지은[j][1:3] = 옆잇기[j]
                return False
            끝 = cur["y"]
            cur["y"] = 앞자["위"]
            줄놓기(*지은[j])
            cur["y"] = max(끝, cur["y"])
            return True

        옆바닥 = {}                                  # 왼묶음 옆 끝 줄 차례 → 앞 줄 바닥 y
        # 단계 머리 줄 차례 → 그 단계 높이(머리부터 다음 단계 머리 앞까지, 옆 칸 줄·줄 끝 옆에 붙는 메모 빼고).
        # 단계가 남은 쪽에 안 들면 단계 머리 앞에서 쪽을 넘긴다
        단계높이 = {}
        for i, (줄, _, _, _) in enumerate(지은):
            if not 줄.get("_단계머리"):
                continue
            키 = 줄.get("문항", 줄.get("쪽"))
            h, j = 0.0, i
            while j < len(지은) and (j == i or not 지은[j][0].get("_단계머리")) and (
                    지은[j][0].get("문항", 지은[j][0].get("쪽")) == 키):
                if j not in 옆들 and j not in 옆기준:
                    h += 높이(지은[j][2]) + (_띄움(지은[j][0]) * 띄움칸 * G if j > i else 0.0)
                j += 1
            단계높이[i] = h
        옆시작 = {}                                  # 문항 키 → (첫 쪽, 문항 첫 줄 y): 옆 칸을 쌓기 시작할 자리
        단계y = {}                                   # (문항 키, 단계 n) → (쪽, 단계 머리 y)
        옆칸기록 = []                                # 배치 `옆칸`: [{"쪽", "왼", "오", "줄": [id…]}](검사가 넘침을 셈)

        def 블록폭(블록):
            w = 0.0
            for sts, _, 더 in 블록:
                if isinstance(sts, dict):
                    w = max(w, 더 + sts["w"])
                else:
                    xs = [x for s in sts for pc in s["pts"] for x, _ in pc]
                    if xs:
                        w = max(w, 더 + max(xs))
            return w

        def 옆놓기(키):
            """문항 키의 옆 칸 줄을 그 문항 첫 쪽 옆 칸에 공식 → 그림 → 수직선·표 차례로 쌓는다. `단계 N 뒤` 는 그 단계 머리
            높이에 맞춘다(이미 찼으면 바로 아래). 옆 칸 폭을 넘거나 쪽 아래를 넘는 것은 지금 자리(문항 본문 끝)에 안폭 전체로"""
            nonlocal cur
            쪽, y0 = 옆시작.pop(키)
            차례들 = sorted((j for j in 옆들 if 지은[j][0].get("문항", 지은[j][0].get("쪽")) == 키),
                         key=lambda j: (옆들[j][0], j))
            바닥, 붙임, 놓은, 넘침 = y0, True, [], []
            for j in 차례들:
                줄, x0, 블록, 테 = 지은[j]
                목표 = 바닥 + (0.0 if 붙임 else 옆쌓기틈 * G)
                닻 = 단계y.get((키, 옆들[j][1])) if 옆들[j][1] is not None else None
                if 닻 and 닻[0] is 쪽:
                    목표 = max(목표, 닻[1])
                명세 = 줄.get("그림명세")
                if (블록폭(블록) > 테[1] - 테[0] + 0.5 and isinstance(명세, dict) and 명세.get("종류") != "표"):
                    # 그림 엔진은 라벨 때문에 받은 폭의 `최대키움` 배까지 키운다: 키워도 옆 칸에 들게 받는 폭을 줄여 다시
                    from .. import 그림그리기
                    if self.seed is not None:
                        self._씨앗(줄)
                    블록 = self._줄블록(줄, x0, x0 + (테[1] - 테[0]) / 그림그리기.최대키움, G, k, 단, 줄칸, 분수칸, A)
                    지은[j][2] = 블록
                if 블록폭(블록) > 테[1] - 테[0] + 0.5 or 목표 + 높이(블록) > H - 아래:
                    넘침.append(j)
                    continue
                지금, 지금y = cur, 쪽["y"]
                cur = 쪽
                cur["y"] = 목표
                줄놓기(줄, x0, 블록, 테)
                바닥 = cur["y"]
                쪽["y"] = 지금y
                cur = 지금
                붙임 = bool(줄.get("_옆머리글"))
                놓은.append(줄.get("id"))
            if 놓은:
                옆칸기록.append({"쪽": 쪽["번호"], "왼": round(옆왼, 3), "오": round(W - 오, 3), "줄": 놓은})
            for j in 넘침:
                줄 = 지은[j][0]
                if self.seed is not None:
                    self._씨앗(줄)
                블록 = self._줄블록(줄, 왼, W - 오, G, k, 단, 줄칸, 분수칸, A)
                if cur["y"] > 위 + 0.5:
                    cur["y"] += 띄움칸 * G
                if cur["y"] + 높이(블록) > H - 아래 and _찬쪽(cur):
                    새쪽(None)
                줄놓기(줄, 왼, 블록, (왼, W - 오))

        # 정리 상자(`상자줄`) 앞뒤는 한 칸 띄운다: 테두리가 상자틈만큼 밖으로 나가 붙은 줄에 닿는다
        상자띄움 = {q for a, n, _ in 상자들(줄들) for q in (a, a + n)}
        # 대본 `띄움`(덩어리 사이 빈 줄): 앞 줄 옆에 붙여 놓는 줄(옆 메모·같은 층 메모·묶음 결과·왼묶음 옆·메모와 나란한 본문)은 안 띄운다
        띄움빼기 = set(옆기준) | 같은층 | {j + 1 for j in 메모나란} | set(옆묶음) | set(옆잇기) | {
            j for j in range(len(지은)) if _묶음수(지은[j][0])}
        i = 0
        while i < len(지은):
            if i in 옆들:                    # 옆 칸 줄은 문항이 끝날 때 `옆놓기` 가
                i += 1
                continue
            줄 = 지은[i][0]
            키 = 줄.get("문항", 줄.get("쪽"))
            if 키 != 문항키 and 문항키 in 옆시작:
                옆놓기(문항키)
            if cur is None or (y["쪽넘김"] == "문항" and 키 != 문항키 and _찬쪽(cur)):
                새쪽(_문항번호(줄))
            if 옆들 and 키 != 문항키:
                옆시작[키] = (cur, cur["y"])
            문항키 = 키
            띄 = max(_띄움(줄) * 띄움칸 if i not in 띄움빼기 else 0, 1 if i in 상자띄움 else 0)
            if (i in 단계높이 and cur["y"] > 위 + 0.5 and cur["y"] + 띄 * G + 단계높이[i] > H - 아래
                    and 단계높이[i] <= H - 아래 - 위 and _찬쪽(cur)):
                새쪽(None)
            if 띄 and cur["y"] > 위 + 0.5:
                cur["y"] += 띄 * G
            if i in 단계높이:
                단계y[(키, 줄["_단계머리"])] = (cur, cur["y"])
            e, n = 덩이.get(i, (i + 1, 1))
            if n > 1:
                칸높이 = [sum(높이(지은[j][2]) + _띄움(지은[j][0]) * 띄움칸 * G for j in range(i, e) if _칸(지은[j][0]) == c) for c in range(n)]   # 메모 끌어올리기 전 높이(넉넉함)
                h = max(칸높이)
                if h <= H - 아래 - 위:          # 한 쪽에 드는 덩이만 나란히(넘치면 아래로 차례대로)
                    if cur["y"] + h > H - 아래 and _찬쪽(cur):
                        새쪽(None)
                    # 칸 맨 앞 메모는 글이 든 칸만큼만 차지하게 위로 끌어올린다. x 가 안 겹치는 메모는 한 층에 나란히
                    #.
                    # 띠는 칸 가운데 층이 가장 많은 칸 높이로 맞추고, 층이 적은 칸은 띠 아래쪽(본문 바로 위)에 앉힌다
                    앞메모 = [self._앞메모(지은, [j for j in range(i, e) if _칸(지은[j][0]) == c], G) for c in range(n)]
                    층들 = [self._메모층(지은, m, 화살x, G) for m in 앞메모]
                    칸띠 = [sum(max(h for _, _, h in 층) for 층 in L) for L in 층들]
                    띠 = max(칸띠)
                    y0, 끝y = cur["y"], cur["y"]
                    for c in range(n):
                        쌓음 = 띠 - 칸띠[c]
                        for 층 in 층들[c]:
                            층h = max(h for _, _, h in 층)
                            for j, 빈위, h in 층:
                                cur["y"] = y0 + (쌓음 + 층h - h - 빈위) * G
                                줄놓기(*지은[j])
                            쌓음 += 층h
                        cur["y"] = y0 + 띠 * G
                        for j in range(i, e):
                            if _칸(지은[j][0]) == c and j not in {m[0] for m in 앞메모[c]}:
                                if (j in 옆기준 and 옆메모놓기(j)) or (j in 옆잇기 and 옆잇기놓기(j)):
                                    continue
                                if j not in 띄움빼기 and cur["y"] > y0 + 띠 * G + 0.5:
                                    cur["y"] += _띄움(지은[j][0]) * 띄움칸 * G     # 칸 안 덩어리 띄움(칸 첫 줄은 안 띄움)
                                if j in 옆묶음:            # 왼묶음 옆(갈래 괄호): 묶인 줄을 앞 줄 높이부터 쌓는다(아래 한 칸 길과 같음)
                                    앞자 = 줄자리.get(지은[j - 1][0].get("id")) or {}
                                    if 앞자.get("쪽") == 앞자.get("끝쪽") == cur["번호"]:
                                        옆바닥[옆묶음[j] - 1] = cur["y"]
                                        cur["y"] = 앞자["위"]
                                줄놓기(*지은[j])
                                메모옆(j)
                                if j in 옆바닥:
                                    cur["y"] = max(cur["y"], 옆바닥.pop(j))
                        끝y = max(끝y, cur["y"])
                    cur["y"] = 끝y
                    i = e
                    continue
                e = i + 1
            for j in range(i, e):
                줄, x0, 블록, 테 = 지은[j]
                if j in 옆묶음:
                    앞자 = 줄자리.get(지은[j - 1][0].get("id")) or {}
                    if 앞자.get("쪽") == 앞자.get("끝쪽") == cur["번호"]:   # 앞 줄이 앞 쪽이면 그냥 아래로
                        옆바닥[옆묶음[j] - 1] = cur["y"]           # 묶인 줄을 앞 줄 높이부터 쌓고, 끝나면 둘 중 낮은 바닥 아래로
                        cur["y"] = 앞자["위"]
                옆 = self._묶음옆자리(지은, j, cur, 줄자리)
                if 옆:
                    # 묶음 결과 줄: `}` 오른쪽, 묶인 줄들 높이 가운데(다음 줄은 묶인 줄과 결과 줄 중 낮은 바닥 아래 모눈부터)
                    끝 = cur["y"]
                    cur["y"] = 옆[1]
                    줄놓기(줄, 옆[0], 블록, 테)
                    if cur["y"] > 끝 + 0.5:
                        끝 = 위 + math.ceil((cur["y"] - 위) / G - 1e-6) * G
                    cur["y"] = 끝
                    continue
                if (j in 옆기준 and 옆메모놓기(j)) or (j in 같은층 and 같은층놓기(j)) or (j in 옆잇기 and 옆잇기놓기(j)):
                    if j in 옆바닥:
                        cur["y"] = max(cur["y"], 옆바닥.pop(j))
                    continue
                if cur["y"] + 높이(블록) > H - 아래 and _찬쪽(cur):
                    새쪽(None)
                    옆바닥.pop(j, None)
                    for q in [q for q in 옆바닥 if q > j]:
                        옆바닥.pop(q)
                줄놓기(줄, x0, 블록, 테)
                메모옆(j)
                if j in 옆바닥:
                    cur["y"] = max(cur["y"], 옆바닥.pop(j))
            i = e
        if 문항키 in 옆시작:
            옆놓기(문항키)

        # ③ 주석 화살표: 가리키는 글과 주석이 같은 쪽에 있을 때만. 묶음 중괄호: 묶인 줄들 오른쪽
        for 쪽 in 쪽들:
            self._화살긋기(쪽, 화살, 펜비)
            self._중괄호긋기(쪽, 줄들, 펜비)
            self._왼괄호긋기(쪽, 줄들, 펜비)
            self._상자긋기(쪽, 줄들, 펜비)
        for 쪽 in 쪽들:
            self._마무리(쪽)
        for 쪽 in 쪽들:
            for s in 쪽["획"]:
                if s.get("줄") in 줄맵:
                    줄맵[s["줄"]].setdefault("_획", []).append((쪽["번호"], s["id"]))
        out줄맵 = {}
        for 줄id, v in 줄맵.items():
            획 = v.get("_획", [])
            out줄맵[줄id] = {"쪽": 획[0][0] if 획 else v["쪽"], "획": [i for _, i in 획]}
            쪽번호들 = sorted({p for p, _ in 획})
            if len(쪽번호들) > 1:
                out줄맵[줄id]["쪽들"] = 쪽번호들
        for 쪽 in 쪽들:
            쪽.pop("y", None)
        out = {"꼴": 1, "쪽크기": [W, H], "양식": y, "쪽들": 쪽들, "줄맵": out줄맵, "줄자리": 줄자리,
               "없는글자": sorted(self.missing), "모르는명령": sorted(self.모르는명령), "흔들림": self.흔들림}
        if 옆칸기록:
            out["옆칸"] = 옆칸기록
        return out

    def _갈래칸들(self, 줄들, k, 단, 안폭, G):
        """대본에 `칸` 이 없어도 같은 깊이 갈래 2~3개가 저마다 짧고(`갈래줄수`) 가장 긴 줄이 안폭 ÷ 갈래 수 안에 들면
        갈래마다 `칸` 을 채운 줄 목록. 고친 줄만 얕은 사본이라 받은 풀이줄은 그대로"""
        후보 = 갈래후보들(줄들)
        if not 후보:
            return 줄들
        들여s = 들여쓰기들(줄들)
        out = list(줄들)
        for 갈래 in 후보:
            m = len(갈래)
            칸폭 = 안폭 / m - G
            된다 = True
            for c, (h, e) in enumerate(갈래):
                바닥 = 0 if c == 0 else 들여s[h]
                for i in range(h, e):
                    if 줄들[i].get("kind") == "주석":
                        continue
                    if self._자연폭(줄들[i]) * k + (들여s[i] - 바닥) * 단 > 칸폭:
                        된다 = False
                        break
                if not 된다:
                    break
            if 된다:
                for c, (h, e) in enumerate(갈래):
                    for i in range(h, e):
                        out[i] = dict(out[i], 칸=c)
        return out

    @staticmethod
    def _앞메모(지은, 차례들, G):
        """칸 줄 차례들 중 맨 앞에 잇달아 오는 메모(한 조각짜리 주석) → [(차례, 위의 빈 칸 수, 글이 든 칸 수)].
        글은 줄 조각 아래쪽에 앉으므로 위의 빈 칸만큼 끌어올리면 메모가 본문 한 줄을 통째로 차지하지 않는다"""
        out = []
        for j in 차례들:
            줄, _, 블록, _ = 지은[j]
            if 줄.get("kind") != "주석" or len(블록) != 1 or not 블록[0][0]:
                break
            sts, cells, _ = 블록[0]
            위 = min(yy for s in sts for pc in s["pts"] for _, yy in pc)
            빈위 = max(0, min(cells - 1, int(위 // G)))
            out.append((j, 빈위, cells - 빈위))
        return out

    @staticmethod
    def _묶음옆자리(지은, j, cur, 줄자리):
        """`묶음` N 인 결과 줄을 `}` 오른쪽에 둘 (x0, 블록 위 y) 또는 None.
        묶인 N 줄이 모두 지금 쪽에 있고 결과 줄이 한 조각이며 칸 오른끝 안에 들 때만(아니면 다음 줄에 한 단 들여 둠).
        `}` 는 `_중괄호긋기` 가 묶인 줄 오른끝 + 6 에서 8 폭으로 긋는다"""
        줄, _, 블록, 테 = 지은[j]
        n = _묶음수(줄)
        if not n or j < n or len(블록) != 1 or not 블록[0][0] or isinstance(블록[0][0], dict):
            return None
        ids = {지은[q][0].get("id") for q in range(j - n, j)}
        if any(줄자리.get(i, {}).get("쪽") != cur["번호"] or 줄자리.get(i, {}).get("끝쪽") != cur["번호"] for i in ids):
            return None
        sts = [s for s in cur["획"] if s.get("줄") in ids and not s.get("highlighter")]
        if not sts:
            return None
        xs = [x for s in sts for pc in s["pts"] for x, _ in pc]
        ys = [yy for s in sts for pc in s["pts"] for _, yy in pc]
        rx = [x for s in 블록[0][0] for pc in s["pts"] for x, _ in pc]
        ry = [yy for s in 블록[0][0] for pc in s["pts"] for _, yy in pc]
        왼 = max(xs) + 6.0 + 8.0 + 묶음틈
        if 왼 + max(rx) - min(rx) > 테[1]:
            return None
        return 왼 - min(rx), (min(ys) + max(ys)) / 2 - (min(ry) + max(ry)) / 2

    @staticmethod
    def _메모층(지은, 메모, 화살x, G):
        """칸 맨 앞 메모 [(차례, 빈위, 칸 수)] → 층 목록(위 층부터) [[(차례, 빈위, 칸 수)…]…].
        메모가 차지하는 x(끌어올림 선 자리부터 글 끝까지)가 앞 층 메모와 안 겹치면 그 층에 같이 둔다(`to` 없는 머리말도).
        선 자리가 왼쪽인 메모부터 위 층에 채운다: 아래 층 메모는 제 선 자리부터 오른쪽이라 위 층 선이 그 글을 지나지 않는다"""
        자리 = []
        for n, (j, 빈위, h) in enumerate(메모):
            줄, x0, 블록, _ = 지은[j]
            xs = [x for s in 블록[0][0] for pc in s["pts"] for x, _ in pc]
            a, b = x0 + min(xs), x0 + max(xs)
            선 = 화살x.get(줄.get("id"))
            if 선 is not None:
                a = min(a, 선 - 2.0)
            자리.append((a, n, b, (j, 빈위, h)))
        층들 = []
        for a, _, b, m in sorted(자리, key=lambda t: (t[0], t[1])):
            for 층 in 층들:
                if all(b + G / 2 <= p or q + G / 2 <= a for p, q in 층["x"]):
                    break
            else:
                층 = {"x": [], "줄": []}
                층들.append(층)
            층["x"].append((a, b))
            층["줄"].append(m)
        return [층["줄"] for 층 in 층들]

    def _자연폭(self, 줄):
        """줄을 끊지 않고 쓴 폭(글씨체 단위, 쪽 배율 k 를 곱하기 전). 칸 폭 나누기용(흔들기 난수는 뒤에 줄마다 다시 심는다).
        잘라 낸 그림 줄은 노트에 놓을 폭(`_그림자료`)이라 그림 옆 칸이 그림 폭만큼 비켜 선다"""
        if 줄.get("kind") == "그림":
            if isinstance(줄.get("그림명세"), dict):
                try:
                    return self._명세크기(줄, 1e9)[0] / (self.y["글자"]["높이"] / self.f.수치["한글높이"])
                except (TypeError, ValueError, KeyError, ZeroDivisionError, OverflowError):
                    pass
            자료 = self._그림자료(줄)
            return 자료[1] / (self.y["글자"]["높이"] / self.f.수치["한글높이"]) if 자료 else 0.0
        if not (줄.get("text") or "").strip():
            return 0.0
        return self._자리(self.줄상자들(줄, 줄.get("_크기", 1.0)))[1]

    def _당겨짓기(self, 줄, 새x0, 옛x0, 옛블록, 테, *값):
        """줄을 새x0 으로 옮겨 짓되(`=` 맞춤·⟹ 계단), 오른쪽으로 밀려 줄이 더 꺾이면 안 꺾이는 데까지 왼쪽으로 당긴다
        (아무리 당겨도 꺾이면 옛 자리 그대로). (x0, 블록)"""
        블록 = self._줄블록(줄, 새x0, 테[1], *값)
        if len(블록) <= len(옛블록) and not self.억지끊음 and self.줄인배 == 1.0 or 새x0 <= 옛x0:
            return 새x0, 블록
        k = 값[1]
        if self.seed is not None:
            self._씨앗(줄)
        x = 테[1] - self._자리(self.줄상자들(줄, 줄.get("_크기", 1.0)))[1] * k - 1.0
        if self.seed is not None:
            self._씨앗(줄)
        if 옛x0 < x < 새x0:
            return x, self._줄블록(줄, x, 테[1], *값)
        return 옛x0, self._줄블록(줄, 옛x0, 테[1], *값)

    def _줄블록(self, 줄, x0, 오른끝, G, k, 단, 줄칸, 분수칸, A):
        """줄 하나 → [(획 목록(줄 원점 0,0 기준 쪽 단위), 칸 수, 더 들여쓰기)]"""
        if 줄.get("kind") == "그림":
            return self._그림블록(줄, 오른끝 - x0, G, k)
        if not (줄.get("text") or "").strip():
            return [([], 줄칸, 0.0)]
        블록 = []
        크기 = 줄.get("_크기", 1.0)
        boxes = self.줄상자들(줄, 크기)
        rows = self.줄나누기(boxes, (오른끝 - x0) / k, (오른끝 - x0 - 단) / k)
        억지, self.줄인배 = self.억지끊음, 1.0
        for 배 in 긴식줄임 if 억지 else ():               # 끊을 데가 없는 긴 식은 가운데를 자르지 않고 글씨를 줄인다
            if self.seed is not None:
                self._씨앗(줄)
            새boxes = self.줄상자들(줄, 크기 * 배)
            새rows = self.줄나누기(새boxes, (오른끝 - x0) / k, (오른끝 - x0 - 단) / k)
            if self.억지끊음 < 억지:
                boxes, rows, 억지, self.줄인배 = 새boxes, 새rows, self.억지끊음, 배
            if not 억지:
                break
        self.억지끊음 = 억지
        끊음, 폭 = (줄.get("id"), 줄.get("text")), 오른끝 - x0     # 끊는 자리도 「보통」 그대로(글씨 폭이 달라 줄 수가 바뀌지 않게)
        if self._칸적음 is not None:
            차례 = {id(b): i for i, b in enumerate(boxes)}
            self._칸적음.setdefault(끊음, {})[폭] = (len(boxes), [(차례[id(r[0])], len(r)) for r in rows])
        elif self._칸기준 and 끊음 in self._칸기준:
            적은 = self._칸기준[끊음]
            가까운 = min(적은, key=lambda w: abs(w - 폭))      # 옆 칸 폭은 글씨에 따라 조금 달라진다
            if abs(가까운 - 폭) <= 12 and 적은[가까운][0] == len(boxes):
                rows = [boxes[i:i + n] for i, n in 적은[가까운][1]]
        for ri, row in enumerate(rows):
            b = self.hbox(row)
            asc, desc = b.asc * k, b.desc * k
            if asc + desc + 5 * k <= G * 줄칸:
                cells = 줄칸
                base = G * 줄칸 - 3.0 * k - desc
            else:             # 분수 줄: 분수선이 모눈 선에 오도록
                base = G * math.ceil((asc - A + 2 * k) / G) + A
                cells = max(분수칸, math.ceil((base + desc + 2 * k) / G))
            조각 = (줄.get("id"), 줄.get("text"), ri, len(rows))     # 분수 높이가 글씨 흔들림에 따라 달라 줄이 밀리지 않게
            if self._칸적음 is not None:
                self._칸적음[조각] = (cells, base)
            elif self._칸기준:
                cells, base = self._칸기준.get(조각, (cells, base))
            sts = [dict(s, pts=[[(x * k, base + yy * k) for x, yy in pc] for pc in s["pts"]]) for s in b.strokes]
            블록.append((sts, cells, 단 if ri else 0.0))
        return 블록

    @staticmethod
    def _걸친x(블록, 자리):
        """블록에서 줄 글 자리 [a, e) 의 획이 든 첫 줄 조각의 (왼 x, 오른 x)(줄 왼끝 기준). 없으면 None"""
        a, e = 자리
        for sts, _, 더들여 in 블록:
            if isinstance(sts, dict):            # 그림
                continue
            xs = [x for s in sts if s.get("src") is not None and a <= s["src"] < e for pc in s["pts"] for x, _ in pc]
            if xs:
                return 더들여 + min(xs), 더들여 + max(xs)
        return None

    def _주석자리(self, 지은, 멀리=3):
        """주석 줄(`to` 있음)을 가리키는 글 옆으로 옮긴다(지은[i][1] 의 x0 를 고침). 가까운 줄부터 앞·뒤로 찾는다.
        나란한 칸 안이면 같은 칸 줄에서만 찾고 그 칸 안에 둔다(지은[i][3] = (왼끝, 오른끝)).
        돌려줌: 화살표 할 일 [{"주석", "대상", "자리": (a, e), "아래": 주석이 대상 뒤에 오는가, "가운데": 대상 가운데 x}]"""
        할일 = []
        for i, (줄, x0, 블록, (왼끝, 오른끝)) in enumerate(지은):
            if 줄.get("kind") != "주석" or not 줄.get("to") or not 블록 or not 블록[0][0]:
                continue
            앞본문 = i - 1                    # 메모가 줄줄이 달려 멀리 넘어가도 바로 앞 본문 줄은 본다
            while 앞본문 >= 0 and 지은[앞본문][0].get("kind") == "주석":
                앞본문 -= 1
            차례 = [j for n in range(1, 멀리 + 1) for j in (-n, n)]
            if 앞본문 >= 0 and i - 앞본문 > 멀리:
                차례.append(앞본문 - i)
            for d in 차례:
                if not 0 <= i + d < len(지은) or 지은[i + d][0].get("kind") == "그림":
                    continue
                if _칸(줄) is not None and _칸(지은[i + d][0]) != _칸(줄):
                    continue
                대상, tx0, t블록, _ = 지은[i + d]
                자리 = 찾기(대상.get("text") or "", 줄["to"])
                걸침 = self._걸친x(t블록, 자리) if 자리 else None
                if not 걸침:
                    continue
                가운데 = tx0 + (걸침[0] + 걸침[1]) / 2
                폭 = max(x for s in 블록[0][0] for pc in s["pts"] for x, _ in pc)
                지은[i][1] = max(왼끝, min(가운데 + 8.0, 오른끝 - 폭))
                할일.append({"주석": 줄.get("id"), "대상": 대상.get("id"), "자리": 자리, "아래": d < 0, "가운데": 가운데,
                           "화살글": bool(_화살머리.match(줄.get("text") or ""))})
                break
        return 할일

    def _화살긋기(self, 쪽, 할일, 펜비):
        """주석 화살표: 가리키는 글 가운데에서 세로로 주석 높이까지 가서 주석 왼쪽으로 꺾는다(↳ 꼴)"""
        for h in 할일:
            a, e = h["자리"]
            대 = [s for s in 쪽["획"] if s.get("줄") == h["대상"] and s.get("src") is not None and a <= s["src"] < e]
            주 = [s for s in 쪽["획"] if s.get("줄") == h["주석"]]
            if not 대 or not 주:
                continue
            ty = [yy for s in 대 for pc in s["pts"] for _, yy in pc]
            zx = [x for s in 주 for pc in s["pts"] for x, _ in pc]
            zy = [yy for s in 주 for pc in s["pts"] for _, yy in pc]
            cx = h["가운데"]
            가운데y = (min(zy) + max(zy)) / 2
            줄x = [x for s in 쪽["획"] if s.get("줄") == h["대상"] for pc in s["pts"] for x, _ in pc]
            반칸 = self.y["쪽"]["칸"] / 2         # 행렬 칸 옆 메모는 모눈에 맞춰 놓아 가리킨 항보다 반 칸쯤 처질 수 있다
            if min(zx) > max(줄x) and min(zy) < max(ty) + 반칸 and max(zy) > min(ty) - 반칸:     # 옆 메모: 줄 끝에서 가로 화살표
                x0, x1 = max(줄x) + 2.0, min(zx) - 2.0
                if x1 - x0 >= 4.0 and not h.get("화살글"):      # 「→0으로 감」처럼 글이 화살표로 시작하면 안 그음
                    if self._막힌띠(쪽, (h["대상"], h["주석"]), x0, 가운데y - 1.0, x1, 가운데y + 1.0):
                        continue
                    for p in ([(x0, 가운데y), (x1, 가운데y)], [(x1 - 2.6, 가운데y - 2.2), (x1, 가운데y), (x1 - 2.6, 가운데y + 2.2)]):
                        쪽["획"].append(dict(kind="polyline", color=주[0]["color"], w=self.W0 * 0.8 * 펜비, pts=[p], 줄=h["주석"], 화살=h["대상"]))
                continue
            방향 = 1 if h["아래"] else -1
            틈 = 2.0 + (표시틈 + 네모굵기 if any(s.get("네모") for s in 대) else 0.0)      # 네모를 두른 항은 네모 밖에서 시작
            시작y = max(ty) + 틈 if h["아래"] else min(ty) - 틈
            if (가운데y - 시작y) * 방향 < 3.0:
                continue                  # 위아래가 붙어 있으면 화살표가 글을 덮는다
            끝x = min(zx) - 2.5
            if 끝x - cx >= 4.0:
                cx = self._빈세로(쪽, h, 대, cx, 시작y, 가운데y, 끝x - 4.0)
                if cx is None:
                    continue              # 사이 줄 글을 뚫지 않고는 못 감: 화살표 없이 주석만
                if self._막힌띠(쪽, (h["대상"], h["주석"]), cx, 가운데y - 1.0, 끝x, 가운데y + 1.0):
                    continue
                길 = [(cx, 시작y), (cx, 가운데y), (끝x, 가운데y)]
                머리 = [(끝x - 2.6, 가운데y - 2.2), (끝x, 가운데y), (끝x - 2.6, 가운데y + 2.2)]
            else:                         # 주석이 글 바로 아래(위)라 꺾을 자리가 없다: 곧은 화살표
                끝y = min(zy) - 2.0 if h["아래"] else max(zy) + 2.0
                x = min(max(cx, min(zx)), max(zx))
                if self._막힌띠(쪽, (h["대상"], h["주석"]), x - 1.5, 시작y, x + 1.5, 끝y):
                    continue
                길 = [(x, 시작y), (x, 끝y)]
                머리 = [(x - 2.2, 끝y - 2.6 * 방향), (x, 끝y), (x + 2.2, 끝y - 2.6 * 방향)]
            for p in (길, 머리):
                쪽["획"].append(dict(kind="polyline", color=주[0]["color"], w=self.W0 * 0.8 * 펜비, pts=[p], 줄=h["주석"], 화살=h["대상"]))

    @staticmethod
    def _막힌띠(쪽, 뺄줄, x0, y0, x1, y1):
        """네모 (x0, y0)~(x1, y1) 이 다른 줄 글을 가로지르는가"""
        return any(a <= max(x0, x1) and b >= min(x0, x1) for a, b in 글띠들(쪽["획"], min(y0, y1), max(y0, y1), 뺄줄))

    @staticmethod
    def _빈세로(쪽, h, 대, cx, y0, y1, 오른끝):
        """지시선 세로 다리 x: 가운데 cx 가 사이 줄 글 획을 뚫으면 가리키는 글 폭 안(오른끝까지)에서 빈 x 를 찾는다.
        못 찾으면 None"""
        막 = [(a - 1.5, b + 1.5) for a, b in 글띠들(쪽["획"], min(y0, y1), max(y0, y1), (h["대상"], h["주석"]))]
        if not any(a <= cx <= b for a, b in 막):
            return cx
        tx = [x for s in 대 for pc in s["pts"] for x, _ in pc]
        후보 = sorted((x for x in [min(tx) + k * 0.5 for k in range(int((min(max(tx), 오른끝) - min(tx)) / 0.5) + 1)]),
                    key=lambda x: abs(x - cx))
        return next((x for x in 후보 if not any(a <= x <= b for a, b in 막)), None)

    def _중괄호긋기(self, 쪽, 줄들, 펜비):
        """`묶음` N 인 결과 줄: 바로 앞 N 줄(같은 쪽에 있는 획)의 오른쪽에 그 높이만큼 `}` 를 긋는다"""
        for i, 줄 in enumerate(줄들):
            n = _묶음수(줄)
            if not n or i < n:
                continue
            ids = {z.get("id") for z in 줄들[i - n:i]}
            sts = [s for s in 쪽["획"] if s.get("줄") in ids and not s.get("highlighter")]
            if not sts:
                continue
            xs = [x for s in sts for pc in s["pts"] for x, _ in pc]
            ys = [yy for s in sts for pc in s["pts"] for _, yy in pc]
            x, y0, y1 = max(xs) + 6.0, min(ys), max(ys)
            if y1 - y0 < 4.0:
                continue
            m, w = (y0 + y1) / 2, 4.0
            길 = (quad_pts((x, y0), (x + w, y0), (x + w, y0 + 0.2 * (y1 - y0)), 6)
                 + quad_pts((x + w, m - 0.15 * (y1 - y0)), (x + w, m), (x + 2 * w, m), 6)[1:])
            아래 = quad_pts((x + 2 * w, m), (x + w, m), (x + w, m + 0.15 * (y1 - y0)), 6)[1:] \
                + quad_pts((x + w, y1 - 0.2 * (y1 - y0)), (x + w, y1), (x, y1), 6)
            색 = next((s["color"] for s in sts if s.get("color") not in (None, "고정")), None)
            for p in (길, 아래):
                쪽["획"].append(dict(kind="polyline", color=색, w=self.W0 * 펜비, pts=[p], 줄=줄.get("id")))

    def _왼괄호긋기(self, 쪽, 줄들, 펜비):
        """`왼묶음` N: 그 줄부터 N 줄(같은 쪽에 있는 획)의 왼쪽에 그 높이만큼 `(`·`[`·`{` 를 긋는다"""
        for a, n, 꼴, _ in 왼묶음들(줄들):
            ids = {z.get("id") for z in 줄들[a:a + n]}
            sts = [s for s in 쪽["획"] if s.get("줄") in ids and not s.get("highlighter")]
            if not sts:
                continue
            xs = [x for s in sts for pc in s["pts"] for x, _ in pc]
            ys = [yy for s in sts for pc in s["pts"] for _, yy in pc]
            if 꼴 == "→":
                self._갈래괄호긋기(쪽, 줄들[a:a + n], sts, 펜비)
                continue
            w = 왼괄호폭
            x, y0, y1 = min(xs) - 왼괄호틈 - w, min(ys), max(ys)
            if y1 - y0 < 4.0:
                continue
            m = (y0 + y1) / 2
            if 꼴 == "(":                # 높을수록 깊게 굽힌다(곧으면 `|` 로 읽힘). 굽은 꼭대기가 x + w - 깊이/2
                깊이 = min(2.5 * w, max(w, 0.12 * (y1 - y0)))
                길들 = [quad_pts((x + w, y0), (x + w - 깊이, m), (x + w, y1), 16)]
            elif 꼴 == "[":
                길들 = [[(x + w, y0), (x, y0), (x, y1), (x + w, y1)]]
            else:
                h = y1 - y0
                길들 = [quad_pts((x + 2 * w, y0), (x + w, y0), (x + w, y0 + 0.2 * h), 6)
                       + quad_pts((x + w, m - 0.15 * h), (x + w, m), (x, m), 6)[1:],
                       quad_pts((x, m), (x + w, m), (x + w, m + 0.15 * h), 6)
                       + quad_pts((x + w, y1 - 0.2 * h), (x + w, y1), (x + 2 * w, y1), 6)[1:]]
                길들 = [[(px - w, py) for px, py in 길] for 길 in 길들]      # { 는 폭이 두 배라 왼쪽으로 한 폭 더
            색 = next((s["color"] for s in sts if s.get("color") not in (None, "고정")), None)
            for p in 길들:
                쪽["획"].append(dict(kind="polyline", color=색, w=self.W0 * 펜비, pts=[p], 줄=줄들[a].get("id")))

    def _갈래괄호긋기(self, 쪽, 묶인, sts, 펜비):
        """갈래 괄호 화살: 묶인 줄 왼쪽 세로선을 첫 갈래 첫 줄 높이부터 끝 갈래 첫 줄 높이까지 긋고,
        두 끝에서 그 갈래 첫 글 앞까지 가로 화살. 가운데 갈래는 화살 없이 세로선 옆(본보기 그대로). 색은 본문 색"""
        첫줄들 = [z.get("id") for z in 묶인 if not z.get("_갈래이어")]
        자리 = []
        for zid in (첫줄들[0], 첫줄들[-1]):
            pts = [(x, yy) for s in sts if s.get("줄") == zid for pc in s["pts"] for x, yy in pc]
            if not pts:
                return
            ys_ = [yy for _, yy in pts]
            자리.append((min(x for x, _ in pts), (min(ys_) + max(ys_)) / 2))
        xv = min(x for s in sts for pc in s["pts"] for x, _ in pc) - 왼괄호틈 - 갈래화살폭
        (x1, y1), (x2, y2) = 자리
        if y2 - y1 < 4.0:
            return
        h = 갈래화살머리
        길들 = [[(x1 - 왼괄호틈, y1), (xv, y1), (xv, y2), (x2 - 왼괄호틈, y2)]]
        for ex, ey in ((x1 - 왼괄호틈, y1), (x2 - 왼괄호틈, y2)):
            길들.append([(ex - h, ey - 0.7 * h), (ex, ey), (ex - h, ey + 0.7 * h)])
        for p in 길들:
            쪽["획"].append(dict(kind="polyline", color=None, w=self.W0 * 펜비, pts=[p], 줄=묶인[0].get("id")))

    def _상자긋기(self, 쪽, 줄들, 펜비):
        """`상자줄` N: 그 줄부터 N 줄(같은 쪽에 있는 획·그림, 칠·괄호·화살 포함)을 두른 사각형 하나(테두리만).
        쪽에 걸치면 쪽마다 그 쪽에 든 줄만 두른다. 굿노트 사각형 도형(`굿노트쓰기.shape_of` rect 다섯 점)으로 쓰인다"""
        y = self.y
        왼 = y["여백"]["왼쪽"]
        W = y["쪽"]["크기"][0]
        for a, n, 색이름 in 상자들(줄들):
            ids = {z.get("id") for z in 줄들[a:a + n]}
            상 = []                                  # (왼, 위, 오른, 아래)
            for s in 쪽["획"]:
                if s.get("줄") not in ids or not s["pts"]:
                    continue
                xs = [x for pc in s["pts"] for x, _ in pc]
                ys = [yy for pc in s["pts"] for _, yy in pc]
                # 답상자·형광 칠은 `_마무리` 가 뒤에 긋는다: 그 칠이 나갈 만큼 미리 넓혀 잰다
                p = 3.0 + 0.5 * float((y.get("답상자") or {}).get("굵기", 0)) if s.get("ans") else (
                    (표시틈 if s["표시"][1] != "밑선" else 밑선틈) if s.get("표시") else 표시틈 + 네모굵기 / 2 if s.get("네모") else 2.0 if s.get("형광") is not None else 0.0)
                상.append((min(xs) - p, min(ys) - p, max(xs) + p, max(ys) + p))
            for g in 쪽.get("그림", ()):
                if g.get("줄") in ids:
                    상.append((g["x"], g["y"], g["x"] + g["w"], g["y"] + g["h"]))
            if not 상:
                continue
            x0 = max(min(r[0] for r in 상) - 상자틈, max(왼 - 상자틈, 0.0))
            x1 = min(max(r[2] for r in 상) + 상자틈, W - 2.0)
            y0, y1 = min(r[1] for r in 상) - 상자틈, max(r[3] for r in 상) + 상자틈
            if 색이름 == "회색":              # 그대로 옮기기의 회색 네모: 한 줄 네모(`_네모들`)와 같은 옅고 굵은 선, 글씨 뒤
                쪽["획"].insert(0, dict(kind="rect", color=형광색, w=네모굵기, highlighter=True, 줄=줄들[a].get("id"),
                                       pts=[[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]))
                continue
            색 = 양식꼴.원본색값(y, 색이름) or 양식꼴.색값(y["색"].get("본문", "검정"))
            쪽["획"].append(dict(kind="rect", color=색, w=self.W0 * 펜비 * 상자굵기, highlighter=False, 줄=줄들[a].get("id"),
                                pts=[[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]))

    def _그림id(self, 줄id, n=0):
        """그림 항목 id: 같은 seed·줄이면 같은 id(부분 갱신이 옛 항목을 그대로 둘 수 있게). seed 가 없으면 아무 id"""
        r = random.Random(None if self.seed is None else repr(("그림", self.seed, 줄id, n)))
        return str(uuid.UUID(int=r.getrandbits(128), version=4)).upper()

    def _그림자료(self, 줄):
        """그림 줄의 (절대 경로, 노트 폭pt, 노트 높이pt) 또는 None(그림파일·그림크기가 없거나 파일이 없음).
        폭 = 원본 쪽에서 차지한 폭 비율 × 안폭"""
        파일, 크기 = 줄.get("그림파일"), 줄.get("그림크기")
        if not 파일 or not 크기 or len(크기) < 3:
            return None
        try:
            gw, gh, 쪽폭 = (float(v) for v in 크기[:3])
        except (TypeError, ValueError):
            return None
        if min(gw, gh, 쪽폭) <= 0:
            return None
        경로 = 파일 if os.path.isabs(파일) or not self.폴더 else os.path.join(self.폴더, 파일)
        if not os.path.isfile(경로):
            return None
        y = self.y
        안폭 = y["쪽"]["크기"][0] - y["여백"]["왼쪽"] - y["여백"]["오른쪽"]
        w = min(1.0, gw / 쪽폭) * 안폭
        return os.path.abspath(경로), w, w * gh / gw

    def _명세크기(self, 줄, 폭):
        """`그림명세` 로 다시 그릴 그림의 (폭pt, 높이pt): 폭 = `그림크기` 비율 × 안폭(없으면 안폭의 0.6)을 `폭` 안에,
        한 쪽 높이를 넘으면 쪽 안에 들게 줄임. 표는 칸 글 폭대로"""
        from .. import 그림그리기
        y = self.y
        안폭 = y["쪽"]["크기"][0] - y["여백"]["왼쪽"] - y["여백"]["오른쪽"]
        w = 0.6 * 안폭
        크기 = 줄.get("그림크기")
        try:
            if 크기 and len(크기) >= 3 and float(크기[0]) > 0 and float(크기[2]) > 0:
                w = min(1.0, float(크기[0]) / float(크기[2])) * 안폭
        except (TypeError, ValueError):
            pass
        G = y["쪽"]["칸"]
        w = min(w, max(폭, G))
        w, h = 그림그리기.크기(줄["그림명세"], w, self._그림글폭)
        쪽높이 = y["쪽"]["크기"][1] - y["여백"]["위"] - y["여백"]["아래"] - 2 * 그림여백
        확대 = min(1.0, max(쪽높이, G) / h) if h > 0 else 1.0
        return w * 확대, h * 확대

    def _그림글상자(self, text):
        """그림 라벨 글 → (Box, k): 본문 글씨체 0.85배"""
        k = self.y["글자"]["높이"] / self.f.수치["한글높이"]
        return self.hbox(self.줄상자들({"kind": "본문", "text": text}, sz=그림글배)), k

    def _그림글폭(self, text):
        b, k = self._그림글상자(text)
        return b.w * k, (b.asc + b.desc) * k

    def _다시그림블록(self, 줄, 폭, G):
        """`그림명세` → 도형 펜 선 + 글씨체 라벨 블록. 그릴 것이 없으면 None(원본 그림 길로)"""
        from .. import 그림그리기
        try:
            w, h = self._명세크기(줄, 폭)
            선들, 글들 = 그림그리기.획들(줄["그림명세"], w, h, self._그림글폭)
        except (TypeError, ValueError, KeyError, ZeroDivisionError, OverflowError):
            return None
        if not 선들:
            return None
        pad = 그림여백
        out = [dict(s, w=s["w"] * self.W0, pts=[[(x, pad + yy) for x, yy in pc] for pc in s["pts"]]) for s in 선들]
        바닥 = pad + h
        for text, gx, gy, 붙임 in 글들:
            b, k = self._그림글상자(text)
            if not b.strokes:
                continue
            bw, asc, desc = b.w * k, b.asc * k, b.desc * k
            틈 = 그림글틈
            x = gx - bw / 2
            if "오른" in 붙임:
                x = gx + 틈
            elif "왼" in 붙임:
                x = gx - 틈 - bw
            base = gy + (asc - desc) / 2          # 가운데: 글 높이 가운데가 자리에
            if "위" in 붙임:
                base = gy - 틈 - desc
            elif "아래" in 붙임:
                base = gy + 틈 + asc
            for s in b.strokes:
                out.append(dict(s, pts=[[(x + xx * k, pad + base + yy * k) for xx, yy in pc] for pc in s["pts"]]))
            바닥 = max(바닥, pad + base + desc)
        xs = [x for s in out for pc in s["pts"] for x, _ in pc]
        if min(xs) < 0:                             # 왼쪽으로 나간 라벨만큼 오른쪽으로
            dx = -min(xs)
            out = [dict(s, pts=[[(x + dx, yy) for x, yy in pc] for pc in s["pts"]]) for s in out]
        return [(out, max(1, math.ceil((바닥 + pad) / G - 1e-6)), 0.0)]

    def _그림블록(self, 줄, 폭, G, k):
        y = self.y
        if isinstance(줄.get("그림명세"), dict):     # 그림 다시 그리기(못 그리면 아래 원본 그림 길)
            블록 = self._다시그림블록(줄, 폭, G)
            if 블록:
                return 블록
        자료 = self._그림자료(줄)
        if 자료:
            # 잘라 낸 그림: 칸(또는 안폭)보다 넓으면 줄이고, 한 쪽 높이를 넘으면 쪽 안에 들게 줄인다
            파일, w, h = 자료
            쪽높이 = y["쪽"]["크기"][1] - y["여백"]["위"] - y["여백"]["아래"] - 2 * 그림여백
            확대 = min(1.0, max(폭, G) / w, max(쪽높이, G) / h)
            w, h = w * 확대, h * 확대
            return [({"그림": 파일, "w": w, "h": h}, max(1, math.ceil((h + 2 * 그림여백) / G - 1e-6)), 0.0)]
        원본 = 줄.get("획") or []
        sts = []
        for s in 원본:
            if "조각" in s:                     # goodnotes._항목 꼴
                for pc in s["조각"]:
                    if pc:
                        sts.append(dict(kind="const", color=tuple(s["색"]), w=pc[0][2], pts=[[(x, yy) for x, yy, _ in pc]],
                                        highlighter=bool(s.get("형광"))))
            else:
                sts.append(dict(s, color=tuple(s["color"]) if s.get("color") else None))
        if sts:
            xs = [x for s in sts for pc in s["pts"] for x, _ in pc]
            ys = [yy for s in sts for pc in s["pts"] for _, yy in pc]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            확대 = min(1.0, 폭 / w) if w > 0 else 1.0
            pad = 그림여백
            out = [dict(s, color=s["color"] or 양식꼴.색값(y["색"]["본문"]), w=s["w"] / (y["펜"]["굵기"] / self.W0),
                        pts=[[((x - min(xs)) * 확대, pad + (yy - min(ys)) * 확대) for x, yy in pc] for pc in s["pts"]])
                   for s in sts]
            return [(out, max(1, math.ceil((h * 확대 + 2 * pad) / G)), 0.0)]
        # 획이 없는 그림(스캔·사진에서 온 것): 설명 글은 해설 hwpx 몫이고 노트엔 그려 넣을 빈 칸만 둔다.
        # 칸이 어디인지는 옅은 모서리 넷으로만 보인다(글씨를 쓰면 판독 설명이 노트에 박혀 지우기 번거롭다)
        칸수 = max(1, int(y.get("그림칸", 4)))
        x1, y0, y1 = 폭 - 1.0, 0.25 * G, 칸수 * G - 0.25 * G
        m = min(G, 0.25 * (y1 - y0), 0.25 * x1)
        회색 = 양식꼴.색값("회색")
        모서리 = [[(0, y0 + m), (0, y0), (m, y0)], [(x1 - m, y0), (x1, y0), (x1, y0 + m)],
                 [(0, y1 - m), (0, y1), (m, y1)], [(x1 - m, y1), (x1, y1), (x1, y1 - m)]]
        sts = [dict(kind="polyline", color=회색, w=0.6 * self.W0, pts=[p]) for p in 모서리]
        return [(sts, 칸수, 0.0)]

    def _마무리(self, 쪽):
        """답 형광펜 상자, 색 기본값, 한 획 = 한 조각, 항목 id"""
        y = self.y
        out = 쪽["획"]
        본문 = 양식꼴.색값(y["색"].get("본문", "검정"))
        for s in out:
            if s.get("color") is None:
                s["color"] = 본문
            elif s.get("color") == "고정":
                s["color"] = (0.8, 0.8, 0.8, 1.0)
        상자 = y.get("답상자")
        ans = [s for s in out if s.get("ans")]
        # 형광 항(판독 `형광`, 답이 아닌 두른 항): 항마다 옅은 회색 사각형, 글씨 뒤
        형 = [s for s in out if s.get("형광") is not None and s.get("줄") is not None and not s.get("highlighter")]
        for g in self._상자묶기(형, lambda s: (s["줄"], s["형광"])):
            # 형광펜 한 번 그은 꼴: 항 높이만큼 굵은 가로 획(획 하나라 굿노트에서도 칠로 보임)
            cy, 굵기 = (g[1] + g[3]) / 2, g[3] - g[1] + 4.0
            # 둥근 끝이 굵기 반만큼 나가므로 끝점을 안으로 당긴다(항이 굵기보다 좁으면 가운데 한 점): 옆 항·`+` 를 안 덮음
            왼, 오 = g[0] - 2.0 + 굵기 / 2, g[2] + 2.0 - 굵기 / 2
            if 왼 > 오:
                왼 = 오 = (g[0] + g[2]) / 2
            out.insert(0, dict(kind="polyline", pts=[[(왼, cy), (오, cy)]],
                               color=형광색, w=굵기, highlighter=True, 줄=g[4]))
        for g in self._네모들(out):
            out.insert(0, dict(kind="rect", pts=[[(g[0], g[1]), (g[2], g[1]), (g[2], g[3]), (g[0], g[3]), (g[0], g[1])]],
                               color=형광색, w=네모굵기, highlighter=True, 줄=g[4]))
        self._표시긋기(out)
        if ans and 상자:
            groups = self._상자묶기(ans, lambda s: None)
            색 = 양식꼴.색값(상자["색"])[:3] + (float(상자["알파"]),)
            for g in groups:
                p = 3.0
                if 상자["모양"] == "동그라미":
                    cx, cy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
                    hl = dict(kind="ellipse", pts=[ellipse_pts(cx, cy, (g[2] - g[0]) / 2 * 1.2 + p, (g[3] - g[1]) / 2 * 1.25 + p)])
                else:
                    hl = dict(kind="rect", pts=[[(g[0] - p, g[1] - p), (g[2] + p, g[1] - p), (g[2] + p, g[3] + p),
                                                 (g[0] - p, g[3] + p), (g[0] - p, g[1] - p)]])
                out.insert(0, dict(hl, color=색, w=float(상자["굵기"]), highlighter=True, 줄=g[4]))
        펼침 = []
        for s in out:
            s.pop("ans", None)
            s.pop("src", None)
            s.pop("형광", None)
            s.pop("표시", None)
            s.pop("네모", None)
            s.pop("_모", None)
            s["color"] = tuple(s["color"])
            s["highlighter"] = bool(s.get("highlighter"))
            for pc in s["pts"]:
                if pc:
                    펼침.append(dict(s, pts=[[(round(x, 3), round(yy, 3)) for x, yy in pc]],
                                     id=str(uuid.UUID(int=self.idrng.getrandbits(128), version=4)).upper()))
        쪽["획"] = 펼침

    def _네모들(self, out):
        """원본 네모 [(왼, 위, 오른, 아래, 줄 id)]. 묶음이 같은 것은 줄이 달라도 한 네모(원본에서 여러 줄을 세로로 두른 것)"""
        묶음 = {}
        for s in out:
            if s.get("네모") and s.get("줄") is not None and not s.get("highlighter"):
                묶음.setdefault(s["네모"], []).append(s)
        네모들 = []
        for 열쇠, sts in 묶음.items():
            조각 = self._상자묶기(sts, lambda s: None)
            if isinstance(열쇠, str):
                조각 = [[min(g[0] for g in 조각), min(g[1] for g in 조각), max(g[2] for g in 조각), max(g[3] for g in 조각), 조각[0][4]]]
            네모들 += [(g[0] - 표시틈, g[1] - 표시틈, g[2] + 표시틈, g[3] + 표시틈, g[4]) for g in 조각]
        return 네모들

    def _표시긋기(self, out):
        """대본 `표시`: 상자 = 항을 두른 형광펜 사각형(틈 3pt), 동그라미 = 항 상자를 품는 형광펜 타원
        (반지름 = 상자 반 + 3pt), 밑선 = 항 아래 2pt 가는 선.
        (답상자가 없는 양식은 0.5·5.2). 형광 칠은 글씨 뒤(앞에 끼움), 밑선은 글씨와 같은 층"""
        y = self.y
        대상 = [s for s in out if s.get("표시") and s.get("줄") is not None and not s.get("highlighter")]
        if not 대상:
            return
        상자 = y.get("답상자") or {}
        알파, 굵기 = float(상자.get("알파", 0.5)), float(상자.get("굵기", 5.2))
        색표 = y.get("표시색") or {}
        묶음 = {}
        for s in 대상:
            묶음.setdefault((s["줄"], s["표시"][0]), []).append(s)
        상자들_ = [(g, sts[0]["표시"][1:]) for sts in 묶음.values() for g in self._상자묶기(sts, lambda s: None)]
        글자색표 = y.get("표시글자색") or {}
        for sts in 묶음.values():         # 글자 꼴: 모양 없이 그 항 글자만 뜻 색(본보기: 상자 안 글은 검정 그대로)
            꼴, 뜻 = sts[0]["표시"][1:]
            if 꼴 == "글자":
                c = 양식꼴.색값(글자색표.get(뜻) or 양식꼴.기본표시글자색.get(뜻, "검정"))
                for s in sts:
                    s["color"] = c
        for g, (꼴, 뜻) in 상자들_:
            if 꼴 not in 모양꼴들:            # 글자·갈래·이음은 모양 없음
                continue
            색 = 양식꼴.색값(색표.get(뜻) or 양식꼴.기본표시색.get(뜻) or 양식꼴.기본표시색["작은값" if 뜻 == "답" else "핵심"])
            p = 표시틈
            if 꼴 == "밑선":
                yy = g[3] + 밑선틈
                진하게 = tuple(v * 밑선진하기 for v in 색[:3]) + (1.0,)     # 연한 형광 색 그대로는 가는 선이 안 보임
                out.append(dict(kind="polyline", pts=[[(g[0], yy), (g[2], yy)]], color=진하게,
                                w=밑선굵기, highlighter=False, 줄=g[4]))
                continue
            if 꼴 == "동그라미":
                cx, cy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
                hl = dict(kind="ellipse", pts=[ellipse_pts(cx, cy, (g[2] - g[0]) / 2 + p, (g[3] - g[1]) / 2 + p)])
            else:
                hl = dict(kind="rect", pts=[[(g[0] - p, g[1] - p), (g[2] + p, g[1] - p), (g[2] + p, g[3] + p),
                                             (g[0] - p, g[3] + p), (g[0] - p, g[1] - p)]])
            out.insert(0, dict(hl, color=색[:3] + (알파,), w=굵기, highlighter=True, 줄=g[4]))

    @staticmethod
    def _상자묶기(획들, 열쇠):
        """획들 → [[왼, 위, 오른, 아래, 줄 id]…]. 열쇠가 같은 획끼리 가까운 상자를 다 합친다(분자·분모·분수선이 한 상자,
        줄을 끊어 두 줄 조각에 걸치면 조각마다 따로)"""
        groups = []
        for s in 획들:
            xs_ = [x for pc in s["pts"] for x, _ in pc]
            ys_ = [yy for pc in s["pts"] for _, yy in pc]
            if xs_:
                groups.append([min(xs_), min(ys_), max(xs_), max(ys_), s.get("줄"), 열쇠(s)])
        merged = True
        while merged:
            merged = False
            for i in range(len(groups)):
                for j in range(i + 1, len(groups)):
                    g, h = groups[i], groups[j]
                    if g[5] == h[5] and h[0] <= g[2] + 8 and g[0] <= h[2] + 8 and h[1] <= g[3] + 8 and g[1] <= h[3] + 8:
                        groups[i] = [min(g[0], h[0]), min(g[1], h[1]), max(g[2], h[2]), max(g[3], h[3]), g[4], g[5]]
                        del groups[j]
                        merged = True
                        break
                if merged:
                    break
        return [g[:5] for g in groups]


def 조판(풀이줄, 글씨체=None, 양식=None, seed=None, 폴더=None, 흔들림=None) -> dict:
    """풀이줄(dict 또는 줄 목록) + 글씨체 꾸러미 폴더 + 노트 양식 → 배치.
    폴더 = 상대 `그림파일` 을 찾을 작업 폴더(없으면 풀이줄 dict 의 `폴더`) · 흔들림 = 「글씨 흔들림」(None = 보통)"""
    return 조판기(글씨체, 양식, seed, 폴더, 흔들림).배치(풀이줄)


# ── 그리기 ───────────────────────────────────────────────────
def 바탕그림(양식, 배율=2.0):
    """양식 바탕(모눈·줄·빈·PDF)만 그린 RGB 그림"""
    from PIL import Image, ImageDraw
    y = 양식꼴.읽기(양식)
    W, H = y["쪽"]["크기"]
    G = y["쪽"]["칸"]
    w, h = int(W * 배율), int(H * 배율)
    if y["쪽"]["바탕"] == "PDF":
        import pymupdf as fitz
        doc = fitz.open(y["쪽"]["바탕pdf"])
        pg = doc[0]
        pix = pg.get_pixmap(matrix=fitz.Matrix(w / pg.rect.width, h / pg.rect.height))
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples).resize((w, h))
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    선 = (205, 215, 235)
    if y["쪽"]["바탕"] == "모눈":
        for i in range(int(W / G) + 1):
            d.line([(i * G * 배율, 0), (i * G * 배율, h)], fill=선)
    if y["쪽"]["바탕"] in ("모눈", "줄"):
        for i in range(int(H / G) + 1):
            d.line([(0, i * G * 배율), (w, i * G * 배율)], fill=선)
    return img


def 획그리기(img, strokes, 배율=2.0):
    """획 목록을 그림 위에(형광펜은 글씨 아래 반투명). 돌려줌: 새 그림.
    앤티앨리어싱·굵기와 같은 지름의 끝 원으로 그린다."""
    from PIL import Image
    from .획그림 import 칠하기

    def 조각들(s):
        return [[(x, yy, s["w"]) for x, yy in pc] for pc in s["pts"] if pc]

    def 색(s):
        return tuple(int(255 * v) for v in s["color"][:3]) + (255,)

    img = img.convert("RGBA")
    for a in sorted({s["color"][3] for s in strokes if s.get("highlighter")}):
        hl = Image.new("RGBA", img.size, (0, 0, 0, 0))
        칠하기(hl, [(색(s), 조각들(s)) for s in strokes if s.get("highlighter") and s["color"][3] == a], 배율)
        if hl.getbbox():
            hl.putalpha(hl.split()[3].point(lambda v, a=a: int(v * a)))
            img = Image.alpha_composite(img, hl)
    칠하기(img, [(색(s), 조각들(s)) for s in strokes if not s.get("highlighter")], 배율)
    return img.convert("RGB")


def 그림붙이기(img, 그림들, 배율=2.0):
    """못 연 파일은 건너뜀. 돌려줌: 새 그림"""
    from PIL import Image
    if not 그림들:
        return img
    img = img.convert("RGBA")
    for g in 그림들:
        try:
            with Image.open(g["파일"]) as f:
                pic = f.convert("RGBA").resize((max(1, int(g["w"] * 배율)), max(1, int(g["h"] * 배율))), Image.LANCZOS)
        except (OSError, ValueError):
            continue
        img.alpha_composite(pic, (int(g["x"] * 배율), int(g["y"] * 배율)))
    return img.convert("RGB")


def 그리기(배치, 쪽=1, 배율=2.0, 바탕=True):
    """배치의 쪽 하나(1부터)를 RGB 그림으로"""
    from PIL import Image
    W, H = 배치["쪽크기"]
    if 바탕:
        img = 바탕그림(배치["양식"], 배율)
    else:
        img = Image.new("RGB", (int(W * 배율), int(H * 배율)), "white")
    p = 배치["쪽들"][쪽 - 1]
    return 획그리기(그림붙이기(img, p.get("그림"), 배율), p["획"], 배율)


견본줄 = [
    {"id": "견1", "text": "$\\therefore$ 조건 (나)에서 $x = 3$ 이므로", "역할": "결론"},
    {"id": "견2", "text": "i) $X = 2$ 일 때 확률은", "역할": "갈래머리", "들여쓰기": 1},
    {"id": "견3", "text": "$P = \\frac{2}{9} + \\frac{1}{27} = \\frac{7}{27}$", "답상자": True, "들여쓰기": 2},
]


def 견본(글씨체=None, 양식=None, seed=1, 배율=2.0, 흔들림=None, 줄=None):
    """본보기 세 줄(`줄` 을 주면 그 줄들)을 양식 바탕 위에 찍어 글이 있는 곳만 자른 그림(양식·글씨체 카드용)"""
    y = copy.deepcopy(양식꼴.읽기(양식))
    y["쪽넘김"] = "가득"
    y["문항"] = {"쪽마다": False, "번호자리": None}
    배치 = 조판(줄 or 견본줄, 글씨체, y, seed, 흔들림=흔들림)
    img = 그리기(배치, 1, 배율)
    xs = [x for s in 배치["쪽들"][0]["획"] for pc in s["pts"] for x, _ in pc]
    ys = [yy for s in 배치["쪽들"][0]["획"] for pc in s["pts"] for _, yy in pc]
    m = y["쪽"]["칸"] * 0.5
    box = (max(0, min(xs) - m), max(0, min(ys) - m), min(배치["쪽크기"][0], max(xs) + m), min(배치["쪽크기"][1], max(ys) + m))
    return img.crop(tuple(int(v * 배율) for v in box))
