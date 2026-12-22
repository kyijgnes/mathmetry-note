# -*- coding: utf-8 -*-
"""판독·검수 파이프라인."""
from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
from pathlib import Path

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import 경로  # noqa: E402
import claude_api as API  # noqa: E402
import pdf읽기 as R  # noqa: E402
import 작업 as J  # noqa: E402
import 판독대조 as D  # noqa: E402
from 작업 import 작업  # noqa: E402

_N = {"anyOf": [{"type": "number"}, {"type": "null"}]}
_S = {"anyOf": [{"type": "string"}, {"type": "null"}]}
_그림상자 = _S
# 판독·검수가 내는 질문 하나. 받은 뒤 `_질문받기` 가 문항의 "질문" 꼴로 옮긴다.
_질문 = {
    "type": "object",
    "properties": {
        "field": {"type": "string"},
        "ask": {"type": "string"},
        "options": {"type": "array", "items": {
            "type": "object",
            "properties": {"label": {"type": "string"}, "value": {"type": "string"}},
            "required": ["label", "value"],
            "additionalProperties": False,
        }},
        "free": {"type": "boolean"},
    },
    "required": ["field", "ask", "options", "free"],
    "additionalProperties": False,
}
쪽스키마 = {
    "type": "object",
    "properties": {
        "page": {"type": "integer"},
        "header": _S,
        "problems": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "no": {"type": "string"}, "points": _N, "stem": {"type": "string"},
                "boxed": {"type": "array", "items": {"type": "string"}},
                "choices": {"type": "array", "items": {"type": "string"}},
                "answer": _S, "solution": _S, "figure": _S, "figure_box": _그림상자, "box": _그림상자,
                "uncertain": _S,
                "questions": {"type": "array", "items": _질문},
            },
            "required": ["no", "points", "stem", "boxed", "choices", "answer", "solution",
                         "figure", "figure_box", "box", "uncertain", "questions"],
            "additionalProperties": False,
        }},
    },
    "required": ["page", "header", "problems"],
    "additionalProperties": False,
}


class 실패글(str):
    """실패 목록 한 줄(「p3: 키가 맞지 않음」). 글자 그대로 쓰던 곳은 그대로 되고,
    창은 `종류`로 문구를 고른다."""
    종류 = ""


def _실패(쪽, e: Exception) -> 실패글:
    s = 실패글(f"p{쪽}: {e}")
    s.종류 = getattr(e, "종류", "") or ""
    return s


def _키문제(e: Exception) -> bool:
    """어느 쪽을 불러도 똑같이 실패할 까닭. 이러면 나머지 쪽을 부르지 않고 멈춘다."""
    return getattr(e, "종류", "") in ("키없음", "키잘못")


def _지침(이름: str) -> str:
    return (Path(경로.지침) / f"{이름}.md").read_text("utf-8")


# ───────────────────────────────────────────── 질문
def _다른곳(전: str, 후: str, 둘레: int = 6) -> str:
    """두 값이 다른 자리만 짧게(선택지의 보이는 말). 짧은 값은 통째로."""
    import difflib
    전, 후 = 전 or "", 후 or ""
    if len(후) <= 40:
        return 후 or "(비어 있음)"
    m = difflib.SequenceMatcher(None, 전, 후, autojunk=False)
    바뀜 = [op for op in m.get_opcodes() if op[0] != "equal"]
    if not 바뀜:
        return 후[:30] + "…"
    a, b = max(0, 바뀜[0][3] - 둘레), min(len(후), 바뀜[-1][4] + 둘레)
    return ("…" if a else "") + 후[a:b] + ("…" if b < len(후) else "")


def _질문받기(문항: dict, qs: list, 출처: str) -> int:
    """모델이 낸 questions → 문항의 "질문". 선택지 말이 비면 지금 값과 다른 곳을 보인다. 붙인 수."""
    n = 0
    for i, q in enumerate(qs or [], 1):
        칸 = q.get("field", "")
        지금 = J.칸값(문항, 칸)
        선택지 = [{"말": (o.get("label") or "").strip() or _다른곳(str(지금 or ""), o.get("value") or ""),
                 "값": o.get("value")} for o in q.get("options") or []]
        if J.질문더하기(문항, f"{출처}{i}", 칸, q.get("ask", ""), 선택지, bool(q.get("free"))):
            n += 1
    return n


