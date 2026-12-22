# -*- coding: utf-8 -*-
r"""해설 hwpx → 풀이줄."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import 경로  # noqa: E402,F401
import hwp수식2latex as 역  # noqa: E402

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"

_그림개체 = {"pic", "ole", "container", "rect", "ellipse", "line", "polygon", "curve", "arc", "chart",
          "connectLine", "textart", "video"}
_원문자 = "①②③④⑤⑥⑦⑧⑨⑩"
_갈래식 = re.compile(r"\s*(?:\(?(?:i{1,3}|iv|vi{0,3}|ix|x)\)|\(\d{1,2}\)|\d{1,2}\)|\([가-하]\)|[가-하]\)"
                  r"|[ㄱ-ㅎ]\s*[.)]|[①-⑩]|[Cc]ase\s*\d|\[\d{1,2}\])")
_결론식 = re.compile(r"\s*(?:∴|\$\s*\\therefore)")
_정답식 = re.compile(r"\s*\[?정답\]?\s*[:：]?")
_묶음식 = re.compile(r"\$\\left\.\s*\\begin\{matrix\}(.*?)\\end\{matrix\}\s*\\right\\\}(.*)\$", re.S)
# 왼묶음(`파이프라인.왼묶음수식`): (앞 줄 식) \left( · \left[ · \left\{ 세로 쌓기 \right.
_왼묶음식 = re.compile(r"\$(.*?)\\left(\(|\[|\\\{)\s*\\begin\{matrix\}(.*?)\\end\{matrix\}\s*\\right\.\s*\$", re.S)
_수식안글 = re.compile(r"\\text\s*\{([^{}]*)\}")


def 수식글풀기(tex: str) -> str:
    """수식 안 글(`\\text{미분}`)이 든 tex → 줄 글(`$a$ 미분 $b$`). 글이 없으면 `$tex$`."""
    out, k = [], 0
    for m in _수식안글.finditer(tex):
        if tex[k:m.start()].strip():
            out.append("$" + tex[k:m.start()].strip() + "$")
        if m.group(1).strip():
            out.append(m.group(1).strip())
        k = m.end()
    if tex[k:].strip():
        out.append("$" + tex[k:].strip() + "$")
    return " ".join(out)
주석덧pt = 1.0                      # `파이프라인.주석덧pt` 와 같은 값: 메모 문단만 두 글자에 1pt 더 들인다


# ───────────────────────────────────────────── 머리(header.xml)
class _머리:
    """문단모양 → (왼쪽 여백 pt, 번호 (numbering id, 단계) | None), 글자모양 → (크기 pt, 굵게), 번호 정의."""

    def __init__(self, hdr: str, 그림=None):
        self.문단, self.글자, self.번호틀 = {}, {}, {}
        self.그림 = 그림                      # 그림 개체 요소 → {"그림파일", "그림크기"} | None
        if not hdr:
            return
        r = ET.fromstring(hdr)
        for p in r.iter(HH + "paraPr"):
            왼 = 0.0
            case = p.find(f".//{HP}case")
            틀 = case if case is not None else p
            m = 틀.find(f".//{HH}margin")
            if m is not None:
                e = m.find(HC + "left")
                if e is not None:
                    왼 = int(e.get("value", "0")) / 100
            h = p.find(HH + "heading")
            번 = None
            if h is not None and h.get("type") == "NUMBER":
                번 = (h.get("idRef"), int(h.get("level", "0")))
            self.문단[p.get("id")] = (왼, 번)
        for c in r.iter(HH + "charPr"):
            self.글자[c.get("id")] = (int(c.get("height", "1000")) / 100, c.find(HH + "bold") is not None)
        for n in r.iter(HH + "numbering"):
            머리들 = {}
            for ph in n.iter(HH + "paraHead"):
                머리들[int(ph.get("level", "1"))] = (int(ph.get("start", "1")), ph.get("numFormat", "DIGIT"),
                                                     ph.text or "")
            self.번호틀[n.get("id")] = 머리들


def _번호글(n: int, 꼴: str) -> str:
    if 꼴 == "CIRCLED_DIGIT" and 1 <= n <= 10:
        return _원문자[n - 1]
    if 꼴 == "HANGUL_SYLLABLE" and 1 <= n <= 14:
        return "가나다라마바사아자차카타파하"[n - 1]
    if 꼴 == "HANGUL_JAMO" and 1 <= n <= 14:
        return "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"[n - 1]
    if 꼴 == "LATIN_SMALL" and 1 <= n <= 26:
        return chr(96 + n)
    if 꼴 == "LATIN_CAPITAL" and 1 <= n <= 26:
        return chr(64 + n)
    if 꼴 in ("ROMAN_SMALL", "ROMAN_CAPITAL") and 1 <= n <= 10:
        r = "i ii iii iv v vi vii viii ix x".split()[n - 1]
        return r if 꼴 == "ROMAN_SMALL" else r.upper()
    return str(n)


# ───────────────────────────────────────────── 문단 → 조각
def _수식(e) -> str:
    s = e.find(HP + "script")
    tex = 역.변환(s.text or "") if s is not None else ""
    return tex.strip()


def _조각들(p, 머리: _머리) -> list[tuple]:
    """문단 하나 → [("t", 글) | ("x", latex) | ("줄",) | ("탭",) | ("표", [칸 문단 조각들…]) | ("그림", 글)]
    과 글자 크기 목록(제목 가리기용)."""
    out, 크기 = [], []
    for run in p.findall(HP + "run"):
        c = 머리.글자.get(run.get("charPrIDRef"), (10.0, False))
        for e in run:
            태그 = e.tag.split("}")[-1]
            if 태그 == "t":
                if e.text:
                    out.append(("t", e.text))
                    크기.append((c, len(e.text)))
                for k in e:
                    kt = k.tag.split("}")[-1]
                    if kt == "lineBreak":
                        out.append(("줄",))
                    elif kt == "tab":
                        out.append(("탭",))
                    elif kt in ("fwSpace", "nbSpace"):
                        out.append(("t", " "))
                    if k.tail:
                        out.append(("t", k.tail))
                        크기.append((c, len(k.tail)))
            elif 태그 == "equation":
                tex = _수식(e)
                if tex:
                    out.append(("x", tex))
                    크기.append(((0.0, False), 1))
            elif 태그 == "tbl":
                행, 열 = int(e.get("rowCnt", "1")), int(e.get("colCnt", "1"))
                tc = e.find(f".//{HP}tc")
                if 행 == 1 and 열 == 1 and tc is not None and tc.get("name") == "답상자":
                    속 = [c for q in e.iter(HP + "p") for c in _조각들(q, 머리)[0]]   # 손필기 답 상자: 줄 안 글 그대로
                    out += 속
                    크기.append(((0.0, False), 1))
                elif 행 == 1 and 열 == 1:
                    칸 = [_조각들(q, 머리)[0] for q in e.iter(HP + "p")]
                    out.append(("표", 칸))
                else:
                    out.append(("그림", f"표 {행}×{열}"))
                크기.append(((0.0, False), 1))
            elif 태그 in _그림개체:
                설명 = e.find(HP + "shapeComment")
                글 = (설명.text or "").strip() if 설명 is not None else ""
                칸 = 머리.그림(e) if 머리.그림 else None
                out.append(("그림", 글 if 글 and "입니다" not in 글 else "그림", 칸) if 칸
                           else ("그림", 글 if 글 and "입니다" not in 글 else "그림"))
                크기.append(((0.0, False), 1))
    return out, 크기


def _글(조각들: list[tuple]) -> str:
    """조각 → 줄 글. 이어진 수식은 하나로, 탭은 빈칸 하나로."""
    out, 앞수식 = "", False
    for 조 in 조각들:
        if 조[0] == "x":
            if 앞수식 and out.endswith("$"):
                # `\therefore` + `a=…` 처럼 명령 뒤에 글자가 붙으면 `\thereforea` 가 되므로 한 칸 띄운다
                사이 = " " if re.search(r"\\[A-Za-z]+$", out[:-1]) and re.match(r"[A-Za-z]", 조[1]) else ""
                out = out[:-1] + 사이 + 조[1] + "$"
            else:
                out += "$" + 조[1] + "$"
            앞수식 = True
            continue
        if 조[0] == "t":
            if 조[1].strip():
                앞수식 = False
            out += 조[1]
        elif 조[0] == "탭":
            out += " "
    return re.sub(r"[ \t]{2,}", " ", out).strip()


# 괄호로 시작하는 글자 메모 `(홀, 짝)`·`(4, 5)`: 손필기는 이런 메모를 안 감싸므로 괄호가 메모의 일부다
_짝메모 = re.compile(r"\([^(),]{1,8}(?:,\s*[^(),]{1,8})+\)")


def _괄호줄(t: str) -> bool:
    """`$` 를 빼고 괄호로 시작해 괄호로 끝나는 줄(`파이프라인.괄호줄` 과 같은 판정)."""
    s = t.replace("$", "").strip()
    return s.startswith("(") and s.endswith(")")


def _수식으로시작(조각들) -> bool:
    for 조 in 조각들:
        if 조[0] == "t" and not 조[1].strip():
            continue
        return 조[0] == "x"
    return False


# ───────────────────────────────────────────── 역할
def 역할추정(text: str, kind: str = "본문") -> str:
    """글 → 역할(본문·갈래머리·덧말·강조·결론)."""
    if kind == "주석":
        return "덧말"
    if kind == "그림":
        return "본문"
    if _결론식.match(text):
        return "결론"
    if _정답식.match(text) and "정답" in text[:6]:
        return "강조"
    if _갈래식.match(text) and sum(text.count(c) for c in _원문자) < 2:    # 선지 줄(① … ②)은 갈래가 아니다
        return "갈래머리"
    return "본문"


def _새id(쓴: set) -> str:
    while True:
        i = "L" + secrets.token_hex(2)
        if i not in 쓴:
            쓴.add(i)
            return i


class _줄짓개:
    """줄 dict 를 쌓으며 갈래(머리 뒤 줄은 한 단계 더) 안팎을 센다."""

    def __init__(self):
        self.줄들, self.쓴, self.갈래, self.빈뒤 = [], set(), False, True

    def 끊기(self):
        self.갈래 = False
        self.빈뒤 = True

    def 더하기(self, text: str, kind: str, 자리: dict, 더들임: int = 0, 보기: bool = False, 추가: dict | None = None):
        """보기=True: 〈보기〉 상자 항목. `ㄱ.` 으로 시작해도 갈래가 아니다(본문, 놓인 자리보다 한 단계 더)."""
        text = text.strip()
        if not text:
            return
        n0, 빈뒤, self.빈뒤 = len(self.줄들), self.빈뒤, False
        try:
            self._더하기(text, kind, 자리, 더들임, 보기)
        finally:
            if len(self.줄들) > n0:
                self.줄들[-1]["_빈앞"] = 빈뒤              # 문항 가르기용(끝에서 지움)
                if 추가:
                    self.줄들[-1].update(추가)

    def _더하기(self, text: str, kind: str, 자리: dict, 더들임: int, 보기: bool):
        if 보기:
            self.줄들.append({
                "id": _새id(self.쓴), "쪽": 0, "kind": kind, "text": text, "to": None, "역할": "본문",
                "들여쓰기": (2 if self.갈래 else 0) + 더들임, "답상자": False, "원본자리": 자리, "출력": {}})
            return
        # 선지가 줄 나눔으로 두 줄에 걸치면(① ② ③ / ④ ⑤) 한 줄로
        앞 = self.줄들[-1] if self.줄들 else None
        if (kind == "본문" and 앞 is not None and 앞["kind"] == "본문" and text[0] in _원문자
                and 앞["원본자리"].get("문단") == 자리.get("문단") and 앞["원본자리"].get("칸") == 자리.get("칸")):
            쓴 = [c for c in 앞["text"] if c in _원문자]
            if 쓴 and _원문자.index(text[0]) == _원문자.index(쓴[-1]) + 1:
                앞["text"] += " " + text
                return
        역할 = 역할추정(text, kind)
        if 역할 in ("결론", "강조"):
            self.갈래, 들 = False, 0
        elif 역할 == "갈래머리":
            self.갈래, 들 = True, 1
        elif kind == "주석":
            들 = (2 if self.갈래 else 0) + 1
        else:
            들 = 2 if self.갈래 else 0
        self.줄들.append({
            "id": _새id(self.쓴), "쪽": 0, "kind": kind, "text": text, "to": None, "역할": 역할,
            "들여쓰기": 들 + 더들임, "답상자": 역할 == "강조", "원본자리": 자리, "출력": {}})


# ───────────────────────────────────────────── 문항 가르기
_머리점 = re.compile(r"\s*(\d{1,3})\s*\.(?=\s|$|[^\d])")
_머리괄호 = re.compile(r"\s*(\d{1,3})\s*\)")
_머리대괄호 = re.compile(r"\s*\[\s*(\d{1,3})\s*\]")
_머리번 = re.compile(r"\s*(?:문\s*)?(\d{1,3})\s*번(?=\s|$|[.:)])")


_여러칸표 = re.compile(r"표 (?:\d+×(?:[2-9]|\d{2,})|(?:[2-9]|\d{2,})×\d+)")


def _머리번호(줄: dict, 모양: re.Pattern) -> int | None:
    m = 모양.match(줄["text"])
    return int(m.group(1)) if m and 줄.get("kind") != "그림" else None


def 문항나누기(줄들: list[dict]) -> None:
    """모든 줄에 `문항`(번호 글)을 단다(제자리). 번호 틀이 있으면 틀 번호가 머리, 없으면 글 머리로 가른다.

    머리 글: `N.` · `[N]` · `N번` · `N)`(갈래 `1)` 과 헷갈려 머리가 둘 이상일 때만). 글 머리는 빈 줄 뒤(또는 첫 줄)에서
    시작하고 앞 번호보다 커야 한다(1 은 언제나 새 시작: 두 묶음이 이어진 파일). 머리가 하나도 없으면 `정답` 줄로
    가른다: 문항이 `정답` 으로 시작하면 정답 줄에서, 끝나면 정답 줄 다음 빈 줄 뒤에서. 그래도 없으면 한 문항(`1`).
    머리 앞에 있던 줄(제목 등)은 첫 문항에 붙고, 여러 칸 표(머리 정답표)는 뺀다. 머리 때문에 갈래머리로 읽힌 줄은 본문으로 되돌리고 그 갈래
    들여쓰기를 걷는다. 끝에서 임시 칸(`_빈앞`·`_틀번호`)을 지운다."""
    if not 줄들:
        return

    def 머리찾기(모양) -> list[tuple[int, int]]:
        out, 앞 = [], 0
        for i, z in enumerate(줄들):
            n = _머리번호(z, 모양)
            if n is None or z.get("역할") in ("결론", "강조") or not (z.get("_빈앞") or i == 0):
                continue
            if n == 1 or n > 앞:
                out.append((i, n))
                앞 = n
        return out

    머리들: list[tuple[int, int]] = []
    틀 = [(i, int(z["_틀번호"])) for i, z in enumerate(줄들) if z.get("_틀번호")]
    if 틀:
        머리들 = 틀
    else:
        for 모양, 최소 in ((_머리점, 1), (_머리대괄호, 1), (_머리번, 1), (_머리괄호, 2)):
            찾음 = 머리찾기(모양)
            if len(찾음) >= 최소:
                머리들 = 찾음
                break
    번호들: list[str] = []
    시작들: list[int] = []
    if 머리들:
        시작들 = [i for i, _ in 머리들]
        번호들 = [str(n) for _, n in 머리들]
    else:
        정답 = [i for i, z in enumerate(줄들) if z.get("역할") == "강조" and _정답식.match(z["text"])]
        if len(정답) >= 2:
            앞서 = all(i == 0 or 줄들[i].get("_빈앞") for i in 정답)
            if 앞서:
                시작들 = 정답
            else:                                              # 정답으로 끝나는 문항: 정답 줄 뒤 빈 줄 뒤에서 새로
                시작들 = [0] + [i + 1 for i in 정답[:-1] if i + 1 < len(줄들)]
                시작들 = [j for k, j in enumerate(시작들) if k == 0 or 줄들[j].get("_빈앞")]
            시작들 = sorted(set(시작들))
            if 시작들[0] != 0:
                시작들 = [0] + 시작들
            번호들 = [str(k + 1) for k in range(len(시작들))]
        else:
            시작들, 번호들 = [0], ["1"]
    if 머리들 and 시작들[0] > 0:                       # 첫 머리 앞의 여러 칸 표(해설지 머리 정답표)는 1번 것이 아니다
        앞표 = [i for i in range(시작들[0]) if 줄들[i].get("kind") == "그림" and _여러칸표.fullmatch(줄들[i]["text"])]
        for i in reversed(앞표):
            del 줄들[i]
        시작들 = [i - len(앞표) for i in 시작들]
    경계 = 시작들 + [len(줄들)]
    for k, (a, b) in enumerate(zip(경계, 경계[1:])):
        a0 = 0 if k == 0 else a
        for z in 줄들[a0:b]:
            z["문항"] = 번호들[k]
    # 머리가 갈래머리로 읽혔으면 본문으로, 그 갈래 들여쓰기 걷기
    for k, a in enumerate(시작들):
        z = 줄들[a]
        if z.get("역할") != "갈래머리":
            continue
        z["역할"], z["들여쓰기"] = "본문", max(0, z.get("들여쓰기", 1) - 1)
        for y in 줄들[a + 1:경계[k + 1]]:
            if y.get("_빈앞") or y.get("역할") in ("갈래머리", "결론", "강조"):
                break
            if y.get("들여쓰기", 0) >= 2:
                y["들여쓰기"] -= 2
    for z in 줄들:
        z.pop("_빈앞", None)
        z.pop("_틀번호", None)


# ───────────────────────────────────────────── hwpx
def _구역들(z: zipfile.ZipFile) -> list[str]:
    이름들 = [n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)]
    return sorted(이름들, key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[-1]).group(1)))


class _그림꺼내개:
    """hwpx 그림 개체 → `BinData` 그림을 PNG 로 작업 폴더 `그림/` 에 꺼내고 그림 줄 칸을 돌려준다.

    쪽폭 환산: 노트조판은 `그림크기[0] / 그림크기[2]` 를 노트 안폭에 곱해 그림 폭으로 쓴다. 해설 쪽에서 그림이 글 폭의
    r 배를 차지했으면 쪽폭 = 그림 px ÷ r. 같은 그림은 같은 파일(내용 해시)이라 여러 번 읽어도 늘지 않는다."""

    def __init__(self, z: zipfile.ZipFile, 작업폴더: str, 글폭hu: int):
        self.z, self.폴더, self.글폭 = z, os.path.abspath(작업폴더), max(1, 글폭hu)
        self.이름들 = {n.rsplit("/", 1)[-1].rsplit(".", 1)[0]: n for n in z.namelist() if n.startswith("BinData/")}

    def __call__(self, e) -> dict | None:
        img = e if e.tag == HC + "img" else e.find(f".//{HC}img")
        ref = img.get("binaryItemIDRef") if img is not None else None
        이름 = self.이름들.get(ref or "")
        if not 이름:
            return None
        try:
            from PIL import Image
            import io
            data = self.z.read(이름)
            with Image.open(io.BytesIO(data)) as im:
                im.load()
                im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
        except Exception:                                  # wmf·emf 등 못 여는 그림: 자리 글만
            return None
        상대 = "그림/해설_" + hashlib.sha1(data).hexdigest()[:10] + ".png"
        절대 = os.path.join(self.폴더, 상대)
        if not os.path.isfile(절대):
            os.makedirs(os.path.dirname(절대), exist_ok=True)
            im.save(절대)
        폭hu = 0
        for 태그 in ("curSz", "sz", "orgSz"):
            sz = e.find(HP + 태그) if e.tag != HC + "img" else None
            if sz is None:
                sz = e.find(f".//{HP}{태그}")
            if sz is not None and int(sz.get("width", "0") or 0) > 0:
                폭hu = int(sz.get("width"))
                break
        비율 = min(1.0, 폭hu / self.글폭) if 폭hu else 1.0
        return {"그림파일": 상대, "그림크기": [im.size[0], im.size[1], max(im.size[0], round(im.size[0] / 비율))]}


def _글폭(secs: list[str]) -> int:
    """첫 구역의 글 폭(hwpunit) = 쪽 폭 − 좌우 여백. 못 읽으면 A4 기본(42520)."""
    for sec in secs[:1]:
        m = re.search(r'<hp:pagePr\b[^>]*\bwidth="(\d+)"[^>]*>\s*<hp:margin\b([^>]*)/>', sec)
        if m:
            마 = dict(re.findall(r'(\w+)="(\d+)"', m.group(2)))
            return int(m.group(1)) - int(마.get("left", "0")) - int(마.get("right", "0"))
    return 42520


def 읽기(경로: str, 작업폴더: str | None = None) -> dict:
    """hwpx 파일 → 풀이줄 dict(`버전`·`원본`·`줄`·`질문`).

    작업폴더를 주면 그림 개체를 `<작업폴더>/그림/해설_*.png` 로 꺼내 그림 줄에 `그림파일`·`그림크기` 를 붙인다."""
    with zipfile.ZipFile(경로) as z:
        hdr = z.read("Contents/header.xml").decode("utf-8") if "Contents/header.xml" in z.namelist() else ""
        secs = [z.read(n).decode("utf-8") for n in _구역들(z)]
        그림 = _그림꺼내개(z, 작업폴더, _글폭(secs)) if 작업폴더 else None
        d = 구역읽기(secs, hdr, 그림)
    with open(경로, "rb") as f:
        sha1 = hashlib.sha1(f.read()).hexdigest()
    d["원본"] = {"종류": "hwpx", "파일": os.path.basename(경로), "sha1": sha1, **d["원본"]}
    return d


def 구역읽기(secs: list[str], hdr: str = "", 그림=None) -> dict:
    """section XML 들과 header XML → 풀이줄 dict(`원본` 은 제목만). 그림: 그림 개체 요소 → 그림 줄 칸 함수."""
    머리 = _머리(hdr, 그림)
    문단들 = []                                     # [(차례, 왼pt, 번호, 조각들, 글자크기들)]
    차례 = 0
    빈셈 = Counter()                                # 빈 문단(빈 줄)의 글자 크기: 본문 글자모양으로 짓는다
    for sec in secs:
        for p in ET.fromstring(sec).findall(HP + "p"):
            왼, 번 = 머리.문단.get(p.get("paraPrIDRef"), (0.0, None))
            조, 크기 = _조각들(p, 머리)
            문단들.append([차례, 왼, 번, 조, 크기, [차례]])
            run = p.find(HP + "run")
            if not 조 and run is not None and run.get("charPrIDRef") in 머리.글자:
                빈셈[머리.글자[run.get("charPrIDRef")][0]] += 1
            차례 += 1

    # 본문 글자 크기(가장 많이 쓴 것) · 들여쓰기 한 단계 = 본문 두 글자(파이프라인 주석 여백).
    # 첫 내용 문단(제목 후보)은 빼고 센다: 수식만 있는 쪽은 글자가 제목 두 글자뿐이라 제목 크기를 본문으로
    # 잡아 이어 줄을 못 붙였다. 글자가 없으면 빈 줄 크기로
    첫차례 = next((m[0] for m in 문단들 if _글(m[3])), None)
    셈, 첫셈 = Counter(), Counter()
    for 차, *_, 크기, _이음 in 문단들:
        for (pt, _굵), n in 크기:
            if pt:
                (첫셈 if 차 == 첫차례 else 셈)[pt] += n
    셈 = 셈 or 빈셈 or 첫셈
    본문pt = 셈.most_common(1)[0][0] if 셈 else 10.0
    바탕 = Counter(round(m[1], 1) for m in 문단들 if any(c[0] in "tx" for c in m[3])).most_common(1)
    바탕왼 = 바탕[0][0] if 바탕 else 0.0

    def 단계(왼):
        return max(0, round((왼 - 바탕왼) / (2 * 본문pt)))

    # 제목: 첫 내용 문단이 한 줄이고 본문보다 크고 굵은 글만이면
    제목 = ""
    첫 = next((m for m in 문단들 if _글(m[3])), None)
    if 첫 is not None and all(c[0] in ("t", "탭") for c in 첫[3]):
        글크기 = [c for c, n in 첫[4] if c[0]]
        if 글크기 and all(pt >= 1.2 * 본문pt and 굵 for pt, 굵 in 글크기):
            제목 = _글(첫[3])
            첫[3] = []

    # 이어 줄 붙이기: 딱 한 단계(본문 두 글자) 더 들여 쓴 문단이 수식으로 시작하면 앞 문단의 나뉜 수식.
    # 손필기 갈래 깊이는 세 글자씩 들이므로(`파이프라인.깊이칸`) 갈래 머리 뒤 줄은 이어 줄이 아니다
    합친 = []
    for m in 문단들:
        앞 = 합친[-1] if 합친 else None
        if (앞 is not None and m[3] and 앞[3] and _수식으로시작(m[3]) and abs(m[1] - 앞[1] - 2 * 본문pt) < 0.3
                and m[2] is None and 앞[3][-1][0] in ("t", "x")):
            앞[3] = 앞[3] + m[3]
            앞[5].append(m[0])
            continue
        합친.append(m)

    # 번호 세기
    번호셈: dict[tuple, int] = {}
    짓 = _줄짓개()
    대기 = None                                       # (묶인 줄 수, 결과 줄 차례): 결과를 다음 문단에 둔 묶음
    for 차례, 왼, 번, 조, _크기, 이음 in 합친:
        if not _글(조) and not any(c[0] in ("표", "그림") for c in 조):
            짓.끊기()                                 # 빈 줄: 갈래 끝
            continue
        머리글, 틀번호 = "", ""
        if 번 is not None:
            틀 = 머리.번호틀.get(번[0], {}).get(번[1] + 1)
            if 틀:
                시작, 꼴, 모양 = 틀
                k = 번호셈.get(번, 시작 - 1) + 1
                번호셈[번] = k
                머리글 = re.sub(r"\^\d", _번호글(k, 꼴), 모양).strip() + " "
                틀번호 = str(k) if 꼴 == "DIGIT" else ""
            짓.끊기()                                 # 새 문항: 갈래 끝
        줄수0 = len(짓.줄들)
        자리0 = {"문단": 차례} if len(이음) == 1 else {"문단": 차례, "이어": 이음[1:]}
        들 = 단계(왼)
        # 줄 나눔·표·그림에서 끊는다
        토막, 토막들 = [], []
        for c in 조:
            if c[0] == "줄":
                토막들.append(("글", 토막))
                토막 = []
            elif c[0] in ("표", "그림"):
                토막들.append(("글", 토막))
                토막들.append((c[0], c[1] if c[0] == "표" else (c[1], c[2] if len(c) > 2 else None)))
                토막 = []
            else:
                토막.append(c)
        토막들.append(("글", 토막))
        k = 0
        for 종, v in 토막들:
            자리 = dict(자리0, 토막=k) if len(토막들) > 1 else dict(자리0)
            if 종 == "표":
                for j, 칸 in enumerate(v):
                    짓.더하기(_글(칸), "본문", dict(자리, 칸=j), 더들임=1, 보기=True)
                    for 조 in 칸:                              # 상자 안 그림 개체도 그림 줄로
                        if 조[0] == "그림":
                            짓.더하기(조[1], "그림", dict(자리, 칸=j), 추가=조[2] if len(조) > 2 else None)
            elif 종 == "그림":
                짓.더하기(v[0], "그림", 자리, 추가=v[1])
            else:
                t = _글(v)
                if not t:
                    k += 1
                    continue
                if 머리글:
                    t, 머리글 = 머리글 + t, ""
                묶 = _묶음식.fullmatch(t) if len(토막들) == 1 else None
                왼묶 = _왼묶음식.fullmatch(t) if len(토막들) == 1 and not 묶 else None
                if 왼묶:
                    행들 = [r.strip() for r in 왼묶.group(3).split("\\\\") if r.strip()]
                    앞 = 왼묶.group(1).strip()
                    if re.fullmatch(r"\\Rightarrow|⇒", 앞) and 행들:     # 괄호 앞 ⇒ 만: 첫 행 머리(`파이프라인.왼묶음문단`)
                        행들[0], 앞 = 앞 + " " + 행들[0], ""
                    if 앞:
                        짓.더하기(수식글풀기(앞), "본문", dict(자리, 묶은줄=0), 더들임=들)
                    for j, r in enumerate(행들):
                        짓.더하기(수식글풀기(r), "본문", dict(자리, 묶은줄=j + bool(앞)), 더들임=들)
                    짓.줄들[len(짓.줄들) - len(행들)].update(왼묶음=len(행들), 왼묶음꼴=왼묶.group(2)[-1])
                    if 앞:
                        짓.줄들[len(짓.줄들) - len(행들)]["왼묶음옆"] = True
                    k += 1
                    continue
                if 묶:
                    행들 = [r.strip() for r in 묶.group(1).split("\\\\") if r.strip()]
                    for j, r in enumerate(행들):
                        짓.더하기(f"${r}$", "본문", dict(자리, 묶은줄=j), 더들임=들)
                    if 묶.group(2).strip():
                        짓.더하기(f"${묶.group(2).strip()}$", "본문", dict(자리, 묶은줄=len(행들)), 더들임=들)
                        짓.줄들[-1]["묶음"] = len(행들)
                    else:
                        대기 = (len(행들), len(짓.줄들))
                    k += 1
                    continue
                kind = "본문"
                덧 = abs((왼 - 바탕왼) % 본문pt - 주석덧pt) < 0.3
                if 들 >= 1 and len(토막들) == 1 and (_괄호줄(t) or 덧 and t.replace("$", "").lstrip().startswith("(")):
                    # 손필기는 괄호로 시작하는 메모를 안 감싼다(`파이프라인.메모글`): 감싼 괄호만 벗긴다: 두 겹이면 벗기고, 한 겹은 「(홀, 짝)」 꼴 짝 메모가 아닐 때만
                    kind = "주석"
                    if t.startswith("(") and t.endswith(")") and (_괄호줄(t[1:-1]) or not _짝메모.fullmatch(t)):
                        t = t[1:-1].strip()
                elif t.startswith("[그림:") and t.endswith("]"):
                    kind, t = "그림", t[4:-1].strip()
                짓.더하기(t, kind, 자리, 더들임=max(0, 들 - (1 if kind == "주석" else 0)))
            k += 1
        if 틀번호 and len(짓.줄들) > 줄수0:
            짓.줄들[줄수0]["_틀번호"] = 틀번호
        if 대기 and len(짓.줄들) > 대기[1]:            # 결과 없는 묶음 문단 뒤 첫 줄이 결과 줄
            짓.줄들[대기[1]]["묶음"], 대기 = 대기[0], None
    문항나누기(짓.줄들)
    return {"버전": 1, "원본": {"제목": 제목} if 제목 else {}, "줄": 짓.줄들, "질문": []}


# ───────────────────────────────────────────── 한글 변환기 판독(타자 해설 PDF)
def 판독에서(문항들: list[dict], 파일: str = "", sha1: str = "") -> dict:
    """한글 변환기 판독 결과(`problems`: no·stem·boxed·choices·answer·solution) → 풀이줄(`원본.종류` 타자pdf).

    줄 차례는 한글 변환기 해설 hwpx 와 같다: 「N. 발문 (배점)」 · 〈보기〉 항목 · 선지 한 줄 · `[정답] ③` · 풀이 줄."""
    import 조판
    짓 = _줄짓개()
    for k, p in enumerate(문항들):
        짓.끊기()
        no = p.get("no") or str(k + 1)
        쪽 = p.get("page") or 0
        발문 = (p.get("stem") or "").strip()
        if p.get("points"):
            발문 += f" ({조판._배점(p.get('points'))})"

        def 더(t, kind="본문", 더들임=0, 칸=None):
            n = len(짓.줄들)
            짓.더하기(t, kind, {"문항": k, **({"칸": 칸} if 칸 else {})}, 더들임,
                     보기=bool(칸 and 칸.startswith("boxed")))
            if len(짓.줄들) > n:
                짓.줄들[-1]["쪽"] = 쪽
                짓.줄들[-1]["문항"] = str(no)
        for i, 줄 in enumerate(발문.split("\n")):
            더((f"{no}. " if i == 0 else "") + 줄, 칸="stem")
        for j, b in enumerate(p.get("boxed") or []):
            더(b, 더들임=1, 칸=f"boxed[{j}]")
        if p.get("choices"):
            더(" ".join(f"{_원문자[j]} {c}" for j, c in enumerate(p["choices"][:10])), 칸="choices")
        if p.get("figure"):
            더(str(p["figure"]), "그림", 칸="figure")
        짓.끊기()
        for 줄 in 조판.해설줄들(p):
            더(줄, 칸="solution")
    for z in 짓.줄들:
        z.pop("_빈앞", None)
    return {"버전": 1, "원본": {"종류": "타자pdf", "파일": 파일, "sha1": sha1}, "줄": 짓.줄들, "질문": []}


# ───────────────────────────────────────────── 문제가 든 해설
# 한 파일에 문제와 해설이 같이 든 것(한글 변환기가 만든 해설 hwpx: 문항 문단에 발문·선지, 다음 문단에 `[정답] ③` 과 풀이)은
# 문항마다 머리부터 해설이 시작하기 앞까지를 문제로 뗀다. 문제는 노트에 안 옮기고 손풀이 쓰기 요청에만 싣는다.
_해설머리 = re.compile(r"\s*(?:\[\s*(?:정답|풀이|해설)\s*\]|【\s*(?:정답|풀이|해설)\s*】|<\s*(?:풀이|해설)\s*>"
                   r"|〈\s*(?:풀이|해설)\s*〉|(?:정답|풀이|해설)\s*(?=[:：)\s]|$|[①-⑩]))")
_선지머리 = re.compile(r"\s*[①-⑩]")


def 번호뗀글(t: str) -> str:
    """「12. 발문」 → 「발문」(문항 머리 번호만 걷음)."""
    m = _머리점.match(t) or _머리대괄호.match(t) or _머리번.match(t)
    return t[m.end():].lstrip() if m else t


def 해설줄인가(z: dict) -> bool:
    """정답·풀이·해설 머리로 시작하는 줄(번호 머리 뒤도 봄: 「1. 정답 ③」)."""
    return z.get("kind") != "그림" and bool(_해설머리.match(번호뗀글(z.get("text") or "")))


def 선지줄인가(z: dict) -> bool:
    t = z.get("text") or ""
    return z.get("kind") != "그림" and bool(_선지머리.match(번호뗀글(t))) and sum(t.count(c) for c in _원문자) >= 2


def _해설시작(묶음: list[dict]) -> int | None:
    """문항 줄들에서 해설이 시작하는 자리: 첫 해설 머리 줄, 없으면 마지막 선지 줄 다음 글 줄. 못 찾으면 None."""
    for i, z in enumerate(묶음):
        if 해설줄인가(z):
            return i
    선지 = [i for i, z in enumerate(묶음) if 선지줄인가(z)]
    if 선지:
        뒤 = [i for i in range(선지[-1] + 1, len(묶음)) if 묶음[i].get("kind") != "그림"]
        if 뒤:
            return 뒤[0]
    return None


def 문항묶음(줄들: list[dict]) -> list[tuple[str, list[dict]]]:
    """줄을 `문항`(번호 글)이 바뀌는 데서 묶는다. 번호 없는 줄은 앞 묶음에."""
    out: list[tuple[str, list[dict]]] = []
    for z in 줄들:
        n = str(z.get("문항") or "")
        if out and (out[-1][0] == n or not n):
            out[-1][1].append(z)
        else:
            out.append((n, [z]))
    return out


def 문제포함(줄들: list[dict]) -> bool:
    """문항 절반 이상이 「머리에 발문 + 뒤에 해설」 꼴이면 참(문제와 해설이 같이 든 파일)."""
    묶음들 = 문항묶음(줄들)
    if not 묶음들:
        return False
    n = 0
    for _, 묶음 in 묶음들:
        k = _해설시작(묶음)
        if k is not None and any(z.get("kind") != "그림" and 번호뗀글(z.get("text") or "").strip()
                                 for z in 묶음[:k]):
            n += 1
    return n * 2 >= len(묶음들)


def 문제떼기(줄들: list[dict]) -> tuple[list[dict], list[dict]]:
    """문제가 든 해설 줄 → (문제 줄, 해설 줄). 문항마다 해설이 시작하기 앞까지가 문제다(머리 앞 표·제목은 문제 쪽).
    해설 시작을 못 찾은 문항은 통째 해설에 둔다(문제 없음). 해설 줄에는 `문항` 이 그대로 남아 문항 나누기가 같다."""
    문제, 해설 = [], []
    for _, 묶음 in 문항묶음(줄들):
        k = _해설시작(묶음)
        if k is None:
            해설 += 묶음
            continue
        문제 += 묶음[:k]
        해설 += 묶음[k:]
    return 문제, 해설
