# -*- coding: utf-8 -*-
"""글자·수식 폭 재기 **한 벌**."""
import re

# 전각(한 칸을 통째로 먹는 글자) — 한글·한자·전각기호·원숫자
_전각 = re.compile(r"[ᄀ-ᇿ⺀-鿿가-힯"
                   r"︰-﹏＀-￯　-〿"
                   r"㈀-㋿①-⓿]")


def 글자폭(ch, pt=10.5):
    """글자 하나의 폭(pt). 전각은 한 칸, 로마자·숫자는 반 칸, 빈칸은 1/4 칸."""
    if ch in " \t":
        return pt * 0.26
    if ch == "　":                       # 전각 빈칸
        return pt
    return pt if _전각.match(ch) else pt * 0.5


def 글폭(s, pt=10.5):
    return sum(글자폭(c, pt) for c in s)


# ────────────────────────────────────── 아직 안 찍은 수식 어림
#
# 한글 수식 스크립트를 **중괄호 깊이를 세며** 훑는다. 깊이를 안 세면
# `sum _{n=1}^{inf}` 의 `=` 를 등호로 보고 폭을 두 배로 불린다
# (세미파이널의 과대 추정이 이것이었다).
_큰기호 = {"sum", "prod", "int", "dint", "tint", "oint", "lim", "limsup",
          "liminf"}
_쌓임 = {"over", "atop"}
_뿌리 = {"sqrt", "root"}
_괄호 = {"left", "right"}
_행렬 = {"matrix", "pmatrix", "bmatrix", "dmatrix", "vmatrix", "cases",
        "pile", "lpile", "rpile", "cpile", "eqalign"}
_서식 = {"it", "rm", "bold", "vec", "hat", "bar", "dot", "ddot", "tilde",
        "widehat", "overline", "underline", "mathrm", "acute", "grave",
        "check", "breve", "arch", "under", "displaystyle"}
# 한글 수식에서 **보통 빈칸은 안 찍힌다**(토큰을 가르는 구실만 한다).
# 찍히는 것은 백틱(작은 칸)과 물결(넓은 칸)뿐이다.
수식글자 = 1.18   # 수식 편집기 글자는 본문보다 넓다
_빈칸 = {"`": 0.25, "~": 0.5, " ": 0.0, "\t": 0.0}

# **낱말 하나가 글자 하나로 찍히는 것.** 이것을 안 가리면 `partial`(∂ 하나)을
# 일곱 글자로 세어 폭이 다섯 배가 된다. 옛 어림 둘이 다 이래서 빗나갔다.
_기호 = {
    # 그리스
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta",
    "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu", "xi",
    "omicron", "pi", "varpi", "rho", "varrho", "sigma", "varsigma", "tau",
    "upsilon", "phi", "varphi", "chi", "psi", "omega",
    "GAMMA", "DELTA", "THETA", "LAMBDA", "XI", "PI", "SIGMA", "UPSILON",
    "PHI", "PSI", "OMEGA",
    # 연산·관계·화살표
    "inf", "infty", "partial", "nabla", "times", "div", "cdot", "pm", "mp",
    "leq", "geq", "neq", "approx", "equiv", "sim", "simeq", "propto", "cong",
    "subset", "supset", "subseteq", "supseteq", "in", "notin", "ni",
    "cup", "cap", "emptyset", "forall", "exists", "angle", "perp",
    "parallel", "to", "rightarrow", "leftarrow", "Rightarrow", "Leftarrow",
    "leftrightarrow", "mapsto", "prime", "degree", "circ", "ast", "star",
    "bullet", "oplus", "otimes", "odot", "wedge", "vee", "neg", "aleph",
    "hbar", "ell", "Re", "Im", "wp", "surd", "top", "bot", "square",
    "ldots", "cdots", "vdots", "ddots", "dots",
    "therefore", "because", "because", "qed", "infin",
}


def _낱알(s):
    """깊이 0 에서 낱알로 가른다 — `{묶음}` · 낱말 · 글자 하나."""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c == "{":
            깊이, j = 1, i + 1
            while j < n and 깊이:
                if s[j] == "{":
                    깊이 += 1
                elif s[j] == "}":
                    깊이 -= 1
                j += 1
            out.append(("묶음", s[i + 1:j - 1]))
            i = j
        elif c.isalpha():
            j = i
            while j < n and s[j].isalpha():
                j += 1
            out.append(("낱말", s[i:j]))
            i = j
        elif c.isspace():
            i += 1                      # 빈칸은 토큰을 가르는 구실만 한다(안 찍힌다).
        else:                           #   없애 두지 않으면 `over` 가 앞 낱알 대신
            out.append(("글자", c))     #   빈칸을 집어 분수 폭이 두 배가 된다.
            i += 1
    return out


def _깊이0(s, ch):
    """깊이 0 에 있는 ch 의 자리 목록. `matrix{a#b}` 안의 `#` 은 건드리면 안 된다."""
    out, 깊이 = [], 0
    for i, c in enumerate(s):
        if c == "{":
            깊이 += 1
        elif c == "}":
            깊이 -= 1
        elif c == ch and 깊이 <= 0:
            out.append(i)
    return out


_붙은쌓임 = re.compile(r"(?<=[^\s{])(over|atop)(?=[^\s}])")


