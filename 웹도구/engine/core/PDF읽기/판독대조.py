# -*- coding: utf-8 -*-
"""판독 결과를 칸 단위로 대조한다."""
from __future__ import annotations
import re

# ───────────────────────────────────────────── 칸 · 같은 값
_공백명령 = re.compile(r"\\[,;:! ]|\\(?:quad|qquad|displaystyle|limits|left|right|big|Big|bigg|Bigg)(?![a-zA-Z])")
_바꿈 = (("\\dfrac", "\\frac"), ("\\tfrac", "\\frac"), ("\\leq", "\\le"), ("\\geq", "\\ge"), ("\\neq", "\\ne"),
       ("\\lbrace", "\\{"), ("\\rbrace", "\\}"), ("\\to", "\\rightarrow"), ("−", "-"), ("，", ","))


def 열쇠(v) -> str:
    """뜻이 같은 표기를 한 꼴로. 숫자는 숫자 글자로(4 와 4.0 은 같다)."""
    if v is None:
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(int(v)) if float(v).is_integer() else str(v)
    s = str(v)
    for a, b in _바꿈:
        s = s.replace(a, b)
    s = "\x00".join(_공백명령.sub("", t) for t in s.split("\\\\"))   # 행 바꿈 \\ 뒤 공백을 `\ ` 로 먹지 않게
    s = re.sub(r"[\s$~]", "", s).replace("\x00", "\\\\")
    s = re.sub(r"([\^_])\{([^{}\\])\}", r"\1\2", s)     # x^{2} = x^2
    s = re.sub(r"\\(?:mathrm|text|operatorname)\{([^{}]*)\}", r"\1", s)
    s = s.rstrip(".")
    try:                                                # 배점 "4" · "4점" · 4.0
        f = float(s.rstrip("점"))
        return str(int(f)) if f.is_integer() else str(f)
    except ValueError:
        return s


def 같은값(가, 나) -> bool:
    return 열쇠(가) == 열쇠(나)


def 번호(no) -> str:
    """"06" = "6"."""
    s = str(no if no is not None else "").strip().rstrip(".")
    return str(int(s)) if s.isdigit() else s


def 칸들(문항: dict, 해설도: bool = True) -> list[tuple[str, object]]:
    """대조할 칸. 배점·발문·보기 항목·선지 항목·정답(·풀이). 그림 설명·uncertain·질문은 안 본다."""
    out = [("points", 문항.get("points")), ("stem", 문항.get("stem"))]
    out += [(f"boxed[{i}]", v) for i, v in enumerate(문항.get("boxed") or [])]
    out += [(f"choices[{i}]", v) for i, v in enumerate(문항.get("choices") or [])]
    out.append(("answer", 문항.get("answer")))
    if 해설도:
        out.append(("solution", 문항.get("solution")))
    return out


def 문항대조(기준: dict, 대상: dict) -> list[dict]:
    """다른 칸 [{"칸", "기준", "대상"}]. 목록 칸은 자리끼리, 한쪽에만 있는 자리도 다른 칸."""
    가 = dict(칸들(기준))
    나 = dict(칸들(대상))
    out = []
    for 칸 in list(가) + [k for k in 나 if k not in 가]:
        a, b = 가.get(칸), 나.get(칸)
        if 칸 == "solution" and not 열쇠(a) and not 열쇠(b):
            continue
        if not 같은값(a, b):
            out.append({"칸": 칸, "기준": a, "대상": b})
    return out


def 쪽대조(기준: dict, 대상: dict | None, 해설도: bool = True) -> tuple[int, list[dict]]:
    """(전체 칸 수, 다른 칸 [{"no", "칸", "기준", "대상"}]). 전체는 기준 쪽 칸 수.
    기준에 있는데 대상에 없는 문항은 칸 전부, 대상에만 있는 문항은 "문항" 한 칸으로 센다."""
    기준문항 = [p for p in (기준 or {}).get("problems", [])]
    대상문항 = {번호(p.get("no")): p for p in (대상 or {}).get("problems", [])}
    전체, 다름 = 0, []
    본 = set()
    for p in 기준문항:
        n = 번호(p.get("no"))
        본.add(n)
        칸 = [(k, v) for k, v in 칸들(p, 해설도) if not (k == "solution" and not 열쇠(v))]
        전체 += len(칸)
        q = 대상문항.get(n)
        if q is None:
            다름 += [{"no": n, "칸": k, "기준": v, "대상": None} for k, v in 칸]
            continue
        다름 += [{"no": n, **d} for d in 문항대조(p, q) if 해설도 or d["칸"] != "solution"]
    for n in 대상문항:
        if n not in 본:
            전체 += 1
            다름.append({"no": n, "칸": "문항", "기준": None, "대상": "(정답에 없는 문항)"})
    return 전체, 다름
