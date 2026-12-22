# -*- coding: utf-8 -*-
r"""노트 양식 꼴: 쪽 위에 어디에 무슨 색으로 놓나."""
from __future__ import annotations

import copy
import json
import os

팔레트 = {
    "검정": (0.0, 0.0, 0.0, 1.0),
    "진파랑": (0.0118, 0.2745, 0.5608, 1.0),
    "남색": (0.0, 0.24, 0.46, 1.0),
    "파랑": (0.19, 0.36, 0.69, 1.0),
    "분홍": (1.0, 0.5412, 0.5373, 1.0),
    "초록": (0.4392, 0.6431, 0.0, 1.0),
    "노랑": (1.0, 0.79, 0.0, 1.0),
    "회색": (0.55, 0.55, 0.55, 1.0),       # 연필 글(그림 자리 표시·문항 번호 동그라미)
    "연보라": (0.7333, 0.7490, 1.0, 1.0),
    "연분홍": (1.0, 0.70, 0.80, 1.0),
    "연초록": (0.70, 0.93, 0.60, 1.0),
    "형광노랑": (1.0, 0.95, 0.40, 1.0),
    "빨강": (0.85, 0.16, 0.16, 1.0),        # 판독 펜 색(`원본색`): 사진 빨강 주석
    "주황": (0.93, 0.47, 0.09, 1.0),
    "보라": (0.50, 0.25, 0.70, 1.0),
}
역할들 = ("본문", "갈래머리", "덧말", "강조", "결론")
색들 = ("검정", "빨강", "파랑", "초록", "분홍", "주황", "보라")    # 판독 `색` 이름(`파이프라인.색들` 과 같은 튜플, import 안 함)
바탕들 = ("모눈", "줄", "빈", "PDF")

기본노트 = {                      # 기본 노트. 변수 이름은 다른 모듈이 써서 그대로 둔다
    "종류": "노트", "이름": "기본 노트",
    "쪽": {"크기": [834.24, 1078.83], "바탕": "모눈", "칸": 29.33, "바탕pdf": None},
    "여백": {"왼쪽": 76, "위": 29.33, "오른쪽": 236},
    "글자": {"높이": 12.6, "줄": 1, "분수줄": 2},
    "들여쓰기칸": 1,
    "색": {"본문": "검정", "갈래머리": "진파랑", "덧말": "분홍", "강조": "초록", "결론": "검정"},
    "원본색": {"쓰기": True, "검정": "본문", "빨강": "빨강", "파랑": "진파랑", "초록": "초록", "분홍": "분홍",
             "주황": "주황", "보라": "보라"},
    "펜": {"굵기": 2.08, "도형펜": True},
    "답상자": {"모양": "사각형", "색": "연보라", "알파": 0.5, "굵기": 5.2},
    "문항": {"쪽마다": True, "번호자리": "왼쪽위 동그라미"},
    "쪽넘김": "문항",
    "표시색": {"조건": "분홍", "핵심": "연초록", "작은값": "연보라"},
    "표시글자색": {"조건": "분홍", "핵심": "초록", "작은값": "보라", "답": "보라", "갈래": "진파랑"},
    "갈래나란히": True,
    "옆칸비": 0.4,
    "짝색": ["초록", "주황", "파랑"],
}
기본표시색 = dict(기본노트["표시색"])
기본표시글자색 = dict(기본노트["표시글자색"])
글자뜻들 = ("답", "갈래")              # 글자 색에만 있는 뜻(형광 모양 색 `표시색` 에는 없음)
표시뜻들 = tuple(기본표시색)          # `조판.표시뜻들` 과 같은 차례

옛이름: dict[str, str] = {}


def 새이름(이름: str | None) -> str | None:
    return 옛이름.get(이름, 이름)


class 양식오류(ValueError):
    pass


def 색값(c) -> tuple:
    """색 이름 또는 [r, g, b(, a)] → (r, g, b, a)"""
    if isinstance(c, str):
        if c not in 팔레트:
            raise 양식오류(f"모르는 색 이름: {c} (팔레트: {', '.join(팔레트)})")
        return 팔레트[c]
    if isinstance(c, (list, tuple)) and len(c) in (3, 4) and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in c):
        return tuple(float(v) for v in c) + ((1.0,) if len(c) == 3 else ())
    raise 양식오류(f"색 꼴이 아님: {c!r}")


def 원본색값(y, 이름):
    """판독 펜 색 이름 → (r, g, b, a). 양식 `원본색.쓰기` 가 꺼졌거나 모르는 이름이면 None(역할 색을 쓴다)"""
    표 = y.get("원본색") or {}
    if 이름 == "회색" and 표.get("쓰기"):          # 그대로 옮기기만 적는 옅은 글(판독 `색들` 에는 없음)
        return 팔레트["회색"]
    if not 표.get("쓰기") or 이름 not in 색들:
        return None
    v = 표.get(이름) or ("본문" if 이름 == "검정" else 이름)
    return 색값(y["색"].get("본문", "검정") if v == "본문" else v)


