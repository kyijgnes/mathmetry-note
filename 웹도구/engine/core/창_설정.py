# -*- coding: utf-8 -*-
"""설정 두 가지: 글씨 흔들림과 결과를 두는 자리."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def 글씨흔들림() -> str:
    """같은 글자도 쓸 때마다 획이 조금씩 다른 정도: 반듯하게 · 보통 · 자유롭게. 환경변수 `MATHMETRY_WOBBLE` 로 바꾼다."""
    from 툴.손필기.노트조판 import 획변형
    return 획변형.흔들림(os.environ.get("MATHMETRY_WOBBLE"))


def 결과자리() -> Path:
    """결과 폴더. 서버가 작업마다 `Mathmetry_결과자리` 에 적는다."""
    return Path(os.environ["Mathmetry_결과자리"])


def 결과내보내기(작업이름: str, 파일) -> Path:
    """완성한 결과 파일 하나를 `결과자리` 아래 작업 이름 폴더에 복사하고 그 경로를 돌려준다."""
    이름 = "".join(c for c in str(작업이름) if c not in '\\/:*?"<>|').strip(" .") or "결과"
    대상 = 결과자리() / 이름 / os.path.basename(str(파일))
    대상.parent.mkdir(parents=True, exist_ok=True)
    if os.path.normcase(os.path.abspath(대상)) != os.path.normcase(os.path.abspath(파일)):
        shutil.copy2(파일, 대상)
    return 대상
