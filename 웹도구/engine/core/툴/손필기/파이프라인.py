# -*- coding: utf-8 -*-
r"""손필기 파이프라인: 넣기(조각) → 판독(쪽마다 줄 JSON) → 질문(doubt) → 해설 hwpx."""
from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import 경로  # noqa: E402
import claude_api as API  # noqa: E402
from 작업 import 글읽기, 바꿔쓰기  # noqa: E402

받는종류 = (".goodnotes", ".pdf", ".png", ".jpg", ".jpeg", ".hwpx", ".hwp")
종류들 = ("본문", "주석", "그림")
역할들 = ("본문", "갈래머리", "덧말", "강조", "결론")
# 판독이 적는 펜 색 이름. 노트조판 양식꼴이 같은 튜플을 따로 둔다
색들 = ("검정", "빨강", "파랑", "초록", "분홍", "주황", "보라")
쪽사이빈줄 = 1                     # 노트 쪽 나눔은 풀이 흐름과 상관없어 한 줄만 띄운다

# 고를 수 있는 판독 모델(설정 창의 목록). 값 = (모델, effort)
모델들 = {"Sonnet 5.5 · 보통": ("claude-sonnet-5-5", "medium"),
        "Opus 5.5 · 높음": ("claude-opus-5-5", "high")}
기본모델 = {"획": ("claude-sonnet-5-5", "medium"), "스캔": ("claude-opus-5-5", "high")}
출력어림 = {"claude-sonnet-5-5": 1850, "claude-opus-5-5": 3750}
기본출력어림 = 3750
# 지침 글자당 토큰. 한글 지침은 글자 하나가 토큰 하나 남짓
지침토큰배 = 1.25
잉크문턱 = 100                       # 조각 그림 회색이 이보다 어두우면 잉크
행바닥 = 0.15                        # 이 비율 아래는 출력이 거의 없다고 본다(1차 맞춤의 0 점)
기준행 = 0.33                        # 출력어림 그대로 쓰는 줄 높이 비율
행배범위 = (0.6, 1.9)
사진바탕 = 230
사진잉크차 = 40
사진덩이폭 = 700
사진덩이문턱 = 190
사진출력바닥 = 1300
사진덩이토큰 = 15.5
사진배범위 = (0.4, 2.6)

_S = {"anyOf": [{"type": "string"}, {"type": "null"}]}
판독스키마 = {
    "type": "object",
    "properties": {
        "lines": {"type": "array", "items": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": list(종류들)},
                           "text": {"type": "string"}, "to": _S,
                           "역할": {"type": "string", "enum": list(역할들)},
                           "깊이": {"type": "integer"}, "답상자": {"type": "boolean"},
                           "이음": {"type": "boolean"}, "묶음": {"type": "integer"},
                           "왼묶음": {"type": "integer"}, "왼묶음꼴": {"type": "string", "enum": ["", "(", "[", "{"]},
                           "왼묶음옆": {"type": "boolean"},
                           "칸": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                           "형광": {"type": "array", "items": {"type": "string"}}, "그림상자": _S,
                           "색": {"type": "string", "enum": list(색들)},
                           "색항": {"type": "array", "items": {
                               "type": "object",
                               "properties": {"항": {"type": "string"}, "색": {"type": "string", "enum": list(색들)}},
                               "required": ["항", "색"], "additionalProperties": False}},
                           "상자줄": {"type": "integer"},
                           "상자색": {"type": "string", "enum": ["", *색들]}},
            "required": ["kind", "text", "to", "역할", "깊이", "답상자", "이음", "묶음", "왼묶음", "왼묶음꼴", "왼묶음옆",
                         "칸", "형광", "그림상자", "색", "색항", "상자줄", "상자색"],
            "additionalProperties": False,
        }},
        "doubt": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["lines", "doubt"],
    "additionalProperties": False,
}


# ───────────────────────────────────────────── 작업
def 작업뿌리() -> str:
    return os.path.join(경로.사용자, "손필기")


def 작업이름(폴더이름: str) -> str:
    """사용량 기록의 job. 한글 변환기 작업 이름과 안 겹치게 머리를 붙인다."""
    return f"손필기:{폴더이름}"


def _sha1(path: str) -> str:
    """파일 내용의 sha1. 200MB 넘는 파일은 크기와 앞뒤 8MB 만 읽는다(공유폴더의 큰 파일을 통째로 안 읽게)."""
    h = hashlib.sha1()
    크기 = os.path.getsize(path)
    with open(path, "rb") as f:
        if 크기 > 200 << 20:
            h.update(str(크기).encode())
            h.update(f.read(8 << 20))
            f.seek(-(8 << 20), os.SEEK_END)
            h.update(f.read())
        else:
            for b in iter(lambda: f.read(4 << 20), b""):
                h.update(b)
    return h.hexdigest()


class 손작업:
    def __init__(self, 폴더: str):
        self.폴더 = Path(폴더)
        p = self.폴더 / "작업.json"
        self.정보 = json.loads(글읽기(p)) if p.is_file() else {}

    @classmethod
    def 찾기(cls, 파일: str) -> "손작업":
        """파일 하나 → 그 작업(없으면 새로). 같은 파일(sha1)은 같은 폴더를 다시 연다."""
        확장자 = os.path.splitext(파일)[1].lower()
        if 확장자 not in 받는종류:
            raise ValueError(f"받지 않는 파일 종류: {확장자 or '(없음)'}")
        s = _sha1(파일)
        뿌리 = Path(작업뿌리())
        뿌리.mkdir(parents=True, exist_ok=True)
        for d in 뿌리.iterdir():
            j = d / "작업.json"
            if j.is_file():
                try:
                    if json.loads(글읽기(j)).get("sha1") == s:
                        return cls(str(d))
                except ValueError:
                    pass
        이름 = "".join(c for c in Path(파일).stem if c not in '\\/:*?"<>|').strip() or "노트"
        폴더 = 뿌리 / f"{이름}_{s[:8]}"
        폴더.mkdir(parents=True, exist_ok=True)
        w = cls(str(폴더))
        w.정보 = {"sha1": s, "이름": Path(파일).name, "걸음": "넣기", "양식": "기본", "예상달러": 0.0}
        shutil.copy2(파일, 폴더 / f"원본{확장자}")
        w.저장()
        return w

    def 저장(self) -> None:
        p = self.폴더 / "작업.json"
        바꿔쓰기(p, json.dumps(self.정보, ensure_ascii=False, indent=1))

    @property
    def 이름(self) -> str:
        return 작업이름(self.폴더.name)

    @property
    def 원본(self) -> Path:
        return next(self.폴더.glob("원본.*"), self.폴더 / "원본")

    @property
    def 결과폴더(self) -> Path:
        p = self.폴더 / "결과"
        p.mkdir(exist_ok=True)
        return p

    def 쪽들(self) -> list[dict]:
        p = self.폴더 / "쪽들.json"
        return json.loads(글읽기(p)) if p.is_file() else []

    def 차례들(self) -> list[int]:
        return list(range(1, len(self.쪽들()) + 1))

    def 쪽(self, k: int) -> dict:
        return self.쪽들()[k - 1]

    def 번호(self, k: int) -> str:
        return str(self.쪽(k).get("번호", k))

    def _json(self, 폴더: str, k: int) -> Path:
        return self.폴더 / 폴더 / f"p{k:03d}.json"

    def 읽은쪽(self, k: int) -> dict | None:
        p = self._json("판독", k)
        return json.loads(글읽기(p)) if p.is_file() else None

    def 쪽쓰기(self, k: int, data: dict, 폴더: str = "판독") -> None:
        p = self._json(폴더, k)
        p.parent.mkdir(exist_ok=True)
        바꿔쓰기(p, json.dumps(data, ensure_ascii=False, indent=1))

    def 실제달러(self) -> float:
        return sum(d.get("usd", 0.0) for d in API.기록들(작업=self.이름))


# ───────────────────────────────────────────── 넣기
def _넣기모듈():
    from 툴.손필기 import 넣기 as m
    return m


def 넣기(w: 손작업, 진행=None) -> list[dict]:
    """조각 그림을 만든다(이미 만들었으면 그대로). 쪽 목록. 진행(말): 오래 걸릴 때 알림."""
    if not w.쪽들():
        if not w.원본.is_file():
            raise ValueError("원본 파일을 찾을 수 없음: " + str(w.원본))
        if w.원본.suffix.lower() in (".hwpx", ".hwp"):
            _hwpx넣기(w)
            w.정보["예상달러"] = _손풀이().예상(w)
            w.저장()
            return w.쪽들()
        쪽들 = _넣기모듈().읽기(str(w.원본), str(w.폴더 / "조각"), **({"진행": 진행} if 진행 else {}))
        if not 쪽들:
            raise ValueError("읽을 쪽이 없음")
        # 맵(조각 좌표 → 쪽 전체 그림 좌표)은 그림 자르기가 쓴다. 없으면 옛 동작
        바꿔쓰기(w.폴더 / "쪽들.json", json.dumps(
            [dict({"번호": x.get("번호", i), "종류": x.get("종류", "스캔"), "조각": [str(c) for c in x.get("조각", [])]},
                  **({"맵": x["맵"]} if x.get("맵") else {}))
             for i, x in enumerate(쪽들, 1)], ensure_ascii=False, indent=1))
    w.정보["예상달러"] = 예상(w)
    w.저장()
    return w.쪽들()


def _hwpx넣기(w: 손작업) -> None:
    """해설 hwpx → 판독 없이 한 쪽 판독(`판독\\p001.json`). 줄마다 역할·들여쓰기·원본자리(문단)가 붙어 온다.
    해설읽기가 단 `문항`(번호 글)·그림칸(`그림파일`·`그림크기`)도 있으면 싣는다. 구형 hwp 는 한글로 hwpx 를 만들어 읽는다."""
    from 툴.손필기 import 해설읽기
    from 툴.손필기 import 풀이줄 as L
    원본 = str(w.원본)
    if w.원본.suffix.lower() == ".hwp":
        원본 = str(_넣기모듈().hwp변환(원본, str(w.폴더)))
    d = 해설읽기.읽기(원본, str(w.폴더))      # 그림 개체는 작업 폴더 `그림` 으로 꺼내 그림 줄에 붙인다
    if not d["줄"]:
        raise ValueError("읽을 줄이 없는 hwpx")
    if 해설읽기.문제포함(d["줄"]):            # 문제가 든 해설(한글 변환기 해설 hwpx): 발문·선지는 문제로 떼어 둔다
        문제줄, d["줄"] = 해설읽기.문제떼기(d["줄"])
        _해설속문제(w, 문제줄)
    바꿔쓰기(w.폴더 / "쪽들.json", json.dumps([{"번호": 1, "종류": "hwpx", "조각": []}], ensure_ascii=False))
    lines = [{k: z[k] for k in ("kind", "text", "to", "역할", "들여쓰기", "답상자", "원본자리", "문항") + L.그림칸
              if k in z} for z in d["줄"]]
    w.쪽쓰기(1, {"lines": lines, "doubt": []}, "판독원본")
    w.쪽쓰기(1, {"lines": lines, "doubt": [], "질문": []})
    if d["원본"].get("제목"):
        w.정보["제목"] = d["원본"]["제목"]


# ───────────────────────────────────────────── 문제지
# 손풀이는 문제지와 해설지를 짝으로만 쓴다. 문제지는 작업 폴더 `문제원본.<확장자>` 사본, 읽은 문항은 `문제\q<번호>.json`
# (`문제읽기`). 작업.json 「문제지」: {"이름", "종류": hwpx|hwp|타자pdf|스캔pdf|해설포함, "sha1", "쪽수", "읽음", "문항수"},
# 「문제밀기」: 문제 번호 = 해설 번호 + 밀기(10-4). hwpx·hwp 는 넣을 때 바로 읽고(0원), PDF 는 쓰기를 누른 뒤
# `판독` 이 손풀이 쓰기 앞에 한글 변환기 판독(문제 판독만, 이중 판독·렌더 대조 끔)으로 읽는다.
문제진행표 = "문제"      # 진행(끝, 전체, 문제진행표): 창이 「문제지 읽는 중」 으로 알아보는 표


def _문제읽기():
    from 툴.손필기 import 문제읽기 as m
    return m


def 문제정보(w: 손작업) -> dict:
    return dict(w.정보.get("문제지") or {})


def 문제원본(w: 손작업) -> Path | None:
    return next((p for p in w.폴더.glob("문제원본.*") if p.suffix.lower() in (".hwpx", ".hwp", ".pdf")), None)


def 문제넣기(w: 손작업, 파일: str) -> dict:
    """문제지를 작업에 넣는다(사본). hwpx·hwp 는 바로 읽어 `문제` 폴더를 채우고(0원), PDF 는 읽을 쪽만 준비한다(0원).
    돌려줌: `짝(w)`. 받지 않는 형식·읽을 문항이 없는 hwpx 는 ValueError(작업은 그대로)."""
    파일 = os.path.abspath(os.fspath(파일))
    종류 = _문제읽기().파일종류(파일)
    if not os.path.isfile(파일):
        raise ValueError("파일을 찾을 수 없습니다: " + 파일)
    Q = _문제읽기()
    임시 = Path(tempfile.mkdtemp(prefix="문제지_"))
    try:
        확장 = Path(파일).suffix.lower()
        사본 = 임시 / f"문제원본{확장}"
        shutil.copy2(파일, 사본)
        문항들 = []
        if 종류 in ("hwpx", "hwp"):
            읽을 = _넣기모듈().hwp변환(str(사본), str(임시)) if 종류 == "hwp" else str(사본)
            문항들 = Q.hwpx에서(읽을, str(임시))
            if not 문항들:
                raise ValueError(안내말("문제없음"))
        for p in 문제원본들(w):
            p.unlink()
        shutil.rmtree(Q.폴더(w.폴더), ignore_errors=True)
        shutil.move(str(사본), str(w.폴더 / 사본.name))
        정보 = {"이름": Path(파일).name, "종류": 종류, "sha1": _sha1(파일), "쪽수": _문제읽기().쪽수(파일),
              "읽음": bool(문항들), "문항수": len(문항들)}
        if 문항들:
            그림 = Q.폴더(임시) / "그림"
            if 그림.is_dir():
                shutil.copytree(그림, Q.폴더(w.폴더) / "그림", dirs_exist_ok=True)
            Q.저장(w.폴더, 문항들, 해설정답(w))
        w.정보["문제지"] = 정보
        w.정보.pop("문제밀기", None)
        if 문항들 and w.쪽들():
            w.정보["문제밀기"] = 밀기어림(w)
        w.저장()
    finally:
        shutil.rmtree(임시, ignore_errors=True)
    return 짝(w)


def 문제원본들(w: 손작업) -> list[Path]:
    return [p for p in w.폴더.glob("문제원본.*")]


def _해설속문제(w: 손작업, 문제줄: list[dict]) -> None:
    """해설 hwpx 에 든 문제를 `문제` 폴더로(따로 넣은 문제지가 있으면 그것이 이긴다)."""
    if 문제정보(w).get("종류") not in (None, "해설포함"):
        return
    Q = _문제읽기()
    문항들 = Q.줄에서(문제줄, w.정보.get("이름", ""), str(w.폴더))
    if not 문항들:
        return
    Q.저장(w.폴더, 문항들)
    w.정보["문제지"] = {"이름": w.정보.get("이름", ""), "종류": "해설포함", "읽음": True, "문항수": len(문항들)}


