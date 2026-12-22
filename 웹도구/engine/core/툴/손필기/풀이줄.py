# -*- coding: utf-8 -*-
r"""풀이줄: 손필기 노트·해설 hwpx 의 공통 정본."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from 작업 import 글읽기, 바꿔쓰기

버전 = 1
역할들 = ("본문", "갈래머리", "덧말", "강조", "결론", "머리", "단계머리")
구조칸 = ("단계", "까닭", "덧", "짝앞", "짝", "자리")
판독칸 = ("깊이", "이음", "묶음", "왼묶음", "왼묶음꼴", "왼묶음옆", "칸", "형광", "그림상자", "색", "색항", "상자줄", "상자색",
         "문항") + ("띄움", "표시", "원문") + 구조칸
표시꼴 = ("상자", "동그라미", "밑선", "갈래", "이음", "글자")
표시뜻 = ("조건", "핵심", "작은값", "갈래", "답")
띄움최대 = 2
그림칸 = ("그림파일", "그림크기", "그림명세")   # 판독 뒤 자른 그림(`그림자르기.자르기`). 그림 줄에만
# 그림명세: 그림 다시 그리기 명세. 있으면 노트조판이 원본 PNG 대신
#   선·글씨체로 다시 그린다. `그림파일`·`그림크기` 는 그대로 둔다(되돌림·폭 비율)
종류들 = ("본문", "주석", "그림")


# ───────────────────────────────────────────── 읽기 · 쓰기
def 읽기(경로) -> dict | None:
    p = Path(경로)
    if not p.is_file():
        return None
    try:
        d = json.loads(글읽기(p))
    except ValueError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("줄"), list) else None


def 쓰기(경로, d: dict) -> None:
    p = Path(경로)
    p.parent.mkdir(parents=True, exist_ok=True)
    바꿔쓰기(p, json.dumps(d, ensure_ascii=False, indent=1))


def sha1(경로) -> str:
    h = hashlib.sha1()
    with open(경로, "rb") as f:
        for b in iter(lambda: f.read(4 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ───────────────────────────────────────────── 판독 줄 → 풀이줄
def 역할추정(text: str, kind: str = "본문") -> str:
    from 툴.손필기 import 해설읽기
    return 해설읽기.역할추정(text, kind)


def _id(쪽: int, 차례: int, 쓴: set) -> str:
    """(쪽, 쪽 안 차례) 로 정해지는 짧은 id. 겹치면 뒤에 덧번호를 붙여 다시."""
    n = 0
    while True:
        i = "L" + hashlib.sha1(f"{쪽}:{차례}:{n}".encode()).hexdigest()[:5]
        if i not in 쓴:
            쓴.add(i)
            return i
        n += 1


def _역할(x: dict) -> str:
    r = x.get("역할")
    return r if r in 역할들 else 역할추정(x.get("text") or "", x.get("kind") or "본문")


def 줄로(x: dict, 쪽: int, id: str, 갈래: list) -> dict:
    """판독 줄 하나 → 풀이줄 줄. 갈래 = [갈래 안인가] (쪽 안에서 이어지는 상태)."""
    kind = x.get("kind") if x.get("kind") in 종류들 else "본문"
    text = str(x.get("text") or "").strip()
    역할 = _역할(dict(x, kind=kind, text=text))
    if 역할 in ("결론", "강조"):
        갈래[0], 들 = False, 0
    elif 역할 == "갈래머리" and kind == "본문":
        갈래[0], 들 = True, 1
    elif kind == "주석":
        들 = (2 if 갈래[0] else 0) + 1
    else:
        들 = 2 if 갈래[0] else 0
    if isinstance(x.get("들여쓰기"), int) and x["들여쓰기"] >= 0:
        들 = x["들여쓰기"]
    답 = x.get("답상자")
    out = {"id": id, "쪽": 쪽, "kind": kind, "text": text, "to": x.get("to") or None, "역할": 역할,
           "들여쓰기": 들, "답상자": bool(답) if 답 is not None else 역할 == "강조",
           "원본자리": x.get("원본자리") or {"쪽": 쪽}, "출력": {}}
    for 칸 in 판독칸:                               # 판독이 준 갈래 깊이 · 이어 줄 · 묶음 · 나란한 칸은 있으면 그대로(노트 조판용)
        if 칸 in x:
            out[칸] = x[칸]
    if kind == "그림":                              # 자른 그림은 그림 줄에만(옛 판독·자르기 실패면 없음 → 빈 틀)
        for 칸 in 그림칸:
            if x.get(칸):
                out[칸] = x[칸]
    return out


def 올리기(쪽들: list[tuple[int, list[dict]]], 원본: dict | None = None, 옛: dict | None = None,
         질문: list | None = None) -> dict:
    """[(쪽 번호, 판독 줄 목록)] → 풀이줄 dict. 판독 줄에 `id` 가 있으면 그것(고침 반영이 줄을 끼우거나 지운 쪽),
    없으면 옛 풀이줄의 같은 (쪽, 차례) id 를 잇는다."""
    옛id = {}
    for z in (옛 or {}).get("줄", []):
        if "차례" in z.get("원본자리", {}):
            옛id[(z["쪽"], z["원본자리"]["차례"])] = z["id"]
    쓴 = set(옛id.values()) | {x["id"] for _, lines in 쪽들 for x in lines if x.get("id")}
    줄들 = []
    for 쪽, lines in 쪽들:
        갈래 = [False]
        for i, x in enumerate(lines):
            id = x.get("id") or 옛id.get((쪽, i)) or _id(쪽, i, 쓴)
            z = 줄로(x, 쪽, id, 갈래)
            z["원본자리"] = dict(z["원본자리"], 차례=i)
            줄들.append(z)
    return {"버전": 버전, "원본": dict(원본 or {}), "줄": 줄들, "질문": list(질문 or [])}


def _새id(쓴: set) -> str:
    import secrets
    while True:
        i = "L" + secrets.token_hex(3)[:5]
        if i not in 쓴:
            쓴.add(i)
            return i


# ───────────────────────────────────────────── 획 노트: 줄 ↔ 원본 획 (추정)
def _띠들(항목들: list[dict]) -> list[dict]:
    """항목(id, 상자) → 띠 [{"위", "아래", "id": [...]}], 위에서 아래로.

    손글씨 줄은 위아래로 서로 닿는 일이 많아(지수·분수·형광펜) 상자 겹침으로는 못 가른다. 획 가운데 높이를
    차례로 늘어놓고, 앞 획과 가운데 높이가 획 높이(가운데값)의 반 넘게 벌어지면 새 띠로 끊는다."""
    if not 항목들:
        return []
    가운데 = lambda t: (t["상자"][1] + t["상자"][3]) / 2       # noqa: E731
    높이 = sorted(t["상자"][3] - t["상자"][1] for t in 항목들)
    틈 = max(3.0, 0.5 * 높이[len(높이) // 2])
    띠, 앞 = [], None
    for it in sorted(항목들, key=가운데):
        x0, y0, x1, y1 = it["상자"]
        c = 가운데(it)
        if 띠 and c - 앞 <= 틈:
            띠[-1]["위"] = min(띠[-1]["위"], y0)
            띠[-1]["아래"] = max(띠[-1]["아래"], y1)
            띠[-1]["id"].append(it["id"])
            띠[-1]["가운데들"].append(c)
        else:
            띠.append({"위": y0, "아래": y1, "id": [it["id"]], "가운데들": [c]})
        앞 = c
    for b in 띠:
        b["가운데"] = sum(b.pop("가운데들")) / len(b["id"])
    return 띠


def 획자리(lines: list[dict], 항목들: list[dict]) -> list[list[str]]:
    """한 쪽의 판독 줄과 그 쪽 획(`goodnotes.항목들`: {"id", "상자"}) → 줄마다 획 id 목록(추정).

    획을 가운데 높이로 띠에 묶고(`_띠들`), 이웃 띠 가운데 사이가 가장 많이 벌어진 곳 (줄 수 - 1) 군데에서 끊어
    줄 차례대로 나눠 준다. 옆에 나란히 쓴 줄·그림 안의 넓은 틈은 틀릴 수 있다(추정, 원본자리에 `추정` 표시).
    띠가 줄보다 적으면 비례로 나눠 준다."""
    L, 띠 = len(lines), _띠들([t for t in 항목들 if t.get("상자")])
    B = len(띠)
    if not L or not B:
        return [[] for _ in range(L)]
    if B < L:
        return [list(띠[round(i * (B - 1) / max(1, L - 1))]["id"]) for i in range(L)]
    틈들 = sorted(range(1, B), key=lambda i: (-(띠[i]["가운데"] - 띠[i - 1]["가운데"]), i))[:L - 1]
    끊는곳 = [0] + sorted(틈들) + [B]
    return [[x for t in 띠[a:b] for x in t["id"]] for a, b in zip(끊는곳, 끊는곳[1:])]


# ───────────────────────────────────────────── 연결 파일
def 연결경로(결과폴더, 이름: str) -> Path:
    return Path(결과폴더) / f"{이름}.연결.json"


def 연결쓰기(경로, 풀이줄경로, 노트: tuple | None = None, hwpx: tuple | None = None) -> dict:
    """연결 파일(6-1). 노트 = (.goodnotes 경로, {줄 id: {"쪽", "획"}}), hwpx = (경로, {줄 id: 문단 차례})."""
    d = {"풀이줄": sha1(풀이줄경로) if os.path.isfile(풀이줄경로) else ""}
    if 노트:
        d["노트"] = {"파일": os.path.basename(노트[0]), "sha1": sha1(노트[0]), "줄→획": 노트[1]}
    if hwpx:
        d["hwpx"] = {"파일": os.path.basename(hwpx[0]), "sha1": sha1(hwpx[0]), "줄→문단": hwpx[1]}
    쓰기(경로, d)
    return d


def _맞춤글(t: str) -> str:
    """빈칸·`$` 를 뺀 글. 이웃한 두 수식(`$a$ $(b)$`)은 한 수식 개체로 묶여 다시 읽으면 `$a(b)$` 가 된다(왼묶음 행)."""
    return re.sub(r"[\s$]+", "", t or "")


def 문단맞추기(줄들: list[dict], 읽은줄들: list[dict]) -> dict:
    """풀이줄 줄과 만든 hwpx 를 다시 읽은 줄(`해설읽기.읽기`)을 글로 맞춰 {줄 id: 문단 차례}."""
    import difflib
    a = [_맞춤글(z["text"]) for z in 줄들]
    b = [_맞춤글(z["text"]) for z in 읽은줄들]
    out = {}
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            자리 = 읽은줄들[blk.b + k].get("원본자리") or {}
            if "문단" in 자리:
                out[줄들[blk.a + k]["id"]] = 자리["문단"]
    return out
