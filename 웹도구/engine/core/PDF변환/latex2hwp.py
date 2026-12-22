"""LaTeX 수식 -> 한글(HWP) 수식 스크립트 변환기."""
from __future__ import annotations

import re

# 백슬래시 명령 중 '한글 이름과 다른' 것만 매핑한다.
# (alpha, beta, sin, cos, sum, int, lim, times, cdot ... 등은 그대로 통과)
SYMBOL_MAP: dict[str, str] = {
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥",
    "ne": "!=", "neq": "!=",
    "to": "->", "rightarrow": "->", "longrightarrow": "->",
    "leftarrow": "<-", "longleftarrow": "<-",
    "leftrightarrow": "<->",
    # 쌍선 화살표는 한글 수식에 토큰이 없다 — 유니코드 문자를 그대로 넣는다.
    # ("=>"는 그 두 글자로 찍히고, "<="는 ≤로 보여 \Leftarrow와 \le가 뒤섞였다)
    "Rightarrow": "⇒", "Leftarrow": "⇐", "Leftrightarrow": "⇔",
    "iff": "⇔", "implies": "⇒", "impliedby": "⇐", "gets": "<-", "longleftrightarrow": "<->",
    "Longrightarrow": "⇒", "Longleftarrow": "⇐", "Longleftrightarrow": "⇔",
    # 이름을 그대로 넘기면 한글이 **앞부분만** 아는 낱말로 끊어 읽는다:
    # `hookrightarrow` → `hookright`(↪) + 글자 `arrow` = 「↪arrow」.
    # 그래서 화살표는 이름을 안 넘기고 유니코드 글자로 넣는다(⇒ 와 같은 방식).
    "hookrightarrow": "↪", "hookleftarrow": "↩", "longmapsto": "↦",
    "uparrow": "↑", "downarrow": "↓", "updownarrow": "↕", "Uparrow": "⇑", "Downarrow": "⇓",
    "nearrow": "↗", "searrow": "↘", "nwarrow": "↖", "swarrow": "↙",
    "rightharpoonup": "⇀", "leftharpoonup": "↼", "rightleftharpoons": "⇌",
    "infty": "inf", "pm": "+-", "mp": "-+",
    # `perp` 는 한글 수식이 모르는 낱말이라 글자 그대로 찍힌다
    "perp": "⊥",
    # 다중적분 — 한글 수식은 이중=dint, 삼중=tint
    "iint": "dint", "iiint": "tint", "oint": "oint",
    # 큰 교집합·합집합(첨자 달리는 연산자) — 한글 수식 이름은 INTER·UNION
    "bigcap": "INTER", "bigcup": "UNION",
    # 바닥·천장 괄호 — 쌍선 화살표처럼 유니코드 문자를 그대로 넣는다
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉",
    "mapsto": "↦",
    "nabla": "nabla", "partial": "partial",
    "ldots": "cdots", "dots": "cdots", "dotsc": "cdots",
    "lbrace": "lbrace", "rbrace": "rbrace",
    "{": "lbrace", "}": "rbrace",
    "langle": "langle", "rangle": "rangle",
    # 집합 조건 구분자 — 한글 수식에는 mid/vert 명령이 없어 세로줄 리터럴로
    "mid": "|", "vert": "|", "|": "||",
    # 절댓값·노름의 다른 이름 (\lvert x \rvert / \lVert v \rVert)
    "lvert": "|", "rvert": "|", "lVert": "||", "rVert": "||",
    # 큰 그리스 문자 — 한글 수식은 대문자 이름만 알아본다(Gamma ✗, GAMMA ○)
    "Gamma": "GAMMA", "Delta": "DELTA", "Theta": "THETA", "Lambda": "LAMBDA",
    "Xi": "XI", "Pi": "PI", "Sigma": "SIGMA", "Upsilon": "UPSILON",
    "Phi": "PHI", "Psi": "PSI", "Omega": "OMEGA",
    # \left/\right 짝의 가변 구분자 — 한글엔 없으니 명령만 지우고 뒤 기호는 통과
    "middle": "", "big": "", "Big": "", "bigg": "", "Bigg": "",
    # 크기·첨자 위치 지시자 — 한글 수식엔 없다. 지우지 않으면 'limits' 라는
    # 글자가 수식에 그대로 찍힌다(lim_ 만 써도 한글은 아래에 붙여 준다).
    "limits": "", "nolimits": "", "displaystyle": "", "textstyle": "",
    "circ": "circ", "deg": "circ",
    # 공집합 — 한글 수식에 emptyset/varnothing 명령이 없어 유니코드 문자로 직접 치환
    "emptyset": "∅", "varnothing": "∅",
    "%": "%", "&": "&", "#": "#", "$": "$", "_": "_",
    # 공백류 — 한글 수식에서 **맨 공백은 토큰 구분자라 폭이 0**이다.
    # `$[\ ]$` 가 `[]` 로 붙어 나온 원인. 보이는 공백은 물결 `~`.
    ",": "~", ";": "~", ":": "~", "!": "", " ": "~",
    "quad": "~~", "qquad": "~~~~",
}