def 해설정답(w: 손작업) -> dict[str, str]:
    """읽은 해설 줄의 「정답 ③」(문항 번호 → 값). 해설을 아직 안 읽었으면 빈 dict."""
    줄들 = [x for k in w.차례들() for x in (w.읽은쪽(k) or {}).get("lines") or []]
    return _문제읽기().정답들(줄들) if 줄들 else {}


def 해설번호들(w: 손작업) -> list[str]:
    """해설 문항 번호(손풀이 문항 차례). 번호 없는 문항은 빠진다."""
    return [n for n, _ in _손풀이().문항들(w) if n]


def 문제번호들(w: 손작업) -> list[str]:
    return list(_문제읽기().불러오기(w.폴더))


def 밀기어림(w: 손작업) -> int:
    return _문제읽기().밀기어림(문제번호들(w), 해설번호들(w))


def 문제밀기(w: 손작업, 밀기: int) -> dict:
    """「해설 번호 −20」 처럼 번호를 통째로 민다(문제 번호 = 해설 번호 + 밀기). 돌려줌: `짝(w)`."""
    w.정보["문제밀기"] = int(밀기)
    w.저장()
    return 짝(w)


def 문제남음(w: 손작업) -> bool:
    """넣은 문제지가 PDF 이고 아직 안 읽었나."""
    i = 문제정보(w)
    return i.get("종류") in ("타자pdf", "스캔pdf") and not i.get("읽음")


def 문제있음(w: 손작업) -> bool:
    """문제지를 넣었나(PDF 는 읽기 전이어도 참)."""
    return 문제남음(w) or bool(문제번호들(w))


def 짝(w: 손작업) -> dict:
    """번호 짝(10-4): {"짝": [해설 번호…], "문제만": [문제 번호…], "해설만": [해설 번호…], "밀기", "읽기전": PDF 안 읽음}.
    PDF 문제지를 아직 안 읽었으면 타자 PDF 는 글자층 번호로 어림하고(0원), 스캔은 번호를 몰라 짝을 비운다."""
    Q = _문제읽기()
    밀기 = int(w.정보.get("문제밀기") or 0)
    해설 = 해설번호들(w)
    읽기전 = 문제남음(w)
    if 읽기전:
        p = 문제원본(w)
        문제 = Q.글번호들("\n".join(Q.pdf글(str(p), 99))) if p and 문제정보(w).get("종류") == "타자pdf" else []
    else:
        문제 = 문제번호들(w)
    d = Q.짝맞추기(문제, 해설, 밀기)
    return dict(d, 밀기=밀기, 읽기전=읽기전)


def 문제한글작업(w: 손작업):
    """문제 PDF 를 읽을 한글 변환기 작업(문제 판독만: 이중 판독·렌더 대조·해설 검산 끔). 조각을 준비한다(0원)."""
    from 작업 import 작업
    from 툴.한글변환 import 파이프라인 as HP
    p = 문제원본(w)
    if p is None or p.suffix.lower() != ".pdf":
        raise ValueError(안내말("문제지필요"))
    hw = 작업.찾기(str(p))
    바꿀 = {"종류": "문제지", "손풀이": True, "이중판독": False, "해설검산": False, "렌더대조": False,
          "이름": 문제정보(w).get("이름") or hw.정보.get("이름")}
    if any(hw.정보.get(k) != v for k, v in 바꿀.items()):
        hw.정보.update(바꿀)
        hw.저장()
    HP.준비(hw)
    return hw


def 문제읽기(w: 손작업, 진행=None, 일꾼: int = 0) -> list[str]:
    """PDF 문제지를 한글 변환기 판독으로 읽어 `문제` 폴더를 채운다(이미 읽었으면 아무것도 안 함). 진행(끝, 전체, 문제진행표).
    못 읽은 쪽 까닭 목록(그 쪽 문항은 짝이 없어 건너뛴다)."""
    if not 문제남음(w):
        return []
    from 툴.한글변환 import 파이프라인 as HP
    hw = 문제한글작업(w)
    쪽진행 = (lambda a, b, _p: 진행(a, b, 문제진행표)) if 진행 else None
    실패 = HP.판독(hw, 쪽진행, 일꾼)
    problems = [dict(x, page=x.get("page") or p) for p in hw.쪽들() for x in (hw.읽은쪽(p) or {}).get("problems") or []]
    Q = _문제읽기()
    문항들 = Q.판독에서(problems, 문제정보(w).get("이름", ""))
    if 문항들:
        Q.저장(w.폴더, 문항들, 해설정답(w))
    i = 문제정보(w)
    i.update({"읽음": not 실패, "문항수": len(문항들), "한글작업": hw.폴더.name})
    w.정보["문제지"] = i
    if "문제밀기" not in w.정보 and 문항들:
        w.정보["문제밀기"] = 밀기어림(w)
    w.저장()
    return [f"문제지 {m}" for m in 실패]


def 안내말(열쇠: str) -> str:
    from 툴.손필기 import 안내
    return getattr(안내, {"문제없음": "문제지문항없음", "문제지필요": "문제지필요"}[열쇠])


def _획상자(w: 손작업) -> dict[int, list[dict]]:
    """.goodnotes 원본의 쪽마다 획 항목 [{"id", "상자"}] (쪽들.json 차례). 한 번 읽어 `획상자\\` 에 둔다."""
    if w.원본.suffix.lower() != ".goodnotes":
        return {}
    폴더 = w.폴더 / "획상자"
    if not 폴더.is_dir():
        폴더.mkdir()
        try:
            from 툴.손필기 import goodnotes
            z, 쪽들 = goodnotes.열기(str(w.원본))
            try:
                for k, 쪽 in enumerate(쪽들, 1):
                    바꿔쓰기(폴더 / f"p{k:03d}.json", json.dumps(
                        [{"id": t["id"], "상자": [round(v, 2) for v in t["상자"]]} for t in goodnotes.항목들(z, 쪽)],
                        ensure_ascii=False))
            finally:
                z.close()
        except Exception:  # noqa: BLE001  읽지 못하는 노트면 원본 자리 없이
            pass
    out = {}
    for k in w.차례들():
        p = 폴더 / f"p{k:03d}.json"
        if w.쪽(k).get("종류") == "획" and p.is_file():
            out[k] = json.loads(글읽기(p))
    return out


def 원본획(w: 손작업, k: int, ids: list[str]) -> list[dict]:
    """.goodnotes 원본 k 번째 쪽에서 항목 id 들의 획(`goodnotes.항목들` 꼴). 그림 줄을 노트에 옮겨 넣을 때."""
    if not ids or w.원본.suffix.lower() != ".goodnotes":
        return []
    from 툴.손필기 import goodnotes
    z, 쪽들 = goodnotes.열기(str(w.원본))
    try:
        if not 1 <= k <= len(쪽들):
            return []
        고름 = set(ids)
        return [t for t in goodnotes.항목들(z, 쪽들[k - 1]) if t["id"] in 고름]
    finally:
        z.close()


def _원본종류(w: 손작업) -> str:
    return {".goodnotes": "획", ".hwpx": "hwpx", ".hwp": "hwpx", ".pdf": "스캔"}.get(w.원본.suffix.lower(), "사진")


def _그림읽기():
    from 툴.손필기 import 그림읽기 as G
    return G


def _손풀이():
    from 툴.손필기 import 손풀이 as S
    return S


그림칸 = ("그림상자", "그림파일", "그림크기", "그림명세")


def _그림자르기():
    try:
        from 툴.손필기 import 그림자르기 as m
    except ImportError:
        return None
    return m


def _그림목록경로(w: 손작업) -> Path:
    return w.폴더 / "그림" / "목록.json"


def 그림붙이기(w: 손작업, k: int, lines: list[dict]) -> None:
    """`그림상자` 가 있는 그림 줄을 원본 쪽 그림에서 잘라(`그림자르기.자르기`, 같은 상자로 자른 파일이 없을 때만)
    줄에 `그림파일`(작업 폴더 상대 경로)·`그림크기` [폭px, 높이px, 쪽폭px] 를 붙인다. 못 자르면 안 붙인다(빈 틀·「[그림: …]」).
    획 노트 쪽은 원본 획을 옮겨 넣으므로 자르지 않는다. 자른 것은 `그림\목록.json` 에 {"쪽:차례": {상자, 파일, 크기}}."""
    if w.쪽(k).get("종류") in ("획", "hwpx"):
        return
    목록p = _그림목록경로(w)
    try:
        목록 = json.loads(글읽기(목록p)) if 목록p.is_file() else {}
    except ValueError:
        목록 = {}
    바뀜 = False
    for i, x in enumerate(lines):
        x.pop("그림파일", None)
        x.pop("그림크기", None)
        상자 = x.get("그림상자") if x.get("kind") == "그림" else None
        if not 상자:
            continue
        열쇠 = f"{k}:{i}"
        v = 목록.get(열쇠)
        if not (v and v.get("상자") == 상자 and (w.폴더 / v["파일"]).is_file()):
            m = _그림자르기()
            try:
                r = m.자르기(w, k, i, 상자) if m else None
            except Exception:  # noqa: BLE001  자르기 실패는 그림 줄을 지금처럼 둔다
                r = None
            if not r:
                바뀜 |= 목록.pop(열쇠, None) is not None
                continue
            v = {"상자": 상자, "파일": str(r["파일"]), "크기": [r["원본폭"], r["원본높이"], r["쪽폭"]]}
            목록[열쇠], 바뀜 = v, True
        x["그림파일"], x["그림크기"] = v["파일"], list(v["크기"])
    if 바뀜:
        목록p.parent.mkdir(exist_ok=True)
        바꿔쓰기(목록p, json.dumps(목록, ensure_ascii=False, indent=1))


def 그림경로(w: 손작업, x: dict) -> str | None:
    """줄의 `그림파일` → 있는 파일의 전체 경로(없으면 None)."""
    f = x.get("그림파일") if x.get("kind") == "그림" else None
    if not f:
        return None
    p = w.폴더 / f
    return str(p) if p.is_file() else None


def 풀이줄경로(w: 손작업) -> Path:
    return w.폴더 / "풀이줄.json"