def _합치기(기본, 새):
    out = copy.deepcopy(기본)
    for k, v in (새 or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _합치기(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _양수(v, 칸):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        raise 양식오류(f"{칸}: 0 보다 큰 수가 아님 ({v!r})")


def 검사(y):
    if y.get("종류") != "노트":
        raise 양식오류("종류가 「노트」 가 아님")
    쪽 = y["쪽"]
    if not (isinstance(쪽.get("크기"), (list, tuple)) and len(쪽["크기"]) == 2):
        raise 양식오류("쪽.크기 가 [너비, 높이] 가 아님")
    for v in 쪽["크기"]:
        _양수(v, "쪽.크기")
    _양수(쪽.get("칸"), "쪽.칸")
    if 쪽.get("바탕") not in 바탕들:
        raise 양식오류(f"쪽.바탕 이 {바탕들} 가 아님")
    if 쪽["바탕"] == "PDF" and not (쪽.get("바탕pdf") and os.path.isfile(쪽["바탕pdf"])):
        raise 양식오류("쪽.바탕pdf 파일이 없음")
    for k in ("왼쪽", "위", "오른쪽", "아래"):
        v = y["여백"].get(k, 0)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise 양식오류(f"여백.{k}: 0 이상의 수가 아님")
    if y["여백"]["왼쪽"] + y["여백"]["오른쪽"] >= 쪽["크기"][0] - 40:
        raise 양식오류("여백이 쪽 너비보다 넓음")
    _양수(y["글자"].get("높이"), "글자.높이")
    for k in ("줄", "분수줄"):
        if not isinstance(y["글자"].get(k), int) or y["글자"][k] < 1:
            raise 양식오류(f"글자.{k}: 1 이상의 정수가 아님")
    v = y.get("들여쓰기칸")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
        raise 양식오류("들여쓰기칸: 0 이상의 수가 아님")
    for r in 역할들:
        색값(y["색"].get(r, "검정"))
    원본 = y.get("원본색")
    if not isinstance(원본, dict) or not isinstance(원본.get("쓰기"), bool):
        raise 양식오류("원본색.쓰기 가 true·false 가 아님")
    for 이름 in 색들:
        if 원본.get(이름) != "본문":
            색값(원본.get(이름, 이름))
    _양수(y["펜"].get("굵기"), "펜.굵기")
    상자 = y.get("답상자")
    if 상자:
        if 상자.get("모양") not in ("사각형", "동그라미"):
            raise 양식오류("답상자.모양 이 사각형·동그라미 가 아님")
        색값(상자.get("색"))
        _양수(상자.get("알파"), "답상자.알파")
        _양수(상자.get("굵기"), "답상자.굵기")
    if y.get("쪽넘김") not in ("문항", "가득"):
        raise 양식오류("쪽넘김 이 문항·가득 이 아님")
    표시색 = y.get("표시색")
    if not isinstance(표시색, dict):
        raise 양식오류("표시색 이 {뜻: 색} 꼴이 아님")
    for 뜻, c in 표시색.items():
        if 뜻 not in 표시뜻들:
            raise 양식오류(f"표시색: 모르는 뜻 {뜻} ({', '.join(표시뜻들)})")
        색값(c)
    글자색 = y.get("표시글자색")
    if not isinstance(글자색, dict):
        raise 양식오류("표시글자색 이 {뜻: 색} 꼴이 아님")
    for 뜻, c in 글자색.items():
        if 뜻 not in 표시뜻들 + 글자뜻들:
            raise 양식오류(f"표시글자색: 모르는 뜻 {뜻} ({', '.join(표시뜻들 + 글자뜻들)})")
        색값(c)
    if not isinstance(y.get("갈래나란히"), bool):
        raise 양식오류("갈래나란히 가 true·false 가 아님")
    v = y.get("옆칸비")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.2 <= v <= 0.6:
        raise 양식오류("옆칸비: 0.2 ~ 0.6 의 수가 아님")
    짝 = y.get("짝색")
    if not isinstance(짝, (list, tuple)) or not 짝:
        raise 양식오류("짝색 이 색 목록이 아님")
    for c in 짝:
        색값(c)


def 읽기(양식=None) -> dict:
    """양식 dict 또는 JSON 파일 경로 → 기본값을 채운 dict. 꼴이 어긋나면 양식오류."""
    if 양식 is None:
        양식 = 기본노트
    elif isinstance(양식, (str, os.PathLike)):
        with open(양식, encoding="utf-8") as f:
            양식 = json.load(f)
    y = _합치기(기본노트, 양식)
    if 양식.get("답상자", 1) is None:
        y["답상자"] = None
    y["여백"].setdefault("아래", y["여백"]["위"])
    y.setdefault("그림칸", 4)
    검사(y)
    return y