# ───────────────────────────────────────────── 준비
def 준비(w: 작업) -> None:
    """조각 그림을 만든다(이미 만든 쪽은 건너뛴다)."""
    if not w.쪽들():
        R.main(["준비", str(w.pdf), "--출력", str(w.폴더)])
    w.정보["예상달러"] = 예상(w)
    w.저장()


def 예상(w: 작업) -> float:
    s = 설정(w)
    return API.예상(len(w.쪽들()), w.그림토큰(), s["검수방식"], s["반값"], 이중판독=s["이중판독"],
                  렌더대조=s["렌더대조"], 해설검산=s["해설검산"])


# ───────────────────────────────────────────── 판독
def _조각내용(w: 작업, 쪽: int) -> list:
    내용 = []
    m = w.조각목록()["pages"].get(str(쪽)) or {}
    크기 = {pc["file"]: (pc["w"], pc["h"]) for pc in m.get("pieces", [])}
    for p in w.조각(쪽):
        폭, 높 = 크기.get(p.name, ("?", "?"))
        내용.append({"type": "text", "text": f"조각 {p.stem} ({폭}×{높} px)"})
        내용.append(API.그림블록(p.read_bytes()))
    return 내용


def _가짜판독(w: 작업, 쪽: int):
    def 만들기():
        준비된 = w.폴더 / "시험응답" / f"p{쪽:03d}.json"
        if 준비된.is_file():
            return 준비된.read_text("utf-8")
        글 = w.글자층(쪽)
        문항 = []
        for m in re.finditer(r"(?m)^\s*(\d{1,2})\s*[.．]\s*(.{0,60})", 글):
            문항.append({"no": m.group(1), "points": None, "stem": m.group(2).strip() or "(예시 결과)",
                       "boxed": [], "choices": ["$1$", "$2$", "$3$", "$4$"], "answer": None,
                       "solution": None, "figure": None, "figure_box": None, "box": None,
                       "uncertain": "예시 결과 · 실제로 읽지 않음"})
        if not 문항:
            문항 = [{"no": str(쪽), "points": None, "stem": "(예시 결과 · 넣은 PDF 를 읽지 않음)", "boxed": [],
                   "choices": ["$1$", "$2$", "$3$", "$4$"], "answer": None, "solution": None,
                   "figure": None, "figure_box": None, "box": None, "uncertain": "예시 결과 · 실제로 읽지 않음"}]
        for p in 문항:
            p["questions"] = []
        문항[0]["questions"].append({"field": "choices[2]", "ask": "선지③ 이 3 인지 8 인지(예시)",
                                     "options": [{"label": "3", "value": "$3$"},
                                                 {"label": "8", "value": "$8$"}], "free": False})
        문항[-1]["questions"].append({"field": "points", "ask": "배점이 3점인지 4점인지(예시)",
                                      "options": [{"label": "3점", "value": "3"},
                                                  {"label": "4점", "value": "4"}], "free": True})
        return {"page": 쪽, "header": None, "problems": 문항}
    return 만들기