def 풀이줄올리기(w: 손작업) -> dict:
    """읽은 쪽들 → `풀이줄.json`(정본). 옛 풀이줄의 id 를 (쪽, 차례) 로 잇고, 획 노트는 줄마다 원본 획 id 를 추정해 둔다.
    판독 끝·답하기·다시 읽기·만들기마다 부른다(0원)."""
    from 툴.손필기 import 풀이줄 as L
    옛 = L.읽기(풀이줄경로(w))
    상자 = _획상자(w)
    쪽들 = []
    for k in w.차례들():
        d = w.읽은쪽(k)
        if not d or not d.get("lines"):
            continue
        lines = [dict(x) for x in d["lines"]]
        if k in 상자:
            자리들 = L.획자리(lines, 상자[k])
            상자들 = {t["id"]: t["상자"] for t in 상자[k]}

            def 높이(ids):
                return max(상자들[i][3] for i in ids) - min(상자들[i][1] for i in ids) if ids else 0.0
            글 = sorted(높이(ids) for x, ids in zip(lines, 자리들) if x.get("kind") != "그림" and ids)
            보통 = 글[len(글) // 2] if 글 else 0.0
            for x, ids in zip(lines, 자리들):
                x["원본자리"] = {"쪽": k, "획": ids, "추정": True}
                if x.get("kind") == "그림" and 보통 and 높이(ids) < 1.5 * 보통:
                    x["원본자리"]["획옮김"] = False        # 글 한 줄 높이뿐이면 그림을 잘못 짚은 것: 자리만 비운다
        그림붙이기(w, k, lines)
        쪽들.append((k, lines))
    S = _손풀이()
    if S.지었나(w):                            # 해설지: 지은 문항은 손풀이 대본줄이 정본(원문 줄은 `원문` 칸으로 매달림)
        쪽들 = S.대본줄들(w)
    for _, lines in 쪽들:                      # 읽은 그림 명세(`그림읽기`)를 그림 줄에 단다. 없으면 원본 PNG 그대로
        _그림읽기().붙이기(w, lines)
    질문 = [dict(q, 쪽=k) for k in w.차례들() for q in (w.읽은쪽(k) or {}).get("질문") or []]
    원본 = {"종류": _원본종류(w), "파일": w.정보.get("이름", ""), "sha1": w.정보.get("sha1", "")}
    d = L.올리기(쪽들, 원본, 옛, 질문)
    for z, x in zip(d["줄"], (x for _, lines in 쪽들 for x in lines)):      # 그림 칸은 `판독칸` 에 없어도 싣는다
        for 칸 in 그림칸:
            if 칸 in x:
                z[칸] = x[칸]
    if 옛:                                  # 만들기가 채운 출력 자리는 같은 id 면 남긴다(다시 만들면 새로 채움)
        옛출력 = {z["id"]: z.get("출력") or {} for z in 옛["줄"]}
        for z in d["줄"]:
            z["출력"] = 옛출력.get(z["id"], {})
    L.쓰기(풀이줄경로(w), d)
    return d


# ───────────────────────────────────────────── 설정 · 예상
def _앱설정() -> dict:
    try:
        with open(경로.설정, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def 모델(w: 손작업 | None, 종류: str) -> tuple[str, str]:
    """쪽 종류(획·스캔) → (모델, effort). 작업.json → 설정.json(「손필기_획모델」) → 기본."""
    종류 = 종류 if 종류 in 기본모델 else "스캔"
    i = w.정보 if w is not None else {}
    앱 = _앱설정()
    m = i.get(f"{종류}모델") or 앱.get(f"손필기_{종류}모델") or 기본모델[종류][0]
    e = i.get(f"{종류}effort") or 앱.get(f"손필기_{종류}effort") or (
        기본모델[종류][1] if m == 기본모델[종류][0] else
        next((v[1] for v in 모델들.values() if v[0] == m), "medium"))
    return m, e


def _그림토큰(path: str) -> int:
    try:
        from PIL import Image
        with Image.open(path) as im:
            return int(im.size[0] * im.size[1] / 750)
    except Exception:  # noqa: BLE001
        return 1500


def _세로선지우기(잉크):
    """사진 잉크에서 조각 높이 반 넘게 이어진 좁은 덩어리(포스트잇·종이 가장자리, 긴 세로 화살)를 지운다.
    모든 가로줄에 걸려 줄 높이를 1 로 밀던 것."""
    import numpy as np
    from 툴.손필기.글씨체만들기 import 뼈대
    라벨, n = 뼈대.덩이(잉크)
    if not n:
        return 잉크
    ys, xs = np.nonzero(라벨)
    l = 라벨[ys, xs]
    위, 아래, 왼, 오른 = (np.full(n + 1, v) for v in (잉크.shape[0], -1, 잉크.shape[1], -1))
    np.minimum.at(위, l, ys)
    np.maximum.at(아래, l, ys)
    np.minimum.at(왼, l, xs)
    np.maximum.at(오른, l, xs)
    지울 = (아래 - 위 + 1 > 잉크.shape[0] / 2) & (오른 - 왼 + 1 < 잉크.shape[1] / 8)
    지울[0] = False
    return 잉크 & ~지울[라벨]


def 글덩이(path: str) -> int:
    """사진 조각 → 글씨 크기 잉크 덩어리 수(사진 출력 어림의 잣대, 위 `사진덩이…` 설명)."""
    import numpy as np
    from PIL import Image
    from 툴.손필기 import 그림자르기
    from 툴.손필기.글씨체만들기 import 뼈대
    with Image.open(path) as im:
        im = im.convert("RGB")
        im = im.resize((사진덩이폭, max(1, round(im.size[1] * 사진덩이폭 / im.size[0]))), Image.BOX)
    rgb, _ = 그림자르기.평탄(im)
    L = (rgb[..., 0] * 299 + rgb[..., 1] * 587 + rgb[..., 2] * 114) // 1000
    잉크 = _세로선지우기(뼈대.작은덩이지우기(L < 사진덩이문턱, 8))
    라벨, n = 뼈대.덩이(잉크)
    if not n:
        return 0
    ys, xs = np.nonzero(라벨)
    l = 라벨[ys, xs]
    위, 아래, 왼, 오른 = (np.full(n + 1, v) for v in (잉크.shape[0], -1, 잉크.shape[1], -1))
    np.minimum.at(위, l, ys)
    np.maximum.at(아래, l, ys)
    np.minimum.at(왼, l, xs)
    np.maximum.at(오른, l, xs)
    h, w = (아래 - 위 + 1)[1:], (오른 - 왼 + 1)[1:]
    return int(((h >= 5) & (h <= 60) & (w <= 6 * h)).sum())


@functools.lru_cache(maxsize=256)
def _행값(path: str, 때: float) -> tuple[int, int, bool, int] | None:
    try:
        import numpy as np
        from PIL import Image, ImageFilter
        from 툴.손필기.글씨체만들기 import 뼈대
        with Image.open(path) as im:
            g = im.convert("L")
            g = g.reduce(max(1, round(g.size[0] / 460)))           # 폭 460px 남짓으로(쪽 크기와 상관없이 같은 잣대)
        바탕 = np.asarray(g.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.BoxBlur(8)), float)
        사진 = bool(np.median(바탕) < 사진바탕)
        a = np.asarray(g)
        잉크 = 뼈대.작은덩이지우기(a < 바탕 - 사진잉크차 if 사진 else a < 잉크문턱, 6)     # 스캔 점은 줄로 안 센다
        if 사진:
            잉크 = _세로선지우기(잉크)
        줄 = 잉크.sum(axis=1) >= 2
        return int(줄.sum()), 잉크.shape[0], 사진, (글덩이(path) if 사진 else 0)
    except Exception:  # noqa: BLE001
        return None


def _행(path: str) -> tuple[int, int, bool, int] | None:
    """조각 그림 → (잉크가 있는 가로줄 수, 높이, 사진인가, 글덩이 수(사진만, 스캔은 0)). 못 읽으면 None."""
    try:
        return _행값(path, os.path.getmtime(path))
    except OSError:
        return None


def 출력배(조각: list[str]) -> float:
    """스캔 쪽 출력 어림에 곱할 값. 스캔은 조각들 줄 높이 비율로 1차 맞춤(행배범위 안). 조각이 반 넘게 사진이면
    글덩이 수로 (`사진출력바닥` + `사진덩이토큰` × 덩이) ÷ `기본출력어림`(사진배범위 안). 못 재면 1."""
    값 = [v for v in (_행(c) for c in 조각) if v]
    높이 = sum(v[1] for v in 값)
    if not 높이:
        return 1.0
    if 2 * sum(v[2] for v in 값) > len(값):
        배 = (사진출력바닥 + 사진덩이토큰 * sum(v[3] for v in 값 if len(v) >= 4)) / 기본출력어림
        return min(max(배, 사진배범위[0]), 사진배범위[1])
    비율 = sum(v[0] for v in 값) / 높이
    return min(max((비율 - 행바닥) / (기준행 - 행바닥), 행배범위[0]), 행배범위[1])


def _지침토큰() -> int:
    return int(len(_지침()) * 지침토큰배)


캐시살이 = 300                      # 지침 캐시가 사는 초(ephemeral 5분, 읽을 때마다 다시 5분)


def _캐시기록경로() -> str:
    return os.path.join(작업뿌리(), "지침캐시.json")


def _지침열쇠() -> str:
    return hashlib.sha1(_지침().encode("utf-8")).hexdigest()


def 캐시적기(모델: str) -> None:
    """판독을 부른 뒤: 이 지침·모델 캐시가 지금 살아 있다고 적는다(`예상` 이 첫 쪽을 읽기 값으로 셈)."""
    try:
        p = Path(_캐시기록경로())
        옛 = json.loads(글읽기(p)) if p.is_file() else {}
        옛[모델] = {"지침": _지침열쇠(), "때": time.time()}
        p.parent.mkdir(parents=True, exist_ok=True)
        바꿔쓰기(p, json.dumps(옛, ensure_ascii=False))
    except (OSError, ValueError):
        pass


def 캐시살았나(모델: str, 지금: float | None = None) -> bool:
    """같은 지침을 이 모델로 `캐시살이` 초 안에 부른 적이 있나."""
    try:
        r = json.loads(Path(_캐시기록경로()).read_text("utf-8")).get(모델) or {}
    except (OSError, ValueError):
        return False
    return r.get("지침") == _지침열쇠() and 0 <= (지금 or time.time()) - float(r.get("때") or 0) < 캐시살이


def 예상(w: 손작업) -> float:
    """지침은 모델마다 첫 쪽만 캐시 쓰기로 보고,
    같은 지침 캐시를 5분 안에 쓴 적이 있으면(`캐시살았나`) 첫 쪽도 읽기 값으로 본다."""
    if _손풀이().해설입력(w):                  # 해설지: 읽기는 0원, 손풀이 짓기만(끈 작업은 0)
        return _손풀이().예상(w)
    지침토큰 = _지침토큰()
    달러, 쓴모델 = 0.0, set()
    for s in w.쪽들():
        m, _ = 모델(w, s.get("종류", "스캔"))
        p = API.가격.get(m) or API.가격[API.검수모델]
        그림 = sum(_그림토큰(c) for c in s.get("조각", []))
        읽기 = m in 쓴모델 or 캐시살았나(m)
        쓴모델.add(m)
        출력 = 출력어림.get(m, 기본출력어림) * (출력배(s.get("조각", [])) if s.get("종류", "스캔") == "스캔" else 1.0)
        달러 += (그림 * p[0] + 지침토큰 * (p[2] if 읽기 else p[1]) + 출력 * p[3]) / 1e6
    return 달러


# ───────────────────────────────────────────── 판독
def _지침() -> str:
    return Path(경로.자료("core", "툴", "손필기", "지침", "풀이판독.md")).read_text("utf-8")


def _png(path: str) -> bytes:
    """조각 그림 → png 바이트(png 가 아니면 바꿔서)."""
    b = Path(path).read_bytes()
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return b
    from PIL import Image
    with Image.open(io.BytesIO(b)) as im:
        out = io.BytesIO()
        im.convert("RGB").save(out, "PNG")
        return out.getvalue()


def _가짜판독(w: 손작업, k: int, 머리: str = "", 기본=None):
    """시험 모드 응답: 작업 폴더 `시험응답\\<머리>pNNN.json` 이 있으면 그것, 없으면 기본(), 그것도 없으면 합성 풀이 한 쪽.
    노트 고침 다시 읽기는 머리 「다시」."""
    def 만들기():
        준비된 = w.폴더 / "시험응답" / f"{머리}p{k:03d}.json"
        if 준비된.is_file():
            return 준비된.read_text("utf-8")
        if 기본 is not None:
            return 기본()
        return {"lines": [
            {"kind": "본문", "text": f"{k}) $f(x)=x^{{2}}-2x$ 의 극값", "to": None},
            {"kind": "본문", "text": "$f'(x)=2x-2=0$", "to": None},
            {"kind": "주석", "text": "미분해서 0 인 곳", "to": "$f'(x)$"},
            {"kind": "본문", "text": "$\\therefore x=1$, 극솟값 $f(1)=-1$", "to": None},
            {"kind": "그림", "text": "아래로 볼록한 포물선, 꼭짓점 (1, -1)", "to": None},
        ], "doubt": ["1: 2x 의 2 가 z 인지(예시)"]}
    return 만들기


def _그림크기(path: str) -> tuple[int, int] | None:
    """조각 그림 픽셀 (폭, 높이). 판독이 `그림상자` 를 그 조각 픽셀로 적는다. 못 읽으면 None."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:  # noqa: BLE001
        return None


def _요청(w: 손작업, k: int, 고른: list[int] | None = None) -> dict:
    """쪽 판독 요청. 고른: 그 쪽 조각 번호(1부터) 가운데 이번에 보낼 것(잘려서 나눠 읽을 때). 번호는 쪽 전체 번호 그대로."""
    s = w.쪽(k)
    조각 = s.get("조각", [])
    if s.get("종류") == "칠판":
        머리 = f"칠판 판서 {s.get('번호', k)} · 조각 {len(조각)}개(왼쪽에서 오른쪽, 40px 겹침) · 지침 「칠판 판서」 절대로"
    else:
        머리 = f"쪽 {s.get('번호', k)} · 조각 {len(조각)}개(위에서 아래로)"
    번호들 = list(range(1, len(조각) + 1)) if 고른 is None else 고른
    if 고른 is not None:
        머리 += (f" · 이번에는 조각 {번호들[0]}~{번호들[-1]}만 옮김(나머지 조각은 따로 읽음, 이 조각들에 든 줄만,"
               f" 조각 경계에 걸친 줄은 그 줄이 더 많이 든 조각 쪽에서)")
    내용 = [{"type": "text", "text": 머리}]
    for i in 번호들:
        c = 조각[i - 1]
        크기 = _그림크기(c)
        내용.append({"type": "text", "text": f"조각 {i} ({크기[0]}×{크기[1]})" if 크기 else f"조각 {i}"})
        내용.append(API.그림블록(_png(c)))
    m, e = 모델(w, s.get("종류", "스캔"))
    return {"지침": _지침(), "내용": 내용, "모델": m, "effort": e}


최대깊이 = 3
_수식밖낱자 = re.compile(r"(?<![A-Za-z\\])([A-Za-z])\(")


def 낱자수식(t: str) -> str:
    """수식 밖 「n(전체)」 의 n 처럼 괄호 앞 영문 낱자를 수식으로: `$n$(전체)`. 괄호 안이 영문·숫자뿐이면 통째로 `$f(x)$`."""
    out, 자리 = [], 0
    for m in re.finditer(r"\$[^$]*\$", t):
        out += [t[자리:m.start()], m.group(0)]
        자리 = m.end()
    out.append(t[자리:])
    for i in range(0, len(out), 2):                 # 짝수 칸 = 수식 밖
        바깥, 새, 자리 = out[i], [], 0
        for m in _수식밖낱자.finditer(바깥):
            새.append(바깥[자리:m.start()])
            안 = re.match(r"([A-Za-z0-9+\-*/=,. ]*[A-Za-z0-9])\)", 바깥[m.end():])
            if 안:
                새.append(f"${m.group(1)}({안.group(1)})$")
                자리 = m.end() + 안.end()
            else:
                새.append(f"${m.group(1)}$(")
                자리 = m.end()
        out[i] = "".join(새) + 바깥[자리:]
    return "".join(out)


_확률기호 = re.compile(r"(?<![\\A-Za-z{])(?:([EV])\((?=[^()$]*[XYZ])|(P)\((?=[^()$]*[A-Z]))")


def 확률기호(t: str) -> str:
    """수식 안 확률·평균·분산 기호를 정체로: `P(X=1)`·`E(X)`·`V(X)` → `\\mathrm{P}(…)`.
    E·V 는 괄호 안에 확률변수(X·Y·Z)가 있을 때, P 는 대문자(사건·확률변수)가 있을 때만(다항식 P(x) 는 그대로)."""
    return re.sub(r"\$[^$]*\$", lambda m: _확률기호.sub(lambda k: "\\mathrm{%s}(" % (k.group(1) or k.group(2)),
                                                        m.group(0)), t)


최대칸 = 3


def 칸정리(줄들: list[dict]) -> None:
    """나란한 칸 번호를 노트조판이 읽는 꼴로 고친다(제자리). `칸` 이 달린 줄이 이어지고 번호가 줄지 않는 덩이가
    나란한 칸 하나(노트조판 `칸묶음들` 과 같은 규칙). 덩이 안 번호가 한 가지뿐이면 나란한 게 아니라 `칸` 을 빼고,
    번호가 건너뛰거나 1 부터 시작했으면(1·2, 0·2) 0 부터 잇는 번호로 고친다."""
    i, n = 0, len(줄들)
    while i < n:
        if "칸" not in 줄들[i]:
            i += 1
            continue
        j = i + 1
        while j < n and "칸" in 줄들[j] and 줄들[j]["칸"] >= 줄들[j - 1]["칸"]:
            j += 1
        번호 = sorted({z["칸"] for z in 줄들[i:j]})
        for z in 줄들[i:j]:
            if len(번호) < 2:
                del z["칸"]
            else:
                z["칸"] = 번호.index(z["칸"])
        i = j


def _납작(t: str) -> str:
    return "".join(c for c in t if c not in "$ ")


def 형광거르기(항들, text: str) -> list[str]:
    """판독 `형광`(두른 항 글 목록) → 그 줄 text 에 실제로 든 항만(`$`·띄어쓰기는 무시, 겹친 것은 하나). 확률 기호를
    정체로 바꾼 text 와도 맞도록 항에도 같은 바꿈을 해 본다. 옛 판독(칸 없음)·문자열 아닌 값은 빈 목록.
    같은 항이 한 줄에 여럿일 때 판독이 붙인 번째(`항#2`)는 남긴다(노트가 그 자리에 칠함)."""
    from 툴.손필기.노트조판.조판 import 번째나누기
    out = []
    if not isinstance(항들, list):
        return out
    납작 = _납작(text)
    for v in 항들:
        if not isinstance(v, str) or not _납작(v):
            continue
        v, 번째 = 번째나누기(text, v.strip().strip("$").strip())
        꼬리 = f"#{번째}" if 번째 > 1 else ""
        for 후보 in (v, 확률기호(f"${v}$")[1:-1]):
            if _납작(후보) in 납작 and 후보 + 꼬리 not in out:
                out.append(후보 + 꼬리)
                break
    return out


왼묶음꼴들 = ("(", "[", "{")


def 왼묶음정리(줄들: list[dict]) -> None:
    """`왼묶음` N(왼쪽 괄호로 묶은 첫 줄부터 N 줄)을 남은 줄·다음 왼묶음 앞까지로 자르고, 그림 줄을 만나면 거기서 끊는다.
    두 줄이 안 되면 묶음을 뺀다. 묶인 줄 안에서 다시 시작한 왼묶음도 뺀다(겹친 괄호는 바깥 것만)."""
    끝 = 0
    for i, z in enumerate(줄들):
        n = z.get("왼묶음")
        if not n:
            continue
        m = 1
        while m < n and i + m < len(줄들) and 줄들[i + m]["kind"] != "그림" and not 줄들[i + m].get("왼묶음"):
            m += 1
        if i < 끝 or m < 2 or z["kind"] == "그림":
            for k in ("왼묶음", "왼묶음꼴", "왼묶음옆"):
                z.pop(k, None)
            continue
        z["왼묶음"], 끝 = m, i + m
        앞 = 줄들[i - 1] if i else None
        머리 = re.match(r"\$\s*\\Rightarrow(?![A-Za-z])\s*", z["text"])
        if (머리 and not z.get("왼묶음옆") and 앞 and 앞["kind"] == "본문" and 앞["text"].endswith("$")
                and z["text"][머리.end():].strip("$ ")):
            # 괄호 바로 왼쪽 ⇒ 는 앞 줄 끝에
            if not re.search(r"\\Rightarrow\s*\$$", 앞["text"]):
                앞["text"] = 앞["text"][:-1].rstrip() + " \\Rightarrow$"
            나머지 = z["text"][머리.end():]
            if 나머지.startswith("$"):
                # `$\Rightarrow$ $…$`: ⇒ 수식이 거기서 닫혔다. 닫는 $ 를 버리고 뒤 수식을 그대로 둔다
                z["text"] = 나머지[1:].lstrip()
            else:
                z["text"] = "$" + 나머지


def 색항거르기(항들, text: str, 줄색: str) -> list[dict]:
    """판독 `색항`([{"항", "색"}]) → 그 줄 text 에 든 항이고(`형광거르기` 와 같은 맞춤, `#n` 유지) 색이 `색들` 안이며
    줄 색과 다른 것만. 같은 항은 처음 것 하나. 옛 판독(칸 없음)·꼴이 틀린 값은 빈 목록."""
    out = []
    if not isinstance(항들, list):
        return out
    for v in 항들:
        if not isinstance(v, dict) or v.get("색") not in 색들 or v["색"] == 줄색:
            continue
        항 = 형광거르기([v.get("항")], text)
        if 항 and all(o["항"] != 항[0] for o in out):
            out.append({"항": 항[0], "색": v["색"]})
    return out


def 상자정리(줄들: list[dict]) -> None:
    """`상자줄` N(여러 줄을 두른 네모의 첫 줄부터 N 줄)을 남은 줄 수까지로 자른다. 그림 줄은 끊지 않는다(정리 상자가
    그림을 품을 수 있다, `왼묶음정리` 와 다름). 두 줄이 안 되면 뺀다. 상자 안에서 다시 시작한 상자는 뺀다(겹친 상자는
    바깥 것만). `상자색` 은 상자가 남을 때만, 색 이름이 아니면 `검정`."""
    끝 = 0
    for i, z in enumerate(줄들):
        n = z.get("상자줄")
        if not n:
            continue
        m = min(n, len(줄들) - i)
        if i < 끝 or m < 2:
            z.pop("상자줄", None)
            z.pop("상자색", None)
            continue
        z["상자줄"], 끝 = m, i + m
        if z.get("상자색") not in 색들:
            z["상자색"] = "검정"


def _상자(글, 조각수: int | None = None) -> str | None:
    """`그림상자` 글 「조각번호 x0 y0 x1 y1」 → 다듬은 같은 꼴 글(조각 번호 1~조각수, 네 정수, x1>x0, y1>y0). 아니면 None."""
    m = re.fullmatch(r"\s*(\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s*", str(글 or ""))
    if not m:
        return None
    n, x0, y0, x1, y1 = map(int, m.groups())
    if n < 1 or (조각수 is not None and n > 조각수) or x1 <= x0 or y1 <= y0:
        return None
    return f"{n} {max(0, x0)} {max(0, y0)} {x1} {y1}"


def 정리(data: dict, 조각수: int | None = None) -> dict:
    """판독 응답을 저장 꼴로: 모르는 kind 는 본문, 빈 줄은 뺀다, doubt 는 글 목록.
    `이음`(앞 줄 식을 `=` 로 잇는 줄)은 참일 때만, `묶음`(중괄호로 묶은 바로 앞 줄 수)은 1 이상일 때만 남긴다.
    `왼묶음`(왼쪽 괄호로 묶은 첫 줄부터 줄 수)·`왼묶음꼴`·`왼묶음옆` 은 `왼묶음정리` 로 거른다(옛 판독엔 없음).
    `↳` 갈래 줄이 앞 줄보다 얕지 않게 깊이를 하나 더 준다. `칸`(나란한 칸 번호)은 `칸정리` 로 거른다.
    `형광`(답이 아닌 두른 항)은 그 줄 text 에 든 항만 남기고, 하나도 없으면 칸을 뺀다(`형광거르기`).
    `그림상자`(그림 자리)는 그림 줄에서 `_상자` 를 통과한 것만 남긴다(조각수를 주면 조각 번호도 본다).
    `색`(펜 색)은 `색들` 안이고 검정이 아닐 때만(주석 줄은 검정도 남겨 본문 색으로), `색항`(줄 안 다른 색 항)은 `색항거르기`, `상자줄`(여러 줄 상자)·`상자색` 은
    `상자정리` 로 거른다(옛 판독엔 없음, 그러면 노트는 역할 색)."""
    줄들 = []
    for x in data.get("lines") or []:
        t = str(x.get("text") or "").strip()
        if not t:
            continue
        줄 = {"kind": x.get("kind") if x.get("kind") in 종류들 else "본문", "text": t,
              "to": (str(x["to"]).strip() or None) if x.get("to") else None}
        if x.get("역할") in 역할들:
            줄["역할"] = x["역할"]
        if isinstance(x.get("깊이"), int) and not isinstance(x.get("깊이"), bool):
            줄["깊이"] = max(0, min(최대깊이, x["깊이"]))
        if isinstance(x.get("답상자"), bool):
            줄["답상자"] = x["답상자"]
        if x.get("이음") is True and 줄들:
            줄["이음"] = True
        if isinstance(x.get("묶음"), int) and not isinstance(x.get("묶음"), bool) and x["묶음"] >= 1 and 줄들:
            줄["묶음"] = min(x["묶음"], len(줄들))
        if isinstance(x.get("왼묶음"), int) and not isinstance(x.get("왼묶음"), bool) and x["왼묶음"] >= 2:
            줄["왼묶음"] = x["왼묶음"]                      # 줄 수는 다 모은 뒤 `왼묶음정리` 가 남은 줄 수로 자른다
            줄["왼묶음꼴"] = x["왼묶음꼴"] if x.get("왼묶음꼴") in 왼묶음꼴들 else "{"
            if x.get("왼묶음옆") is True and 줄들:
                줄["왼묶음옆"] = True
        부모 = next((z for z in reversed(줄들) if not z["text"].startswith("↳")), None)   # 잇단 ↳ 는 같은 줄에 매달림
        if t.startswith("↳") and 부모 is not None and 줄.get("깊이", 0) <= 부모.get("깊이", 0):
            줄["깊이"] = min(최대깊이, 부모.get("깊이", 0) + 1)
        if isinstance(x.get("칸"), int) and not isinstance(x.get("칸"), bool) and 0 <= x["칸"] <= 최대칸:
            줄["칸"] = x["칸"]
        줄["text"] = 확률기호(낱자수식(줄["text"]))
        형광 = 형광거르기(x.get("형광"), 줄["text"])
        if 형광:
            줄["형광"] = 형광
        상자 = _상자(x.get("그림상자"), 조각수) if 줄["kind"] == "그림" else None
        if 상자:
            줄["그림상자"] = 상자
        if x.get("색") in 색들 and (x["색"] != "검정" or 줄["kind"] == "주석"):
            줄["색"] = x["색"]                             # 주석 「검정」은 남김: 없으면 노트가 덧말 색(분홍)으로 그림
        색항 = 색항거르기(x.get("색항"), 줄["text"], 줄.get("색", "검정"))
        if 색항:
            줄["색항"] = 색항
        if isinstance(x.get("상자줄"), int) and not isinstance(x.get("상자줄"), bool) and x["상자줄"] >= 2:
            줄["상자줄"] = x["상자줄"]                      # 줄 수는 다 모은 뒤 `상자정리` 가 자른다
            줄["상자색"] = x.get("상자색")
        줄들.append(줄)
    칸정리(줄들)
    왼묶음정리(줄들)
    상자정리(줄들)
    return {"lines": 줄들, "doubt": [str(d).strip() for d in data.get("doubt") or [] if str(d).strip()]}


# 헷갈린 두 값: 「`2`/`z`」 · 「1 과 l」 · 「2 가 z 인지」
_헷갈림 = re.compile(r"[`'\"「]?([^\s`'\"「」/,]{1,6})[`'\"」]?\s*(?:/|와|과|↔|vs|가|이)\s*"
                  r"[`'\"「]?([^\s`'\"「」/,]{1,6})[`'\"」]?")


# 질문으로 묻지 않는 doubt: 모델이 한 일을 알리는 말, 풀이에 안 담는 것, 본문/주석 갈래 고민
_불확실말 = re.compile(r"불확실|확실하지|헷갈|인지|확인 필요|불분명|흐릿|흐리|일 수|읽힐|구분|애매|여부|유무|위치|비슷|처럼 보|같이 보|보이나|\?")
_묻지않음 = (
    re.compile(r"옮기지 않|적지 않|생략|빼고"),                                  # 안 옮긴 것(빈 동그라미 등), 그림 관계
    re.compile(r"한 번만 옮김|두 번 보임|합쳐 옮김|한 줄로 합침"),                    # 조각 겹침, 줄 합침
    re.compile(r"(?:주석|본문|덧말|강조)(?:으로|이|일|인지|색|\s*/)|분류|역할"),          # 본문↔주석 갈래
    re.compile(r"색이 (?:안 )?보이지|색 구분|색 펜 여부|흑백|색을 알 수"),          # 흑백 스캔에서 색 묻기
    re.compile(r"펜 색|무슨 색|색인지|색이 (?:파랑|빨강|초록|분홍|주황|보라|검정)|색항|"
               r"상자(?:가|의) (?:범위|어디)|네모(?:가|의) 범위|상자줄|상자색"),               # 펜 색·정리 상자 범위
    re.compile(r"계산 실수|앞 줄과 값이 안 맞|값이 안 맞"),                          # 쓴 그대로 옮기는 틀린 계산
    re.compile(r"보이는 대로만|세부 형태|화살표 대상|\bto\b 를"),                   # 그림 모양·가리킨 대상(글이 안 바뀜)
)
_줄머리 = re.compile(r"\s*(?:줄\s*)?(\d+(?:\s*[,·、]\s*\d+)*)\s*(?:번째)?\s*(?:줄)?\s*[:：.)\]]\s*(.*)", re.S)


_두값 = re.compile(r"[^\s/]{1,8}\s*(?:/|와|과|↔|vs)\s*[^\s/]{1,8}")      # 「2 와 z」 · 「a/p」


_한글 = re.compile(r"[가-힣]")


def 묻을만한가(d: str) -> bool:
    """줄 번호를 뗀 doubt 글이 사람에게 물을 값어치가 있는가: 글자 값이 둘로 읽혀 최종 글이 달라지는 헷갈림만."""
    if re.search(r"번호|로마\s*숫자", d) and "동그라미" not in d:     # i)·ii)·I) 차례 번호는 앞뒤로 정해진다
        return False
    if not (_불확실말.search(d) or (len(d) <= 40 and _두값.search(d))):
        return False
    return not any(r.search(d) for r in _묻지않음)


def 질문들(data: dict) -> list[dict]:
    """doubt → 질문 목록. 「줄: 무엇이 헷갈림」에서 줄을 찾고, 「a/b」 꼴이면 바꾼 값도 선택지로.
    물을 값어치 없는 doubt(`묻을만한가`)는 거르고, 같은 줄의 doubt 는 한 질문으로 묶는다.
    「3, 8, 13: …」처럼 여러 줄에 걸친 하나의 헷갈림은 첫 줄 한 질문으로 둔다."""
    줄들 = data.get("lines") or []
    묶음: dict[int, list[str]] = {}
    out = []
    for d in data.get("doubt") or []:
        m = _줄머리.match(d)
        줄 = None
        if m:
            첫 = int(re.split(r"\D+", m.group(1).strip())[0])
            줄 = 첫 if 첫 < len(줄들) else None
        물음 = (m.group(2).strip() if m and 줄 is not None else "") or d
        if not 묻을만한가(물음):
            continue
        if 줄 is None:
            out.append({"물음": 물음, "줄": None})
        elif 줄 in 묶음:
            if 물음 not in 묶음[줄]:
                묶음[줄].append(물음)
        else:
            묶음[줄] = [물음]
            out.append({"물음": None, "줄": 줄})
    result = []
    for i, q in enumerate(out, 1):
        if q["줄"] is None:
            result.append({"id": f"doubt{i}", "칸": "", "물음": q["물음"],
                           "선택지": [{"말": "확인함", "값": ""}], "직접입력": False, "답": None})
            continue
        줄 = q["줄"]
        물음 = " / ".join(묶음[줄])
        지금 = 줄들[줄]["text"]
        선택지 = [{"말": f"읽은 대로 · {지금}", "값": 지금}]
        for a, b in _헷갈림.findall(물음):
            if _한글.search(a + b):                       # 「번호」「한」 같은 문장 속 낱말은 바꿀 값이 아니다
                continue
            for 옛, 새 in ((a, b), (b, a)):
                if 옛 in 지금 and 새 not in 지금:
                    v = 지금.replace(옛, 새, 1)
                    if all(c["값"] != v for c in 선택지):
                        선택지.append({"말": f"「{새}」로 · {v}", "값": v})
                    break
        result.append({"id": f"doubt{i}", "칸": f"lines[{줄}]", "물음": 물음,
                       "선택지": 선택지[:4], "직접입력": True, "답": None})
    return result


def _받기(w: 손작업, k: int, r: API.응답) -> dict:
    data = 정리(r.json(), len(w.쪽(k).get("조각", [])) or None)
    data["_지침열쇠"] = _지침열쇠()               # 어느 지침으로 읽었나(`옛지침`: 지침이 바뀐 뒤 같은 그림을 다시 넣을 때)
    w.쪽쓰기(k, data, "판독원본")
    data["질문"] = 질문들(data)
    w.쪽쓰기(k, data)
    return data


판독최대출력 = 20000


def _나눠읽기(w: 손작업, k: int, 번호들: list[int]) -> dict:
    """최대 출력에서 잘린 쪽을 조각 번호 앞 절반·뒤 절반으로 나눠 따로 읽고 판독 응답 하나로 잇는다(절반도 잘리면 또 나눔).
    뒤 절반 doubt 의 줄 번호는 앞 절반 줄 수만큼 민다. 조각 경계에서 두 번 옮긴 줄(앞 끝 = 뒤 처음)은 하나만 둔다."""
    if len(번호들) < 2:
        raise API.API오류("나눠 읽어도 응답이 길어 잘림(최대 출력 초과)", "잘림")
    가운데 = len(번호들) // 2
    lines, doubt = [], []
    for 반 in (번호들[:가운데], 번호들[가운데:]):
        q = _요청(w, k, 반)
        try:
            r = API.부르기(q["지침"], q["내용"], 모델=q["모델"], effort=q["effort"], 최대출력=판독최대출력,
                         스키마=판독스키마, 작업=w.이름, 용도="손필기판독", 가짜=_가짜판독(w, k, f"나눔{반[0]}_"))
            d = r.json()
            if not r.가짜:
                캐시적기(q["모델"])
        except API.API오류 as e:
            if e.종류 != "잘림" or len(반) < 2:
                raise
            d = _나눠읽기(w, k, 반)
        새 = list(d.get("lines") or [])
        if lines and 새 and _납작(str(lines[-1].get("text") or "")) == _납작(str(새[0].get("text") or "")):
            새 = 새[1:]
            밀기 = len(lines) - 1
        else:
            밀기 = len(lines)
        for x in d.get("doubt") or []:
            m = _줄머리.match(str(x))
            if m and 밀기:
                번호 = ", ".join(str(int(v) + 밀기) for v in re.split(r"\s*[,·、]\s*", m.group(1).strip()))
                x = f"{번호}: {m.group(2)}"
            doubt.append(x)
        lines += 새
    return {"lines": lines, "doubt": doubt}


def 쪽판독(w: 손작업, k: int) -> dict:
    """쪽 하나를 읽는다. 최대 출력(`판독최대출력`)에서 잘리면 실패로 두지 않고 조각을 나눠 다시 읽는다(`_나눠읽기`).
    잘린 첫 응답 값은 사용량 기록에 남는다(돈은 나감)."""
    q = _요청(w, k)
    try:
        r = API.부르기(q["지침"], q["내용"], 모델=q["모델"], effort=q["effort"], 최대출력=판독최대출력,
                     스키마=판독스키마, 작업=w.이름, 용도="손필기판독", 가짜=_가짜판독(w, k))
    except API.API오류 as e:
        if e.종류 != "잘림":
            raise
        if not API.시험모드():
            캐시적기(q["모델"])
        return _받기(w, k, API.응답(글=json.dumps(_나눠읽기(w, k, list(range(1, len(w.쪽(k).get("조각", [])) + 1))),
                                             ensure_ascii=False), 모델=q["모델"]))
    if not r.가짜:
        캐시적기(q["모델"])
    return _받기(w, k, r)


def 판독(w: 손작업, 진행=None, 일꾼: int = 0) -> list[str]:
    """안 읽은 쪽을 읽는다. 진행(끝난 수, 전체, 쪽). 실패한 쪽의 까닭 목록(`실패글`).
    첫 쪽은 혼자 불러 지침 캐시를 쓰고 나머지는 동시에(한글 변환기 `_쪽마다` 그대로)."""
    from 툴.한글변환 import 파이프라인 as HP
    차례 = w.차례들()
    남은 = 남은쪽(w)
    끝 = len(차례) - len(남은)
    if 진행:
        진행(끝, len(차례), None)
    실패 = HP._쪽마다(쪽판독, w, 남은, 끝, len(차례), 진행, 일꾼)
    # 해설지 입력이면 읽은 줄 → 손풀이 대본. 옵션 켜진 해설지는 그림마다 명세도 읽는데
    # 그림은 원문만 보므로 짓기와 **같이** 돈다. 못 읽은 그림은 원본 그대로라 실패에 안 셈.
    if _손풀이().해설지(w):                   # 문제지 PDF 는 쓰기 앞에 읽는다
        실패 += 문제읽기(w, 진행, 일꾼)
    실패 += _짓기와그림(w, 진행, 일꾼)
    풀이줄올리기(w)
    return 실패


class _그림멈춤(Exception):
    """짓기가 멈추거나 실패해 뒤에서 돌던 그림 읽기를 접음."""


def _짓기와그림(w: 손작업, 진행, 일꾼: int) -> list[str]:
    """손풀이 짓기와 그림 읽기를 같이 돌린다. 그림 진행은 짓기가 끝난 뒤에만 창에 보인다(막대가 둘 사이를 오가지 않게).
    짓기가 예외(멈춤·키 문제)로 끝나면 그림은 다음 진행 때 접는다. 그림 쪽 예외는 짓기가 끝난 뒤 올린다."""
    import threading
    G = _그림읽기()
    상태 = {"보임": False, "멈춤": False}
    그림오류: list[BaseException] = []

    def 그림진행(a, b, p):
        if 상태["멈춤"]:
            raise _그림멈춤()
        if 상태["보임"] and 진행:
            진행(a, b, p)

    def 그림일():
        try:
            G.읽기(w, 그림진행, 일꾼)
        except BaseException as e:  # noqa: BLE001  짓기 쪽 스레드에서 올린다
            그림오류.append(e)

    t = threading.Thread(target=그림일, daemon=True, name="그림읽기")
    t.start()
    try:
        실패 = _손풀이().짓기(w, 진행, 일꾼)
        if t.is_alive():
            상태["보임"] = True
            if 진행:
                전체 = len(G.그림들(w))
                진행(전체 - len(G.남은그림(w)), 전체, G.진행표)
    except BaseException:
        상태["멈춤"] = True
        t.join()            # 그림 쪽도 줄에 남은 것은 안 띄우고 나간 것만 받은 뒤 「멈춤」
        raise
    t.join()
    if 그림오류 and not isinstance(그림오류[0], _그림멈춤):
        raise 그림오류[0]
    return 실패


def 남은쪽(w: 손작업) -> list[int]:
    """아직 판독 안 한 쪽 차례(`판독` 이 부를 쪽)."""
    return [k for k in w.차례들() if w.읽은쪽(k) is None]


# ───────────────────────────────────────────── 조판
def 줄목록(w: 손작업) -> list[list[dict]]:
    """읽은 쪽마다 줄 목록(안 읽은 쪽은 뺀다). 자른 그림이 있는 그림 줄엔 `그림파일`(전체 경로)·`그림크기` 가 붙는다."""
    out = []
    for k in w.차례들():
        d = w.읽은쪽(k)
        if not d or not d.get("lines"):
            continue
        lines = [dict(x) for x in d["lines"]]
        그림붙이기(w, k, lines)
        for x in lines:
            if "그림파일" in x:
                x["그림파일"] = 그림경로(w, x)
                if not x["그림파일"]:
                    x.pop("그림파일")
                    x.pop("그림크기", None)
        out.append(lines)
    return out


def _들여쓴문단(머리, 바탕: int, 왼pt: float) -> int:
    """paraPr `바탕` 을 본떠 왼쪽 여백만 준 문단모양. 한글은 HwpUnitChar 갈래에 값, 기본 갈래에 두 배를 적는다."""
    본 = re.search(r'<hh:paraPr id="%d"[^>]*>.*?</hh:paraPr>' % 바탕, 머리.hdr, re.S).group(0)
    새id = max(int(v) for v in re.findall(r'<hh:paraPr id="(\d+)"', 머리.hdr)) + 1
    x = re.sub(r'id="\d+"', f'id="{새id}"', 본, count=1)
    v = round(왼pt * 100)
    case, 가름, default = x.partition("<hp:default>")
    case = re.sub(r'<hc:left value="-?\d+"', f'<hc:left value="{v}"', case)
    default = re.sub(r'<hc:left value="-?\d+"', f'<hc:left value="{2 * v}"', default)
    x = case + 가름 + default
    머리.hdr = 머리.hdr.replace("</hh:paraProperties>", x + "</hh:paraProperties>", 1)
    머리._세기("paraProperties")
    return 새id


# ── 긴 수식 나누기
# 손으로 한 줄에 길게 쓴 식(「a = b = c, d : e = 8 : 5」)은 수식 개체 하나가 단보다 넓어 단을 넘어 잘린다.
# 단 폭보다 넓은 수식은 맨 바깥(괄호·중괄호·\left…\right 밖)의 관계 기호 앞이나 쉼표 뒤에서 나눠
# 이어 줄(들여 쓴 문단)로 넘긴다. 그래도 넓은 덩이는 맨 바깥 +·- 앞에서, 그래도 넓으면 글자를 줄인다.
_관계명령 = ("\\le", "\\leq", "\\ge", "\\geq", "\\ne", "\\neq", "\\Rightarrow", "\\Leftrightarrow",
          "\\rightarrow", "\\to", "\\iff", "\\approx", "\\equiv")
수식여유pt = 4.0                 # 단 오른쪽 끝에 붙지 않게 남기는 몫
수식최소배 = 0.6                 # 줄여도 이보다 작게는 안 줄인다(baseUnit 600 = 6pt)


def _바깥자르기(tex: str, 더하기: bool = False) -> list[str]:
    """맨 바깥 끊을 자리로 tex 를 나눈다. 관계 기호(=·<·>·\\le·\\Rightarrow·\\to …)는 다음 덩이 머리로,
    쉼표는 앞 덩이 꼬리로. 더하기=True 면 이항 +·- 앞에서 끊는다(관계로는 못 끊을 때)."""
    out, 시작, 깊이, i, n = [], 0, 0, 0, len(tex)

    def 끊기(at):
        nonlocal 시작
        if tex[시작:at].strip():
            out.append(tex[시작:at])
            시작 = at
    while i < n:
        c = tex[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", tex[i:])
            명 = "\\" + m.group(1)
            if 명 in ("\\left", "\\begin"):
                깊이 += 1
            elif 명 in ("\\right", "\\end"):
                깊이 = max(0, 깊이 - 1)
            elif 명 in ("\\{", "\\lbrace"):
                깊이 += 1
            elif 명 in ("\\}", "\\rbrace"):
                깊이 = max(0, 깊이 - 1)
            elif 깊이 == 0 and not 더하기 and 명 in _관계명령:
                끊기(i)
            i += len(m.group(0))
            continue
        if c in "{([":
            깊이 += 1
        elif c in "})]":
            깊이 = max(0, 깊이 - 1)
        elif 깊이 == 0 and not 더하기 and c in "=<>":
            if not (i and tex[i - 1] in "<>!") :
                끊기(i)
        elif 깊이 == 0 and not 더하기 and c == ",":
            끊기(i + 1)
        elif 깊이 == 0 and 더하기 and c in "+-" and tex[:i].strip() and tex[:i].rstrip()[-1] not in "=<>+-(,^_{":
            끊기(i)
        i += 1
    if tex[시작:].strip():
        out.append(tex[시작:])
    return out


def 수식덩이들(tex: str, 폭pt: float, 잼, 첫폭pt: float | None = None) -> list[str]:
    """tex 를 폭pt 안에 드는 덩이들로(잼(tex) = pt 폭). 첫 덩이만 첫폭pt(앞 글 뒤 남은 자리) 안에.
    끊을 곳 사이 조각을 앞에서부터 모으다 넘치면 새 덩이. 조각 하나가 넘치면 +·- 로 한 번 더 나눈다."""
    첫폭pt = 폭pt if 첫폭pt is None else 첫폭pt
    if 잼(tex) <= 첫폭pt:
        return [tex]
    조각들 = []
    for p in _바깥자르기(tex):
        조각들 += _바깥자르기(p, 더하기=True) if 잼(p) > 폭pt else [p]
    덩이들: list[str] = []
    for p in 조각들:
        if 덩이들 and 잼(덩이들[-1] + p) <= (첫폭pt if len(덩이들) == 1 else 폭pt):
            덩이들[-1] += p
        else:
            덩이들.append(p)
    return [d.strip() for d in 덩이들 if d.strip()] or [tex]


_it첨자 = re.compile(r"(?<![A-Za-z])it\s*(?=[_^])")


def _한덩이(s: str, i: int) -> int:
    """s[i] 부터 첨자 인자 한 덩이(중괄호 묶음이나 낱말 하나)의 끝 자리."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i < len(s) and s[i] == "{":
        깊이 = 0
        for k in range(i, len(s)):
            깊이 += {"{": 1, "}": -1}.get(s[k], 0)
            if 깊이 == 0:
                return k + 1
        return len(s)
    m = re.compile(r"[A-Za-z]+|\d+|\S").match(s, i)
    return m.end() if m else i


def 첨자고침(script: str) -> str:
    """`{rm H} it _{2}` → `{rm H} _{it 2} it`: 글꼴 되돌림 `it` 바로 뒤의 첨자를 앞 글자에 붙인다.
    rhwp 는 `it` 뒤 첨자를 받침 없는 것으로 보고 「H_2」 처럼 글자 그대로 그린다.
    한글은 두 꼴이 같게 그리고, 첨자 안에도 `it` 를 넣어 로만체가 첨자로 번지지 않게 한다."""
    out, 자리 = [], 0
    for m in _it첨자.finditer(script):
        if m.start() < 자리:
            continue
        out.append(script[자리:m.start()])
        i = m.end()
        while i < len(script) and script[i] in "_^":
            끝 = _한덩이(script, i + 1)
            속 = script[i + 1:끝].strip()
            속 = 속[1:-1] if 속.startswith("{") and 속.endswith("}") else 속
            out.append(f"{script[i]}{{it {속}}} ")
            i = 끝
            while i < len(script) and script[i] == " ":
                i += 1
        out.append("it ")
        자리 = i
    out.append(script[자리:])
    return "".join(out)


class _줄짓개:
    """줄 글(`글 $수식$ 글`) → 문단 몇 개의 run 조각. 넓은 수식은 나눠 다음 문단(이어 줄)으로 넘긴다."""

    def __init__(self, 짓, g):
        import 수식크기
        import 문항조판 as Q
        self.짓, self.g, self._크기, self._토큰 = 짓, g, 수식크기.크기, Q._토큰

    def 폭(self, tex: str) -> float:
        return self._크기(첨자고침(self.짓._tex(tex)))[0] / 100

    def 수식(self, tex: str, 폭pt: float) -> str:
        """수식 개체 XML. 폭pt 보다 넓으면 baseUnit 을 줄여 넣는다."""
        return self.수식글(첨자고침(self.짓._tex(tex)), 폭pt)

    def 수식글(self, script: str, 폭pt: float) -> str:
        """한글 수식 글 → 수식 개체 XML(`수식` 과 같이 넓으면 줄임)."""
        import html
        import xml조판 as X
        w = self._크기(script)[0] / 100
        if w <= 폭pt:
            return self.짓.수식(script)
        기준 = max(int(1000 * 수식최소배), int(1000 * 폭pt / w))
        w, h, bl = self._크기(script, 기준)
        i, z = self.짓._새id()
        return X._수식틀.format(id=i, z=z, bl=bl, w=w, h=h, s=html.escape(script, quote=False)).replace(
            'baseUnit="1000"', f'baseUnit="{기준}"', 1)

    def 글폭(self, 글: str) -> float:
        """글·수식이 섞인 글의 어림 폭(pt)."""
        import 폭 as W
        x, 자리 = 0.0, 0
        for m in self._토큰.finditer(글 or ""):
            x += W.글폭(글[자리:m.start()], self.g.본문pt) + self.폭(m.group(1) or m.group(2)) + 1.0
            자리 = m.end()
        return x + W.글폭((글 or "")[자리:], self.g.본문pt)

    def 줄들(self, 글: str, 폭pt: float, 이어폭pt: float, 꼬리: tuple | None = None) -> list[list]:
        """[첫 문단 조각, 이어 줄 조각 …]. 줄바꿈 글자는 빈칸으로(R9).

        앞 글이 차지한 폭(x)을 세어, 수식이 남은 자리에 안 들면 남은 자리(단의 35% 이상일 때)에 맞춰 첫 덩이를
        나누고, 자리가 모자라면 수식을 통째로 이어 줄로 내린다. 수식 개체는 글자처럼 줄을 안 넘기므로 렌더 엔진에 맡기지 않는다.
        「$n$(전체)」 처럼 기호에 붙은 괄호 묶음은 남은 자리에 안 들면 묶음째 이어 줄로 내린다(괄호 안에서 안 끊김).
        꼬리 = (XML, 폭pt): 줄 끝에 붙일 개체(답 상자). 안 들면 이어 줄로. 뒤에 빈칸 하나를 붙인다: 개체 뒤에 글자가
        없으면 rhwp 가 그 줄을 문단 들여쓰기 없이 그리고 표를 앞 수식 위에 겹쳐 그린다."""
        import 폭 as W
        pt = self.g.본문pt
        줄들, x = [[]], 0.0

        def 폭(): return 이어폭pt if len(줄들) > 1 else 폭pt  # noqa: E704

        def 새줄():
            nonlocal x
            if 줄들[-1]:
                줄들.append([])
            x = 0.0

        def 읽기(조각글: str):
            nonlocal x
            자리 = 0
            for m in self._토큰.finditer(조각글):
                if m.start() > 자리:
                    t = re.sub(r"[\r\n]+", " ", 조각글[자리:m.start()])
                    줄들[-1].append(("t", t))
                    x = (x + W.글폭(t, pt)) % 폭()
                tex = m.group(1) or m.group(2)
                남은 = 폭() - x
                if self.폭(tex) <= 남은:
                    덩이들 = [tex]
                else:
                    덩이들 = 수식덩이들(tex, 이어폭pt, self.폭, 첫폭pt=남은) if 남은 >= 0.35 * 폭() else []
                    if not 덩이들 or self.폭(덩이들[0]) > 남은:      # 남은 자리에 첫 덩이가 안 듦: 이어 줄부터
                        새줄()
                        덩이들 = 수식덩이들(tex, 이어폭pt, self.폭, 첫폭pt=폭())
                for k, d in enumerate(덩이들):
                    if k:
                        줄들.append([])
                        x = 0.0
                    줄들[-1].append(("x", self.수식(d, 폭() - x)))
                    x += self.폭(d) + 1.0
                자리 = m.end()
            if 자리 < len(조각글):
                t = re.sub(r"[\r\n]+", " ", 조각글[자리:])
                줄들[-1].append(("t", t))
                x = (x + W.글폭(t, pt)) % 폭()

        for 조각글, 묶음 in 괄호묶음들(글 or ""):
            if 묶음 and x > 0 and x + self.글폭(조각글) > 폭() and self.글폭(조각글) <= 이어폭pt:
                새줄()
            읽기(조각글)
        if 꼬리:
            if x > 0 and x + 꼬리[1] > 폭():
                새줄()
            줄들[-1] += [("x", 꼬리[0]), ("t", " ")]
        return 줄들


def 괄호묶음들(글: str) -> list[tuple[str, bool]]:
    """글 → [(조각, 묶음인가)]. 묶음 = 수식이나 영문 낱자 바로 뒤 괄호부터 짝 괄호까지(「$n$(…$f$…)」·「f(…)」).
    괄호 안 `$…$` 의 괄호는 세지 않는다."""
    out, 시작, i, n = [], 0, 0, len(글)
    while i < n:
        if 글[i] == "$":
            j = 글.find("$", i + 1)
            if j < 0:
                break
            if j + 1 < n and 글[j + 1] == "(":
                머리 = i
            else:
                i = j + 1
                continue
            i = j + 1
        elif 글[i] == "(" and i and re.match(r"[A-Za-z]", 글[i - 1]) and not (i > 1 and re.match(r"[A-Za-z\\]", 글[i - 2])):
            머리 = i - 1
        else:
            i += 1
            continue
        # 글[i] == "(" : 짝을 찾는다(수식 안은 건너뜀)
        깊이, k = 0, i
        while k < n:
            if 글[k] == "$":
                e = 글.find("$", k + 1)
                k = n if e < 0 else e + 1
                continue
            깊이 += {"(": 1, ")": -1}.get(글[k], 0)
            k += 1
            if 깊이 == 0:
                break
        if 깊이:
            break
        if 머리 > 시작:
            out.append((글[시작:머리], False))
        out.append((글[머리:k], True))
        시작 = i = k
    if 시작 < n:
        out.append((글[시작:], False))
    return out or [(글, False)]


깊이칸 = 3                         # 갈래 깊이 한 단계 = 본문 세 글자(이어 줄 두 글자와 달라야 해설읽기가 가른다)
주석덧pt = 1.0                     # 메모 문단은 두 글자에 1pt 더 들인다: 나뉜 수식의 이어 문단(딱 두 글자)과 같으면
                                   # 해설읽기가 수식으로 시작하는 메모 `(4, 5)` 를 앞 줄 이어로 붙였다
_갈래번호들 = re.compile(r"case\s*[IVXivx\d]+|(?<![A-Za-z])[ivx]{1,4}\)|[①-⑳]")
_답틀 = ('<hp:tbl id="{id}" zOrder="{z}" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
       'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="0" '
       'rowCnt="1" colCnt="1" cellSpacing="0" borderFillIDRef="{bf}" noAdjust="0">'
       '<hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" protect="0"/>'
       '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
       'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" '
       'vertOffset="0" horzOffset="0"/><hp:outMargin left="141" right="141" top="0" bottom="{mb}"/>'
       '<hp:inMargin left="{m}" right="{m}" top="{mt}" bottom="{mt}"/><hp:tr>'
       '<hp:tc name="답상자" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
       '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" '
       'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" '
       'hasNumRef="0">{속}</hp:subList><hp:cellAddr colAddr="0" rowAddr="0"/>'
       '<hp:cellSpan colSpan="1" rowSpan="1"/><hp:cellSz width="{w}" height="{h}"/>'
       '<hp:cellMargin left="{m}" right="{m}" top="{mt}" bottom="{mt}"/></hp:tc></hp:tr></hp:tbl>')
답칸여백 = 283                      # 답 상자 안쪽 여백 HWPUNIT(1mm)
# 답 상자 바깥 아래 여백. 한글은 상자 높이로 줄을 키우면서 줄간격 몫을 안 더해 다음 문단이 붙어 보였다
#`). 본문 한 줄의 줄간격 몫(10pt × 60% = 6pt ≈ 2mm)쯤 띄운다
답칸아래 = 600


def 깊이들(줄들: list[dict]) -> list[int]:
    """줄마다 해설 hwpx 갈래 깊이. 판독 줄의 `깊이` 가 있으면 그것, 없으면(옛 판독·hwpx 에서 고친 줄) 역할로 센다:
    갈래 머리 0, 그 뒤 줄은 다음 갈래 머리까지 1, 갈래 번호를 둘 넘게 든 결론(「∴ case I ~ case IV」)은 갈래 밖 0."""
    out, 갈래 = [], False
    for x in 줄들:
        역할 = x.get("역할") or 해설읽기역할(x)
        d = x.get("깊이")
        if isinstance(d, int) and not isinstance(d, bool):
            d = max(0, min(최대깊이, d))
            갈래 = d >= 1 or 역할 == "갈래머리"
        elif 역할 == "갈래머리" and x.get("kind", "본문") == "본문":
            d, 갈래 = 0, True
        elif 역할 == "결론" and 갈래 and len(_갈래번호들.findall(x.get("text") or "")) >= 2:
            d, 갈래 = 0, False
        else:
            d = 1 if 갈래 else 0
        out.append(d)
    return out


def 해설읽기역할(x: dict) -> str:
    from 툴.손필기 import 해설읽기
    return 해설읽기.역할추정(x.get("text") or "", x.get("kind") or "본문")


def 결론머리(앞: str, tex: str) -> tuple[str, str] | None:
    """줄 끝 수식이 감쌀 `∴` 결론(`노트조판.조판.결론통째`: `∴ a = 1/2` 처럼 `이름 = 값`)이면 (∴ 앞 글, ∴ 부터의 글).
    `$\\therefore a = …$`·`$\\therefore$ $a = …$`·`∴ $a = …$` 셋 다, 상자 글은 원래 글 그대로(되읽기가 같게). 아니면 None."""
    from 툴.손필기.노트조판.조판 import 결론통째
    if not 결론통째(tex):
        return None
    if re.match(r"\s*\\therefore\b", tex):
        return 앞, f"${tex}$"
    m = re.search(r"(?:∴|\$\s*\\therefore\s*\$)(\s*)$", 앞)
    if m:
        return 앞[:m.start()], 앞[m.start():] + f"${tex}$"
    return None


def 답나누기(글: str) -> tuple[str, str | None]:
    """답 상자 줄 → (상자 앞 글, 상자에 넣을 글 `$…$`). 줄 끝 수식의 맨 바깥 마지막 `=` 뒤를 상자로(없으면 그 수식 전체),
    `∴ a = 1/2` 결론이면 ∴ 부터 통째(`결론머리`). 줄이 수식으로 안 끝나면 (글, None)."""
    m = None
    for m in re.finditer(r"\$([^$]+)\$", 글):
        pass
    if m is None or 글[m.end():].strip():
        return 글, None
    tex = m.group(1)
    결 = 결론머리(글[:m.start()], tex)
    if 결:
        return 결
    덩이 = _바깥자르기(tex)
    if len(덩이) > 1 and 덩이[-1].lstrip().startswith("=") and 덩이[-1].lstrip()[1:].strip():
        앞 = "".join(덩이[:-1]).rstrip() + " ="
        return 글[:m.start()] + f"${앞}$", f"${덩이[-1].lstrip()[1:].strip()}$"
    return 글[:m.start()].rstrip(), f"${tex}$"


def 답상자(짓, 줄짓: "_줄짓개", 글: str, bf: int, pp: int) -> tuple[str, float]:
    """글(`답나누기` 의 `$…$`, 앞에 `∴` 글이 붙을 수 있음)을 테두리 1×1 표(글자처럼, 칸 이름 「답상자」)로. (XML, 폭pt)."""
    import 폭 as W
    조각, w, h = [], 0, 0
    for p in re.split(r"(\$[^$]+\$)", 글):
        if p.startswith("$") and p.endswith("$") and len(p) > 1:
            script = 첨자고침(짓._tex(p[1:-1]))
            pw, ph, _ = 줄짓._크기(script)
            조각.append(("x", 짓.수식(script)))
            w, h = w + pw, max(h, ph)
        elif p:
            조각.append(("t", p))
            w, h = w + int(W.글폭(p, 줄짓.g.본문pt) * 100), max(h, int(줄짓.g.본문pt * 100))
    속 = 짓.문단(pp, 짓.run(짓.본문, 조각))
    W_, H = w + 2 * 답칸여백, h + 2 * (답칸여백 // 2)
    i, z = 짓._새id()
    return _답틀.format(id=i, z=z, bf=bf, w=W_, h=H, m=답칸여백, mt=답칸여백 // 2, mb=답칸아래, 속=속), W_ / 100 + 3.0


def 메모글(t: str) -> str:
    """주석 → 해설에 쓸 글. 괄호로 시작하는 메모(`$(A, B)$ :`·`(4, 5)`)는 그대로, 아니면 「(…)」 로 감싼다 괄호로 시작하지만 괄호 줄이 아닌 메모는 `해설읽기` 가 문단의 덧들임(`주석덧pt`)으로
    메모인 줄 안다."""
    return t if t.replace("$", "").strip().startswith("(") else f"({t})"


# ── 묶음(중괄호로 묶은 줄들 → 결과 줄)
_통수식 = re.compile(r"\s*\$([^$]+)\$\s*")
묶음줄임 = 0.9                   # 결과 줄을 `}` 오른쪽에 같이 두려고 줄여도 되는 데까지


def 통수식(t: str) -> str | None:
    """줄 전체가 수식 하나면 그 tex(묶음 행으로 쓸 수 있는 것만: 줄바꿈·환경 없음). 아니면 None."""
    m = _통수식.fullmatch(t or "")
    if not m or "\\\\" in m.group(1) or "\\begin" in m.group(1):
        return None
    return m.group(1).strip()


def 묶음들(줄들: list[dict]) -> dict[int, int]:
    """한 쪽 줄들 → {묶인 첫 줄 차례: 결과 줄 차례}. 결과 줄(`묶음: N`)의 바로 앞 N 줄이 모두 줄 전체가 수식인 본문이고
    (답상자·이음·묶음 아님) 앞 묶음과 안 겹칠 때만. 아니면 묶음은 옛 꼴(결과 줄 한 단 들임)로 둔다."""
    out, 끝 = {}, -1
    for r, x in enumerate(줄들):
        n = x.get("묶음")
        if (x["kind"] != "본문" or not isinstance(n, int) or isinstance(n, bool) or n < 1 or r - n <= 끝):
            continue
        행들 = 줄들[r - n:r]
        if all(y["kind"] == "본문" and 통수식(y["text"]) and not y.get("답상자") and not y.get("이음")
               and not y.get("묶음") for y in 행들):
            out[r - n], 끝 = r, r
    return out


def 묶음수식(행들: list[str], 결과: str | None = None) -> str:
    """묶인 줄 tex 들(과 결과 tex) → `\\left. \\begin{matrix} … \\end{matrix} \\right\\} 결과`. 해설읽기가 이 꼴을 다시 줄로 가른다."""
    tex = "\\left. \\begin{matrix} " + " \\\\ ".join(행들) + " \\end{matrix} \\right\\}"
    return tex + (" " + 결과 if 결과 else "")


def 묶음글(script: str) -> str:
    """묶음 수식 한글 글 → 묶인 줄을 왼쪽 맞춤(`matrix` 는 가운데 맞춤이라 `lpile`)."""
    return re.sub(r"^(\s*left\s+\.\s+)matrix\{", r"\1lpile{", script, count=1)


def 묶음문단(짓, 줄짓: "_줄짓개", 줄들: list[dict], 단: float, 깊이pp: dict, d: int, g) -> tuple[str | None, bool]:
    """묶인 줄들 + 결과 줄(맨 끝) → (문단 XML, 결과 줄도 넣었나). 묶인 줄은 왼쪽 맞춘 세로 쌓기에 오른쪽 `}`,
    결과 줄이 줄 전체가 수식이고 답상자가 아니며 한 줄에 들면(`묶음줄임` 까지 줄여서) `}` 오른쪽에 같이(원본 꼴), 아니면 묶인 줄만 넣고
    결과 줄은 다음 문단(한 단 더 들임)으로 둔다. 묶인 줄만으로도 줄여서 안 들면 (None, False): 옛 꼴로."""
    폭 = 단 - d * 깊이칸 * g.본문pt
    행들 = [통수식(y["text"]) for y in 줄들[:-1]]
    결과 = 줄들[-1]
    r = 통수식(결과["text"]) if 결과["kind"] == "본문" and not 결과.get("답상자") else None

    def 글(tex):
        return 묶음글(첨자고침(짓._tex(tex)))
    script, 같이 = None, False
    if r:
        script = 글(묶음수식(행들, r))
        같이 = 줄짓._크기(script)[0] / 100 * 묶음줄임 <= 폭
    if not 같이:
        script = 글(묶음수식(행들))
        if 줄짓._크기(script)[0] / 100 * 수식최소배 > 폭:
            return None, False
    return 짓.문단(깊이pp[d][0], 짓.run(짓.본문, [("x", 줄짓.수식글(script, 폭))])), 같이


_왼괄호 = {"(": ("\\left(", "("), "[": ("\\left[", "["), "{": ("\\left\\{", "lbrace")}


def 줄수식(t: str) -> str | None:
    """줄 글 → 수식 하나(수식 밖 글은 `\\text{…}`). 묶음 행으로 쓸 수 없는 것(줄바꿈·환경·빈 글)은 None."""
    if not (t or "").strip() or "\\\\" in t or "\\begin" in t or t.count("$") % 2:
        return None
    조각들 = [(k % 2 == 1, c.strip()) for k, c in enumerate(t.split("$")) if c.strip()]
    out = []
    for n, (수식, c) in enumerate(조각들):
        if not 수식:             # 수식 옆 글은 한 칸 띄운다(한글 수식은 띄어쓰기를 지우고 따옴표 안 빈칸만 남긴다)
            c = (" " if n else "") + c.replace("{", "(").replace("}", ")") + (" " if n < len(조각들) - 1 else "")
            c = "\\text{" + c + "}"
        out.append(c)
    return " ".join(out) or None


_앞화살 = re.compile(r"\\Rightarrow(?![A-Za-z])\s*")


def 왼묶음수식(행들: list[str], 꼴: str, 앞: str | None = None) -> str:
    """왼쪽 괄호로 묶은 줄 tex 들 → `(앞 식) \\left( \\begin{matrix} … \\end{matrix} \\right.`. 해설읽기가 다시 줄로 가른다."""
    tex = _왼괄호[꼴][0] + " \\begin{matrix} " + " \\\\ ".join(행들) + " \\end{matrix} \\right."
    return (앞 + " " + tex) if 앞 else tex


def 왼묶음글(script: str) -> str:
    """왼묶음 수식 한글 글 → 묶인 줄을 왼쪽 맞춤(`matrix` → `lpile`)."""
    return re.sub(r"(left\s*(?:\(|\[|lbrace)\s*)matrix\{", r"\1lpile{", script, count=1)


def 왼묶음문단(짓, 줄짓: "_줄짓개", 줄들: list[dict], 꼴: str, 옆: bool, 단: float, 깊이pp: dict, d: int,
           g) -> str | None:
    """왼묶음(옆이면 줄들[0] 이 앞 줄) → 한 문단 XML(왼쪽 맞춘 세로 쌓기 앞에 `(`·`[`·`{`), 못 지으면 None(옛 꼴: 줄마다 문단).
    묶인 줄은 본문이고 답상자·이음·묶음이 아니어야 한다. 한글 낱말은 수식 안 글(`"미분"`)로 넣는다."""
    앞줄, 묶인 = (줄들[0], 줄들[1:]) if 옆 else (None, 줄들)
    if any(y["kind"] != "본문" or y.get("답상자") or y.get("이음") or y.get("묶음") for y in 줄들):
        return None
    행들 = [줄수식(y["text"]) for y in 묶인]
    앞 = 줄수식(앞줄["text"]) if 앞줄 else None
    if not all(행들) or (앞줄 and not 앞):
        return None
    if not 앞줄 and _앞화살.match(행들[0]):            # 첫 행 머리 ⇒ 는 괄호 앞에
        앞, 행들[0] = "\\Rightarrow", _앞화살.sub("", 행들[0], count=1)
        if not 행들[0]:
            return None
    script = 왼묶음글(첨자고침(짓._tex(왼묶음수식(행들, 꼴, 앞))))
    폭 = 단 - d * 깊이칸 * g.본문pt
    if 줄짓._크기(script)[0] / 100 * (묶음줄임 if 옆 else 수식최소배) > 폭:
        return None                 # 옆 꼴은 조금만 줄인다(많이 줄면 앞 줄 따로, 묶음은 다음 문단: 부르는 쪽)
    return 짓.문단(깊이pp[d][0], 짓.run(짓.본문, [("x", 줄짓.수식글(script, 폭))]))


def 그림폭mm(x: dict, 단: float) -> float:
    """해설 그림 폭: (원본 그림 폭 ÷ 원본 쪽 폭) × 단폭, 단폭을 넘지 않게. 크기를 모르면 단폭의 절반."""
    크기 = x.get("그림크기") or []
    비 = 크기[0] / 크기[2] if len(크기) >= 3 and 크기[2] else 0.5
    return min(단, max(1.0, 비 * 단)) * 25.4 / 72.0


def 그림문단(짓, x: dict, 단: float, pp: int, g) -> str:
    """자른 그림 줄 → 글자처럼 붙는 그림 한 문단(단 가운데). 판독 설명은 개체 설명(`shapeComment`)에만 넣는다:
    해설읽기가 그것을 그림 줄 글로 되읽어 다시 읽기에서 같은 줄로 맞는다."""
    조각 = 짓.그림(x["그림파일"], 그림폭mm(x, 단), 설명=x.get("text") or "그림", 들임=0.0)
    if 조각 and 조각[0][0] == "raw":                   # 문항 발문 아래에 붙일 때의 줄 바꿈은 뺀다(한 줄 = 한 문단)
        조각 = 조각[1:]
    return 짓.문단(pp, 짓.run(짓.본문, 조각))


def 줄문단들(짓, 쪽들: list[list[dict]], 본문pp: int, 주석pp: int, g=None, 이어pp: int | None = None,
          주석이어pp: int | None = None, 깊이pp: dict | None = None, 답: tuple | None = None) -> list[str]:
    """줄 → 문단 XML. 본문은 그대로, 주석은 들여 쓴 괄호 줄, 그림은 자른 그림이 있으면 그림 개체(`그림문단`),
    없으면 「[그림: …]」(안의 `$…$` 도 수식).
    단보다 넓은 수식은 나눠 이어 줄(본문은 `이어pp`, 주석은 `주석이어pp`)로 넘긴다. 쪽 사이는 빈 줄.
    깊이pp = {깊이: (본문, 이어, 주석, 주석이어)}: 갈래 깊이(`깊이들`)마다 들여 쓴 문단모양(없으면 깊이 0 만).
    답 = (상자테 id, 상자 안 문단모양): `답상자` 줄의 답을 테두리 상자로(없으면 강조 없음).
    묶음(`묶음들`)은 묶인 줄들(과 결과 줄)을 한 문단의 중괄호 수식으로(`묶음문단`): 연결에서 그 줄들은 한 문단을 같이 가리킨다.
    왼묶음(`왼묶음`)도 묶인 줄들(옆이면 앞 줄까지)을 한 문단의 왼쪽 괄호 수식으로(`왼묶음문단`)."""
    from 툴.손필기.노트조판.조판 import 왼묶음들
    g = g or 짓.g
    이어pp = 주석pp if 이어pp is None else 이어pp
    주석이어pp = 주석pp if 주석이어pp is None else 주석이어pp
    깊이pp = 깊이pp or {0: (본문pp, 이어pp, 주석pp, 주석이어pp)}
    줄짓 = _줄짓개(짓, g)
    단 = g.단폭 - 수식여유pt
    out = []
    빈 = 짓.문단(본문pp, 짓.run(짓.본문, []))
    for n, 줄들 in enumerate(쪽들):
        if n:
            out += [빈] * 쪽사이빈줄
        깊이 = 깊이들(줄들)
        묶 = 묶음들(줄들)
        왼 = {}                            # 문단을 시작할 줄 차례 → (끝 차례(안 듦), 괄호 꼴, 옆)
        쓴줄 = {q for k, r in 묶.items() for q in range(k, r + 1)}       # `}` 묶음 문단 줄과 겹치면 왼묶음은 옛 꼴
        for a, m, 꼴, 옆 in 왼묶음들(줄들):
            s = a - 1 if 옆 else a
            if not 쓴줄 & set(range(s, a + m)):
                왼[s] = (a + m, 꼴, 옆)
                쓴줄 |= set(range(s, a + m))
        건넘 = set()                       # 묶음 문단에 이미 넣은 줄
        for i, (x, d) in enumerate(zip(줄들, 깊이)):
            if i in 건넘:
                continue
            if i in 왼:
                e, 꼴, 옆 = 왼[i]
                # 묶음 안 메모(주석) 줄은 괄호 행에서 빼고 괄호 문단 뒤에 제 문단으로
                묶줄 = [y for y in 줄들[i:e] if y["kind"] != "주석"]
                xml = (왼묶음문단(짓, 줄짓, 묶줄, 꼴, 옆, 단, 깊이pp, min(d, max(깊이pp)), g)
                       if x["kind"] != "주석" and len(묶줄) >= (3 if 옆 else 2) else None)
                if xml:
                    out.append(xml)
                    건넘.update(q for q in range(i + 1, e) if 줄들[q]["kind"] != "주석")
                    continue
                if 옆:                     # 앞 줄 옆에 안 들면 앞 줄은 제 문단, 묶음은 다음 줄부터 괄호 문단
                    왼[i + 1] = (e, 꼴, False)
            if i in 묶:
                xml, 같이 = 묶음문단(짓, 줄짓, 줄들[i:묶[i] + 1], 단, 깊이pp, min(d, max(깊이pp)), g)
                if xml:
                    out.append(xml)
                    건넘.update(range(i + 1, 묶[i] + (1 if 같이 else 0)))
                    continue
            t = x["text"]
            if x["kind"] == "그림" and x.get("그림파일") and os.path.isfile(x["그림파일"]):
                out.append(그림문단(짓, x, 단, 깊이pp[0][0], g))
                continue
            if x["kind"] != "주석" and (x.get("이음") or x.get("묶음")):
                # `=` 이어 줄 · 묶음 결과(`}→` 의 → 는 판독 글에 남김)는 한 단 더. 깊이칸(세 글자)이라
                # 해설읽기가 나뉜 수식의 이어 문단(두 글자)과 가르고 따로 한 줄로 읽는다
                d += 1
            d = min(d, max(깊이pp))
            본, 본이어, 주, 주이어 = 깊이pp[d]
            안쪽 = d * 깊이칸 * g.본문pt
            꼬리 = None
            if x["kind"] == "주석":
                글, pp, 이어 = 메모글(t), 주, 주이어
                폭, 이어폭 = 단 - 안쪽 - 2 * g.본문pt, 단 - 안쪽 - 4 * g.본문pt
            else:
                글 = f"[그림: {t}]" if x["kind"] == "그림" else t
                pp, 이어 = 본, 본이어
                폭, 이어폭 = 단 - 안쪽, 단 - 안쪽 - 2 * g.본문pt
                if x.get("답상자") and 답 and x["kind"] == "본문":
                    글, 상자 = 답나누기(글)
                    if 상자:
                        꼬리 = 답상자(짓, 줄짓, 상자, *답)
            for k, 조각 in enumerate(줄짓.줄들(글, 폭, 이어폭, 꼬리)):
                out.append(짓.문단(이어 if k else pp, 짓.run(짓.본문, 조각)))
    return out


def _짓기(쪽들: list[list[dict]], out: str, g, 프로필: dict, 제목: str, 틀: dict | None) -> None:
    """쪽설정을 마친 hwpx(`out`)에 줄 문단을 지어 넣는다(`xml조판.짓기` 와 같은 자리에)."""
    import zipfile
    import xml조판 as X
    import 후처리 as A
    sec, hdr = A.읽기(out)
    머리 = X._머리(hdr)
    짓 = X._짓개(g, 머리, 틀)
    if 틀:
        큰id = [int(v) for v in re.findall(r'\bid="(\d+)"', sec) if int(v) < 2 ** 31]
        짓.id = max([짓.id] + 큰id) + 1
        with zipfile.ZipFile(out) as z:
            있는그림 = [int(m.group(1)) for n in z.namelist() for m in [re.match(r"BinData/image(\d+)\.", n)] if m]
        짓.그림앞 = max(있는그림 or [0])
    본문pp = 머리.문단(0, g.줄간격, "LEFT")
    주석pp = _들여쓴문단(머리, 본문pp, g.본문pt * 2)
    if 프로필.get("제목", True) and 제목:
        c = 머리.글자(g.번호글꼴, 프로필.get("제목pt", 14.0), True)
        짓.문단들.append(짓.문단(본문pp, 짓.run(c, [("t", 제목)])))
        짓.문단들.append(짓.문단(본문pp, 짓.run(짓.본문, [])))
    주석이어pp = _들여쓴문단(머리, 본문pp, g.본문pt * 4 + 주석덧pt)
    # 깊이마다 (본문, 이어, 주석, 주석이어) 문단모양. 쓰든 안 쓰든 다 지어 두어야 고친 줄만 다시 지을 때
    # 옛 hwpx 와 머리(header)가 같다(`부분갱신.해설문단바꾸기`)
    깊이pp = {0: (본문pp, 주석pp, _들여쓴문단(머리, 본문pp, g.본문pt * 2 + 주석덧pt), 주석이어pp)}
    for d in range(1, 최대깊이 + 1):
        안 = d * 깊이칸 * g.본문pt
        본, 둘, 메모, 메모넷 = (_들여쓴문단(머리, 본문pp, 안 + k) for k in
                           (0, 2 * g.본문pt, 2 * g.본문pt + 주석덧pt, 4 * g.본문pt + 주석덧pt))
        깊이pp[d] = (본, 둘, 메모, 메모넷)
    답 = (머리.상자테(), 머리.문단(0, 100, "LEFT"))
    짓.문단들 += 줄문단들(짓, 쪽들, 본문pp, 주석pp, g, 이어pp=주석pp, 주석이어pp=주석이어pp, 깊이pp=깊이pp, 답=답)
    if not 짓.문단들:
        짓.빈(본문pp)
    if 틀:
        끝 = A.문단들(sec)[-1][1]
        A.쓰기(out, sec[:끝] + "".join(짓.문단들) + sec[끝:], 머리.hdr)
        X._캐럿처음(out, 짓.그림파일들)
        return
    첫 = re.search(r"<hp:p\b.*?</hp:p>", sec, re.S)
    머리말 = re.search(r"<hp:secPr\b.*?</hp:secPr>\s*<hp:ctrl>.*?</hp:ctrl>", 첫.group(0), re.S).group(0)
    문단들 = 짓.문단들
    문단들[0] = re.sub(r'(<hp:run charPrIDRef="\d+")(/>|>)',
                    lambda m: m.group(1) + ">" + 머리말 + ("</hp:run>" if m.group(2) == "/>" else ""),
                    문단들[0], count=1)
    A.쓰기(out, sec[:첫.start()] + "".join(문단들) + sec[첫.end():], 머리.hdr)
    X._캐럿처음(out, 짓.그림파일들)


기본해설제목 = "해설"


def 해설만들기(w: 손작업, 양식이름: str = "기본", 알림=print, 저장: str | None = None) -> str:
    """읽은 줄 → 해설 hwpx(작업 폴더 「결과」, 저장을 주면 그 경로: 확인 걸음 미리보기용). 만든 파일 경로."""
    import 조판
    import 지면 as G
    import 후처리 as A
    import xml조판 as X
    쪽들 = 줄목록(w)
    if not 쪽들:
        raise ValueError("읽은 쪽이 없음")
    프로필 = 조판.양식(양식이름)
    tmp = tempfile.mkdtemp(prefix="handconv_")
    out = os.path.join(tmp, "out.hwpx")
    try:
        값 = 조판._지면값(프로필)
        용지 = 조판._용지(프로필)
        틀 = 조판.틀(프로필)
        정보 = None
        제목 = os.path.splitext(w.정보.get("이름", ""))[0]
        머리제목 = w.정보.get("해설제목") or 기본해설제목       # 파일 이름은 머리에 안 씀
        if 틀:
            알림("양식 사본 준비")
            정보 = 조판._틀몸(틀, out)
        else:
            알림("빈 문서 준비")
            shutil.copy2(X.빈문서, out)
            g0 = G.지면(단폭=1, 단수=프로필.get("단수", 2), 용지=용지, 이름=프로필.get("이름", ""), **값)
            A.쪽설정(out, g0, 용지=용지, 여백=프로필.get("여백"))
        g = G.재기(out, 이름=프로필.get("이름", ""), **값)
        _짓기(쪽들, out, g, 프로필, 머리제목, 틀)
        알림(f"줄 {sum(map(len, 쪽들))}개 만듦")
        if 정보:
            알림("양식에 끼우기")
            조판._틀합치기(정보, out)
        결과 = 저장 or w.결과폴더 / f"{제목 or '손필기'} 해설 ({프로필.get('이름', 양식이름)}).hwpx"
        shutil.copy2(out, 결과)
        알림(f"결과 {결과}")
        return str(결과)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ───────────────────────────────────────────── 손필기 노트(.goodnotes)
def _제목(w: 손작업) -> str:
    return os.path.splitext(w.정보.get("이름", ""))[0] or "손필기"


def 글씨체폴더(열쇠: str | None) -> str | None:
    return 경로.자료("core", "글씨체", "기본 손글씨")


def _노트풀이줄(w: 손작업, d: dict) -> dict:
    """조판에 넘길 풀이줄: 자른 그림이 있는 그림 줄은 `그림파일` 을 전체 경로로(노트 그림 항목), 획 노트에서 온 그림 줄에는
    원본 획(`획`)을 붙인다. 그 밖의 그림 줄은 자리만 비운다."""
    줄들 = []
    for z in d["줄"]:
        z = dict(z)
        자리 = z.get("원본자리") or {}
        if "그림파일" in z:
            z["그림파일"] = 그림경로(w, z)
            if not z["그림파일"]:
                z.pop("그림파일")
                z.pop("그림크기", None)
        if z["kind"] == "그림" and z.get("그림파일"):
            pass
        elif z["kind"] == "그림" and 자리.get("획") and 자리.get("획옮김", True):
            try:
                z["획"] = [{"색": t["색"], "형광": t["형광"], "조각": t["조각"]}
                          for t in 원본획(w, 자리.get("쪽", z["쪽"]), 자리["획"])]
            except Exception:  # noqa: BLE001  원본을 못 읽으면 자리 비우기로
                z.pop("획", None)
        줄들.append(z)
    return dict(d, 줄=줄들)


def 노트배치(w: 손작업, 글씨체: str | None = None, 노트양식: str | None = None, d: dict | None = None,
         흔들림: str | None = None) -> dict:
    """풀이줄 → 노트 조판 배치(`노트조판.조판`). 미리보기·만들기가 같이 쓴다. 같은 작업이면 같은 획.
    흔들림 = 「글씨 흔들림」(None = 지금 앱 설정)"""
    from 툴.손필기 import 노트조판 as N
    from 툴.양식 import 노트양식 as NY
    d = d or 풀이줄올리기(w)
    if not d["줄"]:
        raise ValueError("읽은 줄이 없음")
    return N.조판(_노트풀이줄(w, d), 글씨체폴더(글씨체), NY.양식(N.양식꼴.새이름(노트양식)), seed=_씨(w),
                흔들림=흔들림 or _앱흔들림())


def _앱흔들림() -> str:
    import 창_설정
    return 창_설정.글씨흔들림()


def 노트만들기(w: 손작업, 글씨체: str | None = None, 노트양식: str | None = None, 알림=print,
            d: dict | None = None) -> tuple[str, dict]:
    """풀이줄 → 손필기 노트 .goodnotes(작업 폴더 「결과」). (파일 경로, 줄맵 {줄 id: {"쪽", "획"}})."""
    from 툴.손필기 import 노트조판 as N
    d = d or 풀이줄올리기(w)
    알림("손글씨 조판")
    배치 = 노트배치(w, 글씨체, 노트양식, d)
    if 배치.get("없는글자"):
        알림("글씨체에 없는 글자 " + "".join(배치["없는글자"][:20]))
    결과 = w.결과폴더 / f"{_제목(w)} 손필기 노트.goodnotes"
    줄맵 = N.굿노트쓰기(배치, str(결과), 제목=_제목(w), seed=_씨(w))
    from 툴.손필기 import 부분갱신 as B
    # 고침 반영이 그 줄 획만 바꿀 때, 다시 만들기가 바뀐 문항 쪽만 바꿀 때 쓴다
    B.배치쓰기(노트배치경로(w), 배치, 글씨체=글씨체, 노트양식=노트양식, 씨=_씨(w), 줄차례=줄차례(w, d))
    알림(f"노트 {len(배치['쪽들'])}쪽 · 결과 {결과}")
    return str(결과), 줄맵


def _씨(w: 손작업) -> int:
    """같은 작업이면 같은 손글씨 흔들기·항목 id(노트 조판 seed). 작업 `글씨씨`(글씨 다시 흔들기 수)가 있으면 그만큼 바꾼다."""
    씨 = int((w.정보.get("sha1") or "0")[:8] or "0", 16)
    n = int(w.정보.get("글씨씨") or 0)
    return 씨 if not n else (씨 + n * 0x9E3779B1) % (1 << 32)


def 줄차례(w: 손작업, d: dict) -> list[list]:
    """풀이줄 → [[줄 id, 문항]…](줄 차례대로). 노트 배치에 적어 두면 `부분갱신.문항배치` 가 쪽을 문항으로 맞춘다.

    해설지 작업의 문항 = `손풀이.문항들` 차례(1부터, 고치기 `바뀐문항` 과 같은 수). 문항마다 대본 줄 수(원문이 바뀐
    문항은 원문 줄 수)로 나누고, 합이 풀이줄과 안 맞으면 줄의 `문항` 글이 바뀔 때마다 하나씩 센다.
    손으로 쓴 풀이 작업은 원본 쪽 번호."""
    줄 = d["줄"]
    S = _손풀이()
    if not S.해설지(w):
        return [[z["id"], z.get("쪽", 1)] for z in 줄]
    수 = []
    for q, (_, 원문) in enumerate(S.문항들(w), 1):
        대 = S.대본(w, q)
        수.append(len(대["줄"]) if 대 and 대.get("원문열쇠") == S.원문열쇠(원문) and 대.get("줄") else len(원문))
    if sum(수) == len(줄):
        out, i = [], 0
        for q, n in enumerate(수, 1):
            out += [[z["id"], q] for z in 줄[i:i + n]]
            i += n
        return out
    out, q, 앞 = [], 0, object()
    for z in 줄:
        키 = z.get("문항", z.get("쪽"))
        if 키 != 앞:
            q, 앞 = q + 1, 키
        out.append([z["id"], q])
    return out


def 노트배치경로(w: 손작업) -> Path:
    return w.폴더 / "노트배치.json"


def 만들기(w: 손작업, hwpx: bool = True, 노트: bool = True, 양식이름: str = "기본", 글씨체: str | None = None,
         노트양식: str | None = None, 알림=print) -> dict:
    """확인을 마친 작업 → 고른 결과(해설 hwpx · 손필기 노트)와 연결 파일. {"hwpx", "노트", "연결"} 경로(안 만든 것은 None).
    해설도 고른 때 노트 조판이 실패하면 해설은 그대로 만들고 「노트실패」에 화면 한 줄을 담는다(원문은 `안내` 로그).

    풀이줄 `출력` 에 줄마다 노트 쪽·획 id 와 hwpx 문단 차례를 넣고, `결과\\<이름>.연결.json`을 쓴다.
    hwpx 문단 차례는 만든 hwpx 를 `해설읽기.읽기` 로 다시 읽어 글로 맞춘다."""
    from 툴.손필기 import 풀이줄 as L
    if _손풀이().해설지(w):                    # 해설지 입력은 노트만
        hwpx, 노트 = False, True
    if not (hwpx or 노트):
        raise ValueError("만들 결과를 고르지 않음")
    d = 풀이줄올리기(w)
    out = {"hwpx": None, "노트": None, "연결": None, "노트실패": None}
    줄맵, 문단맵 = {}, {}
    if 노트:
        try:
            out["노트"], 줄맵 = 노트만들기(w, 글씨체, 노트양식, 알림, d)
        except Exception as e:  # noqa: BLE001  노트가 안 돼도 해설은 만든다(노트실패 = 화면 한 줄)
            if not hwpx:
                raise
            from 툴.손필기 import 안내
            out["노트실패"] = f"노트를 못 만듦: {e}"
            알림("노트는 못 만듦 · 해설만 만듦")
    if hwpx:
        out["hwpx"] = 해설만들기(w, 양식이름, 알림)
        try:
            from 툴.손필기 import 해설읽기
            문단맵 = 문단잇기(d["줄"], 해설읽기.읽기(out["hwpx"])["줄"])
        except Exception as e:  # noqa: BLE001  다시 읽기 실패는 결과를 막지 않는다
            알림(f"해설 문단 잇기 못 함 · {e}")
    out["연결"] = _출력적기(w, d, (out["노트"], 줄맵) if out["노트"] else None,
                          (out["hwpx"], 문단맵) if out["hwpx"] else None)
    w.정보["결과"] = {k: os.path.basename(out[k]) if out[k] else None for k in ("hwpx", "노트", "연결")}
    w.저장()
    out["내보냄"] = 내보내기(w, 알림)
    return out


def 내보내기(w: 손작업, 알림=print) -> dict:
    """작업 폴더 「결과」의 해설 hwpx·노트를 사용자 결과 자리(`창_설정.결과자리`)에 복사한다(연결.json 같은 내부 파일은 안 냄).
    돌려줌: {"hwpx"|"노트": 사본 경로}. 못 낸 칸은 빠진다(작업 폴더 것은 그대로 있으니 결과는 안 막는다)."""
    import 창_설정
    out = {}
    for 칸 in ("hwpx", "노트"):
        p = 결과파일(w, 칸)
        if p is None or not p.is_file():
            continue
        try:
            out[칸] = str(창_설정.결과내보내기(_제목(w), p))
        except OSError as e:
            알림(f"결과 자리에 못 둠 · {e}")
            continue
        if 칸 == "hwpx":
            pdf = _결과pdf(p, 알림)
            if pdf is not None:
                try:
                    out["pdf"] = str(창_설정.결과내보내기(_제목(w), pdf))
                except OSError as e:
                    알림(f"PDF 를 결과 자리에 못 둠 · {e}")
    return out


def _결과pdf(hwpx: Path, 알림=print) -> Path | None:
    return None


def 문단잇기(줄들: list[dict], 읽은줄들: list[dict]) -> dict:
    """풀이줄 → 만든 hwpx 문단 차례 {줄 id: 문단}. 글로 맞춘 뒤(`풀이줄.문단맞추기`), 글이 달라 못 맞춘 줄은
    앞뒤로 맞은 두 줄 사이에 남은 문단 수가 못 맞춘 줄 수와 같으면 차례대로 짝짓는다
    (hwpx 를 다시 읽은 글이 판독 글과 조금 달라도 줄이 연결에서 빠지지 않게)."""
    from 툴.손필기 import 풀이줄 as L
    맵 = L.문단맞추기(줄들, 읽은줄들)
    읽은 = []                                   # 문단 차례(한 문단이 줄 여럿이면 처음 한 번만)
    for z in 읽은줄들:
        p = (z.get("원본자리") or {}).get("문단")
        if p is not None and p not in 읽은:
            읽은.append(p)
    쓴 = set(맵.values())
    i = 0
    while i < len(줄들):
        if 줄들[i]["id"] in 맵:
            i += 1
            continue
        j = i
        while j < len(줄들) and 줄들[j]["id"] not in 맵:
            j += 1
        앞 = 맵[줄들[i - 1]["id"]] if i else -1
        뒤 = 맵[줄들[j]["id"]] if j < len(줄들) else float("inf")
        빈 = [p for p in 읽은 if 앞 < p < 뒤 and p not in 쓴]
        if len(빈) == j - i:
            for z, p in zip(줄들[i:j], 빈):
                맵[z["id"]] = p
        i = j
    return 맵


def _출력적기(w: 손작업, d: dict, 노트: tuple | None, hwpx: tuple | None) -> str:
    """풀이줄 `출력`(줄마다 노트 쪽·획 id, hwpx 문단 차례)과 연결 파일을 쓴다. 노트·hwpx = (경로, 맵) 또는 None."""
    from 툴.손필기 import 풀이줄 as L
    줄맵 = 노트[1] if 노트 else {}
    문단맵 = hwpx[1] if hwpx else {}
    for z in d["줄"]:
        출력 = {}
        if z["id"] in 줄맵:
            출력["노트"] = 줄맵[z["id"]]
        if z["id"] in 문단맵:
            출력["hwpx"] = {"문단": 문단맵[z["id"]]}
        z["출력"] = 출력
    L.쓰기(풀이줄경로(w), d)
    연결 = L.연결경로(w.결과폴더, _제목(w))
    L.연결쓰기(연결, 풀이줄경로(w), 노트=(str(노트[0]), 줄맵) if 노트 else None,
             hwpx=(str(hwpx[0]), 문단맵) if hwpx else None)
    return str(연결)


def 연결읽기(w: 손작업) -> dict | None:
    p = 연결파일(w)
    try:
        return json.loads(글읽기(p)) if p.is_file() else None
    except ValueError:
        return None


def 연결파일(w: 손작업) -> Path:
    from 툴.손필기 import 풀이줄 as L
    return L.연결경로(w.폴더 / "결과", _제목(w))


def 결과파일(w: 손작업, 칸: str) -> Path | None:
    """연결에 적힌 결과 파일(칸 = "노트" | "hwpx"). 연결에 없으면 None."""
    연 = 연결읽기(w) or {}
    return w.폴더 / "결과" / 연[칸]["파일"] if 칸 in 연 else None
