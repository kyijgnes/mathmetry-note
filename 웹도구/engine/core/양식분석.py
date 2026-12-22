# -*- coding: utf-8 -*-
r"""사용자 양식 hwpx 를 읽어 **문항이 들어갈 자리와 쓸 모양**을 정한다."""
from __future__ import annotations

import json
import re
import zipfile

_빈글자 = "4294967295"                 # 번호 정의의 charPrIDRef: 「문단 첫 글자를 따름」
_번호머리 = re.compile(r"^\s*(\d{1,3})\s*([.．)])(?!\d)")     # `1.28` 같은 소수는 번호가 아니다
질문칸들 = ("견본시작", "견본끝", "글자.본문", "글자.번호", "글자.선지", "글자.보기", "글자.해설",
         "문단.문항", "문단.해설", "번호형식", "문항사이빈줄")
_정수칸 = {k for k in 질문칸들 if k != "번호형식"}
채울칸들 = ("시험명", "학년도", "대학", "전형", "과목")


# ───────────────────────────────────────────── 읽기
def 읽기(hwpx: str) -> tuple[str, str]:
    with zipfile.ZipFile(hwpx) as z:
        return (z.read("Contents/section0.xml").decode("utf-8"),
                z.read("Contents/header.xml").decode("utf-8"))


def 덩이들(xml: str, 태그: str) -> list[tuple[int, int]]:
    """`<태그 …>…</태그>` 의 맨 바깥 덩이 자리들(같은 태그가 안에 또 있어도 깊이로 센다)."""
    out, 깊이, 시작 = [], 0, 0
    for m in re.finditer(r"<%s(?=[\s>/])[^>]*?(/?)>|</%s>" % (태그, 태그), xml):
        if m.group(0).startswith("</"):
            깊이 -= 1
            if 깊이 == 0:
                out.append((시작, m.end()))
        elif m.group(1):                       # 빈 태그
            if 깊이 == 0:
                out.append((m.start(), m.end()))
        else:
            if 깊이 == 0:
                시작 = m.start()
            깊이 += 1
    return out


