# -*- coding: utf-8 -*-
r"""한글 수식 스크립트 → 한글이 잴 **수식 크기**(폭·높이·기준선) 어림. 한글 없이 쓴다."""
import math
import re

기준 = 1000

# ────────────────────────────────────── 글자 폭
_기울 = dict(zip("abcdefghijklmnopqrstuvwxyz",
                (525, 450, 450, 525, 525, 600, 525, 600, 375, 450, 525, 300, 900,
                 600, 525, 525, 450, 450, 525, 375, 600, 525, 750, 600, 525, 525)))
_기울.update(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 (825, 750, 750, 825, 750, 675, 825, 825, 375, 525, 825, 675, 975,
                  825, 825, 750, 825, 750, 600, 750, 825, 825, 1050, 825, 825, 675)))
_곧은 = dict(zip("abcdefghijklmnopqrstuvwxyz",
                (525, 600, 525, 600, 600, 375, 600, 600, 300, 300, 600, 300, 900,
                 600, 600, 600, 600, 450, 525, 375, 600, 600, 825, 600, 600, 450)))
_곧은.update({k: v for k, v in _기울.items() if k.isupper()})
_곧은["Z"] = 675
for _c in "0123456789":
    _기울[_c] = _곧은[_c] = 525

# 글자 하나 (폭, 갈래). 갈래: o 보통 · b 이항 연산 · r 관계 · ( 여는 · ) 닫는 · p 쉼표
_글자 = {
    "+": (825, "b"), "-": (825, "b"), "=": (825, "r"), "<": (900, "r"), ">": (900, "r"),
    ":": (300, "r"), "(": (375, "("), ")": (375, ")"), "[": (300, "("), "]": (300, ")"),
    ",": (300, "p"), ".": (300, "o"), ";": (300, "o"), "!": (300, "o"), "'": (300, "o"),
    "/": (525, "o"), "?": (525, "o"), "*": (525, "o"), "|": (225, "o"), "%": (900, "o"),
    "°": (450, "o"), "·": (375, "o"), "×": (825, "b"), "÷": (825, "b"), "±": (825, "b"),
    "≤": (1050, "r"), "≥": (1050, "r"), "≠": (1050, "r"),
}

# 낱말(예약어) → (폭, 갈래). 그리스 글자·기호·함수
_낱말 = {
    # 그리스 소문자
    "alpha": 675, "beta": 600, "gamma": 525, "delta": 450, "epsilon": 450, "varepsilon": 450,
    "zeta": 450, "eta": 525, "theta": 525, "vartheta": 600, "iota": 375, "kappa": 600,
    "lambda": 600, "mu": 600, "nu": 525, "xi": 450, "omicron": 525, "pi": 600, "varpi": 900,
    "rho": 525, "varrho": 525, "sigma": 600, "varsigma": 375, "tau": 450, "upsilon": 600,
    "phi": 600, "varphi": 675, "chi": 675, "psi": 675, "omega": 675,
    # 그리스 대문자
    "ALPHA": 825, "BETA": 825, "GAMMA": 675, "DELTA": 900, "EPSILON": 750, "ZETA": 750,
    "ETA": 900, "THETA": 825, "IOTA": 450, "KAPPA": 900, "LAMBDA": 750, "MU": 1050,
    "NU": 825, "XI": 750, "OMICRON": 825, "PI": 900, "RHO": 675, "SIGMA": 825, "TAU": 600,
    "UPSILON": 600, "PHI": 675, "CHI": 900, "PSI": 675, "OMEGA": 825,
    # 기호(보통)
    "inf": 1050, "INF": 1050, "partial": 525, "nabla": 1050, "prime": 300, "cdot": 1050,
    "in": 1050, "ni": 1050, "cup": 1050, "cap": 1050, "exists": 1050, "angle": 1050,
    "therefore": 1050, "because": 1050, "oplus": 1050, "otimes": 1050, "odot": 1050,
    "wedge": 1050, "vee": 1050, "neg": 675, "aleph": 1050, "hbar": 600, "ell": 450,
    "triangle": 1050, "propto": 1050, "forall": 2550, "perp": 2025, "DEG": 825,
    "lbrace": 600, "rbrace": 600, "->": 1050, "<-": 1050, "<->": 1050,
}
_낱말 = {k: (v, "o") for k, v in _낱말.items()}
_낱말.update({k: (1050, "r") for k in ("cdots", "vdots", "ddots")})
_낱말["ldots"] = (900, "r")
_낱말.update({k: (1050, "o") for k in ("lfloor", "rfloor", "lceil", "rceil")})
_낱말.update({k: (825, "b") for k in ("times", "div", "+-")})
_낱말.update({k: (1050, "b") for k in ("-+", "circ", "ast", "star", "bullet", "!=", "ne", "neq",
                                        "approx", "equiv", "sim", "simeq", "cong", "notin")})
