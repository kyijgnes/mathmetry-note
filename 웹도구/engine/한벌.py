# -*- coding: utf-8 -*-
r"""해설지 한 벌을 창 없이 손풀이 노트로: 넣기 → 쓰기(API) → 노트(.goodnotes)와 PDF.

    가르기({"solution": (경로, 이름), …}) -> ({"solution": "problem", …}, "need_solution")     올린 것이 해설지인지 문제지인지
    한벌(해설, 문제, 진행=…, 방식="explain") -> {"노트", "PDF", "쪽수", "문항수", "알림", "조판흠", "확인할곳", "확인글", "못쓴문항", "말", "작업"}

방식 「copy」(화면 이름 「글씨만 바꾸기」): 받은 풀이의 글·식·줄 차례를 그대로 손글씨로만 바꾼다(`툴.손필기.그대로`). hwpx 는 클로드를 안 부른다.
방식 「explain」(화면 이름 「설명까지 더하기」): 해설 PDF 는 타자든 스캔이든 먼저 쪽을 읽어 해설 hwpx 로 지은 뒤 같은 길을 탄다. 앱은 스캔 PDF 의 줄을 그대로 옮기지만
여기서는 설명 붙은 손풀이까지 짓는다.
두 방식 모두 원본이 틀려 보이면 말없이 고치지 않고 `확인글` 에 적는다. 결과는 환경변수 `Mathmetry_결과자리` 폴더에 놓인다.
같은 자료 폴더에서 다시 부르면 이미 읽은 쪽과 쓴 문항은 클로드를 다시 부르지 않는다.
"""
from __future__ import annotations

import contextlib
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 경로  # noqa: E402,F401

판독최대출력 = 32000                            # 스캔 쪽은 생각이 길어 기본 16000 에서 잘릴 수 있음
원본대로지침 = """

# 이번 일: 원본에 적힌 대로
- 해설에 적힌 식·숫자·부호·번호가 **틀려 보여도 고치지 않는다.** 보이는 모양대로 옮기고(계산해서 맞는 쪽으로 읽지 않는다), 그 문항의 `의심` 에 「원본은 …, 맞는지 확인」 꼴로 한 줄씩 적는다
  (예: 「원본은 $2x+1$, 앞 줄로는 $2x-1$, 맞는지 확인」). 계산이 안 맞는 줄, 정답과 풀이가 어긋난 것, 잘못 매긴 번호가 여기에 든다. 없으면 빈 목록이다.
- 번호가 안 적힌 풀이는 `no` 를 빈 글로 둔다. 번호를 짐작해서 붙이지 않는다. 한 쪽에 번호 없는 풀이가 여럿이면 문항마다 따로 낸다."""


class 못만듦(RuntimeError):
    """끝까지 못 간 까닭. `까닭들` 에 한 줄씩, `종류` 는 허브·API 오류 종류(한도참·멈춤…, 모르면 ""),
    `코드` 는 막힌 걸음: bad_file · no_items · write_failed · build_failed."""

    def __init__(self, 까닭들, 코드: str = "write_failed", 종류: str = ""):
        super().__init__(" / ".join(map(str, 까닭들)))
        self.까닭들 = [str(x) for x in 까닭들]
        self.코드 = 코드
        self.종류 = 종류 or next((x.종류 for x in 까닭들 if getattr(x, "종류", "")), "")


def 남은한도() -> float | None:
    """허브에 남은 달러. 못 물으면 None."""
    import 허브
    try:
        return round(float(허브.내상태()["remaining_usd"]), 4)
    except Exception:  # noqa: BLE001  화면에 보일 값일 뿐이라 못 물어도 일은 계속한다
        return None


@contextlib.contextmanager
def _막히면그만():
    """허브가 막으면(한도 참·멈춤 같은 것) 남은 문항은 부르지 않고 같은 까닭으로 끝낸다. 막은 오류를 담는 목록을 준다."""
    import claude_api as API
    원래, 막힘 = API.부르기, []

    def 부르기(*a, **k):
        if 막힘:
            raise API.API오류(str(막힘[0]), 막힘[0].종류)
        if k.get("용도") == "판독":
            k.setdefault("최대출력", 판독최대출력)
            if any("문서 종류: 해설" in (b.get("text") or "") for b in a[1]):
                a = (a[0] + 원본대로지침, *a[1:])
                k["스키마"] = _의심더하기(k["스키마"])
        try:
            return 원래(*a, **k)
        except API.API오류 as e:
            if e.종류 in API.허브오류들:
                막힘.append(e)
            raise
    API.부르기 = 부르기
    try:
        yield 막힘
    finally:
        API.부르기 = 원래


