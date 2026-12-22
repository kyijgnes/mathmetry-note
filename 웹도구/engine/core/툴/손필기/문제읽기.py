# -*- coding: utf-8 -*-
r"""손풀이 문제지 읽기: 문제지 → 문항마다 `문제\q<번호>.json`."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from 툴.손필기 import 해설읽기 as H
from 작업 import 글읽기, 바꿔쓰기

폴더이름 = "문제"
_원문자 = "①②③④⑤⑥⑦⑧⑨⑩"
_배점 = re.compile(r"\s*[(（]\s*\d+(?:\.\d+)?\s*점\s*[)）]\s*$")
_보기머리 = re.compile(r"\s*(?:[ㄱ-ㅎ]\s*[.)．]|\([가-하]\)|[가-하]\s*\)|\([a-h]\)|\((?:i{1,3}|iv|v)\))")
_보기상자 = re.compile(r"\s*[<〈＜《]\s*보\s*기\s*[>〉＞》]\s*$")
_정답값 = re.compile(r"(?:\[\s*정답\s*\]|【\s*정답\s*】|정답)\s*[:：]?\s*(.+)")
_표자리 = re.compile(r"표\s*\d+\s*[×x]\s*\d+")


# ───────────────────────────────────────────── 자리
def 폴더(작업폴더) -> Path:
    return Path(작업폴더) / 폴더이름


def 파일이름(번호: str) -> str:
    """`q<번호>.json` (번호 글 그대로, 파일 이름에 못 쓰는 글자만 뺌)."""
    return "q" + "".join(c for c in str(번호) if c not in '\\/:*?"<>| ') + ".json"


# ───────────────────────────────────────────── 선지 · 정답
def 선지나누기(t: str) -> list[str]:
    """「① $a$ ② $b$ …」 → ["$a$", "$b$", …]."""
    조각 = re.split(f"[{_원문자}]", t)
    return [c.strip() for c in 조각[1:]][:10]


def 정답글(t: str) -> str | None:
    """「1. 정답 ③」·「[정답] ③」 → 「③」. 정답이 아니면 None."""
    m = _정답값.search(H.번호뗀글(t or ""))
    if not m or not H._해설머리.match(H.번호뗀글(t or "")):
        return None
    값 = m.group(1).strip()
    원 = re.match(f"[{_원문자}]", 값)
    if 원:
        return 원.group(0)
    return 값[:40] or None


def 정답들(줄들: list[dict]) -> dict[str, str]:
    """해설 줄에서 문항마다 첫 정답 값."""
    out: dict[str, str] = {}
    for 번호, 묶음 in H.문항묶음(줄들):
        for z in 묶음:
            v = 정답글(z.get("text") or "") if z.get("kind") != "그림" else None
            if v:
                out.setdefault(번호, v)
                break
    return out


# ───────────────────────────────────────────── 줄 → 문항
def _머리자리(묶음: list[dict], 번호: str) -> int:
    """문항 머리 줄(「8. …」) 자리. 없으면 첫 글 줄."""
    for i, z in enumerate(묶음):
        if z.get("kind") == "그림":
            continue
        t = z.get("text") or ""
        if H.번호뗀글(t) != t:
            return i
    return next((i for i, z in enumerate(묶음) if z.get("kind") != "그림"), 0)


def 문항하나(번호: str, 묶음: list[dict], 파일: str = "", 작업폴더=None) -> dict:
    """한 문항의 문제 줄 → 문항 자료. 머리 앞(시험지 머리 표 등)은 버리고, 해설 줄이 섞였으면 그 앞까지만 본다."""
    k = H._해설시작(묶음)
    if k is not None:
        묶음 = 묶음[:k]
    a = _머리자리(묶음, 번호)
    발문, 보기, 선지, 그림 = [], [], [], []
    보기중 = False
    for i, z in enumerate(묶음[a:]):
        t = (z.get("text") or "").strip()
        if z.get("kind") == "그림":
            if _표자리.fullmatch(t) and not z.get("그림파일"):
                그림.append({"설명": t})
            else:
                그림.append({"설명": t, **({"그림파일": z["그림파일"]} if z.get("그림파일") else {})})
            continue
        if i == 0:
            t = H.번호뗀글(t)
        if not t:
            continue
        if H.선지줄인가(z) or (선지 and t[:1] in _원문자):
            선지 += 선지나누기(t)
            보기중 = False
            continue
        if _보기상자.match(t):
            보기중 = True
            continue
        if 보기중 or _보기머리.match(t):
            보기.append(t)
            continue
        발문.append(_배점.sub("", t).rstrip())
    글 = "\n".join(x for x in 발문 if x)
    쪽 = next((z.get("쪽") for z in 묶음 if z.get("쪽")), None)
    out = {"번호": str(번호), "발문": 글, "보기": 보기, "선지": 선지, "정답": None, "그림": 그림,
           "원본": {"파일": 파일, "쪽": 쪽}}
    return out


def 줄에서(줄들: list[dict], 파일: str = "", 작업폴더=None) -> list[dict]:
    """해설읽기 꼴 줄(`문항` 칸) → 문항 자료 목록(번호 차례). 번호 없는 묶음은 버린다."""
    out = []
    for 번호, 묶음 in H.문항묶음(줄들):
        if not 번호:
            continue
        q = 문항하나(번호, 묶음, 파일, 작업폴더)
        if q["발문"] or q["선지"] or q["보기"]:
            out.append(q)
    return out


def hwpx에서(경로, 작업폴더=None) -> list[dict]:
    """문제 hwpx → 문항 자료. 작업폴더를 주면 그림을 `문제\\그림\\q<번호3>_<n>.png` 로 꺼낸다(0원)."""
    읽을폴더 = str(폴더(작업폴더)) if 작업폴더 else None
    d = H.읽기(str(경로), 읽을폴더)
    줄들 = d["줄"]
    if H.문제포함(줄들):                       # 문제와 해설이 같이 든 파일을 문제지 자리에 넣음
        줄들 = H.문제떼기(줄들)[0]
    문항들 = 줄에서(줄들, os.path.basename(str(경로)), 작업폴더)
    if 작업폴더:
        _그림옮기기(작업폴더, 문항들)
    return 문항들


def _그림옮기기(작업폴더, 문항들: list[dict]) -> None:
    """해설읽기가 꺼낸 `문제\\그림\\해설_<해시>.png` → `문제\\그림\\q008_1.png`, 그림파일은 작업 폴더 상대."""
    뿌리 = 폴더(작업폴더)
    for q in 문항들:
        n = 0
        for g in q["그림"]:
            src = g.get("그림파일")
            if not src:
                continue
            n += 1
            머리 = f"q{int(q['번호']):03d}" if str(q["번호"]).isdigit() else 파일이름(q["번호"])[:-5]
            이름 = f"{머리}_{n}.png"
            원 = 뿌리 / src
            새 = 뿌리 / "그림" / 이름
            if 원.is_file() and 원 != 새:
                새.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(원, 새)
            g["그림파일"] = f"{폴더이름}\\그림\\{이름}"
    for p in (뿌리 / "그림").glob("해설_*.png") if (뿌리 / "그림").is_dir() else []:
        try:
            p.unlink()
        except OSError:
            pass


def 판독에서(problems: list[dict], 파일: str = "") -> list[dict]:
    """한글 변환기 판독 `problems` → 문항 자료. 해설이 같이 읽혔어도(solution) 문제 칸만 쓴다.
    정답은 판독이 읽은 `answer` 가 있을 때만(문제지 정답표·해설 정답에서 온 것)."""
    out = []
    for k, p in enumerate(problems):
        번호 = str(p.get("no") or k + 1).strip()
        정답 = p.get("answer")
        if isinstance(정답, int) and 1 <= 정답 <= 10:
            정답 = _원문자[정답 - 1]
        정답 = str(정답).strip() if 정답 not in (None, "") else None
        그림 = [{"설명": str(p["figure"]).strip()}] if p.get("figure") else []
        out.append({"번호": 번호, "발문": _배점.sub("", str(p.get("stem") or "")).strip(),
                    "보기": [str(b).strip() for b in p.get("boxed") or [] if str(b).strip()],
                    "선지": [str(c).strip() for c in p.get("choices") or []][:10], "정답": 정답, "그림": 그림,
                    "원본": {"파일": 파일, "쪽": p.get("page") or None}})
    return out


# ───────────────────────────────────────────── 저장 · 불러오기
def 저장(작업폴더, 문항들: list[dict], 정답: dict[str, str] | None = None) -> list[Path]:
    """문항마다 `문제\\q<번호>.json`. 옛 q*.json 은 지운다(그림 폴더는 둠). 정답(해설에서 온 것)이 있으면 빈 칸만 채운다.
    같은 번호가 둘이면 앞 것만."""
    뿌리 = 폴더(작업폴더)
    뿌리.mkdir(parents=True, exist_ok=True)
    for p in 뿌리.glob("q*.json"):
        p.unlink()
    out, 본 = [], set()
    for q in 문항들:
        if q["번호"] in 본:
            continue
        본.add(q["번호"])
        q = dict(q)
        if not q.get("정답") and 정답 and 정답.get(q["번호"]):
            q["정답"] = 정답[q["번호"]]
        p = 뿌리 / 파일이름(q["번호"])
        바꿔쓰기(p, json.dumps(q, ensure_ascii=False, indent=1))
        out.append(p)
    return out


def 불러오기(작업폴더) -> dict[str, dict]:
    """{번호: 문항 자료} (번호 차례). 깨진 파일은 건너뛴다."""
    뿌리 = 폴더(작업폴더)
    out: dict[str, dict] = {}
    if not 뿌리.is_dir():
        return out
    for p in 뿌리.glob("q*.json"):
        try:
            q = json.loads(글읽기(p))
        except (OSError, ValueError):
            continue
        if isinstance(q, dict) and q.get("번호"):
            out[str(q["번호"])] = q
    return dict(sorted(out.items(), key=lambda kv: _번호열쇠(kv[0])))


def 문항(작업폴더, 해설번호: str, 밀기: int = 0) -> dict | None:
    """해설 문항 번호에 짝인 문제(없으면 None)."""
    return 불러오기(작업폴더).get(_민번호(해설번호, 밀기))


# ───────────────────────────────────────────── 번호 짝
def _번호열쇠(n: str):
    return (0, int(n), "") if str(n).isdigit() else (1, 0, str(n))


def _민번호(n, 밀기: int) -> str:
    n = str(n)
    return str(int(n) + 밀기) if 밀기 and n.isdigit() else n


def 짝맞추기(문제번호들, 해설번호들, 밀기: int = 0) -> dict:
    """문제 번호 = 해설 번호 + 밀기. 돌려줌: {"짝": [해설 번호…], "문제만": [문제 번호…], "해설만": [해설 번호…]}."""
    문제 = [str(n) for n in 문제번호들]
    해설 = [str(n) for n in 해설번호들 if n not in (None, "")]
    문제집 = set(문제)
    짝 = [n for n in 해설 if _민번호(n, 밀기) in 문제집]
    짝문제 = {_민번호(n, 밀기) for n in 짝}
    return {"짝": 짝, "문제만": [n for n in 문제 if n not in 짝문제], "해설만": [n for n in 해설 if n not in 짝]}


def 밀기어림(문제번호들, 해설번호들) -> int:
    """번호가 통째로 밀린 벌(문제 1~20, 해설 21~40): 짝이 가장 많은 밀기. 그대로가 같으면 0."""
    문제 = [int(n) for n in 문제번호들 if str(n).isdigit()]
    해설 = [int(n) for n in 해설번호들 if str(n).isdigit()]
    if not 문제 or not 해설:
        return 0
    후보 = {0} | {min(문제) - min(해설)}
    return max(sorted(후보, key=abs), key=lambda d: len(set(문제) & {n + d for n in 해설}))


_글머리 = re.compile(r"(?m)^\s*(\d{1,2})\s*[.．]\s*\S")


def 글번호들(글: str) -> list[str]:
    """글자층의 문항 머리 번호(0원 어림, 차례·겹침 없이). 스캔 PDF 는 글이 없어 빈 목록."""
    out = []
    for m in _글머리.finditer(글):
        n = m.group(1)
        if n not in out:
            out.append(n)
    return out


# ───────────────────────────────────────────── 파일(넣기 자리 판정, `넣기.문제지종류` 등이 부름)
파일확장자 = (".hwpx", ".hwp", ".pdf")
글자층_최소글자 = 30          # `넣기.글자층_최소글자` 와 같은 기준(쪽 평균 글자 수)


def pdf글(경로, 쪽수_: int = 12) -> list[str]:
    """PDF 앞 쪽들의 글자층(쪽마다). 못 열면 빈 목록."""
    try:
        import pymupdf as fitz
        with fitz.open(os.fspath(경로)) as doc:
            return [doc[i].get_text() for i in range(min(len(doc), 쪽수_))]
    except Exception:  # noqa: BLE001
        return []


def 파일종류(경로) -> str:
    from 툴.손필기 import 안내
    경로 = os.fspath(경로)
    확장 = os.path.splitext(경로)[1].lower()
    if os.path.isdir(경로) or 확장 not in 파일확장자:
        raise ValueError(안내.문제지형식)
    if 확장 == ".pdf":
        쪽들 = pdf글(경로, 5)
        글자 = sum(len("".join(t.split())) for t in 쪽들)
        return "타자pdf" if 쪽들 and 글자 / len(쪽들) >= 글자층_최소글자 else "스캔pdf"
    return 확장[1:]


def 쪽수(경로) -> int:
    if not os.fspath(경로).lower().endswith(".pdf"):
        return 0
    try:
        import pymupdf as fitz
        with fitz.open(os.fspath(경로)) as doc:
            return doc.page_count
    except Exception:  # noqa: BLE001
        return 0
