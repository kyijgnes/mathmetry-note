# -*- coding: utf-8 -*-
r"""손필기 파이프라인: 넣기(조각) → 판독(쪽마다 줄 JSON) → 질문(doubt) → 해설 hwpx."""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import 경로  # noqa: E402
from 작업 import 글읽기, 바꿔쓰기  # noqa: E402

받는종류 = (".goodnotes", ".pdf", ".png", ".jpg", ".jpeg", ".hwpx", ".hwp")
종류들 = ("본문", "주석", "그림")
역할들 = ("본문", "갈래머리", "덧말", "강조", "결론")
# 판독이 적는 펜 색 이름. 노트조판 양식꼴이 같은 튜플을 따로 둔다
색들 = ("검정", "빨강", "파랑", "초록", "분홍", "주황", "보라")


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
        return 0.0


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
    return False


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


def 안내말(열쇠: str) -> str:
    from 툴.손필기 import 안내
    return getattr(안내, {"문제없음": "문제지문항없음", "문제지필요": "문제지필요"}[열쇠])


def _획상자(w: 손작업) -> dict[int, list[dict]]:
    return {}


def 원본획(w: 손작업, k: int, ids: list[str]) -> list[dict]:
    return []


def _원본종류(w: 손작업) -> str:
    return {".goodnotes": "획", ".hwpx": "hwpx", ".hwp": "hwpx", ".pdf": "스캔"}.get(w.원본.suffix.lower(), "사진")


def _그림읽기():
    from 툴.손필기 import 그림읽기 as G
    return G


def _손풀이():
    from 툴.손필기 import 손풀이 as S
    return S


그림칸 = ("그림상자", "그림파일", "그림크기", "그림명세")


def 그림붙이기(w: 손작업, k: int, lines: list[dict]) -> None:
    return None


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
    return {}


def 예상(w: 손작업) -> float:
    return 0.0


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


def 해설만들기(w: 손작업, 양식이름: str = "기본", 알림=print, 저장: str | None = None) -> str:
    raise ValueError("이 길은 공개본에 없음: hwpx 만 받음")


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


def _이전보관(w: 손작업, 파일: Path, 이름: str) -> Path:
    r"""덮기 전 노트를 `결과\이전\<이름>` 에 둔다. 옛 보관은 지운다(직전 하나만)."""
    폴더 = w.결과폴더 / "이전"
    폴더.mkdir(exist_ok=True)
    for f in 폴더.iterdir():
        if f.is_file():
            f.unlink()
    대상 = 폴더 / 이름
    shutil.copy2(파일, 대상)
    return 대상