def 설정(w: 작업) -> dict:
    """이 작업의 판독·검수 고르기(작업.json 에 둔다). 창의 넣기 화면에서 바꾼다.

    판독모델·판독effort·검수모델·검수effort: 기본은 claude_api 값. 측정할 때만 바꾼다(창에는 없음).
    검수방식: "그림"(원본 조각과 대조, 기본) · "가볍게"(JSON 만 보고 형식·논리 검사, 싸다).
    이중판독: Haiku 로 한 번 더 읽어 대조(쪽당 약 5원). 작업.json 에 없으면 앱 설정.json 의 같은 키, 그것도 없으면 켬.
    렌더대조: 만든 한글 쪽 그림을 원본과 Opus 로 대조(쪽당 약 45원). 같은 차례로 읽고 없으면 끔.
    해설검산: 해설 문서면 풀이와 정답이 맞는지 Opus 로 확인. 같은 차례로 읽고 없으면 켬(문제지면 늘 끔).
    """
    i = w.정보
    방식 = i.get("검수방식") or "그림"

    def 켬(키, 기본):
        v = i.get(키)
        return bool(_앱설정().get(키, 기본) if v is None else v)
    return {"렌더대조": 켬("렌더대조", False),
            "해설검산": i.get("종류") == "해설" and 켬("해설검산", True),
            "렌더대조모델": i.get("렌더대조모델") or API.렌더대조모델,
            "렌더대조effort": i.get("렌더대조effort") or API.렌더대조effort,
            "해설검산모델": i.get("해설검산모델") or API.해설검산모델,
            "해설검산effort": i.get("해설검산effort") or API.해설검산effort,"판독모델": i.get("판독모델") or API.판독모델,
            "판독effort": i.get("판독effort") or API.판독effort,
            "검수모델": i.get("검수모델") or API.검수모델,
            "검수effort": i.get("검수effort") or (API.가벼운검수effort if 방식 == "가볍게" else API.검수effort),
            "검수방식": 방식,
            "반값": bool(i.get("반값")),
            "이중판독": 켬("이중판독", True),
            "대조모델": i.get("대조모델") or API.대조모델,
            "대조effort": i.get("대조effort") or API.대조effort}


