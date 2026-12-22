# -*- coding: utf-8 -*-
r"""손풀이 고치기 엔진."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from 툴.손필기 import 손풀이 as S
from 툴.손필기 import 안내
from 작업 import 글읽기, 바꿔쓰기

보관수 = 10

_잠금 = threading.RLock()


def _P():
    from 툴.손필기 import 파이프라인 as P
    return P


def _C():
    from 툴.손필기 import 창_손풀이 as C
    return C


# ───────────────────────────────────────────── 작업.json 칸
def 바뀐문항(w) -> list[int]:
    """다시 만들기를 기다리는 문항 차례(작업.json `바뀐문항`)."""
    return sorted({int(q) for q in w.정보.get("바뀐문항") or []})


def _바뀜(w, q: int) -> None:
    with _잠금:
        있던 = 바뀐문항(w)
        if q not in 있던:
            w.정보["바뀐문항"] = sorted(있던 + [q])
            w.저장()


def _쓰기(w, q: int, d: dict) -> None:
    p = S.대본경로(w, q)
    p.parent.mkdir(exist_ok=True)
    바꿔쓰기(p, json.dumps(d, ensure_ascii=False, indent=1))


def _열쇠(d: dict) -> str:
    """버전이 같은가 볼 열쇠: 줄(박은 id 빼고)·뺀원문."""
    return json.dumps([[{k: v for k, v in z.items() if k != "id"} for z in d.get("줄") or []],
                       sorted(d.get("뺀원문") or [])], ensure_ascii=False, sort_keys=True)


# ───────────────────────────────────────────── 풀이줄 id 박기
def _id박기(w, 풀이: dict) -> None:
    """지은 문항마다 대본줄에 지금 풀이줄 id 를 적는다(이미 같으면 안 씀)."""
    for 문항 in _C().문항목록(w, 풀이):
        if not 문항["지음"]:
            continue
        d = S.대본(w, 문항["q"])
        바뀜 = False
        for z, 줄 in zip(d["줄"], 문항["줄"]):
            if z.get("id") != 줄["id"]:
                z["id"] = 줄["id"]
                바뀜 = True
        if 바뀜:
            _쓰기(w, 문항["q"], d)


def _올리기(w) -> dict:
    풀이 = _P().풀이줄올리기(w)
    _id박기(w, 풀이)
    return 풀이


def _자리(w, 줄id: str) -> tuple[int, int, dict]:
    """줄 id → (문항 차례, 대본 안 차례, 지금 풀이줄). 풀이줄을 새로 올려 대본과 맞춘 뒤 찾는다."""
    풀이 = _올리기(w)
    for 문항 in _C().문항목록(w, 풀이):
        for j, z in enumerate(문항["줄"]):
            if z["id"] == 줄id:
                if not 문항["지음"]:
                    raise ValueError(안내.못지은문항)
                return 문항["q"], j, 풀이
    raise KeyError(f"줄 {줄id} 없음")


# ───────────────────────────────────────────── 버전
def _기록폴더(w, q: int) -> Path:
    return w.폴더 / "대본" / "기록" / f"q{q:03d}"


def _버전파일들(w, q: int) -> list[tuple[int, Path]]:
    out = []
    for p in _기록폴더(w, q).glob("v*.json"):
        try:
            out.append((int(p.stem[1:]), p))
        except ValueError:
            continue
    return sorted(out)


def _버전읽기(p: Path) -> dict | None:
    try:
        return json.loads(글읽기(p))
    except (OSError, ValueError):
        return None


def _버전파일(w, q: int, n: int) -> Path:
    return _기록폴더(w, q) / f"v{n:02d}.json"


def _보관(w, q: int, d: dict, 까닭: str, 요청: str = "", 모델: str | None = None, 달러: float = 0.0,
        때: float | None = None) -> int:
    """대본 d 를 새 버전으로 남기고 d["버전"] 을 그 번호로 적어 대본에 쓴다. 넘치면 오래된 것을 지운다."""
    with _잠금:
        있던 = _버전파일들(w, q)
        n = (있던[-1][0] if 있던 else 0) + 1
        d["버전"] = n
        기록 = {"때": round(때 if 때 is not None else time.time(), 3), "까닭": 까닭, "요청": 요청 or "",
              "모델": 모델 or d.get("모델") or "", "달러": round(float(달러 or 0), 6)}
        폴더 = _기록폴더(w, q)
        폴더.mkdir(parents=True, exist_ok=True)
        바꿔쓰기(_버전파일(w, q, n), json.dumps(dict(d, 기록=기록), ensure_ascii=False, indent=1))
        _쓰기(w, q, d)
        _줄이기(w, q, n)
        return n


def _줄이기(w, q: int, 지금: int) -> None:
    파일들 = _버전파일들(w, q)
    지울 = []
    for n, p in 파일들:
        v = _버전읽기(p) or {}
        if n != 지금 and (v.get("기록") or {}).get("까닭") != "처음":
            지울.append(p)
    넘침 = len(파일들) - 보관수
    for p in 지울[:max(0, 넘침)]:
        p.unlink(missing_ok=True)


def _지금보관(w, q: int) -> None:
    """지금 대본이 아직 버전에 없으면(처음 지은 것, 직접 고친 것) 버전으로 남긴다."""
    with _잠금:
        d = S.대본(w, q)
        if not d or not d.get("줄"):
            return
        n = d.get("버전")
        if n:
            v = _버전읽기(_버전파일(w, q, int(n)))
            if v is not None and _열쇠(v) == _열쇠(d):
                return
        if not _버전파일들(w, q):
            p = S.대본경로(w, q)
            _보관(w, q, d, "처음", d.get("요청") or "", d.get("모델"), d.get("달러") or 0.0, p.stat().st_mtime)
        else:
            _보관(w, q, d, "직접 고침")
