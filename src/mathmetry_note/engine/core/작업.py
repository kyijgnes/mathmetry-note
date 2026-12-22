# -*- coding: utf-8 -*-
r"""작업 하나 = 폴더 하나."""
from __future__ import annotations
import os
import threading
import time
from pathlib import Path


def 바꿔쓰기(p, 글: str) -> None:
    """옆 임시 파일에 다 쓴 뒤 바꿔치기한다: 다른 스레드가 읽어도 빈 파일·쓰다 만 글이 안 보인다.
    윈도는 누가 읽는 중이면 바꿔치기를 거절하므로 잠깐씩 다시 한다(2초까지). 폴더는 부르는 쪽이 만든다."""
    p = Path(p)
    임시 = p.with_name(f"{p.name}.{os.getpid()}_{threading.get_ident()}.tmp")
    try:
        임시.write_text(글, "utf-8")
        다시(lambda: os.replace(임시, p))
    finally:
        임시.unlink(missing_ok=True)


def 글읽기(p) -> str:
    """`바꿔쓰기` 로 쓰는 파일 읽기: 바꿔치는 순간에는 열기가 거절되므로 잠깐씩 다시 한다."""
    return 다시(lambda: Path(p).read_text("utf-8"))


def 다시(일, 시한: float = 2.0):
    """파일이 잠깐 잡혀 있어(PermissionError) 안 되면 시한까지 다시 해 본다."""
    끝 = time.monotonic() + 시한
    while True:
        try:
            return 일()
        except PermissionError:
            if time.monotonic() >= 끝:
                raise
            time.sleep(0.005)
