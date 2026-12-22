# -*- coding: utf-8 -*-
r"""한글(HWP) 수식 스크립트 → LaTeX. `latex2hwp.convert` 를 되돌린다."""
from __future__ import annotations

import re

# ───────────────────────────────────────────── 이름표
# 그대로 `\이름` 이 되는 한글 수식 낱말(정방향이 `\이름` 을 그대로 통과시킨 것)
_그리스 = ("alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi "
         "omicron pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega").split()
함수들 = {"sin", "cos", "tan", "sec", "csc", "cot", "sinh", "cosh", "tanh", "coth",
        "log", "ln", "exp", "lim"}            # latex2hwp.FUNC_NAMES: 앞뒤에 물결을 끼우는 것
_명령 = set(_그리스) | 함수들 | set(
    "max min det gcd lcm arg ker dim Pr mod sum prod coprod int oint times cdot div cdots vdots ddots "
    "in notin ni subset subseteq supset supseteq cap cup setminus forall exists neg lnot sim simeq approx "
    "equiv cong propto perp parallel angle triangle therefore because prime star ast bullet circ oplus "
    "ominus otimes odot wedge vee ell hbar aleph nabla partial langle rangle uparrow downarrow models "
    "vdash dagger".split())
# 이름이 바뀌는 것
_바꿈 = {
    "inf": r"\infty", "lbrace": r"\{", "rbrace": r"\}", "dint": r"\iint", "tint": r"\iiint",
    "INTER": r"\bigcap", "UNION": r"\bigcup", "ldots": r"\cdots", "LDOTS": r"\cdots",
    "GAMMA": r"\Gamma", "DELTA": r"\Delta", "THETA": r"\Theta", "LAMBDA": r"\Lambda", "XI": r"\Xi",
    "PI": r"\Pi", "SIGMA": r"\Sigma", "UPSILON": r"\Upsilon", "PHI": r"\Phi", "PSI": r"\Psi",
    "OMEGA": r"\Omega",
    # 라틴 글자와 모양이 같은 큰 그리스 문자
    "ALPHA": "A", "BETA": "B", "EPSILON": "E", "ZETA": "Z", "ETA": "H", "IOTA": "I", "KAPPA": "K",
    "MU": "M", "NU": "N", "OMICRON": "O", "RHO": "P", "TAU": "T", "CHI": "X",
    # 한글 수식 화살표 낱말(대문자는 겹화살표)
    "RARROW": r"\Rightarrow", "LARROW": r"\Leftarrow", "LRARROW": r"\Leftrightarrow",
    "rarrow": r"\rightarrow", "larrow": r"\leftarrow", "lrarrow": r"\leftrightarrow",
    "UPARROW": r"\Uparrow", "DOWNARROW": r"\Downarrow", "UDARROW": r"\Updownarrow", "udarrow": r"\updownarrow",
    "DLINE": r"\|", "dline": r"\|", "LINE": "|",
}
_큰연산 = {"sum", "prod", "coprod", "int", "oint", "dint", "tint", "lim", "INTER", "UNION",
         "max", "min", "sup", "inf"}
# latex2hwp.FUNC_ROMAN · _예약명령: `{rm 이름} it` 로 나간 것은 `\이름` 으로
_로만함수 = {"arctan", "arcsin", "arccos", "arccot", "arcsec", "arccsc",
          "sech", "csch", "arsinh", "arcosh", "artanh", "sgn", "sup", "inf"}
# 한글 명령은 아니지만 연산 이름으로 쓰는 낱말(`proj_u v`): 바로 세운 글자로
_글자이름 = {"proj", "rank", "span", "diag", "nullity", "grad", "curl", "Var", "Cov", "tr", "Re", "Im"}
_예약어 = {"div", "inf", "sup", "in", "to", "not", "over", "atop", "times", "from", "under",
        "of", "it", "rm", "bold", "left", "right", "sqrt", "root", "int", "sum", "prod",
        "cap", "cup", "matrix", "cases", "pile"}
