# -*- coding: utf-8 -*-
r"""노트 양식 프로필: 목록 · 읽기 · 쓰기 · 견본."""
from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path

import 경로
from 툴.손필기.노트조판 import 양식꼴

종류 = "노트"
기본이름 = 양식꼴.기본노트["이름"]
양식오류 = 양식꼴.양식오류


def 노트인가(p) -> bool:
    return isinstance(p, dict) and p.get("종류") == 종류


def _파일이름(이름: str) -> str:
    return "".join(c for c in 이름 if c not in '\\/:*?"<>|').strip() or "노트 양식"


def _읽은것(f: Path) -> dict | None:
    try:
        p = json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return p if 노트인가(p) else None


def _파일들(폴더: str):
    if os.path.isdir(폴더):
        for f in sorted(Path(폴더).glob("*.json")):
            p = _읽은것(f)
            if p is not None:
                p.setdefault("이름", f.stem)
                yield f, p


def 목록() -> list[dict]:
    """앱에 든 노트 양식 먼저, 그다음 사용자 것. 꼴이 어긋난 파일은 뺀다. 이름이 겹치면 앞의 것."""
    out, 이름들 = [], set()
    for 폴더, 내것 in ((경로.양식, False), (경로.내양식, True)):
        for f, p in _파일들(폴더):
            try:
                y = 양식꼴.읽기(p)
            except (양식오류, KeyError, TypeError):
                continue
            if y["이름"] in 이름들:
                continue
            이름들.add(y["이름"])
            y["내것"] = 내것
            out.append(y)
    return out


def 이름들() -> list[str]:
    return [p["이름"] for p in 목록()]


def 양식(이름: str | None = None) -> dict:
    """이름의 노트 양식(기본값 채움). 없으면 기본."""
    L = 목록()
    for p in L:
        if p["이름"] == 이름:
            return p
    for p in L:
        if p["이름"] == 기본이름:
            return p
    return dict(양식꼴.읽기(None), 내것=False)


def _내파일(이름: str) -> Path | None:
    return next((f for f, p in _파일들(경로.내양식) if p["이름"] == 이름), None)


def _hwpx이름들() -> set:
    return set()


def _저장본(p: dict) -> dict:
    """파일에 쓸 꼴: 화면용 칸(`내것`)을 빼고, 문항.쪽마다 를 쪽넘김과 맞춘다."""
    out = {k: copy.deepcopy(v) for k, v in p.items() if k != "내것"}
    out["종류"] = 종류
    out.setdefault("문항", {})
    out["문항"]["쪽마다"] = out.get("쪽넘김") == "문항"
    return out


def 저장(p: dict, 옛이름: str | None = None) -> dict:
    """사용자 노트 양식을 쓴다(검사 먼저). 옛이름이 다르면 이름 바꾸기. 앱에 든 이름·hwpx 양식 이름과 겹치면 양식오류."""
    y = 양식꼴.읽기(_저장본(p))
    이름 = (y.get("이름") or "").strip()
    if not 이름:
        raise 양식오류("이름이 비었음")
    y["이름"] = 이름
    기본들 = {q["이름"] for _, q in _파일들(경로.양식)}
    if 이름 in 기본들:
        raise 양식오류(f"앱에 든 양식과 이름이 같음: {이름}")
    if 이름 != 옛이름 and (_내파일(이름) is not None or 이름 in _hwpx이름들()):
        raise 양식오류(f"이미 있는 양식 이름: {이름}")
    if y["쪽"]["바탕"] == "PDF":
        y["쪽"]["바탕pdf"] = _바탕사본(y["쪽"]["바탕pdf"], 이름)
    os.makedirs(경로.내양식, exist_ok=True)
    옛 = _내파일(옛이름) if 옛이름 else None
    f = _내파일(이름) or Path(경로.내양식, _파일이름(이름) + ".json")
    if 옛 is not None and 옛 != f and f.exists():
        raise 양식오류(f"같은 파일 이름이 이미 있음: {f.name}")
    임시 = str(f) + ".tmp"
    Path(임시).write_text(json.dumps(_저장본(y), ensure_ascii=False, indent=1), "utf-8")
    os.replace(임시, f)
    if 옛 is not None and 옛 != f:
        옛.unlink(missing_ok=True)
    return dict(y, 내것=True)


def _바탕사본(pdf: str, 이름: str) -> str:
    """사용자 바탕 PDF 를 내양식\\노트바탕\\ 에 복사해 둔다(원본을 옮기거나 지워도 양식이 살게)."""
    폴더 = os.path.join(경로.내양식, "노트바탕")
    if os.path.abspath(os.path.dirname(pdf)) == os.path.abspath(폴더):
        return pdf
    os.makedirs(폴더, exist_ok=True)
    끝 = os.path.join(폴더, _파일이름(이름) + ".pdf")
    shutil.copyfile(pdf, 끝)
    return 끝