def _두번까지(일, 막힘: list) -> list:
    """실패가 남으면 한 번 더 한다(끝난 쪽·문항은 건너뜀). 허브가 막았으면 바로 올린다."""
    실패 = 일()
    if 실패 and not 막힘:
        실패 = 일()
    if 막힘:
        raise 못만듦([str(막힘[0])], 종류=막힘[0].종류)
    return 실패


def _의심더하기(스키마: dict) -> dict:
    """해설 쪽 판독 답의 문항마다 `의심`(원본이 틀려 보이는 곳) 목록을 더 받는다."""
    import json
    v = json.loads(json.dumps(스키마))
    문항 = v["properties"]["problems"]["items"]
    문항["properties"]["의심"] = {"type": "array", "items": {"type": "string"}}
    문항["required"].append("의심")
    return v


def _번호(x: dict) -> str:
    return str(x.get("no") or "").strip()


def _끝번호(no: str) -> int:
    import re
    m = re.search(r"\d+", no)
    return int(m.group()) if m else 0


def _풀이글(x: dict) -> list[str]:
    return [t for v in (x.get("stem"), x.get("solution")) for t in str(v or "").split("\n") if t.strip()]


def _이어붙이기(hw, 판정=None) -> int:
    """쪽을 넘어간 풀이를 앞 문항에 붙이고, 번호 없는 문항에 차례로 번호를 붙인다. 번호를 붙인 수를 돌려준다.

    앞 쪽과 같은 번호면 이어짐. 번호 없이 시작하는 쪽은 `그대로.쪽판정` 에 물어 가르고, 모르면 나눈 뒤 `의심` 에 적는다.
    쪽 안쪽의 「(2)」 같은 것은 바로 앞 문항에 붙인다."""
    from 툴.손필기 import 그대로 as D
    쪽들 = {p: d for p in hw.쪽들() if (d := hw.읽은쪽(p)) and d.get("problems")}
    차례 = list(쪽들)
    물음 = [(p, _풀이글(쪽들[a]["problems"][-1])[-14:], _풀이글(쪽들[p]["problems"][0])[:14]) for a, p in zip(차례, 차례[1:])
          if not _번호(쪽들[p]["problems"][0]) or _번호(쪽들[p]["problems"][0]).startswith("(")]
    답 = (판정 or (lambda v: D.쪽판정(v, hw.이름)))(물음) if 물음 else {}
    앞, 앞쪽, 바뀐, 붙인 = None, 0, set(), 0
    for p, d in 쪽들.items():
        남길 = []
        for i, x in enumerate(d["problems"]):
            no = _번호(x)
            물은 = i == 0 and p in 답
            이음 = 앞 is not None and (
                답[p] == "이어짐" if 물은 else no.startswith("(") if i else 앞쪽 != p and no == _번호(앞) and not x.get("stem"))
            if not 이음:
                if not no or no.startswith("("):
                    x["no"] = str(_끝번호(_번호(앞)) + 1 if 앞 is not None else 1)
                    붙인 += 1
                    바뀐.add(p)
                if 물은 and 답[p] == "모름":
                    x["의심"] = [f"{p}쪽이 앞 쪽에서 이어지는지 불확실해 나눔, 맞는지 확인", *(x.get("의심") or [])]
                남길.append(x)
                앞, 앞쪽 = x, p
                continue
            앞["solution"] = "\n".join(str(t).strip() for t in (앞.get("solution"), x.get("stem"), x.get("solution")) if t)
            for k in ("boxed", "choices", "의심", "질문"):
                if 앞.get(k) or x.get(k):
                    앞[k] = [*(앞.get(k) or []), *(x.get(k) or [])]
            for k in ("answer", "figure", "uncertain"):
                앞[k] = 앞.get(k) or x.get(k)
            바뀐 |= {앞쪽, p}
        d["problems"] = 남길
    for p in sorted(바뀐):
        hw.쪽쓰기(p, 쪽들[p])
    return 붙인


def _읽기확인(hw) -> list[list[str]]:
    """해설을 읽으며 생긴 확인할 곳: 원본이 틀려 보이는 곳, 잘 안 보인 글자."""
    out = []
    for p in hw.쪽들():
        for x in (hw.읽은쪽(p) or {}).get("problems") or []:
            말들 = [*(x.get("의심") or []), x.get("uncertain"), *(q.get("물음") for q in x.get("질문") or [])]
            out += [[_번호(x), str(t).strip()] for t in dict.fromkeys(말들) if t and str(t).strip()]
    return out