_악센트 = {"vec": (r"\vec", r"\overrightarrow"), "hat": (r"\hat", r"\widehat"),
         "bar": (r"\bar", r"\overline"), "tilde": (r"\tilde", r"\widetilde"),
         "dot": (r"\dot", r"\dot"), "ddot": (r"\ddot", r"\ddot"),
         "acute": (r"\acute", r"\acute"), "grave": (r"\grave", r"\grave"),
         "check": (r"\check", r"\check"), "under": (r"\underline", r"\underline")}
_환경 = {"cases": "cases", "matrix": "matrix", "eqalign": "matrix", "pile": "matrix", "lpile": "matrix",
       "rpile": "matrix", "pmatrix": "pmatrix", "bmatrix": "bmatrix", "dmatrix": "vmatrix"}
_괄호환경 = {("(", ")"): "pmatrix", ("[", "]"): "bmatrix", (r"\{", r"\}"): "Bmatrix", ("|", "|"): "vmatrix"}
_기호 = {"->": r"\to", "<-": r"\leftarrow", "<->": r"\leftrightarrow", "!=": r"\ne", "+-": r"\pm",
       "-+": r"\mp", "<=": r"\le", ">=": r"\ge", "||": r"\|"}
_글자 = {
    "≤": r"\le", "≥": r"\ge", "≦": r"\le", "≧": r"\ge", "≠": r"\ne", "⇒": r"\Rightarrow",
    "⇐": r"\Leftarrow", "⇔": r"\Leftrightarrow", "⌊": r"\lfloor", "⌋": r"\rfloor", "⌈": r"\lceil",
    "⌉": r"\rceil", "↦": r"\mapsto", "∅": r"\emptyset", "×": r"\times", "·": r"\cdot", "÷": r"\div",
    "∞": r"\infty", "±": r"\pm", "∓": r"\mp", "∈": r"\in", "→": r"\to", "←": r"\leftarrow",
    "°": r"^{\circ}", "%": r"\%", "$": r"\$", "∴": r"\therefore", "∵": r"\because", "⊥": r"\perp",
    "∠": r"\angle", "△": r"\triangle", "′": "'",
    "ℝ": r"\mathbb{R}", "ℂ": r"\mathbb{C}", "ℤ": r"\mathbb{Z}", "ℚ": r"\mathbb{Q}", "ℕ": r"\mathbb{N}",
    "ℍ": r"\mathbb{H}", "ℙ": r"\mathbb{P}", "𝔽": r"\mathbb{F}", "𝔼": r"\mathbb{E}", "𝔻": r"\mathbb{D}",
    "ℒ": r"\mathcal{L}", "ℱ": r"\mathcal{F}", "ℬ": r"\mathcal{B}", "ℰ": r"\mathcal{E}",
    "ℋ": r"\mathcal{H}", "ℐ": r"\mathcal{I}", "ℳ": r"\mathcal{M}", "ℛ": r"\mathcal{R}",
    "𝒫": r"\mathcal{P}", "𝒪": r"\mathcal{O}",
}
_글자.update({c: "\\" + n for c, n in zip("αβγδεζηθικλμνξπρστυφχψω",
                                         "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda "
                                         "mu nu xi pi rho sigma tau upsilon phi chi psi omega".split())})

_토큰식 = re.compile(r'(?P<sp>\s+)|(?P<q>"[^"]*"?)|(?P<til>[~`]+)|(?P<w>[A-Za-z]+)'
                  r'|(?P<op><->|->|<-|!=|\+-|-\+|<=|>=|\|\|)|(?P<c>.)', re.S)


def _아는낱말(w: str) -> bool:
    """그 자체로 읽는 한글 수식 낱말인가(쪼개지 않는다)"""
    l = w.lower()
    return (w in _명령 or l in _명령 or w in _바꿈 or w in _로만함수 or l in _예약어 or l in _악센트 or l in _환경
            or l in ("atop", "lbrace", "rbrace", "langle", "rangle", "lfloor", "rfloor", "lceil", "rceil",
                     "prime", "dint", "tint", "ldots", "eqalign", "lpile", "rpile"))