def 표밖(xml: str, 자리들: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """표(`hp:tbl`) 안에 든 것을 뺀 자리들."""
    표 = 덩이들(xml, "hp:tbl")
    return [(a, b) for a, b in 자리들 if not any(s <= a < e for s, e in 표)]


def 조종들(문단: str) -> list[str]:
    """문단에 직접 달린(표 안 아닌) 구역 설정·조종(단·머리말·쪽 번호 …) XML 들, 나온 차례대로."""
    자리 = 표밖(문단, 덩이들(문단, "hp:secPr") + 덩이들(문단, "hp:ctrl"))
    return [문단[a:b] for a, b in sorted(자리)]


def 단조종(조각: str) -> bool:
    return "<hp:colPr" in 조각 and "<hp:header" not in 조각 and "<hp:footer" not in 조각


# ───────────────────────────────────────────── header 조회
def _한(hdr: str, 태그: str, i) -> str:
    m = re.search(r'<hh:%s id="%s"[^>]*/>' % (태그, i), hdr)
    if m:
        return m.group(0)
    m = re.search(r'<hh:%s id="%s"[^>]*?(?<!/)>.*?</hh:%s>' % (태그, i, 태그), hdr, re.S)
    return m.group(0) if m else ""


def 있나(hdr: str, 태그: str, i) -> bool:
    return i is not None and bool(re.search(r'<hh:%s id="%s"[\s>/]' % (태그, i), hdr))


def 글꼴이름(hdr: str, lang: str, fid) -> str:
    m = re.search(r'<hh:fontface lang="%s"[^>]*>(.*?)</hh:fontface>' % lang, hdr, re.S)
    if m:
        f = re.search(r'<hh:font id="%s" face="([^"]*)"' % fid, m.group(1))
        if f:
            return f.group(1)
    return ""


def 글자값(hdr: str, i) -> dict:
    x = _한(hdr, "charPr", i)
    if not x:
        return {}
    키 = int(re.search(r'height="(\d+)"', x).group(1)) / 100.0
    ref = re.search(r"<hh:fontRef ([^>]*)/>", x)
    refs = dict(re.findall(r'(\w+)="(\d+)"', ref.group(1))) if ref else {}
    색 = re.search(r'textColor="([^"]*)"', x)
    return {"id": int(i), "pt": 키, "한글": 글꼴이름(hdr, "HANGUL", refs.get("hangul", "0")),
            "영문": 글꼴이름(hdr, "LATIN", refs.get("latin", "0")), "굵게": "<hh:bold/>" in x,
            "색": 색.group(1) if 색 else ""}


def 번호정의(hdr: str, i) -> dict:
    x = _한(hdr, "numbering", i)
    m = re.search(r'<hh:paraHead\b[^>]*level="1"[^>]*?(?:/>|>(.*?)</hh:paraHead>)', x, re.S) if x else None
    if not m:
        return {}
    c = re.search(r'charPrIDRef="(\d+)"', m.group(0))
    return {"형식": m.group(1) or "", "글자": None if not c or c.group(1) == _빈글자 else int(c.group(1))}


def 문단값(hdr: str, i) -> dict:
    x = _한(hdr, "paraPr", i)
    if not x:
        return {}
    # 한글은 여백을 두 벌 적는다(HwpUnitChar 갈래가 실제 값). 앞 갈래를 읽는다.
    앞 = x.split("<hp:default>", 1)[0]
    v = lambda k: int((re.search(r'<hc:%s value="(-?\d+)"' % k, 앞) or [0, 0])[1]) / 100.0   # noqa: E731
    줄 = re.search(r'<hh:lineSpacing type="(\w+)" value="(\d+)"', x)
    머리 = re.search(r'<hh:heading type="(\w+)" idRef="(\d+)"', x)
    정렬 = re.search(r'<hh:align horizontal="(\w+)"', x)
    return {"id": int(i), "왼": v("left"), "들여쓰기": v("intent"), "위": v("prev"), "아래": v("next"),
            "줄간격": (줄.group(1), int(줄.group(2))) if 줄 else ("PERCENT", 160),
            "정렬": 정렬.group(1) if 정렬 else "LEFT",
            "번호": int(머리.group(2)) if 머리 and 머리.group(1) == "NUMBER" else None}


# ───────────────────────────────────────────── 문단 표
def _런들(문단: str) -> list[tuple[str, str]]:
    """[(charPr, 보이는 글)]: 표를 걷어 낸 뒤 run 마다."""
    for a, b in reversed(덩이들(문단, "hp:tbl")):
        문단 = 문단[:a] + 문단[b:]
    out = []
    for a, b in 덩이들(문단, "hp:run"):
        r = 문단[a:b]
        c = re.match(r'<hp:run\b[^>]*charPrIDRef="(\d+)"', r)
        속 = re.sub(r"<hp:equation\b.*?</hp:equation>", "▣", r, flags=re.S)
        for s, e in reversed(덩이들(속, "hp:ctrl") + 덩이들(속, "hp:secPr")):
            속 = 속[:s] + 속[e:]
        글 = "".join(re.findall(r"<hp:t(?:\s[^>]*)?>(.*?)</hp:t>", 속, re.S))
        글 = re.sub(r"<hp:tab\b[^>]*/>", "\t", 글)
        글 = re.sub(r"<[^>]+>", "", 글)
        out.append((c.group(1) if c else "0", 글))
    return out


def 글들(xml: str) -> list[str]:
    """XML 조각의 `<hp:t>` 글들(태그·탭을 걷은 보이는 글), 나온 차례대로."""
    out = []
    for m in re.finditer(r"<hp:t(?:\s[^>]*)?>(.*?)</hp:t>", xml, re.S):
        글 = re.sub(r"<[^>]+>", "", m.group(1))
        out.append(글.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
    return out


def _표글(표xml: str) -> str:
    """표 하나의 칸 글을 ` | ` 로 이어서."""
    칸들 = []
    for a, b in 덩이들(표xml, "hp:tc"):
        글 = "".join(글들(표xml[a:b])).strip()
        if 글:
            칸들.append(글)
    return " | ".join(칸들)


def 문단표(sec: str, hdr: str) -> list[dict]:
    import 후처리 as A
    out = []
    for k, (a, b) in enumerate(A.문단들(sec)):
        p = sec[a:b]
        머리 = re.match(r"<hp:p\b[^>]*>", p).group(0)
        pp = re.search(r'paraPrIDRef="(\d+)"', 머리)
        st = re.search(r'styleIDRef="(\d+)"', 머리)
        런 = _런들(p)
        글 = "".join(g for _, g in 런)
        조 = 조종들(p)
        표들 = 덩이들(p, "hp:tbl")                  # 맨 바깥 표들(표밖 으로 거르면 표 자신까지 빠진다)
        개체 = []
        if any("<hp:secPr" in x for x in 조):
            개체.append("구역설정")
        for x in 조:
            if "<hp:colPr" in x:
                n = re.search(r'colCount="(\d+)"', x)
                개체.append(f"단{n.group(1) if n else '?'}")
            for 이름, 말 in (("header", "머리말"), ("footer", "꼬리말"), ("pageNum", "쪽번호"),
                           ("masterPage", "바탕쪽"), ("autoNum", "자동번호"), ("fieldBegin", "누름틀")):
                if f"<hp:{이름}" in x and 말 not in 개체:
                    개체.append(말)
        for s, e in 표들:
            t = p[s:e]
            r, c = re.search(r'rowCnt="(\d+)"', t), re.search(r'colCnt="(\d+)"', t)
            개체.append(f"표{r.group(1) if r else '?'}x{c.group(1) if c else '?'}"
                      + ("(글자처럼)" if re.search(r'<hp:pos treatAsChar="1"', t) else ""))
        그림 = len(표밖(p, 덩이들(p, "hp:pic")))
        if 그림:
            개체.append(f"그림{그림}")
        수식 = p.count("<hp:equation")
        if 수식:
            개체.append(f"수식{수식}")
        if 'pageBreak="1"' in 머리:
            개체.append("쪽나눔")
        if 'columnBreak="1"' in 머리:
            개체.append("단나눔")
        pv = 문단값(hdr, pp.group(1) if pp else 0)
        번호 = 번호정의(hdr, pv["번호"]) if pv.get("번호") is not None else {}
        out.append({"i": k, "a": a, "b": b, "문단": int(pp.group(1)) if pp else 0,
                    "스타일": int(st.group(1)) if st else 0, "런": 런, "글": 글,
                    "표글": " / ".join(x for x in (_표글(p[s:e]) for s, e in 표들) if x),
                    "조종글": " / ".join(x for x in (" ".join(g for g in 글들(c) if g.strip()) for c in 조
                                                   if re.search(r"<hp:(header|footer|masterPage)\b", c)) if x),
                    "빔": not 글.strip() and not 표들 and not 그림 and not 수식,
                    "개체": 개체, "번호": 번호.get("형식") if 번호 else None,
                    "번호글자": 번호.get("글자") if 번호 else None,
                    "글번호": bool(_번호머리.match(글.replace("▣", "x")))})
    return out


# ───────────────────────────────────────────── AI 분석
_N = {"anyOf": [{"type": "integer"}, {"type": "null"}]}
스키마 = {
    "type": "object",
    "properties": {
        "가능": {"type": "boolean"},
        "까닭": {"type": "string"},
        "머리": {"type": "string"},
        "견본시작": {"type": "integer"},
        "견본끝": {"type": "integer"},
        "글자": {"type": "object",
               "properties": {k: _N for k in ("본문", "번호", "선지", "보기", "해설")},
               "required": ["본문", "번호", "선지", "보기", "해설"], "additionalProperties": False},
        "문단": {"type": "object", "properties": {"문항": _N, "해설": _N},
               "required": ["문항", "해설"], "additionalProperties": False},
        "번호형식": {"type": "string"},
        "문항사이빈줄": {"type": "integer"},
        "채울칸": {"type": "array", "items": {
            "type": "object",
            "properties": {"칸": {"type": "string", "enum": list(채울칸들)}, "문단": {"type": "integer"},
                           "글": {"type": "string"}},
            "required": ["칸", "문단", "글"], "additionalProperties": False}},
        "질문": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "칸": {"type": "string", "enum": list(질문칸들)},
                "물음": {"type": "string"},
                "선택지": {"type": "array", "items": {
                    "type": "object", "properties": {"말": {"type": "string"}, "값": {"type": "string"}},
                    "required": ["말", "값"], "additionalProperties": False}},
                "직접입력": {"type": "boolean"},
            },
            "required": ["id", "칸", "물음", "선택지", "직접입력"],
            "additionalProperties": False,
        }},
    },
    "required": ["가능", "까닭", "머리", "견본시작", "견본끝", "글자", "문단", "번호형식", "문항사이빈줄", "채울칸",
                 "질문"],
    "additionalProperties": False,
}