# 앞뒤를 물결로 한 칸씩 띄워 찍을 화살표
_화살표 = {"to", "rightarrow", "longrightarrow", "Rightarrow", "Longrightarrow", "implies"}
# `=` 처럼 공백 없이 붙여 쓸 기호. cdot 은 한글 `cdot` 이 큰 가운뎃점으로 찍혀 U+00B7 로 대신한다
_붙임기호 = {"le", "leq", "ge", "geq", "cdot"}
SYMBOL_MAP["cdot"] = "·"

# 다음 그룹 1개를 인자로 먹는 악센트류  (LaTeX 이름 -> 한글 이름)
ACCENTS: dict[str, str] = {
    "vec": "vec", "overrightarrow": "vec",
    "hat": "hat", "widehat": "hat",
    "bar": "bar", "overline": "bar",
    "tilde": "tilde", "widetilde": "tilde",
    "dot": "dot", "ddot": "ddot",
}

# 따옴표 리터럴로 처리할 텍스트 명령 — 한글·공백이 섞인 '글'을 담는 것들.
# ⚠ 따옴표 리터럴은 한글에서 **이탤릭**으로 나온다(아래 ROMAN/BOLD 참고).
TEXT_CMDS = {"text", "mathit", "mbox"}

# 곧은 글자(로만체)로 내야 하는 것 — `"S"` 로 내면 기울어진다.
ROMAN_CMDS = {"mathrm", "textrm", "operatorname"}

# 굵은 글자 — 굵은벡터(\mathbf{i}). 한글 토큰은 `bold` 다.
# `{bf i}` 는 한글이 모르는 토큰이라 `bfi` 라는 글자로 찍힌다.
BOLD_CMDS = {"mathbf", "boldsymbol", "bm"}

# `{rm …}`·`{bold …}` 안에 넣어도 되는 내용(글자·숫자·쉼표 정도).
# 한글이나 특수기호가 섞이면 따옴표 리터럴로 물러난다.
_PLAIN = re.compile(r"[A-Za-z0-9,.+\-\s]+")

_예약어 = {"div", "inf", "sup", "in", "to", "not", "over", "atop", "times", "from", "under",
         "of", "it", "rm", "bold", "left", "right", "sqrt", "root", "int", "sum", "prod",
         "cap", "cup", "matrix", "cases", "pile"}
# 맨 명령으로 와도 깨지는 것(`\sup A` 는 A 까지 사라지고 `\inf A` 는 ∞A).
_예약명령 = {"sup", "inf"}


def _예약어_띄우기(a: str) -> str:
    return re.sub(r"[A-Za-z]+", lambda m: " ".join(m.group(0)) if m.group(0) in _예약어
                  else m.group(0), a)

# 칠판체(blackboard bold) — 한글 수식엔 명령이 없어 유니코드 글자로 직접 치환
MATHBB: dict[str, str] = {
    "R": "ℝ", "C": "ℂ", "Z": "ℤ", "Q": "ℚ", "N": "ℕ",
    "H": "ℍ", "P": "ℙ", "F": "𝔽", "E": "𝔼", "D": "𝔻",
}

# 필기체(calligraphic) — 라플라스 변환 ℒ 등, 유니코드 글자로 직접 치환
MATHCAL: dict[str, str] = {
    "L": "ℒ", "F": "ℱ", "B": "ℬ", "E": "ℰ", "H": "ℋ",
    "I": "ℐ", "M": "ℳ", "R": "ℛ", "P": "𝒫", "O": "𝒪",
}

# 한글 수식이 한 토큰으로 모르는 함수명 — `{rm …}` 로 로만체로 렌더
FUNC_ROMAN = {"arctan", "arcsin", "arccos", "arccot", "arcsec", "arccsc",
              "sech", "csch", "arsinh", "arcosh", "artanh", "sgn"}

# 한글 수식이 로만체 함수로 아는 이름들(닫는 중괄호 뒤에서 물결이 필요하다)
FUNC_NAMES = {"sin", "cos", "tan", "sec", "csc", "cot",
              "sinh", "cosh", "tanh", "coth", "log", "ln", "exp", "lim"}