역할말 = {"해설": "solution", "문제": "problem", "문제해설": "both"}
정한역할 = ("solution", "problem", "both", "unused", "broken")
풀이역할 = ("solution", "both")


def 가르기(파일들: dict[str, tuple[str, str]], 앞: dict | None = None) -> tuple[dict[str, str], str]:
    """{칸: (경로, 이름)} → ({칸: 역할}, 멈출 까닭). 역할은 solution · problem · both · unused · broken(못 엶), 모르면 빈 글.

    까닭: need_solution(풀이가 든 파일이 없음) · choose(모르는 파일이 있음) · two_solutions(풀이가 든 파일이 둘). 만들어도 되면 빈 글.
    `앞` 은 전에 정했거나 사람이 고른 역할이라 그대로 쓴다. 「solution?」 는 사람이 해설지 자리에 넣은 것: 풀이가 없는 것이 뚜렷할 때만 되묻는다.
    글로 모르는 스캔이 있을 때만 모델에 한 번 묻는다."""
    import claude_api as API
    from 툴.손필기 import 파일가리기 as G
    from 툴.손필기 import 파이프라인 as P
    앞, 역할, 물을 = 앞 or {}, {}, []
    for 칸, (p, 이름) in 파일들.items():
        적힌 = 앞.get(칸) or ""
        if 적힌 in 정한역할:
            역할[칸] = 적힌
            continue
        try:
            v = G.가리기(p, 이름)
        except Exception:  # noqa: BLE001  다른 파일에 풀이가 있으면 그것만으로 만든다
            역할[칸] = "broken"
            continue
        역할[칸] = 역할말.get(v) or ("solution" if 적힌 == "solution?" else "")
        if v == G.스캔 and not 역할[칸]:
            물을.append(칸)
    if len(파일들) == 2 and not any(앞.values()) and len({P._sha1(p) for p, _ in 파일들.values()}) == 1:
        둘째 = list(파일들)[1]                     # 같은 파일을 두 번 넣음
        역할[둘째] = "unused"
        물을 = [k for k in 물을 if k != 둘째]
    try:
        for 칸, v in zip(물을, G.스캔묻기([파일들[k] for k in 물을])):
            역할[칸] = 역할말.get(v, "")
    except API.API오류 as e:                       # 허브가 막음
        raise 못만듦([e]) from e
    풀이수 = sum(v in 풀이역할 for v in 역할.values())
    if "" in 역할.values():
        return 역할, "choose"
    if not 풀이수 and "broken" in 역할.values():
        raise 못만듦(["못 여는 파일"], "bad_file")
    return 역할, "need_solution" if not 풀이수 else "two_solutions" if 풀이수 > 1 else ""


def _따로든문제(w) -> None:
    """문제가 앞이나 뒤에 몰려 있는 해설(같은 번호가 두 번): 풀이 없는 쪽을 문제로 옮긴다. 그대로 두면 풀이가 없는 문항까지 새로 풀게 된다."""
    from 툴.손필기 import 파이프라인 as P
    from 툴.손필기 import 파일가리기 as G
    from 툴.손필기 import 해설읽기 as H
    d = w.읽은쪽(1)
    if len(w.쪽들()) != 1 or not d or w.정보.get("문제따로"):
        return
    묶음들 = H.문항묶음(d["lines"])
    물음만 = [G.문제글인가("\n".join(z.get("text") or "" for z in 줄들)) for _, 줄들 in 묶음들]
    푼번호 = {n for (n, _), q in zip(묶음들, 물음만) if n and not q}
    문제줄, 해설줄 = [], []
    for (n, 줄들), q in zip(묶음들, 물음만):
        (문제줄 if q and n in 푼번호 else 해설줄).extend(줄들)
    if not 문제줄:
        return
    P._해설속문제(w, 문제줄)
    w.쪽쓰기(1, dict(d, lines=해설줄))
    w.정보["문제따로"] = True
    w.저장()


def _번호말(n: int) -> str:
    return f"번호가 없는 {n}문항에 차례로 번호를 붙임" if n else ""


