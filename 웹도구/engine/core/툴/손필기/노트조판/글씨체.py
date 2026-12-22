# -*- coding: utf-8 -*-
r"""글씨체 꾸러미 읽기·쓰기·검사."""
from __future__ import annotations

import json
import os
from functools import cached_property, lru_cache

from . import 획변형

꼴번호 = 1
획종류 = ("polyline", "quad", "ellipse", "rect", "const", "dynamic")
기호자리 = ("base", "desc", "word", "mid", "big", "paren", "low")
자모역할 = ("cho", "jung", "jong")

기본수치 = {
    "한글높이": 12.6,       # 한글 음절 높이(pt)
    "숫자높이": 12.0,       # 숫자·영문 표본을 이 높이에 맞춰 한꺼번에 키우거나 줄인다
    "가운데줄": 6.0,        # 수식 가운데 줄 높이(기준선 위): 분수선·연산자 자리
    "음절틈": 3.2,
    "수식글자틈": 1.8,
    "연산자틈": 5.2,        # 연산자 앞뒤
    "띄어쓰기": 7.0,
    "분수틈": 3.6,          # 분자·분모 ↔ 분수선
    "지수비율": 0.55,       # 지수·첨자 크기
    "굵기": 2.0787,         # 표본 획의 기본 굵기(양식 펜 굵기가 이 비율로 덮어쓴다)
    "흔들기자리": 0.3,      # 글자마다 자리 ±(pt)
    "흔들기크기": 0.03,     # 글자마다 크기 ±(배)
    "회전": False,
    "작은펜": 1.0,          # 작은 글씨(첨자·덧말·동그라미 안)의 펜 굵기 아래 한계(본문 펜 비): 1 이면 본문과 같은 펜
    "튐": 0.0,              # 한글 글자 하나가 줄에서 위나 아래로 튀는 비율
    "튐폭": [0.8, 1.3],     # 튀는 폭 [작게, 크게](pt)
    "획변형": 1.0,          # 아래 폭 전체에 곱함: 0 끔 · 0.6 작게 · 1 보통 · 1.5 크게
    "획휨": 0.035,          # 굽은 획 가운데가 현에서 벗어나는 정도(현 길이 비)
    "획끝": 0.16,           # 글자에 걸친 느린 일그러짐(pt): 획 끝 자리
    "획길이": 0.04,         # 획 길이 비율
    "획간격": 0.10,         # 획마다 따로 움직이는 자리(pt)
    "획고리": 0.06,         # 동그라미 가로·세로 크기 비율
    "획기울기": 0.4,        # 곧은 획이 따로 기우는 정도(도): 느린 일그러짐 몫과 합쳐 약 1도
}


class 꼴오류(ValueError):
    pass


class 글씨체:
    """읽은 꾸러미. 음절·자모·기호는 파일 꼴 그대로(검사만 거친 것)."""

    def __init__(self, 폴더, 정보, 음절, 자모, 기호):
        self.폴더 = 폴더
        self.정보 = 정보
        self.수치 = dict(기본수치, **정보.get("수치", {}))
        self.음절 = 음절
        self.자모 = 자모
        self.기호 = 기호

    @cached_property
    def 쓸음절(self):
        """조판기가 쓰는 표본: 획마다 짜임 칸(`획변형.달기`)을 단 것. 점 목록은 원본과 같이 쓰고 원본은 안 건드림"""
        return [dict(s, strokes=획변형.달기(s["strokes"])) for s in self.음절]

    @cached_property
    def 쓸자모(self):
        return [dict(p, strokes=획변형.달기(p["strokes"], 부품=True)) for p in self.자모]

    @cached_property
    def 쓸기호(self):
        return {k: [dict(u, strokes=획변형.달기(u["strokes"])) for u in v] for k, v in self.기호.items()}

    @property
    def 이름(self):
        return self.정보.get("이름") or os.path.basename(self.폴더)

    @property
    def 견본(self):
        p = os.path.join(self.폴더, "견본.png")
        return p if os.path.isfile(p) else None

    def 표본수(self):
        return {"음절": len(self.음절), "음절종류": len({s["ch"] for s in self.음절}),
                "자모": len(self.자모), "기호": len(self.기호)}


# ── 검사 ─────────────────────────────────────────────────────
def _수(v, 칸):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise 꼴오류(f"{칸}: 수가 아님 ({v!r})")
    return v


def _획들(sts, 칸):
    if not isinstance(sts, list):
        raise 꼴오류(f"{칸}: strokes 가 목록이 아님")
    for i, s in enumerate(sts):
        if not isinstance(s, dict) or s.get("kind") not in 획종류:
            raise 꼴오류(f"{칸}.strokes[{i}]: kind 가 {획종류} 가 아님")
        _수(s.get("w"), f"{칸}.strokes[{i}].w")
        pts = s.get("pts")
        if not isinstance(pts, list) or not pts:
            raise 꼴오류(f"{칸}.strokes[{i}]: pts 가 비었음")
        for pc in pts:
            if not isinstance(pc, list) or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pc):
                raise 꼴오류(f"{칸}.strokes[{i}]: pts 조각이 [[x, y], …] 꼴이 아님")