_LETTERS = re.compile(r"[A-Za-z]")


def _read_command(s: str, i: int) -> tuple[str, int]:
    """s[i]=='\\' 가정. 명령 이름과 다음 인덱스를 반환."""
    j = i + 1
    if j < len(s) and _LETTERS.match(s[j]):
        k = j
        while k < len(s) and _LETTERS.match(s[k]):
            k += 1
        return s[j:k], k
    # 비문자 단일 토큰 (\\, \{, \,, \! 등)
    if j < len(s):
        return s[j], j + 1
    return "", j


def _read_balanced(s: str, i: int) -> tuple[str, int]:
    """s[i]=='{' 가정. 매칭되는 '}'까지의 내부 문자열과 닫는 괄호 다음 인덱스."""
    assert s[i] == "{"
    depth = 0
    j = i
    while j < len(s):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)  # 짝이 안 맞으면 끝까지


def _skip_spaces(s: str, i: int) -> int:
    while i < len(s) and s[i] == " ":
        i += 1
    return i


def _read_arg(s: str, i: int) -> tuple[str, int]:
    """다음 '인자' 하나의 raw LaTeX와 다음 인덱스. {그룹} 또는 \\명령 또는 한 글자."""
    i = _skip_spaces(s, i)
    if i >= len(s):
        return "", i
    if s[i] == "{":
        return _read_balanced(s, i)
    if s[i] == "\\":
        _, k = _read_command(s, i)
        return s[i:k], k
    return s[i], i + 1


def _read_optional(s: str, i: int) -> tuple[str | None, int]:
    """다음이 '[...]' 면 내부 문자열 반환, 아니면 None."""
    i = _skip_spaces(s, i)
    if i < len(s) and s[i] == "[":
        j = s.find("]", i)
        if j != -1:
            return s[i + 1:j], j + 1
    return None, i