# ───────────────────────────────────────────── 고르기·바로잡기
def _보이는값(칸: str, 값, hdr: str, 표: list[dict] | None):
    """질문 칸에 그 값을 넣었을 때 **결과에 보이는 것**. 둘이 같으면 그 선택지들은 결과가 같다."""
    if 칸 in _정수칸:
        m = re.search(r"-?\d+", str(값 if 값 is not None else ""))
        값 = int(m.group(0)) if m else None
    if 값 is None:
        return None
    if 칸.startswith("글자."):
        v = 글자값(hdr, 값)
        return tuple(sorted((k, x) for k, x in v.items() if k != "id")) if v else ("없음", 값)
    if 칸.startswith("문단."):
        v = 문단값(hdr, 값)
        return tuple(sorted((k, x) for k, x in v.items() if k != "id")) if v else ("없음", 값)
    if 칸 in ("견본시작", "견본끝") and 표:
        # 범위 끝이 빈 문단(개체 없음)만 넘나들면 지우는 글이 같다: 빈 문단이 아닌 첫 자리로 모은다
        n = len(표)
        i = max(0, min(int(값), n))
        if 칸 == "견본끝":
            while i > 0 and 표[i - 1]["빔"] and not 표[i - 1]["개체"]:
                i -= 1
        else:
            while i < n and 표[i]["빔"] and not 표[i]["개체"]:
                i += 1
        return i
    return str(값).strip()


