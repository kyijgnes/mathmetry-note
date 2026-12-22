# -*- coding: utf-8 -*-
r"""자정마다 새 파일(앱.log.YYYY-MM-DD)로 돌고 14일 지난 것은 지운다."""
from __future__ import annotations

import glob
import logging
import logging.handlers


def api호출(모델: str, 입력: int, 출력: int, 원: int, 초: float, 용도: str = "", 작업: str = "",
           가짜: bool = False, 반값: bool = False) -> None:
    """내용·키는 받지 않는다."""
    logging.getLogger("API호출").info("모델=%s 입력=%d 출력=%d 원=%d 소요=%.1f초 용도=%s 작업=%s%s%s",
                                    모델, 입력, 출력, 원, 초, 용도 or "-", 작업 or "-",
                                    " 가짜" if 가짜 else "", " 묶음" if 반값 else "")