def _split_top(s: str, sep: str) -> list[str]:
    """중괄호 깊이 0에서만 sep으로 분리 (행/열 분리용)."""
    out, buf, depth, i = [], [], 0, 0
    while i < len(s):
        c = s[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if depth == 0 and s.startswith(sep, i):
            out.append("".join(buf))
            buf = []
            i += len(sep)
            continue
        buf.append(c)
        i += 1
    out.append("".join(buf))
    return out


def _convert_env(name: str, body: str) -> str:
    rows = [r for r in _split_top(body, r"\\")]
    # 마지막이 공백/빈 행이면 제거
    while rows and rows[-1].strip() == "":
        rows.pop()
    conv_rows = []
    for row in rows:
        cols = _split_top(row, "&")
        conv_rows.append(" & ".join(convert(c.strip()) for c in cols))
    inner = " # ".join(conv_rows)
    base = name.rstrip("*")
    if base == "cases":
        return "cases{" + inner + "}"
    if base in ("matrix", "array", "aligned", "align", "gathered", "split"):
        return "matrix{" + inner + "}"
    if base == "pmatrix":
        return "left ( matrix{" + inner + "} right )"
    if base == "bmatrix":
        return "left [ matrix{" + inner + "} right ]"
    if base == "Bmatrix":
        return "left lbrace matrix{" + inner + "} right rbrace"
    if base == "vmatrix":
        return "left | matrix{" + inner + "} right |"
    return "matrix{" + inner + "}"


_가운데분수 = re.compile(r"\\(atop|over|choose)(?![A-Za-z])")


def _가운데분수풀기(s: str) -> str | None:
    """깊이 0 에 `\\atop`·`\\over`·`\\choose` 가 하나 있으면 왼쪽·오른쪽을 통째로 묶는다.
    LaTeX 는 묶음 안의 왼쪽 전체가 분자인데 한글은 `atop`·`over` 바로 앞 한 덩이만 분자로 삼는다 없으면 None."""
    깊이, i = 0, 0
    while i < len(s):
        c = s[i]
        if c == "\\" and 깊이 == 0:
            m = _가운데분수.match(s, i)
            if m:
                왼, 오 = convert(s[:i].strip()), convert(s[m.end():].strip())
                if m.group(1) == "choose":
                    return " left ( {" + 왼 + "} atop {" + 오 + "} right ) "
                return " {" + 왼 + "} " + m.group(1) + " {" + 오 + "} "
            i += 2
            continue
        if c == "{":
            깊이 += 1
        elif c == "}":
            깊이 -= 1
        i += 1
    return None


def convert(latex: str) -> str:
    """LaTeX 수식 문자열 -> 한글 수식 스크립트 문자열."""
    s = latex
    if "\\atop" in s or "\\over" in s or "\\choose" in s:
        풀림 = _가운데분수풀기(s)
        if 풀림 is not None:
            return re.sub(r"[ ]{2,}", " ", 풀림).strip()
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            cmd, i = _read_command(s, i)

            if cmd in ("frac", "dfrac", "tfrac", "cfrac"):
                a, i = _read_arg(s, i)
                b, i = _read_arg(s, i)
                out.append(" {" + convert(a) + "} over {" + convert(b) + "} ")
            elif cmd in ("binom", "dbinom", "tbinom"):
                # 한글 수식에 binom 이 없어 글자로 찍힌다 → 괄호 + atop
                a, i = _read_arg(s, i)
                b, i = _read_arg(s, i)
                out.append(" left ( {" + convert(a) + "} atop {" + convert(b) + "} right ) ")
            elif cmd == "sqrt":
                opt, i = _read_optional(s, i)
                a, i = _read_arg(s, i)
                if opt is not None:
                    out.append(" root {" + convert(opt) + "} of {" + convert(a) + "} ")
                else:
                    out.append(" sqrt {" + convert(a) + "} ")
            elif cmd in ("boxed", "fbox"):
                # 상자 친 식: 한글 수식엔 상자가 없고 해설 hwpx 는 상자를 안 그린다 → 속 식만
                a, i = _read_arg(s, i)
                out.append(" {" + convert(a) + "} ")
            elif cmd in ACCENTS:
                a, i = _read_arg(s, i)
                out.append(" " + ACCENTS[cmd] + " {" + convert(a) + "} ")
            elif cmd == "mathbb":
                a, i = _read_arg(s, i)
                out.append(MATHBB.get(a, a))
            elif cmd in ("mathcal", "mathscr"):
                a, i = _read_arg(s, i)
                out.append(MATHCAL.get(a, a))
            elif cmd in FUNC_ROMAN:
                # 따옴표 리터럴은 한글에서 **이탤릭으로** 나온다(arccos 가 기울어졌다)
                # — 로만체는 `rm` 이라야 한다.
                # 중괄호로는 안 막힌다: `{rm arctan} {y} over {x} dydx` 를 넣으면
                # 뒤의 y·x·dydx 까지 로만체로 물든다. 뒤에 `it` 를 붙여
                # 이탤릭으로 되돌린다 — 숫자는 그대로 정자로 남는다.
                out.append(' {rm ' + cmd + '} it ')
            elif cmd in _예약명령:
                out.append(' {rm ' + " ".join(cmd) + '} it ')
            elif cmd in ROMAN_CMDS or cmd in BOLD_CMDS:
                a, i = _read_arg(s, i)
                kw = "rm" if cmd in ROMAN_CMDS else "bold"
                if a and _PLAIN.fullmatch(a):
                    # FUNC_ROMAN 과 같은 요령 — 뒤에 `it` 를 붙이지 않으면
                    # 뒤따르는 글자까지 그 서체로 물든다.
                    out.append(" {" + kw + " " + _예약어_띄우기(a) + "} it ")
                else:
                    out.append('"' + a + '"')
            elif cmd in TEXT_CMDS:
                a, i = _read_arg(s, i)
                out.append('"' + a + '"')
            elif cmd == "begin":
                env, i = _read_arg(s, i)
                end_tok = "\\end{" + env + "}"
                j = s.find(end_tok, i)
                if j == -1:
                    j = n
                body = s[i:j]
                i = j + len(end_tok) if j != n else n
                # 앞 글자와 'left'가 붙어 'Aleft' 같은 한 토큰이 되면 HWP가
                # left 구분자를 인식 못하므로 환경 출력을 공백으로 감싼다.
                out.append(" " + _convert_env(env, body) + " ")
            elif cmd == "end":
                _, i = _read_arg(s, i)  # 짝 없는 end 방어
            elif cmd in ("left", "right"):
                d, i = _read_arg(s, i)
                delim = "." if d == "." else convert(d)
                if d == ".":
                    out.append(" " + cmd + " . ")  # 한글: 보이지 않는 구분자
                else:
                    out.append(" " + cmd + " " + delim + " ")
            elif cmd == "\\":  # 줄바꿈 (환경 밖) — 한글 수식의 줄바꿈은 '#'
                out.append(" # ")
            elif cmd in _화살표:
                # 맨 공백은 폭 0 이라 `홀수 →3/5` 로 붙는다 — 물결로 한 칸씩 띄운다
                out.append(" ~ " + SYMBOL_MAP[cmd] + " ~ ")
            elif cmd in _붙임기호:
                # `≤`·`≥`·`·` 는 앞뒤에 맨 공백을 두면 `=` 보다 넓게 찍힌다 → `=` 처럼 붙여 쓴다
                out.append(SYMBOL_MAP[cmd])
            elif cmd in SYMBOL_MAP:
                # 앞 글자와 붙어 한 식별자로 읽히지 않도록 공백으로 감싼다
                out.append(" " + SYMBOL_MAP[cmd] + " ")
            else:
                # alpha, beta, sin, cos, sum, int, lim, times, cdot 등 그대로
                # (앞 글자와 붙으면 'npi','nsin' 처럼 한 토큰이 되므로 공백으로 감쌈)
                # ★ 닫는 중괄호 바로 뒤의 함수명은 한글이 함수로 못 읽어 이탤릭으로
                # 찍힌다(√3 sinθ → s·i·n·θ 처럼). 물결(한글 수식의 공백)을 끼운다.
                if cmd in FUNC_NAMES and "".join(out).rstrip().endswith("}"):
                    out.append(" ~ ")
                out.append(" " + cmd + " ")
                # ★ 함수명 뒤 인자와 붙어 찍힌다(`ln 432` → `ln432`) — 맨 공백은
                # 폭이 0이라 물결을 끼운다. 첨자(`_`·`^`)와 여는 괄호는 제외한다
                # (원본도 `exp(…)`·`lim_{…}` 는 붙여 쓴다).
                if cmd in FUNC_NAMES:
                    j = _skip_spaces(s, i)
                    if j < n and (s[j].isalnum() or s[j] == "\\"):
                        out.append(" ~ ")
        elif c == "{":
            inner, i = _read_balanced(s, i)
            out.append("{" + convert(inner) + "}")
        elif c == "}":
            i += 1  # 짝 없는 닫힘 무시
        elif c == "$":
            i += 1  # 수식 구분자 제거
        else:
            if c == "<" and s[i + 1:i + 2] == "-":
                # 벡터 <-1, 2>처럼 '<' 바로 뒤에 음수가 오면 한글 수식이
                # '<-'를 왼쪽화살표(←)로 읽는다. 공백을 넣어 갈라 준다.
                out.append("< ")
            else:
                out.append(c)
            i += 1

    result = "".join(out)
    # 중괄호 없는 위/아래첨자는 HWP가 범위를 모호하게 해석하므로
    # 단일 토큰을 중괄호로 감싼다.  x^2 -> x^{2},  a_1 -> a_{1}
    result = re.sub(r"([_^])([A-Za-z0-9])", r"\1{\2}", result)
    # `\limits` 를 지운 자리에 남은 묶음표(~)가 첨자를 떼어 놓는다.
    #   `\lim\limits_{x\to0}` → `lim ~ _{x -> 0}` 이 되면 한글이 첨자를 lim 아래가
    #   아니라 옆에 작게 붙인다(2026-09-06). 첨자 바로 앞의 ~ 는 언제나 군더더기다.
    result = re.sub(r"\s*~\s*(?=[_^])", " ", result)
    result = re.sub(r"[ ]{2,}", " ", result)  # 다중 공백 축소
    result = re.sub(r"^(~ )+|( ~)+$", "", result.strip())  # 식 머리·꼬리에 남은 물결
    result = re.sub(r" ?([≤≥·]) ?", r"\1", result)  # ≤ ≥ · 는 `=` 처럼 맨 공백 없이 붙인다
    result = re.sub(r"\{ +", "{", result)      # 여는 중괄호 뒤 공백 제거
    result = re.sub(r" +\}", "}", result)      # 닫는 중괄호 앞 공백 제거
    return result.strip()


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="LaTeX 수식 -> 한글 수식 스크립트")
    ap.add_argument("latex", nargs="?", help="변환할 LaTeX (생략 시 데모 출력)")
    args = ap.parse_args(argv)
    if args.latex:
        print(convert(args.latex))
        return 0
    for src in DEMO:
        print(f"{src!r}\n  -> {convert(src)}\n")
    return 0


DEMO = [
    r"\frac{1}{2}",
    r"x^{2}+y^{2}=r^{2}",
    r"\sqrt{x^2+1}",
    r"\sqrt[3]{x}",
    r"\int_{0}^{1} x^2 \, dx",
    r"\lim_{x \to 0} \frac{\sin x}{x} = 1",
    r"\sum_{k=1}^{n} k = \frac{n(n+1)}{2}",
    r"\vec{a} \cdot \vec{b}",
    r"f(x) = \begin{cases} x^2 & x \ge 0 \\ -x & x < 0 \end{cases}",
    r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}",
    r"\alpha + \beta \le \gamma \times \pi",
]

if __name__ == "__main__":
    raise SystemExit(main())