_낱말.update({k: (1050, "r") for k in ("<=", ">=", "leq", "geq", "le", "ge",
                                        "subset", "supset", "subseteq", "supseteq")})
_낱말["langle"] = (900, "r")
_낱말["rangle"] = (900, "r")
_낱말["''"] = (450, "o")
# 유니코드 그리스 글자는 이름과 같은 폭
_그리스 = dict(zip("αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ",
                  "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron "
                  "pi rho sigma tau upsilon phi chi psi omega GAMMA DELTA THETA LAMBDA XI PI SIGMA "
                  "UPSILON PHI PSI OMEGA".split()))

# 곧은 함수 이름 → 폭. 앞에 글자가 오면 125 띄운다.
_함수 = {"sin": 1425, "cos": 1650, "tan": 1500, "cot": 1500, "sec": 1650, "csc": 1575,
        "sinh": 2025, "cosh": 2250, "tanh": 2100, "coth": 2100, "sech": 2250, "csch": 2175,
        "arcsin": 2925, "arccos": 3150, "arctan": 3000, "log": 1500, "ln": 900, "lg": 900,
        "exp": 1800, "gcd": 1725, "lcm": 1725, "max": 2025, "min": 1800, "mod": 2100,
        "ker": 1650, "dim": 1800, "arg": 1575, "deg": 1800}
_낱말["det"] = (1575, "o")
_첨자폭 = {"i": 225}         # 첨자에서 75 격자 반올림을 안 따르는 글자(0.7 배일 때 폭)

# 큰 연산자: (폭, 높이, 기준선(위에서), 첨자 다는 꼴)  위아래=u · 오른쪽=s
_큰 = {"sum": (1275, 1350, 1026, "u"), "prod": (1350, 1350, 1026, "u"),
       "INTER": (1200, 1350, 1026, "u"), "UNION": (1200, 1350, 1026, "u"),
       "bigcap": (1200, 1350, 1026, "u"), "bigcup": (1200, 1350, 1026, "u"),
       "lim": (1725, 1200, 960, "u"), "Lim": (2100, 1200, 960, "u"),
       "int": (1260, 1911, 1261, "s"), "oint": (1260, 1911, 1261, "s"),
       "dint": (1710, 1911, 1261, "s"), "tint": (2160, 1911, 1261, "s")}

_괄호폭 = {"(": 375, ")": 375, "[": 525, "]": 525, "{": 525, "}": 525, "|": 525, "||": 750,
         "lbrace": 600, "rbrace": 600, "langle": 700, "rangle": 700, ".": 0}
_악센트 = {"bar": 105, "vec": 105, "overline": 105, "under": 105, "hat": 0, "tilde": 0,
         "dot": 0, "ddot": 0, "acute": 0, "grave": 0, "check": 0, "breve": 0, "widehat": 0}
_행렬 = {"matrix": 0, "pmatrix": 750, "bmatrix": 1050, "dmatrix": 1050,
        "cases": 525, "pile": 0, "lpile": 0, "rpile": 0, "eqalign": 0}
_첨자배 = 0.7

_줄높 = 975.0
_줄선 = 838.5