def 검사(정보, 음절, 자모, 기호):
    """꾸러미 꼴(3-1)을 지키는지. 어긋나면 꼴오류."""
    if not isinstance(정보, dict) or 정보.get("꼴") != 꼴번호:
        raise 꼴오류(f"글씨체.json: 꼴 {꼴번호} 이 아님")
    for k, v in 정보.get("수치", {}).items():
        if k not in 기본수치:
            raise 꼴오류(f"글씨체.json 수치: 모르는 칸 {k}")
        if k == "튐폭":
            if not isinstance(v, (list, tuple)) or len(v) != 2 or not 0 <= _수(v[0], "수치.튐폭") <= _수(v[1], "수치.튐폭"):
                raise 꼴오류(f"수치.튐폭: [작게, 크게] 가 아님 ({v!r})")
        elif k != "회전":
            _수(v, "수치." + k)
    if not isinstance(음절, list):
        raise 꼴오류("음절.json: 목록이 아님")
    for i, s in enumerate(음절):
        ch = s.get("ch", "")
        if len(ch) != 1 or not "가" <= ch <= "힣":
            raise 꼴오류(f"음절[{i}]: ch 가 한글 음절 하나가 아님 ({ch!r})")
        _수(s.get("w"), f"음절[{i}].w")
        _수(s.get("h"), f"음절[{i}].h")
        _획들(s.get("strokes"), f"음절[{i}]")
    if not isinstance(자모, list):
        raise 꼴오류("자모.json: 목록이 아님")
    for i, p in enumerate(자모):
        if p.get("role") not in 자모역할 or not isinstance(p.get("idx"), int):
            raise 꼴오류(f"자모[{i}]: role·idx 가 맞지 않음")
        if not isinstance(p.get("box"), list) or len(p["box"]) != 4:
            raise 꼴오류(f"자모[{i}]: box 가 [x0, y0, x1, y1] 가 아님")
        _획들(p.get("strokes"), f"자모[{i}]")
    if not isinstance(기호, dict):
        raise 꼴오류("기호.json: 사전이 아님")
    for 이름, 벌 in 기호.items():
        if not isinstance(벌, list) or not 벌:
            raise 꼴오류(f"기호[{이름}]: 표본이 없음")
        for j, u in enumerate(벌):
            if u.get("kind") not in 기호자리:
                raise 꼴오류(f"기호[{이름}][{j}]: kind 가 {기호자리} 가 아님")
            _수(u.get("w"), f"기호[{이름}][{j}].w")
            _수(u.get("h"), f"기호[{이름}][{j}].h")
            _획들(u.get("strokes"), f"기호[{이름}][{j}]")


# ── 읽기·쓰기 ─────────────────────────────────────────────────
def _json(폴더, 이름):
    p = os.path.join(폴더, 이름)
    if not os.path.isfile(p):
        raise 꼴오류(f"꾸러미에 {이름} 없음: {폴더}")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=8)
def _읽기(폴더, _때):
    정보 = _json(폴더, "글씨체.json")
    음절, 자모, 기호 = _json(폴더, "음절.json"), _json(폴더, "자모.json"), _json(폴더, "기호.json")
    검사(정보, 음절, 자모, 기호)
    return 글씨체(폴더, 정보, 음절, 자모, 기호)


def 읽기(폴더) -> 글씨체:
    """꾸러미 폴더 → 글씨체. 이미 읽은 것을 넘기면 그대로. 같은 폴더는 파일이 안 바뀌면 다시 읽지 않는다."""
    if isinstance(폴더, 글씨체):
        return 폴더
    폴더 = os.path.abspath(폴더)
    때 = tuple(os.path.getmtime(os.path.join(폴더, n)) if os.path.isfile(os.path.join(폴더, n)) else 0
              for n in ("글씨체.json", "음절.json", "자모.json", "기호.json"))
    return _읽기(폴더, 때)


# ── 자리 ─────────────────────────────────────────────────────
try:
    import 경로
    앱폴더 = 경로.자료("core", "글씨체")     # 얼린 exe 에선 __file__ 이 가짜 자리라 경로.py 기준
except ImportError:
    앱폴더 = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "글씨체")


def 사용자폴더():
    try:
        import 경로
        return os.path.join(경로.사용자, "글씨체")
    except ImportError:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Mathmetry", "글씨체")


def 목록() -> list[str]:
    """꾸러미 폴더들: 앱에 든 것 먼저(기본 손글씨가 맨 앞), 그다음 사용자 것. 글씨체.json 이 있는 폴더만."""
    out = []
    for 뿌리 in (앱폴더, 사용자폴더()):
        if os.path.isdir(뿌리):
            for d in sorted(os.listdir(뿌리), key=lambda d: (d != "기본 손글씨", d)):
                if os.path.isfile(os.path.join(뿌리, d, "글씨체.json")):
                    out.append(os.path.join(뿌리, d))
    return out


기본이름 = "기본 손글씨"


def 기본() -> str | None:
    """기본 꾸러미 폴더(기본 손글씨). 없으면 목록의 첫째, 그것도 없으면 None."""
    p = os.path.join(앱폴더, 기본이름)
    if os.path.isfile(os.path.join(p, "글씨체.json")):
        return p
    L = 목록()
    return L[0] if L else None