def 다시만들기(w: 손작업, 문항들: set[int] | None = None, 알림=print, 글씨체: str | None = None,
          노트양식: str | None = None) -> dict:
    r"""고친 대본으로 노트를 다시 만든다. 돌려주는 꼴은 `만들기` 와 같고
    「덧쓴획」 {쪽: 수}·「다시쓴쪽」·「이전」(보관한 직전 노트 경로)이 더 있다.

    결과 노트(패드에서 고쳤으면 결과 자리 사본)를 먼저 읽어 덧쓴 획(연결에 없는 id)을 얹고, 문항들(문항 차례, 1부터)의
    쪽만 새로 조판해 바꾼다. 다른 쪽은 항목 id·자리가 그대로이고 앞 문항이 길어져 쪽이 밀려도 줄로 맞춘다
    (`부분갱신.문항배치`). 문항들=None 이거나 글씨체·노트 양식·글씨씨가 만들 때와 다르면 모든 쪽을 다시 조판한다
    (덧쓴 획은 그래도 남김). 덮기 전 노트는 `결과\이전\` 에 하나 두고, 같은 이름으로 덮어 결과 자리에도 낸다.
    끝나면 작업 `바뀐문항` 에서 다시 만든 문항을 뺀다(통째로면 비움). 만든 노트가 없으면 `만들기` 와 같다."""
    from 툴.손필기 import 노트조판 as N
    from 툴.손필기 import 부분갱신 as B
    p = w.폴더 / "작업.json"
    if p.is_file():                            # 고치기가 다른 손작업으로 적은 바뀐문항·글씨씨를 읽는다
        w.정보 = json.loads(글읽기(p))
    저장 = B.배치읽기(노트배치경로(w))
    노트 = 결과파일(w, "노트")
    if 저장 is None or 노트 is None or not 노트.is_file():
        out = 만들기(w, hwpx=bool((w.정보.get("결과") or {}).get("hwpx")), 양식이름=w.정보.get("양식") or "기본",
                  글씨체=글씨체, 노트양식=노트양식, 알림=알림)
        out.update(덧쓴획={}, 다시쓴쪽=None, 이전=None)
        w.정보["바뀐문항"] = []
        w.저장()
        return out
    글씨체 = 저장.get("글씨체") if 글씨체 is None else 글씨체
    노트양식 = 저장.get("노트양식") if 노트양식 is None else 노트양식
    옛씨 = 저장.get("씨", int((w.정보.get("sha1") or "0")[:8] or "0", 16))
    흔들림 = _앱흔들림()                          # 옛 배치에 칸이 없으면 「보통」 으로 만든 것
    통째 = (문항들 is None or 글씨체 != 저장.get("글씨체") or 노트양식 != 저장.get("노트양식") or 옛씨 != _씨(w)
          or 흔들림 != 저장.get("흔들림", "보통"))
    d = 풀이줄올리기(w)
    사용자노트 = _사용자결과(w, "노트")
    옛배치 = 저장
    if 사용자노트 is not None and 사용자노트.is_file():
        항목, 그림 = B.노트읽기(사용자노트, 그림=True)
        옛배치 = B.노트합치기(저장, 항목, 그림들=그림)
    알림("손글씨 조판")
    새배치 = 노트배치(w, 글씨체, 노트양식, d, 흔들림)
    새배치["줄차례"] = 줄차례(w, d)
    배치, 보고 = B.문항배치(옛배치, 새배치, None if 통째 else set(문항들))
    이전 = _이전보관(w, 사용자노트, 노트.name) if 사용자노트 is not None and 사용자노트.is_file() else None
    줄맵 = N.굿노트쓰기(배치, str(노트), 제목=_제목(w), seed=_씨(w))
    B.배치쓰기(노트배치경로(w), 배치, 글씨체=글씨체, 노트양식=노트양식, 씨=_씨(w))
    out = {"hwpx": None, "노트": str(노트), "연결": None, "노트실패": None, "덧쓴획": 보고["덧쓴획"],
           "다시쓴쪽": 보고["다시쓴쪽"], "이전": str(이전) if 이전 else None}
    문단맵 = {}
    hwpx = 결과파일(w, "hwpx")
    if hwpx is not None and not _손풀이().해설지(w):     # 손으로 쓴 풀이에서 해설도 만들었으면 해설은 통째로 다시
        out["hwpx"] = 해설만들기(w, w.정보.get("양식") or "기본", 알림, 저장=str(hwpx))
        try:
            from 툴.손필기 import 해설읽기
            문단맵 = 문단잇기(d["줄"], 해설읽기.읽기(out["hwpx"])["줄"])
        except Exception as e:  # noqa: BLE001  다시 읽기 실패는 결과를 막지 않는다
            알림(f"해설 문단 잇기 못 함 · {e}")
    out["연결"] = _출력적기(w, d, (out["노트"], 줄맵), (out["hwpx"], 문단맵) if out["hwpx"] else None)
    w.정보["결과"] = {k: os.path.basename(out[k]) if out[k] else None for k in ("hwpx", "노트", "연결")}
    w.정보["바뀐문항"] = [] if 통째 else [q for q in w.정보.get("바뀐문항") or [] if q not in 문항들]
    w.저장()
    out["내보냄"] = 내보내기(w, 알림)
    말 = f"노트 {len(보고['다시쓴쪽'])}쪽 다시 씀" if 보고["다시쓴쪽"] else "바뀐 쪽 없음"
    if 보고["덧쓴획"]:
        말 += f" · 패드에서 쓴 획 {sum(보고['덧쓴획'].values())}개 그대로 둠"
    알림(말)
    return out


def 내보낸파일(w: 손작업, 칸: str) -> Path | None:
    r"""연결에 적힌 결과(칸 = "노트" | "hwpx")를 사용자 결과 자리에 둔 사본 경로(`결과자리\<제목>\<파일>`)."""
    import 창_설정
    연 = 연결읽기(w) or {}
    return 창_설정.결과자리() / _자리이름(_제목(w)) / 연[칸]["파일"] if 칸 in 연 else None


def _자리이름(이름: str) -> str:
    return "".join(c for c in 이름 if c not in '\\/:*?"<>|').strip(" .") or "결과"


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
    return {}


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


def _사용자결과(w: 손작업, 칸: str) -> Path | None:
    """그 칸에서 사용자가 고쳤을 결과: 결과 자리 사본이 연결 뒤로 바뀌었고 작업 폴더 것과 다르면 그 사본, 아니면 작업 폴더 것."""
    from 툴.손필기 import 풀이줄 as L
    i = 결과파일(w, 칸)
    e = 내보낸파일(w, 칸)
    if e is not None and e.is_file():
        s = L.sha1(e)
        if s != (연결읽기(w) or {})[칸]["sha1"] and (i is None or not i.is_file() or s != L.sha1(i)):
            return e
    return i