# ────────────────────────────────────── 낱말 자르기
_토막 = re.compile(r'"[^"]*"|<->|->|<-|!=|<=|>=|\+-|-\+|' "''" r'|[A-Za-z]+|[0-9]|\s+|.', re.S)


def _자르기(s):
    return [t for t in _토막.findall(s) if not t.isspace()]


def _낱말가르기(w):
    """한글은 `sinx`·`lnx` 를 함수 + 글자로 읽는다. 모르는 낱말은 글자 하나씩."""
    if w in _낱말 or w in _함수 or w in _큰 or w.upper() in _예약:
        return [w]
    for n in range(min(6, len(w) - 1), 1, -1):
        if w[:n] in _함수:
            return [w[:n]] + _낱말가르기(w[n:])
    return list(w)


_예약 = {"OVER", "ATOP", "SQRT", "ROOT", "OF", "LEFT", "RIGHT", "RM", "IT", "BOLD", "SUP", "SUB",
         "MATRIX", "PMATRIX", "BMATRIX", "DMATRIX", "VMATRIX", "CASES", "PILE", "LPILE", "RPILE",
         "EQALIGN", "BAR", "VEC", "HAT", "TILDE", "DOT", "DDOT", "ACUTE", "GRAVE", "CHECK",
         "BREVE", "UNDER", "OVERLINE", "WIDEHAT", "FROM", "TO"}


# ────────────────────────────────────── 상자
class _상자:
    """w 폭 · h 높이 · b 기준선(위에서). 갈래와 꼬리표는 이웃과의 띄움을 정한다.

    첨자뒤: 첨자를 단 상자(뒤 연산 띄움이 커진다) · 묶: 분수·루트·괄호·악센트·행렬(뒤 띄움 없음)
    · 기울: 기울인 글자·숫자(뒤에 괄호가 오면 70, 함수 이름이 오면 125)
    · 틈: 기울인 대문자에 위첨자를 단 상자 뒤에 보통 글자가 오거나 수식이 끝날 때 더 띄우는 몫.
    """
    __slots__ = ("w", "h", "b", "갈래", "첨자뒤", "묶", "기울", "글", "틈")

    def __init__(self, w, h=_줄높, b=_줄선, 갈래="o", 묶=False):
        self.w, self.h, self.b, self.갈래 = float(w), float(h), float(b), 갈래
        self.첨자뒤 = False
        self.묶 = 묶
        self.기울 = False
        self.글 = None
        self.틈 = 0.0


def _줄(상자들, 배):
    """한 줄로 잇는다. 이웃 갈래에 따라 띄운다."""
    상자들 = [x for x in 상자들 if x is not None]
    if not 상자들:
        return _상자(0, _줄높 * 배, _줄선 * 배)
    w = 0.0
    for i, x in enumerate(상자들):
        w += x.w
        if i + 1 < len(상자들):
            w += _띄움(x, 상자들[i + 1], i) * 배
    위 = max(x.b for x in 상자들)
    아래 = max(x.h - x.b for x in 상자들)
    r = _상자(w, 위 + 아래, 위)
    끝 = 상자들[-1]
    r.첨자뒤, r.묶, r.기울, r.글, r.틈 = 끝.첨자뒤, 끝.묶, 끝.기울, 끝.글, 끝.틈
    if len(상자들) == 1:
        r.갈래 = 끝.갈래
    return r


def _띄움(a, b, i):
    l, r = a.갈래, b.갈래
    if l == "L":                               # 큰 연산자 뒤는 함수·연산 앞 띄움이 없다
        if r in ("F", "b"):
            return 0
        l = "o"
    if r == "L":
        r = "o"
    더 = a.틈 if r in ("o", "F") else 0.0
    if r == "b":
        if l in ("o", ")", "F", "s"):
            return 200 if a.첨자뒤 else 0 if a.묶 else 140
        return 0
    if l == "b":
        return 0 if r in ("b", "r") else 140
    if l == "p":
        return 70
    if r == "r":
        if l in ("r", "b", "("):
            return 0
        return 300 if a.첨자뒤 else 0 if a.묶 else 210
    if l == "r":
        return 0 if r in ("r", "b", "p") else 210
    if r in ("(", ")"):
        if a.첨자뒤:
            return 100
        return 70 if (a.기울 or l == "F") else 0
    if r == "F" and a.기울 and l != "s" and not (a.글 or "").isdigit():
        return 125 + 더
    return 더