def _pdf에서(해설: str, 알리기, 막힘: list):
    """해설 PDF → (읽기 작업, 지은 해설 hwpx, 화면에 보일 말)."""
    import claude_api as API
    from 툴.손필기 import 창_손풀이 as C
    try:
        hw = C.타자작업(해설)
    except Exception as e:  # noqa: BLE001
        raise 못만듦([f"PDF 를 못 엶: {e}"], "bad_file") from e
    if not C.타자인가(해설):                      # 스캔·손글씨는 큰 모델로 읽는다(앱의 스캔 판독과 같은 모델)
        hw.정보.update(판독모델=API.검수모델, 판독effort=API.검수effort)
        hw.저장()
    실패 = _두번까지(lambda: C.타자읽기(hw, 알리기("읽기")), 막힘)
    if 실패:
        raise 못만듦(실패)
    try:
        if 붙인 := _이어붙이기(hw):
            hw.정보["번호붙임"] = 붙인
            hw.저장()
    except API.API오류 as e:                      # 허브가 막음
        raise 못만듦([e]) from e
    try:
        return hw, C.타자hwpx(hw), _번호말(hw.정보.get("번호붙임") or 0)
    except ValueError as e:
        raise 못만듦([e], "no_items") from e


def _문제넣기(w, 문제: str) -> str:
    """문제지를 넣는다. 못 읽으면 해설만으로 만들고 그 까닭 한 줄을 돌려준다."""
    from 툴.손필기 import 파이프라인 as P
    if P.문제정보(w).get("sha1") == P._sha1(문제):       # 이어 하는 작업: 이미 넣음
        return ""
    try:
        P.문제넣기(w, 문제)
        return ""
    except Exception:  # noqa: BLE001
        return "문제지에서 문항을 못 읽어 해설지만으로 만듦"


def _노트pdf(노트: str) -> str:
    """노트를 쪽마다 그려 옆에 PDF 로 둔다. 그림을 한 장씩만 들고 있어 쪽이 많아도 메모리가 늘지 않는다."""
    import io
    import pymupdf
    from 툴.손필기 import goodnotes
    배율, 놓을 = 2.0, os.path.splitext(노트)[0] + ".pdf"
    z, 쪽들 = goodnotes.열기(노트)
    with z, pymupdf.open() as 책:
        for p in 쪽들:
            b = io.BytesIO()
            goodnotes.그리기(z, p, 배율).convert("RGB").save(b, "PDF", resolution=72 * 배율)
            with pymupdf.open(stream=b.getvalue(), filetype="pdf") as 한쪽:
                책.insert_pdf(한쪽)
        책.save(놓을)
    return 놓을


def _만들기(w, 알림: list) -> dict:
    from 툴.손필기 import 파이프라인 as P
    from 툴.손필기 import 풀이줄 as L
    from 툴.손필기.노트조판 import 검사
    try:
        노트 = P.만들기(w, 알림=lambda 말: 알림.append(str(말)))["내보냄"]["노트"]
        배치 = 노트배치읽기(P.노트배치경로(w))
        흠 = 검사.검사(배치, L.읽기(P.풀이줄경로(w)))
        쪽수, 없는 = len(배치["쪽들"]), list(배치.get("없는글자") or [])
        del 배치
        return {"노트": 노트, "PDF": _노트pdf(노트), "쪽수": 쪽수, "없는글자": 없는,
                "조판흠": [f"{f['쪽']}쪽 {f['종류']}: {f['설명']}" for f in 흠]}
    except Exception as e:
        raise 못만듦([f"{type(e).__name__}: {e}"], "build_failed") from e


def _그대로(해설: str, 진행) -> dict:
    """글씨만 바꾸기. 걸음은 「읽기」(PDF 의 쪽) · 「만들기」(문항)."""
    import claude_api as API
    from 툴.손필기 import 그대로 as D
    from 툴.손필기 import 창_손풀이 as C
    말 = ""
    pdf = str(해설).lower().endswith(".pdf")
    if pdf and API.시험모드():
        raise 못만듦(["허브 토큰이 없음"], 종류="키없음")
    try:
        w = D.작업찾기(해설)
        if pdf:
            D.pdf넣기(w, C.타자인가(해설))
        else:
            D.hwpx넣기(w)
    except Exception as e:  # noqa: BLE001
        raise 못만듦([e], "no_items" if str(e).startswith("읽을 줄이 없는") else "bad_file") from e
    if pdf:
        with _막히면그만() as 막힘:
            실패 = _두번까지(lambda: D.pdf판독(w, 진행 and (lambda 끝, 전체, _표: 진행("읽기", 끝, 전체))), 막힘)
            if 실패:                             # 한 쪽이라도 빠지면 그대로 옮긴 것이 아니다
                raise 못만듦(실패)
            try:
                말 = _번호말(D.문항짓기(w))
            except API.API오류 as e:
                raise 못만듦([e]) from e
    문항 = D.문항들(w)
    if not 문항:
        raise 못만듦(["읽을 줄이 없음"], "no_items")
    if 진행:
        진행("만들기", len(문항), len(문항))
    알림: list[str] = []
    r = _만들기(w, 알림)
    확인글 = D.확인들(w) + D.없는글자확인(w, r.pop("없는글자"))
    return {**r, "문항수": len(문항), "알림": 알림, "확인할곳": dict(Counter(n for n, _ in 확인글)), "확인글": 확인글, "못쓴문항": [],
            "말": 말, "작업": str(w.폴더)}