# 붙은 낱말(`costheta` `sinx` `cosxoverx`)에서 떼어 읽을 낱말. 한글은 띄어 쓰지 않아도 이 낱말들을 알아본다.
# 두 글자는 pi·ln 만 뗀다(in·to·xi·mu 같은 것은 변수 글자 둘과 헷갈린다: `xin` 이 ξn 이 되지 않게)
_떼는낱말 = sorted({w for w in (set(_명령) | set(_바꿈) | _로만함수 | set(_악센트) | {
                    "over", "atop", "sqrt", "root", "from", "left", "right", "LEFT", "RIGHT", "lbrace", "rbrace"})
                if len(w) >= 3 or w in ("pi", "ln")},
               key=len, reverse=True)


def _쪼개기(w: str) -> list[str]:
    """붙은 낱말 → 낱말들. 왼쪽부터 가장 긴 아는 낱말을 떼고, 나머지 글자는 이어 둔다. 아는 낱말이 없으면 [w]"""
    if _아는낱말(w):
        return [w]
    out, 글, i = [], "", 0
    while i < len(w):
        for v in _떼는낱말:
            if w.startswith(v, i):
                if 글:
                    out.append(글)
                    글 = ""
                out.append(v)
                i += len(v)
                break
        else:
            글 += w[i]
            i += 1
    if 글:
        out.append(글)
    if len(out) == 1:
        return out
    # 떼고 남은 글자가 우연히 예약어(`limit` 의 `it`)면 명령으로 읽히지 않게 한 글자씩 둔다
    return [x for v in out for x in ([v] if v in _떼는낱말 or not _아는낱말(v) else list(v))]


def _토큰띄움(script: str) -> tuple[list[tuple[str, str]], list[bool]]:
    """토큰들과, 토큰마다 앞에 빈칸이 있었는가"""
    out, 띄움, 빈 = [], [], False
    for m in _토큰식.finditer(script or ""):
        k = m.lastgroup
        if k == "sp":
            빈 = True
            continue
        if k == "til":
            새 = [("~", "~")] * len(m.group())
        elif k == "w":
            새 = [("w", v) for v in _쪼개기(m.group())]
        else:
            새 = [(k, m.group())]
        out += 새
        띄움 += [빈] + [False] * (len(새) - 1)
        빈 = False
    return out, 띄움


# ───────────────────────────────────────────── 읽기
class _원:
    """원소 하나: base(LaTeX) · inner(중괄호 묶음이면 속) · scr(첨자 LaTeX) · 종류 · 끝괄호(마지막 토큰이 `}`)."""
    __slots__ = ("base", "inner", "scr", "종류", "끝괄호")

    def __init__(self, base, inner=None, 종류="", 끝괄호=False):
        self.base, self.inner, self.scr, self.종류, self.끝괄호 = base, inner, "", 종류, 끝괄호

    @property
    def latex(self):
        return self.base + self.scr


def _묶음(x: _원) -> str:
    """인자 자리에 넣을 꼴 `{…}`."""
    if x.inner is not None and not x.scr:
        return "{" + x.inner + "}"
    return "{" + x.latex + "}"


def _붙이기(조각들: list[str]) -> str:
    out = ""
    for p in 조각들:
        if not p:
            continue
        if re.search(r"\\[A-Za-z]+$", out) and re.match(r"[A-Za-z0-9]", p):
            out += " "
        out += p
    return out


