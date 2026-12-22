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


# ───────────────────────────────────────────── 타자 해설 PDF
# 손풀이 작업은 해설 hwpx 를 원문으로 받는다. 타자 PDF 는 한글 변환기 판독(해설 판독만: 검수·이중 판독 끔)으로 읽고,
# 그 판독을 `해설읽기.판독에서` → 해설 hwpx 로 지어 그 hwpx 를 해설지로 넣는다(파이프라인은 그대로).
class _줄작업:
    """`파이프라인.해설만들기` 가 쓰는 만큼만 갖춘 손작업 대역(그림 자르기 없음). 문항마다 한 쪽으로 넘겨야
    해설 hwpx 를 다시 읽을 때 문항 머리 앞이 빈 줄이 되어 문항이 갈린다(`해설읽기.문항나누기`)."""

    def __init__(self, 줄들: list[dict], 이름: str, 폴더):
        self.폴더 = 폴더
        self.정보 = {"이름": 이름}
        self._쪽들: list[list[dict]] = []
        for x in 줄들:
            if not self._쪽들 or x.get("문항") != self._쪽들[-1][-1].get("문항"):
                self._쪽들.append([])
            self._쪽들[-1].append(x)

    def 차례들(self):
        return list(range(1, len(self._쪽들) + 1))

    def 쪽(self, k):
        return {"번호": k, "종류": "hwpx", "조각": []}

    def 읽은쪽(self, k):
        return {"lines": [dict(x) for x in self._쪽들[k - 1]]}


def 타자인가(파일: str) -> bool:
    """PDF 가 타자 해설인가(글자층 있음). 손글씨 스캔 PDF 는 거짓(지금처럼 판독)."""
    if not str(파일).lower().endswith(".pdf"):
        return False
    from 툴.손필기 import 넣기
    try:
        return 넣기.입력종류(파일) == "타자pdf"
    except Exception:  # noqa: BLE001  못 열면 지금 길(스캔)로 넘겨 그쪽 안내를 쓴다
        return False


def 타자작업(pdf: str):
    """한글 변환기 작업을 열고 쪽 조각을 준비한다(0원). 해설 판독만 하도록 작업.json 에 적는다."""
    from 작업 import 작업
    from 툴.한글변환 import 파이프라인 as HP
    hw = 작업.찾기(pdf)
    hw.정보.update({"종류": "해설", "손풀이": True, "이중판독": False, "해설검산": False, "렌더대조": False})
    hw.저장()
    HP.준비(hw)
    return hw


def 타자읽기(hw, 진행=None) -> list[str]:
    from 툴.한글변환 import 파이프라인 as HP
    return HP.판독(hw, 진행)


def 타자hwpx(hw) -> str:
    """판독한 쪽들 → 해설 hwpx(한글 변환기 작업 폴더 「손풀이원문\\<이름>.hwpx」). 이미 있으면 그대로(같은 sha1 작업으로 이어짐)."""
    from pathlib import Path
    from 툴.손필기 import 해설읽기
    이름 = Path(hw.정보.get("이름") or "해설.pdf").stem
    out = hw.폴더 / "손풀이원문" / f"{이름}.hwpx"
    if out.is_file():
        return str(out)
    문항들 = []
    for p in hw.쪽들():
        for x in (hw.읽은쪽(p) or {}).get("problems") or []:
            문항들.append(dict(x, page=x.get("page") or p))
    d = 해설읽기.판독에서(문항들, str(hw.정보.get("이름", "")), str(hw.정보.get("sha1", "")))
    if not d["줄"]:
        raise ValueError("읽을 줄이 없는 해설 PDF")
    줄들 = [{k: z[k] for k in ("kind", "text", "to", "역할", "들여쓰기", "답상자", "문항") if k in z} for z in d["줄"]]
    out.parent.mkdir(exist_ok=True)
    임시 = out.with_suffix(".tmp.hwpx")
    P.해설만들기(_줄작업(줄들, f"{이름}.pdf", hw.폴더), 알림=lambda *_: None, 저장=str(임시))
    임시.replace(out)
    return str(out)


def 문제밀기(w, 밀기: int) -> dict:
    return P.문제밀기(w, 밀기)


def 타자잇기(w, hw) -> None:
    """타자 PDF 를 읽어 지은 손풀이 작업에 그 읽기 작업을 적는다."""
    w.정보["해설읽기"] = {"작업": hw.이름, "예상": float(hw.정보.get("읽기예상") or 0)}
    w.저장()
