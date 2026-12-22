# -*- coding: utf-8 -*-
r"""손풀이 변환기 창이 해설지 작업에서 쓰는 자료 손잡이."""
from __future__ import annotations
from 툴.손필기 import 파이프라인 as P
from 툴.손필기 import 손풀이 as S


def 문항목록(w, 풀이: dict | None = None) -> list[dict]:
    """풀이줄 줄을 문항으로 가른다. `손풀이.대본줄들` 이 문항 차례대로 이어 붙인 것을 풀이줄이 1:1 로 잇는다(차례 보존)."""
    from 툴.손필기 import 풀이줄 as L
    풀이 = 풀이 or L.읽기(P.풀이줄경로(w)) or P.풀이줄올리기(w)
    줄들 = 풀이["줄"]
    out, i = [], 0
    for q, (번호, 원문) in enumerate(S.문항들(w), 1):
        d = S.대본(w, q)
        지음 = bool(d and d.get("원문열쇠") == S.원문열쇠(원문) and d.get("줄"))
        n = len(d["줄"]) if 지음 else len(원문)
        out.append({"q": q, "번호": 번호, "줄": 줄들[i:i + n], "지음": 지음, "가짜": bool(지음 and d.get("가짜")),
                    "원문": {x["id"]: x.get("text") or "" for x in 원문},
                    "대본원문": [list(z.get("원문") or []) for z in d["줄"]] if 지음 else [[x["id"]] for x in 원문],
                    "의심": [줄의심(z) for z in d["줄"]] if 지음 else [""] * n})
        i += n
    return out


# ───────────────────────────────────────────── 확인할 곳: 대본 줄 `의심`
def 줄의심(z: dict) -> str:
    """대본 줄의 확인할 까닭 한 줄. 사용자가 직접 고친 줄은 이미 본 것이라 빈 글."""
    return "" if z.get("고침") else str(z.get("의심") or "").strip()


def 의심문항들(w) -> list[dict]:
    """확인할 곳이 있는 문항 [{"q", "번호", "줄수"}] (문항 차례). 지은 대본만 본다(0원)."""
    out = []
    for q, (번호, 원문) in enumerate(S.문항들(w), 1):
        d = S.대본(w, q)
        if not (d and d.get("원문열쇠") == S.원문열쇠(원문) and d.get("줄")):
            continue
        n = sum(1 for z in d["줄"] if 줄의심(z))
        if n:
            out.append({"q": q, "번호": 번호, "줄수": n})
    return out


def 문제밀기(w, 밀기: int) -> dict:
    return P.문제밀기(w, 밀기)


# ───────────────────────────────────────────── 끝 화면: 노트 PDF
def 노트pdf(노트: str, 배율: float = 2.0) -> str | None:
    """만든 .goodnotes 를 쪽마다 그려 옆에 같은 이름 PDF 로 둔다. 이미 노트보다 새것이면 그대로.
    못 그리면 None(결과는 안 막는다)."""
    import os
    from 툴.손필기 import goodnotes
    from 툴.손필기 import 안내
    pdf = os.path.splitext(노트)[0] + ".pdf"
    try:
        if os.path.isfile(pdf) and os.path.getmtime(pdf) >= os.path.getmtime(노트):
            return pdf
        z, 쪽들 = goodnotes.열기(노트)
        try:
            그림들 = [goodnotes.그리기(z, p, 배율).convert("RGB") for p in 쪽들]
        finally:
            z.close()
        if not 그림들:
            return None
        임시 = pdf + ".tmp"
        그림들[0].save(임시, "PDF", save_all=True, append_images=그림들[1:], resolution=72 * 배율)
        os.replace(임시, pdf)
        return pdf
    except Exception as e:  # noqa: BLE001  PDF 는 덤: 못 만들면 노트만 보인다
        안내.기록(e, "노트 PDF")
        return None