class _읽개:
    def __init__(self, script: str):
        self.t, self.띄움 = _토큰띄움(script)
        self.i = 0

    def 본다(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else (None, None)

    def 낱말(self, k=0) -> str | None:
        종, 값 = self.본다(k)
        return 값 if 종 == "w" else None

    def 끝괄호였나(self) -> bool:
        return self.i > 0 and self.t[self.i - 1] == ("c", "}")

    # 줄 하나 ---------------------------------------------------------
    def 줄(self, 멈춤) -> list[_원]:
        """멈춤(토큰 → bool)이 참인 토큰 앞까지 원소들. `over` 는 앞뒤 원소를 분수로 접는다."""
        원들: list[_원] = []
        while self.i < len(self.t):
            tok = self.t[self.i]
            if 멈춤(tok):
                break
            w = tok[1].lower() if tok[0] == "w" else None
            if w in ("over", "atop"):
                self.i += 1
                왼 = 원들.pop() if 원들 else _원("")
                오 = self.첨자붙은원소() or _원("")
                원들.append(self._분수(왼, 오, w))
                continue
            x = self.첨자붙은원소()
            if x is not None:
                원들.append(x)
        return 원들

    def _분수(self, 왼: _원, 오: _원, w: str) -> _원:
        분자 = 왼.inner if 왼.inner is not None and not 왼.scr else 왼.latex
        if 오.inner is not None:
            분모, 뒤 = 오.inner, 오.scr
        else:
            분모, 뒤 = 오.latex, ""
        if w == "atop":
            x = _원("{" + 분자 + r" \atop " + 분모 + "}", 끝괄호=True)
        else:
            x = _원(r"\frac{" + 분자 + "}{" + 분모 + "}", 끝괄호=True)
        x.scr = 뒤
        x.끝괄호 = 오.끝괄호
        return x

    def 첨자붙은원소(self) -> _원 | None:
        x = self.원소()
        if x is None:
            return None
        큰 = x.종류 == "큰연산" or x.base == r"\lim"      # lim 은 함수(물결)이면서 from 을 받는다
        while True:
            종, 값 = self.본다()
            if (종, 값) in (("c", "^"), ("c", "_")):
                기호 = 값
            elif 큰 and 종 == "w" and 값.lower() in ("from", "to"):
                기호 = "_" if 값.lower() == "from" else "^"
            else:
                break
            self.i += 1
            if 종 == "w" and self.본다() != ("c", "{"):
                a = self._빈칸까지()                    # `sum from k=1 to n`: 중괄호 없으면 빈칸 앞까지
            else:
                a = self.원소()
                if a is not None and a.inner is None and a.latex.isdigit():
                    # `5^100`: 붙은 숫자는 한 덩이(한글이 그렇게 그린다)
                    while self.본다()[0] == "c" and (self.본다()[1] or "").isdigit() and not self.띄움[self.i]:
                        a = _원(a.latex + self.본다()[1])
                        self.i += 1
            if a is None:
                a = _원("")
            if a.inner is not None and not a.scr:
                arg = "{" + a.inner + "}"
            elif a.inner is None and (len(a.latex) == 1 or re.fullmatch(r"\\[A-Za-z]+|\\.", a.latex)):
                arg = a.latex
            else:
                arg = "{" + a.latex + "}"
            x.scr += 기호 + arg
            x.끝괄호 = self.끝괄호였나()
        return x

    def _빈칸까지(self) -> _원:
        """`from`·`to` 뒤 중괄호 없는 첨자: 다음 빈칸(물결)이나 `to`·`}`·`&`·`#` 앞까지의 원소들"""
        시작, 원들 = self.i, []
        while self.i < len(self.t):
            tok = self.t[self.i]
            if self.i > 시작 and self.띄움[self.i]:
                break
            if tok in (("c", "}"), ("c", "&"), ("c", "#")) or tok[0] == "~":
                break
            if tok[0] == "w" and tok[1].lower() in ("from", "to", "over", "atop"):
                break
            y = self.원소()
            if y is not None:
                원들.append(y)
        if len(원들) == 1:
            return 원들[0]
        속 = _잇기(원들)
        return _원("{" + 속 + "}", inner=속)

    # 원소 하나 -------------------------------------------------------
    def 원소(self) -> _원 | None:
        종, 값 = self.본다()
        if 종 is None:
            return None
        if 종 == "c" and 값 in "^_":
            return _원("")                            # 밑 없는 첨자: 빈 밑
        self.i += 1
        if 종 == "c" and 값 == "{":
            return self._묶음원소()
        if 종 == "c" and 값 == "}":
            return None                               # 짝 없는 닫힘
        if 종 == "q":
            return _원(r"\text{" + 값.strip('"') + "}", 끝괄호=False)
        if 종 == "~":
            return _원("~", 종류="~")
        if 종 == "op":
            return _원(_기호[값])
        if 종 == "c":
            if 값 == "&":
                return _원(r"\&")
            if 값 == "#":
                return _원(r"\\")
            return _원(_글자.get(값, 값))
        return self._낱말원소(값)

    def _묶음원소(self) -> _원:
        첫 = self.낱말()
        if 첫 and 첫.lower() in ("rm", "bold"):           # {rm …} it · {bold …} it
            self.i += 1
            글, 깊이 = [], 0
            while self.i < len(self.t):
                종, 값 = self.t[self.i]
                self.i += 1
                if (종, 값) == ("c", "{"):
                    깊이 += 1
                elif (종, 값) == ("c", "}"):
                    if 깊이 == 0:
                        break
                    깊이 -= 1
                글.append(값.strip('"'))
            if (self.낱말() or "").lower() == "it":
                self.i += 1
            raw = "".join(글)
            if 첫.lower() == "bold":
                return _원(r"\mathbf{" + raw + "}")
            if raw in _로만함수:
                return _원("\\" + raw, 종류="함수" if raw in 함수들 else "")
            return _원(r"\mathrm{" + raw + "}")
        원들 = self.줄(lambda t: t == ("c", "}"))
        if self.본다() == ("c", "}"):
            self.i += 1
        속 = _잇기(원들)
        return _원("{" + 속 + "}", inner=속, 끝괄호=True)

    def _구분자(self) -> str:
        종, 값 = self.본다()
        if 종 is None:
            return "."
        self.i += 1
        if 종 == "w":
            return {"lbrace": r"\{", "rbrace": r"\}", "langle": r"\langle", "rangle": r"\rangle",
                    "lfloor": r"\lfloor", "rfloor": r"\rfloor", "lceil": r"\lceil",
                    "rceil": r"\rceil", "dline": r"\|", "line": "|"}.get(값.lower(), 값)
        if 종 == "op":
            return _기호.get(값, 값)
        if 값 == "{":
            return r"\{"
        if 값 == "}":
            return r"\}"
        return _글자.get(값, 값)

    def _낱말원소(self, 값: str) -> _원 | None:
        w = 값.lower()
        if w == "sqrt":
            a = self.첨자붙은원소() or _원("")
            return _원(r"\sqrt" + _묶음(a), 끝괄호=True)
        if w == "root":
            n = self.첨자붙은원소() or _원("")
            if (self.낱말() or "").lower() != "of":
                # `of` 없는 `root3 over2`: 한글은 제곱근으로 그린다
                return _원(r"\sqrt" + _묶음(n), 끝괄호=True)
            self.i += 1
            a = self.첨자붙은원소() or _원("")
            지수 = n.inner if n.inner is not None and not n.scr else n.latex
            return _원(r"\sqrt[" + 지수 + "]" + _묶음(a), 끝괄호=True)
        if w in _악센트:
            a = self.첨자붙은원소() or _원("")
            속 = a.inner if a.inner is not None and not a.scr else a.latex
            짧은, 긴 = _악센트[w]
            명 = 짧은 if re.fullmatch(r"[A-Za-z0-9]|\\[A-Za-z]+", 속.strip()) else 긴
            return _원(명 + "{" + 속 + "}", 끝괄호=True)
        if w == "left":
            d1 = self._구분자()
            원들 = self.줄(lambda t: t[0] == "w" and t[1].lower() == "right")
            if (self.낱말() or "").lower() == "right":
                self.i += 1
            d2 = self._구분자()
            if len(원들) == 1 and 원들[0].종류 == "matrix" and not 원들[0].scr and (d1, d2) in _괄호환경:
                return _원(원들[0].base.replace("{matrix}", "{%s}" % _괄호환경[(d1, d2)]))
            return _원(_붙이기([r"\left" + d1, _잇기(원들), r"\right" + d2]))
        if w == "right":
            self._구분자()                              # 짝 없는 right
            return None
        if w in _환경 and self.본다() == ("c", "{"):
            self.i += 1
            줄들, 칸들 = [], []
            while True:
                원들 = self.줄(lambda t: t in (("c", "&"), ("c", "#"), ("c", "}")))
                칸들.append(_잇기(원들).strip())
                종, v = self.본다()
                if 종 is None:
                    break
                self.i += 1
                if v == "&":
                    continue
                줄들.append(칸들)
                칸들 = []
                if v == "}":
                    break
            if 칸들 and any(칸들):
                줄들.append(칸들)
            이름 = _환경[w]
            속 = r" \\ ".join(" & ".join(r) for r in 줄들)
            return _원(r"\begin{%s}" % 이름 + 속 + r"\end{%s}" % 이름, 종류=이름, 끝괄호=True)
        if w in ("rm", "bold"):
            다음 = self.낱말()
            if 다음:
                self.i += 1
                return _원((r"\mathrm{" if w == "rm" else r"\mathbf{") + 다음 + "}")
            return None
        if w == "it":
            return None
        if w == "prime":
            return _원("'")
        if 값 in _바꿈 or w in ("inf", "lbrace", "rbrace", "dint", "tint", "ldots"):
            명 = _바꿈.get(값) or _바꿈[w]
            return _원(명, 종류="큰연산" if 값 in _큰연산 or w in _큰연산 else "")
        if 값 in _로만함수:
            return _원("\\" + 값, 종류="함수" if 값 in 함수들 else "")
        if 값 in _글자이름:
            return _원(r"\mathrm{" + 값 + "}")
        if 값 in _명령 or (w in _명령 and w not in _그리스):
            return _원("\\" + w if w in _명령 else "\\" + 값,
                      종류="함수" if w in 함수들 else ("큰연산" if w in _큰연산 else ""))
        return _원(값)


_화살표들 = {r"\to", r"\rightarrow", r"\longrightarrow", r"\Rightarrow", r"\Longrightarrow", r"\implies"}


def _잇기(원들: list[_원]) -> str:
    """원소들 → LaTeX. 정방향이 다시 끼울 함수 앞뒤 물결은 뺀다."""
    조각 = []
    for k, x in enumerate(원들):
        if x.종류 == "~":
            앞 = 원들[k - 1] if k else None
            뒤 = 원들[k + 1] if k + 1 < len(원들) else None
            if 앞 is not None and 앞.종류 == "함수" and not 앞.scr and 뒤 is not None \
                    and re.match(r"[A-Za-z0-9\\]", 뒤.latex):
                continue
            if 뒤 is not None and 뒤.종류 == "함수" and 앞 is not None and 앞.끝괄호:
                continue
            # 정방향이 화살표 앞뒤에 스스로 끼우는 물결
            if (앞 is not None and 앞.latex in _화살표들) or (뒤 is not None and 뒤.latex in _화살표들):
                continue
        뒤 = 원들[k + 1] if k + 1 < len(원들) else None
        if 뒤 is not None and 뒤.종류 == "함수" and re.search(r"[_^]\{[A-Za-z0-9]\}$", x.scr):
            # `a_n\sin` 은 정방향이 첨자를 나중에 묶어 물결 없이 `a_{n} sin` 이 된다. 묶어 내면 물결이 붙는다
            조각.append(x.base + x.scr[:-3] + x.scr[-2])
            continue
        조각.append(x.latex)
    return _붙이기(조각)


def 변환(script: str) -> str:
    """한글 수식 스크립트 → LaTeX(`$` 없이)."""
    r = _읽개(script)
    원들 = []
    while r.i < len(r.t):
        원들 += r.줄(lambda t: False)
        if r.i < len(r.t):                         # 짝 없는 `}` 같은 것: 건너뛴다
            r.i += 1
    return _잇기(원들).strip()


convert = 변환
