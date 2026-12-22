# -*- coding: utf-8 -*-
r"""해설 ↔ 손필기 노트 부분 갱신."""
from __future__ import annotations

import json
from pathlib import Path

from 작업 import 글읽기, 바꿔쓰기


# ───────────────────────────────────────────── 배치 저장
def 배치쓰기(경로, 배치: dict, **덧) -> None:
    """노트 배치를 JSON 으로(튜플은 목록이 된다). 덧 = 글씨체·노트양식·seed 처럼 다시 조판할 때 쓸 값."""
    p = Path(경로)
    p.parent.mkdir(parents=True, exist_ok=True)
    바꿔쓰기(p, json.dumps(dict(배치, **덧), ensure_ascii=False))


def _상자(s: dict) -> tuple:
    xs = [x for pc in s["pts"] for x, _ in pc]
    ys = [y for pc in s["pts"] for _, y in pc]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 0.0, 0.0)


def 줄맵(배치: dict) -> dict:
    """배치 → {줄 id: {"쪽", "획": [항목 id…]}} (노트조판 줄맵과 같은 꼴, 여러 쪽에 걸치면 "쪽들")."""
    out: dict = {}
    for 쪽 in 배치["쪽들"]:
        for s in 쪽["획"]:
            if s.get("줄") and not s.get("사용자"):
                v = out.setdefault(s["줄"], {"쪽": 쪽["번호"], "획": [], "_쪽": set()})
                v["획"].append(s["id"])
                v["_쪽"].add(쪽["번호"])
    for 줄id, a in (배치.get("줄자리") or {}).items():
        out.setdefault(줄id, {"쪽": a["쪽"], "획": [], "_쪽": set()})
    for v in out.values():
        쪽들 = sorted(v.pop("_쪽"))
        if len(쪽들) > 1:
            v["쪽들"] = 쪽들
    return out
