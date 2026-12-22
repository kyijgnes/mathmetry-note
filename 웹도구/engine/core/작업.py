# -*- coding: utf-8 -*-
r"""작업 하나 = 폴더 하나."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

import 경로


def sha1(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(4 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 바꿔쓰기(p, 글: str) -> None:
    """옆 임시 파일에 다 쓴 뒤 바꿔치기한다: 다른 스레드가 읽어도 빈 파일·쓰다 만 글이 안 보인다.
    윈도는 누가 읽는 중이면 바꿔치기를 거절하므로 잠깐씩 다시 한다(2초까지). 폴더는 부르는 쪽이 만든다."""
    p = Path(p)
    임시 = p.with_name(f"{p.name}.{os.getpid()}_{threading.get_ident()}.tmp")
    try:
        임시.write_text(글, "utf-8")
        다시(lambda: os.replace(임시, p))
    finally:
        임시.unlink(missing_ok=True)


def 글읽기(p) -> str:
    """`바꿔쓰기` 로 쓰는 파일 읽기: 바꿔치는 순간에는 열기가 거절되므로 잠깐씩 다시 한다."""
    return 다시(lambda: Path(p).read_text("utf-8"))


def 다시(일, 시한: float = 2.0):
    """파일이 잠깐 잡혀 있어(PermissionError) 안 되면 시한까지 다시 해 본다."""
    끝 = time.monotonic() + 시한
    while True:
        try:
            return 일()
        except PermissionError:
            if time.monotonic() >= 끝:
                raise
            time.sleep(0.005)


class 작업:
    def __init__(self, 폴더: str):
        self.폴더 = Path(폴더)
        self.정보 = self._읽기()

    # ── 열기 ─────────────────────────────────────────
    @classmethod
    def 찾기(cls, pdf: str) -> "작업":
        """PDF 하나 → 그 작업(없으면 새로 만든다). 원본은 사본으로 둔다.
        PDF 로 못 여는 파일(깨짐·이름만 .pdf)은 폴더를 만들기 전에 `안내.PDF깨짐` 으로 거절한다."""
        import pymupdf as fitz
        try:
            with fitz.open(pdf) as doc:
                쪽수 = doc.page_count
        except (RuntimeError, ValueError) as e:     # FileDataError 는 RuntimeError
            import 안내
            raise ValueError(안내.PDF깨짐) from e
        s = sha1(pdf)
        os.makedirs(경로.작업, exist_ok=True)
        for d in Path(경로.작업).iterdir():
            j = d / "작업.json"
            if j.is_file():
                try:
                    if json.loads(글읽기(j)).get("sha1") == s:
                        return cls(str(d))
                except ValueError:
                    pass
        이름 = "".join(c for c in Path(pdf).stem if c not in '\\/:*?"<>|').strip() or "문서"
        폴더 = Path(경로.작업) / f"{이름}_{s[:8]}"
        폴더.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, 폴더 / "원본.pdf")
        w = cls(str(폴더))
        w.정보 = {"sha1": s, "이름": Path(pdf).name, "쪽수": 쪽수, "종류": "문제지",
                 "걸음": "넣기", "예상달러": 0.0, "확인한쪽": [], "양식": "기본"}
        w.저장()
        return w

    def _읽기(self) -> dict:
        p = self.폴더 / "작업.json"
        return json.loads(글읽기(p)) if p.is_file() else {}

    def 저장(self) -> None:
        p = self.폴더 / "작업.json"
        바꿔쓰기(p, json.dumps(self.정보, ensure_ascii=False, indent=1))

    # ── 자리 ─────────────────────────────────────────
    @property
    def 이름(self) -> str:
        return self.폴더.name

    @property
    def pdf(self) -> Path:
        return self.폴더 / "원본.pdf"

    def 조각목록(self) -> dict:
        p = self.폴더 / "조각목록.json"
        return json.loads(글읽기(p)) if p.is_file() else {"pages": {}}

    def 쪽들(self) -> list[int]:
        """조각이 있는(빈 쪽이 아닌) 쪽 번호."""
        m = self.조각목록()["pages"]
        return sorted(int(k) for k, v in m.items() if v.get("pieces"))

    def 조각(self, 쪽: int) -> list[Path]:
        m = self.조각목록()["pages"].get(str(쪽)) or {}
        return [self.폴더 / "조각" / pc["file"] for pc in m.get("pieces", [])]

    def 그림토큰(self) -> int:
        return sum(pc["tokens"] for v in self.조각목록()["pages"].values() for pc in v.get("pieces", []))

    def 쪽json(self, 쪽: int) -> Path:
        return self.폴더 / "json" / f"p{쪽:03d}.json"

    def 읽은쪽(self, 쪽: int) -> dict | None:
        p = self.쪽json(쪽)
        return json.loads(글읽기(p)) if p.is_file() else None

    def 쪽쓰기(self, 쪽: int, data: dict) -> None:
        p = self.쪽json(쪽)
        p.parent.mkdir(exist_ok=True)
        바꿔쓰기(p, json.dumps(data, ensure_ascii=False, indent=1))

    def 글자층(self, 쪽: int) -> str:
        p = self.폴더 / "글자층" / f"p{쪽:03d}.txt"
        return p.read_text("utf-8") if p.is_file() else ""

    @property
    def 결과폴더(self) -> Path:
        p = self.폴더 / "결과"
        p.mkdir(exist_ok=True)
        return p

    def 문항들(self) -> list[dict]:
        """쪽 JSON 을 차례로 이어 붙인 문항 목록(각 문항에 'page')."""
        out = []
        for 쪽 in self.쪽들():
            d = self.읽은쪽(쪽)
            for p in (d or {}).get("problems", []):
                p = dict(p)
                p.setdefault("page", 쪽)
                out.append(p)
        return out

    def 제목(self) -> str:
        return os.path.splitext(self.정보.get("이름", ""))[0]

    def 실제달러(self) -> float:
        import claude_api
        return sum(d.get("usd", 0.0) for d in claude_api.기록들(작업=self.이름))


# ───────────────────────────────────────────── 질문
# 판독·검수·기계 검사가 애매한 곳을 「질문 + 선택지」로 문항 dict 의 "질문" 칸에 붙인다.
#   {"id", "칸", "물음", "선택지": [{"말", "값"}], "직접입력", "답"}
# 칸은 "stem"·"choices[2]"·"boxed[0]"·"answer"·"solution"·"points"·"no". 선택지 값은 그 칸 전체를 바꿀 값.
# 쪽 json 에 같이 저장되므로 다시 열어도 남고, 쪽을 다시 읽으면 그 쪽 json 이 새로 써져 질문도 새로 난다.
# 답한 기록은 작업 폴더 `답기록.jsonl` 에도 한 줄씩 남는다.
import re as _re

칸이름들 = ("stem", "boxed", "choices", "answer", "solution", "points", "no")
질문최대 = 3            # 한 문항에 붙이는 질문 수 상한(너무 많으면 사람이 안 본다)


def 칸풀기(칸: str) -> tuple[str, int | None] | None:
    """"choices[2]" → ("choices", 2), "stem" → ("stem", None), 꼴이 틀리면 None."""
    m = _re.fullmatch(r"\s*([a-z]+)\s*(?:\[\s*(\d+)\s*\])?\s*", str(칸 or ""))
    if not m or m.group(1) not in 칸이름들:
        return None
    이름, 자리 = m.group(1), m.group(2)
    if (이름 in ("boxed", "choices")) != (자리 is not None):
        return None
    return 이름, (int(자리) if 자리 is not None else None)


def 칸값(문항: dict, 칸: str):
    """칸의 지금 값(없는 자리면 None)."""
    k = 칸풀기(칸)
    if k is None:
        return None
    이름, 자리 = k
    if 자리 is None:
        return 문항.get(이름)
    목록 = 문항.get(이름) or []
    return 목록[자리] if 자리 < len(목록) else None


def _보이는값(v) -> str:
    return "(비어 있음)" if v in (None, "") else str(v)


def 질문더하기(문항: dict, id: str, 칸: str, 물음: str, 선택지: list, 직접입력: bool = False,
            덮기: bool = False) -> dict | None:
    """문항에 질문 하나를 붙인다(꼴을 다듬어서). 붙였으면 그 질문, 버렸으면 None.

    선택지: [{"말", "값"}] 또는 값 글자 목록. 같은 값은 하나로, 많아야 4개.
    선택지 2개 미만이면 직접입력일 때만 붙인다. 같은 칸에 답 안 한 질문이 이미 있으면
    덮기=True 일 때만 그것을 갈아 끼우고(옛 선택지는 뒤에 이어 붙임), 아니면 버린다."""
    k = 칸풀기(칸)
    if k is None:
        return None
    이름, 자리 = k
    if 자리 is not None and 자리 > len(문항.get(이름) or []):
        return None
    칸 = f"{이름}[{자리}]" if 자리 is not None else 이름
    질문들 = 문항.setdefault("질문", [])
    옛 = next((q for q in 질문들 if q.get("칸") == 칸 and q.get("답") is None), None)
    if 옛 is not None and not 덮기:
        return None
    고른 = []
    for c in list(선택지 or []) + (list(옛.get("선택지") or []) if 옛 else []):
        c = c if isinstance(c, dict) else {"말": "", "값": c}
        값 = c.get("값")
        if 값 is None or any(x["값"] == str(값) for x in 고른):
            continue
        고른.append({"말": str(c.get("말") or "").strip() or _보이는값(값), "값": str(값)})
    고른 = 고른[:4]
    직접입력 = bool(직접입력 or (옛 and 옛.get("직접입력")))
    if len(고른) < 2 and not 직접입력:
        return None
    if 옛 is not None:
        질문들.remove(옛)
    elif sum(1 for q in 질문들 if q.get("답") is None) >= 질문최대:
        return None
    id = str(id)
    while any(q.get("id") == id for q in 질문들):
        id += "'"
    q = {"id": id, "칸": 칸, "물음": str(물음 or "").strip() or f"{칸} 값은?",
         "선택지": 고른, "직접입력": 직접입력, "답": None}
    질문들.append(q)
    return q