# ────────────────────────────────────── 읽기
class _읽개:
    def __init__(self, 토막들):
        self.t = 토막들
        self.i = 0

    def 다음(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def 먹기(self):
        t = self.다음()
        self.i += 1
        return t


def _묶음(r, 배, 곧게):
    """다음 인자 하나: `{…}` 묶음이거나 낱말 하나."""
    t = r.다음()
    if t is None:
        return _상자(0, _줄높 * 배, _줄선 * 배)
    if t == "{":
        r.먹기()
        x = _목록(r, 배, 곧게, 닫개="}")
        if r.다음() == "}":
            r.먹기()
        x.묶 = True                            # 묶음 뒤에는 연산·괄호 띄움이 없다
        x.첨자뒤 = False
        return x
    return _원자(r, 배, 곧게)


def _글(t, 배, 곧게):
    """글자 하나."""
    if t in _그리스:
        w, g = _낱말[_그리스[t]]
        x = _상자(_격(w * 배, 배), _줄높 * 배, _줄선 * 배, g)
        x.기울 = True
        return x
    if t in _글자:
        w, g = _글자[t]
        x = _상자(_격(w * 배, 배), _줄높 * 배, _줄선 * 배, g)
        x.기울 = t == "'"
        return x
    표 = _곧은 if 곧게 is True else _기울
    if t in 표:
        w = 표[t] + (75 if 곧게 == "bold" else 0)
        if t in _첨자폭 and 배 < 1:
            x = _상자(_첨자폭[t] * 배 / _첨자배, _줄높 * 배, _줄선 * 배)
        else:
            x = _상자(_격(w * 배, 배), _줄높 * 배, _줄선 * 배)
        if 곧게 is True:
            x.h, x.b = 1000 * 배, 860 * 배
        else:
            x.기울 = True
        x.글 = t
        return x
    x = _상자(_격((525 if ord(t) < 128 else 1050) * 배, 배), _줄높 * 배, _줄선 * 배)
    x.기울 = True
    return x


def _격(v, 배):
    """첨자 글자 폭은 75 격자로 반올림된다."""
    if 배 >= 1:
        return v
    return 75.0 * math.floor(v / 75.0 + 0.5)


def _원자(r, 배, 곧게):
    t = r.먹기()
    if t is None:
        return None
    if t.startswith('"'):
        x = [_상자(500 * 배, 1000 * 배, 860 * 배) if c == " " else _글(c, 배, 곧게) for c in t[1:-1]]
        return _줄(x, 1) if x else _상자(0, _줄높 * 배, _줄선 * 배)
    if t in ("~", "`"):
        x = _상자((500 if t == "~" else 125) * 배, 1000 * 배, 860 * 배, "s")
        x.기울 = True
        return x
    if t == "&":
        return _상자(200 * 배, 1000 * 배, 860 * 배)
    if t == "{":
        r.i -= 1
        return _묶음(r, 배, 곧게)
    if t == "}":
        return None
    if not t[0].isalpha() or t in _낱말:
        if t in _낱말:
            w, g = _낱말[t]
            x = _상자(_격(w * 배, 배), _줄높 * 배, _줄선 * 배, g)
            x.기울 = g == "o"
            return x
        return _글(t, 배, 곧게)
    U = t.upper()
    if U in ("SQRT", "ROOT"):
        if U == "ROOT":
            _묶음(r, 배 * 0.55, 곧게)
            if (r.다음() or "").upper() == "OF":
                r.먹기()
        안 = _묶음(r, 배, 곧게)
        return _상자(안.w + 1220 * 배, 안.h + 148 * 배, 안.b + 148 * 배, 묶=True)
    if U == "LEFT":
        왼 = r.먹기() or "("
        안 = _목록(r, 배, 곧게, 닫개="RIGHT")
        오 = "("
        if (r.다음() or "").upper() == "RIGHT":
            r.먹기()
            오 = r.먹기() or ")"
        w = 안.w + (_괄호폭.get(왼, 375) + _괄호폭.get(오, 375)) * 배
        return _상자(w, max(안.h, _줄높 * 배), max(안.b, _줄선 * 배), 묶=True)
    if U in ("RM", "IT", "BOLD"):
        return ("글꼴", U)
    if U in ("BAR", "VEC", "OVERLINE", "HAT", "TILDE", "DOT", "DDOT", "ACUTE", "GRAVE",
             "CHECK", "BREVE", "WIDEHAT", "UNDER"):
        안 = _묶음(r, 배, 곧게)
        더 = _악센트.get(t.lower(), 0) * 배
        if U == "BREVE":
            return _상자(안.w + 더, 안.h, 안.b, 묶=True)
        if U == "UNDER":
            return _상자(안.w + 더, 안.h + 195 * 배, 안.b, 묶=True)
        return _상자(안.w + 더, 안.h + 195 * 배, 안.b + 195 * 배, 묶=True)
    if t.lower() in _행렬 and r.다음() == "{":
        return _행렬상자(r, t.lower(), 배, 곧게)
    if t in _큰:
        return _큰상자(r, t, 배, 곧게)
    if t in _함수:
        return _상자(_격(_함수[t] * 배, 배), _줄높 * 배, _줄선 * 배, "F")
    if U in ("SUP", "SUB"):
        return ("첨자", "^" if U == "SUP" else "_")
    if U in ("OVER", "ATOP"):
        return ("분수", U)
    조각 = _낱말가르기(t)
    if len(조각) == 1 and 조각[0] == t:
        return _글(t, 배, 곧게) if len(t) == 1 else _줄([_글(c, 배, 곧게) for c in t], 배)
    rr = _읽개(조각)
    out = []
    while rr.다음() is not None:
        out.append(_원자(rr, 배, 곧게))
    return out


def _첨자들(r):
    """다음이 ^ / _ 이면 그 기호를, 아니면 None."""
    t = r.다음()
    if t in ("^", "_"):
        return r.먹기()
    if t and t.upper() in ("SUP", "SUB"):
        r.먹기()
        return "^" if t.upper() == "SUP" else "_"
    return None


def _큰상자(r, t, 배, 곧게):
    w, h, b, 꼴 = (v * 배 if isinstance(v, (int, float)) else v for v in _큰[t])
    위 = 아래 = None
    while True:
        k = _첨자들(r)
        if not k:
            break
        x = _묶음(r, 배 * _첨자배 if 배 >= 1 else 배 * 0.55, 곧게)
        if k == "^":
            위 = x
        else:
            아래 = x
    if 꼴 == "u":
        ww = max(w, 위.w if 위 else 0, 아래.w if 아래 else 0)
        hh, bb = h, b
        if 위:
            더 = 위.h - 7 * 배
            hh, bb = hh + 더, bb + 더
        if 아래:
            hh += 아래.h - 7 * 배
        x = _상자(ww, hh, bb, "L")
    else:
        ww = max(w + (위.w if 위 else 0), w - 250 * 배 + (아래.w if 아래 else 0))
        hh, bb = h, b
        if 위:
            더 = 338 * 배 + max(0.0, (위.h - 850 * 배) * 0.6)
            hh, bb = hh + 더, bb + 더
        if 아래:
            hh += 338 * 배 + max(0.0, (아래.h - 850 * 배) * 0.6)
        x = _상자(ww, hh, bb, "L")
    return x


def _행렬상자(r, 이름, 배, 곧게):
    r.먹기()                                  # {
    행들, 칸들, 지금 = [], [], None
    while True:
        t = r.다음()
        if t is None or t == "}":
            if t == "}":
                r.먹기()
            break
        if t in ("#", "&"):
            r.먹기()
            칸들.append(지금 or _상자(0, _줄높 * 배, _줄선 * 배))
            지금 = None
            if t == "#":
                행들.append(칸들)
                칸들 = []
            continue
        지금 = _목록(r, 배, 곧게, 닫개="칸")
    칸들.append(지금 or _상자(0, _줄높 * 배, _줄선 * 배))
    행들.append(칸들)
    if 이름 == "eqalign":
        행들 = [[_줄(행, 배)] for 행 in 행들]
    n칸 = max(len(행) for 행 in 행들)
    폭들 = [max((행[k].w for 행 in 행들 if k < len(행)), default=0.0) for k in range(n칸)]
    w = sum(폭들) + 200 * 배 * (n칸 - 1) + _행렬[이름] * 배
    높들 = [max(x.h for x in 행) for 행 in 행들]
    h = sum(높들) + 150 * 배 * (len(행들) - 1)
    b = _줄선 * 배 if len(행들) == 1 else h / 2 + 360 * 배
    return _상자(w, h, b, "o", 묶=True)


def _펴기(것들, 배):
    """원자 목록(낱말 가르기로 생긴 중첩 목록 포함)을 상자 목록으로 펴고 첨자·분수를 묶는다."""
    평 = []
    for x in 것들:
        if isinstance(x, list):
            평.extend(_펴기(x, 배) if any(isinstance(y, list) for y in x) else x)
        else:
            평.append(x)
    return [x for x in 평 if x is not None and not isinstance(x, tuple)]


def _목록(r, 배, 곧게, 닫개=None):
    """닫개(`}`·`RIGHT`)나 끝까지 읽어 한 상자로. `#` 는 줄 나눔, over 는 분수."""
    줄들, 지금 = [], []
    while True:
        t = r.다음()
        if t is None:
            break
        if 닫개 == "}" and t == "}":
            break
        if 닫개 == "RIGHT" and t.upper() == "RIGHT":
            break
        if 닫개 == "칸" and t in ("&", "#", "}"):
            break
        if t == "#":
            r.먹기()
            줄들.append(지금)
            지금 = []
            continue
        k = _첨자들(r)
        if k:
            바탕 = 지금.pop() if 지금 else _상자(0, _줄높 * 배, _줄선 * 배)
            지금.append(_첨자(r, 바탕, k, 배, 곧게))
            continue
        x = _원자(r, 배, 곧게)
        if isinstance(x, tuple):
            if x[0] == "글꼴":
                곧게 = {"RM": True, "BOLD": "bold"}.get(x[1], False)
                continue
            if x[0] == "분수":
                # over 는 바로 앞 하나(묶음·낱말)만 분자로 삼는다(`1 over 2 + 1`)
                위 = 지금.pop() if 지금 else _상자(0, _줄높 * 배, _줄선 * 배)
                아래 = _묶음(r, 배, 곧게)
                k = _첨자들(r)
                while k:                       # {a} over {b}^{2} 같은 꼴
                    아래 = _첨자(r, 아래, k, 배, 곧게)
                    k = _첨자들(r)
                지금.append(_분수(위, 아래, 배))
                continue
            continue
        if isinstance(x, list):
            지금.extend(_펴기(x, 배))
        elif x is not None:
            지금.append(x)
    줄들.append(지금)
    상자들 = [_줄(_펴기(줄, 배), 배) for 줄 in 줄들]
    if len(상자들) == 1:
        return 상자들[0]
    w = max(x.w for x in 상자들)
    h = sum(x.h for x in 상자들) + 100 * 배 * (len(상자들) - 1)
    return _상자(w, h, 상자들[0].b)


def _분수(위, 아래, 배):
    x = _상자(max(위.w, 아래.w) + 500 * 배, 위.h + 아래.h + 300 * 배, 위.h + 510 * 배, 묶=True)
    return x


def _첨자(r, 바탕, k, 배, 곧게):
    """바탕에 ^ / _ 를 단다(뒤따르는 반대쪽 첨자까지)."""
    작 = 배 * _첨자배 if 배 >= 1 else 배 * 0.55
    위 = 아래 = None
    while k:
        x = _묶음(r, 작, 곧게)
        if k == "^":
            위 = x
        else:
            아래 = x
        k = _첨자들(r)
    w = 바탕.w + max(위.w if 위 else 0.0, 아래.w if 아래 else 0.0)
    꼭대기, 바닥 = 0.0, 바탕.h
    b = 바탕.b
    if 위 is not None:
        # 위첨자는 **바닥**을 바탕 꼭대기에서 494 아래에 맞춘다(분수가 올라가도 바닥은 그대로)
        선 = (494.6 * 배 if 배 >= 1 else 229 * 배 / _첨자배) - (위.h - 위.b)
        꼭대기 = min(꼭대기, 선 - 위.b)
        바닥 = max(바닥, 선 + (위.h - 위.b))
    if 아래 is not None:
        # 아래첨자는 **꼭대기**를 바탕 바닥에서 481 위에 맞춘다
        선 = 바탕.h - 481 * 배 + 아래.b
        꼭대기 = min(꼭대기, 선 - 아래.b)
        바닥 = max(바닥, 선 + (아래.h - 아래.b))
    x = _상자(w, 바닥 - 꼭대기, b - 꼭대기, "F" if 바탕.갈래 == "F" else
             (")" if 바탕.갈래 == ")" else "o"))
    x.첨자뒤 = 바탕.갈래 != "F"
    if 위 is not None and 바탕.기울 and (바탕.글 or "").isupper():
        x.틈 = 150 * 배
    return x


# ────────────────────────────────────── 밖으로
def 크기(script, 기준크기=기준):
    """(폭, 높이, 기준선%): HWPUNIT·정수. 기준크기는 수식 baseUnit."""
    try:
        x = _목록(_읽개(_자르기(script or "")), 1.0, False)
    except Exception:                          # noqa: BLE001 (못 읽는 스크립트는 글자 수로 어림)
        n = len(script or "")
        x = _상자(n * 525, _줄높, _줄선)
    배 = 기준크기 / 기준
    w = max(0, int(round((x.w + x.틈) * 배)))
    h = max(int(round(_줄높 * 배)), int(round(x.h * 배)))
    b = x.b * 배
    선 = int(round(100.0 * b / h)) if h else 86
    return w, h, max(1, min(99, 선))


def _대조(모음):
    """모음(json: [{s, w, h, bl}, …])과 대조해 오차 분포를 찍는다."""
    import json
    자료 = json.load(open(모음, encoding="utf-8"))
    if isinstance(자료, dict):
        자료 = list(자료.values())
    폭오차, 높오차, 선오차, 나쁨 = [], [], [], []
    for d in 자료:
        if not d.get("w"):
            continue
        w, h, b = 크기(d["s"])
        e = (w - d["w"]) / d["w"]
        폭오차.append(abs(e))
        높오차.append(abs(h - d["h"]) / d["h"])
        선오차.append(abs(b - d["bl"]))
        나쁨.append((abs(e), d["s"], d["w"], w, d["h"], h))
    폭오차.sort()
    n = len(폭오차)

    def 몫(v, a):
        return sum(1 for x in v if x <= a) / len(v)
    print(f"{n}개 · 폭 1% 안 {몫(폭오차, .01):.1%} · 3% 안 {몫(폭오차, .03):.1%} · 10% 안 {몫(폭오차, .10):.1%}")
    print(f"높이 3% 안 {몫(높오차, .03):.1%} · 기준선 2%p 안 {몫(선오차, 2):.1%}")
    return sorted(나쁨, reverse=True)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "--대조":
        for 줄 in _대조(sys.argv[2])[:int(sys.argv[3]) if len(sys.argv) > 3 else 0]:
            print(줄)
    else:
        for s in sys.argv[1:]:
            print(s, 크기(s))