def script폭(script, pt=10.5, 배율=1.0):
    """한글 수식 스크립트의 폭 어림(pt).

    · 깊이 0 의 `#` 은 **줄 나눔**이다. 여러 줄이면 **가장 긴 줄**이 폭이다
      (더하면 세 줄짜리 연쇄식이 네 배로 부푼다).
    · 분수(`over`)는 세로로 쌓이므로 **긴 쪽만** 센다. `2overpi` 처럼 붙어 있는
      것도 가른다.
    · 위·아래 첨자는 작게 찍히므로 0.6 배. 큰 기호 뒤 첨자는 위아래로 붙으므로
      더하지 않고 **견준다**.
    · `partial`·`pi` 처럼 **낱말 하나가 기호 하나**인 것은 한 글자로 센다.

    첫 배치를 고를 때만 쓴다.
    """
    if not script:
        return 0.0
    script = _붙은쌓임.sub(r" \1 ", script)
    끊 = _깊이0(script, "#")
    if 끊:
        조각, 앞 = [], 0
        for i in 끊:
            조각.append(script[앞:i])
            앞 = i + 1
        조각.append(script[앞:])
        return max(script폭(c, pt, 배율) for c in 조각)
    알 = _낱알(script)
    폭들 = []                       # 낱알마다의 폭 — over 를 만나면 앞것과 견준다
    i = 0
    while i < len(알):
        종류, 값 = 알[i]
        if 종류 == "낱말":
            if 값 in _쌓임:
                앞 = 폭들.pop() if 폭들 else 0.0
                뒤 = 0.0
                if i + 1 < len(알):
                    뒤 = script폭(알[i + 1][1], pt, 배율)
                    i += 1
                폭들.append(max(앞, 뒤) + pt * 0.3 * 배율)
                i += 1
                continue
            if 값 in _뿌리:
                # `root {n} of {x}` = ⁿ√x — 지수 n 은 작게 붙는다
                지수 = 0.0
                j = i + 1
                if (값 == "root" and j + 2 < len(알)
                        and 알[j + 1][0] == "낱말" and 알[j + 1][1] == "of"):
                    지수 = script폭(알[j][1], pt, 배율 * 0.5)
                    j += 2
                뒤 = script폭(알[j][1], pt, 배율) if j < len(알) else 0.0
                폭들.append(뒤 + 지수 + pt * 0.8 * 배율)
                i = j + 1
                continue
            if 값 in _행렬:
                안 = 알[i + 1][1] if i + 1 < len(알) else ""
                행 = [r for r in 안.split("#")]
                폭들.append(max(
                    sum(script폭(c.strip(), pt, 배율) + pt * 0.2
                        for c in r.split("&"))
                    for r in 행) + pt * 0.3 if 행 else 0.0)
                i += 2
                continue
            if 값 in _큰기호:
                # 뒤따르는 _{}·^{} 는 위아래로 붙는다 — 더하지 않고 견준다
                몸 = pt * 1.5 * 배율
                i += 1
                while (i + 1 < len(알) and 알[i][0] == "글자"
                       and 알[i][1] in ("_", "^")):
                    몸 = max(몸, script폭(알[i + 1][1], pt, 배율 * 0.6))
                    i += 2
                폭들.append(몸)
                continue
            if 값 in _서식:
                pass                       # 폭을 안 바꾼다
            elif 값 in _괄호:
                폭들.append(pt * 0.35 * 배율)
            elif 값 in _기호:
                폭들.append(pt * 0.6 * 배율)
            else:                          # 함수 이름·변수 — 글자수대로
                폭들.append(글폭(값, pt) * 배율 * 수식글자)
            i += 1
            continue
        if 종류 == "글자":
            if 값 in ("_", "^"):
                # 위·아래 첨자는 작게 찍히고, 위아래로 겹치면 한 번만 센다
                뒤 = 0.0
                if i + 1 < len(알):
                    뒤 = script폭(알[i + 1][1] if 알[i + 1][0] == "묶음"
                                else 알[i + 1][1], pt, 배율 * 0.6)
                    i += 2
                else:
                    i += 1
                if (i + 1 < len(알) and 알[i][0] == "글자"
                        and 알[i][1] in ("_", "^")):
                    뒤2 = script폭(알[i + 1][1], pt, 배율 * 0.6)
                    뒤 = max(뒤, 뒤2)
                    i += 2
                폭들.append(뒤)
                continue
            if 값 in _빈칸:
                폭들.append(pt * _빈칸[값] * 배율)
            elif 값 in "{}&#":
                pass
            elif 값 in "=+-<>":
                폭들.append(글폭(값, pt) * 배율 * 수식글자 + pt * 0.25 * 배율)
            else:
                폭들.append(글폭(값, pt) * 배율 * 수식글자)
            i += 1
            continue
        폭들.append(script폭(값, pt, 배율))       # 묶음
        i += 1
    return sum(폭들)


_수식토큰 = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)


def 거리(text, pt=10.5, latex=True):
    """`글 + $수식$` 한 줄의 폭 어림(pt). 재료 JSON 을 그대로 잰다.

    `$…$` 안은 **LaTeX** 다. 한글 수식
    스크립트로 바꾼 뒤에 재야 한다 — LaTeX 그대로 재면 `\\frac` 을 네 글자로 세어
    분수 하나가 25pt 로 부풀고, 들어갈 선지가 '한 줄에 하나' 로 떨어진다.
    """
    바꾸기 = None
    if latex:
        try:
            from latex2hwp import convert as 바꾸기
        except Exception:
            바꾸기 = None
    폭, 자리 = 0.0, 0
    for m in _수식토큰.finditer(text):
        폭 += 글폭(text[자리:m.start()], pt)
        s = m.group(1) or m.group(2)
        폭 += script폭(바꾸기(s) if 바꾸기 else s, pt)
        자리 = m.end()
    return 폭 + 글폭(text[자리:], pt)
