# -*- coding: utf-8 -*-
"""사용자에게 돌려줄 짧은 말과 오류 남기기."""
from __future__ import annotations

import sys
import traceback

문제지형식 = "문제지는 hwpx 만 받음"
문제지문항없음 = "문제지에서 문항을 못 찾음 · 문항 번호(1. 2. …)가 있는 문제지 넣기"
문제지필요 = "문제지 필요"
못지은문항 = "대본이 없는 문항 · save_script 로 먼저 저장하기"


def 기록(오류: BaseException, 무엇: str = "") -> None:
    """까닭과 추적을 표준오류(연결한 프로그램의 로그)로 남긴다."""
    print(f"{무엇}: {오류}", file=sys.stderr)
    traceback.print_exception(type(오류), 오류, 오류.__traceback__, file=sys.stderr)