def 쓸모있는질문(q: dict, hdr: str, 표: list[dict] | None) -> bool:
    """선택지마다 결과가 눈에 띄게 달라지는 질문인가. 아니면(빈 줄만 다른 범위, 모양이 같은 글자모양 등) 묻지 않는다."""
    if q.get("직접입력") and q.get("칸") == "문항사이빈줄":
        return True
    값들 = {_보이는값(q["칸"], c.get("값"), hdr, 표) for c in q.get("선택지") or []}
    return len(값들) >= 2


def _채울칸바로잡기(채울: list, sec: str | None, s: int, e: int, n: int) -> list[dict]:
    """채울 칸: 정해진 칸 이름 · 견본 밖 문단 · 그 문단 글에 실제로 있는 글만 남긴다(칸마다 하나)."""
    문 = None
    if sec is not None:
        import 후처리 as A
        문 = A.문단들(sec)
    out, 본 = [], set()
    for c in 채울 or []:
        try:
            칸, i, 글 = c.get("칸"), int(c.get("문단")), str(c.get("글") or "")
        except (TypeError, ValueError):
            continue
        if 칸 not in 채울칸들 or 칸 in 본 or not 글.strip() or not 0 <= i < n or s <= i < e:
            continue
        if 문 is not None and not any(글 in x for x in 글들(sec[문[i][0]:문[i][1]])):
            continue
        본.add(칸)
        out.append({"칸": 칸, "문단": i, "글": 글})
    return out


