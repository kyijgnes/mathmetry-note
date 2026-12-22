# -*- coding: utf-8 -*-
r"""자리 한 곳: 엔진 폴더와 작업 자료 폴더. `core` 아래 모듈이 이 이름들을 읽는다.

자료 뿌리 = 환경변수 `MATHMETRY_DATA`, 없으면 홈 폴더의 `mathmetry-data`.
"""
import os
import sys

루트 = os.path.dirname(os.path.abspath(__file__))
코어 = os.path.join(루트, "core")
앱이름 = 표시이름 = "Mathmetry"
버전 = "1.3.18"
_뿌리 = os.path.abspath(os.environ.get("MATHMETRY_DATA", "").strip() or os.path.join(os.path.expanduser("~"), "mathmetry-data"))
사용자 = os.path.join(_뿌리, 앱이름)
지침 = os.path.join(코어, "지침")
양식 = os.path.join(코어, "양식")
내양식 = os.path.join(사용자, "양식")
작업 = PDF데이터 = os.path.join(사용자, "작업")
설정 = os.path.join(사용자, "설정.json")
사용량 = os.path.join(사용자, "사용량.jsonl")
로그폴더 = os.path.join(사용자, "로그")
키파일 = os.path.join(사용자, "열쇠.bin")          # 이 묶음에서는 만들지 않음
토큰파일 = os.path.join(사용자, "허브.bin")
허브주소 = (os.environ.get("MATHMETRY_HUB_URL") or os.environ.get("Mathmetry_허브주소", "")).strip()


def 자료(*상대):
    """엔진 폴더 기준 자료 경로."""
    return os.path.join(루트, *상대)


for _p in (코어, *(os.path.join(코어, n) for n in ("공용", "PDF변환", "PDF읽기"))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