def 한벌(해설: str, 문제: str = "", 진행=None, 방식: str = "explain") -> dict:
    """방식 「copy」 는 `_그대로`(문제지는 안 씀). 아래는 「explain」.

    진행(걸음, 끝난 수, 전체): 걸음은 「읽기」(쪽) · 「쓰기」(문항) · 「만들기」(문항). 진행이 올린 예외는 그대로 올라온다.

    두 번 해도 못 쓴 문항이 다섯에 하나를 안 넘으면 그 문항은 해설 줄을 그대로 옮겨 노트를 만들고 `못쓴문항` 에 적는다."""
    if 방식 == "copy":
        return _그대로(해설, 진행)
    import claude_api as API
    from 툴.손필기 import 창_손풀이 as C
    from 툴.손필기 import 파이프라인 as P
    from 툴.손필기 import 손풀이 as S
    if API.시험모드():
        raise 못만듦(["허브 토큰이 없음"], 종류="키없음")
    말: list[str] = []

    def 알리기(걸음):
        def 부름(끝, 전체, 표):
            if 표 == "그림":                         # 그림 읽기는 문항 수와 섞이지 않게 뺀다
                return
            if 표 == P.문제진행표:
                진행("읽기", 끝, 전체)
            elif 걸음 == "쓰기":                      # 엔진은 못 쓴 문항도 끝난 것으로 세므로 대본이 있는 것만 센다
                n = len(S.문항들(w))
                진행(걸음, n - len(S.남은문항(w)), n)
            else:
                진행(걸음, 끝, 전체)
        return 부름 if 진행 else None

    with _막히면그만() as 막힘:
        hw = None
        if str(해설).lower().endswith(".pdf"):
            hw, 해설, 붙임말 = _pdf에서(해설, 알리기, 막힘)
            말.append(붙임말)
        try:
            w = P.손작업.찾기(해설)
            P.넣기(w)
        except Exception as e:  # noqa: BLE001
            raise 못만듦([e], "no_items" if str(e).startswith("읽을 줄이 없는") else "bad_file") from e
        _따로든문제(w)
        if hw is not None:
            C.타자잇기(w, hw)
        if 문제:
            말.append(_문제넣기(w, 문제))
        실패 = _두번까지(lambda: P.판독(w, 알리기("쓰기")), 막힘)
    문항 = S.문항들(w)
    남은 = S.남은문항(w)
    if len(남은) > len(문항) // 5:
        raise 못만듦(실패 or ["못 쓴 문항이 많음"])
    if any(str(x).startswith("문제지") for x in 실패):
        말.append("문제지에 못 읽은 쪽이 있음")
    elif not P.문제있음(w) and not any(x.startswith("문제지") for x in 말):
        말.append("문제지 없이 해설지만으로 만듦")
    if 진행:
        진행("만들기", len(문항), len(문항))
    알림: list[str] = []
    r = _만들기(w, 알림)
    r.pop("없는글자")
    확인글 = (_읽기확인(hw) if hw is not None else []) + [[str(x["번호"] or x["q"]), " · ".join(dict.fromkeys(t for t in x["의심"] if t))] for x in C.문항목록(w) if any(x["의심"])]
    return {**r, "문항수": len(문항), "알림": 알림, "확인할곳": {str(x["번호"] or x["q"]): x["줄수"] for x in C.의심문항들(w)},
            "확인글": 확인글, "못쓴문항": [str(문항[q - 1][0] or q) for q in 남은], "말": " · ".join(filter(None, 말)), "작업": str(w.폴더)}


def 노트배치읽기(p) -> dict:
    import json
    from 작업 import 글읽기
    return json.loads(글읽기(p))

def _먼저():
    from 툴.손필기 import 그림읽기, 그림자르기, 넣기, 문제읽기, 풀이줄
    from 툴.손필기.노트조판 import 글씨체