def 바로잡기(틀: dict, 기계: dict, hdr: str, n: int, 표: list[dict] | None = None,
          sec: str | None = None) -> dict:
    """AI 가 준 틀을 문서에 맞게 바로잡는다: 범위는 문단 수 안, 없는 id 는 기계 값으로.

    표(문단표)를 주면 결과가 안 달라지는 질문을 걸러 내고, sec 를 주면 채울 칸이 그 문단에 정말 있는지 본다.
    """
    t = json.loads(json.dumps(틀))
    for k in ("견본시작", "견본끝", "문항사이빈줄", "번호형식", "가능", "까닭", "머리"):
        t.setdefault(k, 기계.get(k))
    t["견본시작"] = max(0, min(int(t["견본시작"]), n))
    t["견본끝"] = max(t["견본시작"], min(int(t["견본끝"]), n))
    t["문항사이빈줄"] = max(0, min(int(t["문항사이빈줄"] or 0), 20))
    if not re.search(r"\^\d", str(t.get("번호형식") or "")):
        t["번호형식"] = 기계.get("번호형식") or "^1."
    for 칸, 태그 in (("글자", "charPr"), ("문단", "paraPr")):
        t[칸] = dict(t.get(칸) or {})
        for k, 기v in (기계.get(칸) or {}).items():
            v = t[칸].get(k)
            if not 있나(hdr, 태그, v):
                t[칸][k] = 기v if 있나(hdr, 태그, 기v) else None
    t["질문"] = [dict(q, 답=q.get("답")) for q in (t.get("질문") or []) if q.get("칸") in 질문칸들
                 and (표 is None or 쓸모있는질문(q, hdr, 표))]
    채울 = t["채울칸"] if "채울칸" in t else 기계.get("채울칸")
    t["채울칸"] = _채울칸바로잡기(채울, sec, t["견본시작"], t["견본끝"], n)
    return t


def 칸넣기(틀: dict, 칸: str, 값) -> None:
    """`글자.본문` 같은 칸 이름에 값을 넣는다. 정수 칸은 정수로(빈 값은 null)."""
    if 칸 in _정수칸:
        s = str(값).strip() if 값 is not None else ""
        m = re.search(r"-?\d+", s)
        값 = int(m.group(0)) if m else None
    if "." in 칸:
        a, b = 칸.split(".", 1)
        틀.setdefault(a, {})[b] = 값
    else:
        틀[칸] = 값


# ───────────────────────────────────────────── 프로필 숫자
def 프로필값(hwpx: str, 틀: dict) -> dict:
    """틀이 가리키는 글자·문단모양에서 양식 프로필의 숫자 칸을 읽는다(양식요약·지면 값에 쓴다)."""
    _, hdr = 읽기(hwpx)
    out = {}
    본 = 글자값(hdr, 틀["글자"].get("본문")) if 틀["글자"].get("본문") is not None else {}
    번 = 글자값(hdr, 틀["글자"].get("번호")) if 틀["글자"].get("번호") is not None else {}
    if 본:
        out["본문글꼴"] = [본["한글"] or "나눔명조", 본["영문"] or 본["한글"] or "Times New Roman"]
        out["본문pt"] = 본["pt"]
    번 = 번 or 본
    if 번:
        out["번호글꼴"] = 번["한글"] or "나눔고딕"
        out["번호pt"] = 번["pt"]
        out["번호굵게"] = 번["굵게"]
    if 틀["문단"].get("문항") is not None:
        p = 문단값(hdr, 틀["문단"]["문항"])
        if p:
            if p["줄간격"][0] == "PERCENT":
                out["줄간격"] = p["줄간격"][1]
            if p["들여쓰기"] < -5:                 # 양식이 잡아 둔 내어쓰기(번호 자리)
                out["내어쓰기"] = round(-p["들여쓰기"], 1)
    out["문항사이빈줄"] = int(틀.get("문항사이빈줄") or 0)
    out["번호형식"] = 틀.get("번호형식") or "^1."
    out["채울칸"] = list(틀.get("채울칸") or [])
    return out