def _앱설정() -> dict:
    try:
        with open(경로.설정, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _판독요청(w: 작업, 쪽: int, 대조: bool = False) -> dict:
    """판독 요청. 대조=True 면 같은 내용을 이중 판독 모델(Haiku)로."""
    종류 = w.정보.get("종류", "문제지")
    글자층 = w.글자층(쪽)
    내용 = [{"type": "text", "text": f"쪽 {쪽} · 문서 종류: {종류}"}] + _조각내용(w, 쪽)
    if 글자층:
        내용.append({"type": "text", "text": "글자층 초안(수식은 깨져 있음, 그림이 기준):\n" + 글자층[:6000]})
    s = 설정(w)
    모델, effort = (s["대조모델"], s["대조effort"]) if 대조 else (s["판독모델"], s["판독effort"])
    return {"id": f"p{쪽:03d}", "지침": _지침("판독"), "내용": 내용, "모델": 모델,
            "effort": effort, "스키마": 쪽스키마, "가짜": _가짜판독(w, 쪽)}


def _쪽저장(w: 작업, 폴더: str, 쪽: int, data, 꼬리: str = "") -> None:
    d = w.폴더 / 폴더
    d.mkdir(exist_ok=True)
    (d / f"p{쪽:03d}{꼬리}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


def _상자글(v, 크기: dict):
    """판독이 낸 짧은 상자 글(「a 60 520 700 880」) → 저장 꼴 {"piece", "box"}.
    이미 저장 꼴(dict)이면 그대로. 조각 이름은 끝 이름(`a`, `1b`)이나 전체(`p001_a`) 다 받고,
    안 맞아도 그 쪽 조각이 하나뿐이면 그 조각으로 본다.
    숫자가 둘이면 위·아래 y 로 보고 x 는 조각 폭 전체. 꼴이 깨진 것은 그대로 두어 `_상자검사` 가 지운다."""
    if v is None or isinstance(v, dict):
        return v
    t = str(v).replace(",", " ").split()
    if not t:
        return None
    이름 = t[0].removesuffix(".png")
    try:
        수 = [round(float(x)) for x in t[1:]]
    except ValueError:
        return {"piece": 이름, "box": []}
    조각 = next((k for k in 크기 if k == 이름 or k.endswith("_" + 이름)),
              next(iter(크기)) if len(크기) == 1 else 이름)
    if len(수) == 2 and 조각 in 크기:
        수 = [0, 수[0], 크기[조각][0], 수[1]]
    return {"piece": 조각, "box": 수}


def _상자풀기(w: 작업, 쪽: int, data: dict) -> None:
    크기 = {Path(pc["file"]).stem: (pc["w"], pc["h"])
          for pc in (w.조각목록()["pages"].get(str(쪽)) or {}).get("pieces", [])}
    for p in data.get("problems", []):
        for 키 in ("box", "figure_box"):
            if 키 in p:
                p[키] = _상자글(p[키], 크기)


def _판독받기(w: 작업, 쪽: int, r: API.응답) -> dict:
    data = r.json()
    data["page"] = 쪽
    R.tidy_problems(data.get("problems", []))           # 선지 $ 빠짐 같은 기계적 실수
    _상자풀기(w, 쪽, data)
    _쪽저장(w, "판독원본", 쪽, data)                     # 검수·질문 전 그대로(정확도 채점용)
    for 폴더 in ("렌더대조", "해설검산"):                # 새로 읽은 쪽은 뒤 검사를 다시 한다
        (w.폴더 / 폴더 / f"p{쪽:03d}.json").unlink(missing_ok=True)
    for p in data.get("problems", []):
        qs = p.pop("questions", None)
        p["질문"] = []
        _질문받기(p, qs, "판독")
    w.쪽쓰기(쪽, data)
    return data


def _부르기(q: dict, w: 작업, 용도: str) -> API.응답:
    return API.부르기(q["지침"], q["내용"], 모델=q["모델"], effort=q["effort"], 스키마=q["스키마"],
                    작업=w.이름, 용도=용도, 가짜=q["가짜"])


def 쪽판독(w: 작업, 쪽: int) -> dict:
    """한 쪽 판독. 이중 판독이 켜져 있으면 Haiku 를 같이 불러(동시에) 끝나면 대조해 둔다.
    대조는 덤이라 실패해도 판독은 그대로 두고, 다음 판독 때 대조만 다시 한다."""
    if not 설정(w)["이중판독"]:
        return _판독받기(w, 쪽, _부르기(_판독요청(w, 쪽), w, "판독"))
    with ThreadPoolExecutor(max_workers=1) as ex:
        대조 = ex.submit(_부르기, _판독요청(w, 쪽, 대조=True), w, "대조판독")
        data = _판독받기(w, 쪽, _부르기(_판독요청(w, 쪽), w, "판독"))
        try:
            _대조받기(w, 쪽, 대조.result())
        except Exception:  # noqa: BLE001
            pass
    return data


def _대조받기(w: 작업, 쪽: int, r: API.응답) -> list[dict]:
    """Haiku 판독을 받아 판독원본(Sonnet)과 칸 단위로 대조한다. 다른 칸 목록을 대조판독\\pNNN_다름.json 에.
    풀이(solution)는 말이 달라도 뜻이 같은 일이 많아 대조하지 않는다."""
    data = r.json()
    data["page"] = 쪽
    R.tidy_problems(data.get("problems", []))
    _상자풀기(w, 쪽, data)
    for p in data.get("problems", []):
        p.pop("questions", None)
    _쪽저장(w, "대조판독", 쪽, data)
    원본 = w.폴더 / "판독원본" / f"p{쪽:03d}.json"
    기준 = json.loads(원본.read_text("utf-8")) if 원본.is_file() else w.읽은쪽(쪽)
    _, 다름 = D.쪽대조(기준, data, 해설도=False)
    다름 = [d for d in 다름 if d["칸"] != "문항"]
    _쪽저장(w, "대조판독", 쪽, 다름, "_다름")
    return 다름


def 쪽대조판독(w: 작업, 쪽: int) -> list[dict]:
    return _대조받기(w, 쪽, _부르기(_판독요청(w, 쪽, 대조=True), w, "대조판독"))


def _쪽마다(일, w: 작업, 남은: list[int], 끝: int, 전체: int, 진행, 일꾼: int) -> list[str]:
    """쪽마다 일(w, 쪽)을 한다. **첫 쪽은 혼자** 불러 지침 캐시를 쓰고, 나머지는 동시에 불러
    그 캐시를 읽는다.
    「혼자」는 첫 쪽 응답이 **시작될 때까지**(그때 캐시가 써짐, 키도 먹힘이 드러남)만이다. 같은 지침을 여럿이 동시에 부를 때 캐시 쓰기 하나만 앞서게 하는 것은
    `claude_api` 의 캐시 문이 맡는다(이중 판독 Haiku 처럼 첫 쪽이 따로 부르는 것도).
    일꾼 0 이면 열쇠의 동시 상한을 따른다.
    일은 일꾼 수만큼만 띄우고, 하나가 끝나 진행 알림이 지나간 뒤에 다음 것을 띄운다. 그래서 진행이 예외를 올리면
    ([멈추기]) 새 호출은 0, 이미 나간 것만 마저 받는다.
    실패한 쪽의 까닭 목록(`실패글`)."""
    실패 = []
    일꾼 = 일꾼 or API.동시()

    def 하나(p, f):
        nonlocal 끝
        try:
            f()
        except Exception as e:  # noqa: BLE001
            if _키문제(e):
                raise
            실패.append(_실패(p, e))
        끝 += 1
        if 진행:
            진행(끝, 전체, p)

    if not 남은:
        return 실패
    줄 = list(남은)
    떠 = {}                                       # 띄운 일 → 쪽. 일꾼 수만큼만 띄운다(줄 세워 두지 않음)

    def 띄우기():
        while 줄 and len(떠) < max(1, 일꾼):
            p = 줄.pop(0)
            떠[ex.submit(일, w, p)] = p

    with ThreadPoolExecutor(max_workers=max(1, 일꾼)) as ex:
        try:
            n0 = API.응답시작수()
            p = 줄.pop(0)
            첫 = ex.submit(일, w, p)
            떠[첫] = p
            API.응답시작기다리기(n0, 첫.done)
            if not 첫.done():                     # 첫 쪽 응답이 시작됨(캐시 써짐): 나머지를 띄운다
                띄우기()
            while 떠:
                끝난, _ = wait(떠, return_when=FIRST_COMPLETED)
                for f in 끝난:
                    하나(떠.pop(f), f.result)      # 키 문제·멈춤(진행이 올림)이면 여기서 빠진다
                띄우기()                          # 진행 알림이 지나간 뒤에만 다음 일을 띄움
        except BaseException:
            # [멈추기]·키 문제: 줄에 남은 일은 안 띄우고(새 호출 0) 이미 나간 것만 마저 받는다.
            # 받는 동안도 막대는 움직이게 진행을 부르되, 진행이 또 올리는 멈춤은 삼킨다(처음 예외를 올림).
            for f in as_completed(list(떠)):
                try:
                    f.result()
                except Exception:  # noqa: BLE001
                    pass
                끝 += 1
                if 진행:
                    try:
                        진행(끝, 전체, 떠[f])
                    except Exception:  # noqa: BLE001
                        pass
            raise
    return 실패


class 바로읽기로(Exception):
    """기다리던 묶음을 접고 바로 읽기(일반 호출)로 바꿈. `바로읽기로바꾸기(w)` 가 건 깃발을 묶음 확인 때 본다."""


_바꿈깃발: dict[str, threading.Event] = {}


def _깃발(w: 작업) -> threading.Event:
    return _바꿈깃발.setdefault(str(w.폴더), threading.Event())


def _묶음취소(묶음id: str) -> None:
    if not 묶음id or API.시험모드():
        return
    try:
        API._클라이언트("key").messages.batches.cancel(묶음id)
    except Exception:  # noqa: BLE001  취소는 덤(못 해도 결과는 안 받음)
        pass


def _묶음(w: 작업, 이름: str, 남은: list[int], 요청, 받기, 끝: int, 전체: int, 진행) -> list[str]:
    """맡긴 묶음 id 는 작업.json 에 적어 두어
    창을 닫았다 열어도 같은 묶음을 이어 기다린다(두 번 맡기지 않는다). 실패한 쪽의 까닭 목록.

    기다리는 동안 확인할 때마다 진행(끝난 수, 전체, "묶음") 을 부른다(Anthropic 은 묶음이 다 끝나기 전엔
    끝난 수를 0 으로만 알려 주므로, 창은 이것으로 「마지막 확인」 시각을 보인다).
    `바로읽기로바꾸기` 깃발이 서면 `바로읽기로` 를 올린다(부른 쪽이 남은 쪽을 바로 읽음)."""
    if not 남은:
        return []
    깃발 = _깃발(w)
    if 깃발.is_set():
        raise 바로읽기로()
    묶음들 = w.정보.setdefault("묶음", {})

    def 새id(i):
        묶음들[이름] = i
        w.정보.setdefault("묶음맡김", {})[이름] = datetime.now().isoformat(timespec="seconds")
        w.저장()

    def 확인(a, b):
        if 깃발.is_set():
            raise 바로읽기로()
        if 진행:
            진행(끝 + a, 전체, "묶음")

    try:
        결과 = API.묶음부르기([요청(w, p) for p in 남은], 작업=w.이름, 용도=이름, 묶음id=묶음들.get(이름, ""),
                           새id=새id, 진행=확인)
    except 바로읽기로:
        _묶음취소(묶음들.pop(이름, ""))
        (w.정보.get("묶음맡김") or {}).pop(이름, None)
        w.저장()
        raise
    실패 = []
    for p in 남은:
        r = 결과[f"p{p:03d}"]
        try:
            if isinstance(r, Exception):
                raise r
            받기(w, p, r)
        except Exception as e:  # noqa: BLE001
            실패.append(_실패(p, e))
        if 진행:                                   # 받은 쪽마다 막대를 채운다(다시 켜 이어 받을 때도)
            진행(끝 + 남은.index(p) + 1 - len(실패), 전체, p)
    묶음들.pop(이름, None)
    (w.정보.get("묶음맡김") or {}).pop(이름, None)
    w.저장()
    if 진행:
        진행(끝 + len(남은) - len(실패), 전체, None)
    return 실패


def _묶음또는바로(w: 작업, 이름: str, 남은, 요청, 받기, 쪽일, 끝, 전체, 진행, 일꾼) -> list[str]:
    """반값이면 묶음으로, 기다리다 [바로 읽기로 바꾸기] 면 남은 쪽을 그 자리에서 바로 읽는다."""
    if 설정(w)["반값"]:
        try:
            return _묶음(w, 이름, 남은, 요청, 받기, 끝, 전체, 진행)
        except 바로읽기로:
            pass
    _깃발(w).clear()
    return _쪽마다(쪽일, w, 남은, 끝, 전체, 진행, 일꾼)


def 판독(w: 작업, 진행=None, 일꾼: int = 0) -> list[str]:
    """안 읽은 쪽을 읽는다. 진행(끝난 수, 전체, 쪽) 를 쪽마다 부른다. 실패한 쪽의 까닭 목록."""
    쪽들 = w.쪽들()
    남은 = [p for p in 쪽들 if w.읽은쪽(p) is None]
    끝 = len(쪽들) - len(남은)
    if 진행:
        진행(끝, len(쪽들), None)
    실패 = _묶음또는바로(w, "판독", 남은, _판독요청, _판독받기, 쪽판독, 끝, len(쪽들), 진행, 일꾼)
    s = 설정(w)
    # 이중 판독: 묶음이었거나 같이 부른 대조가 실패한 쪽만 따로. 덤이라 실패는 알리지 않는다.
    if s["이중판독"]:
        대조남은 = [p for p in 쪽들 if (w.폴더 / "판독원본" / f"p{p:03d}.json").is_file()
                 and not (w.폴더 / "대조판독" / f"p{p:03d}.json").is_file()]
        읽은 = sum(1 for p in 쪽들 if w.읽은쪽(p) is not None)
        대조진행 = (lambda a, b, p: 진행(읽은, len(쪽들), "대조묶음") if p == "묶음" else None) if 진행 else None
        _묶음또는바로(w, "대조판독", 대조남은, lambda w, p: _판독요청(w, p, 대조=True), _대조받기, 쪽대조판독,
                   0, len(대조남은), 대조진행, 일꾼)
    return 실패


def 전부(w: 작업, 진행=None) -> dict:
    raise RuntimeError("판독만 씀")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    w = 작업.찾기(sys.argv[1])
    print(w.폴더)
    print(전부(w, lambda a, b, p: print(f"  {a}/{b} p{p}")))
