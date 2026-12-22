# -*- coding: utf-8 -*-
r"""자리 한 곳: 엔진 폴더와 사용자 자료 폴더. `core` 아래 모듈이 이 이름들을 읽는다.

자료 뿌리 = 환경변수 `MATHMETRY_MCP_ROOT`, 없으면 `내 문서\Mathmetry MCP`.
"""
import os
import sys

루트 = os.path.dirname(os.path.abspath(__file__))
코어 = os.path.join(루트, "core")
_뿌리 = os.path.abspath(os.environ.get("MATHMETRY_MCP_ROOT", "").strip()
                      or os.path.join(os.path.expanduser("~"), "Documents", "Mathmetry MCP"))
사용자 = os.path.join(_뿌리, "자료", "Mathmetry")
양식 = os.path.join(코어, "양식")
내양식 = os.path.join(사용자, "양식")


def 자료(*상대):
    """엔진 폴더 기준 자료 경로."""
    return os.path.join(루트, *상대)


for _p in (코어, os.path.join(코어, "공용"), os.path.join(코어, "PDF변환")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
