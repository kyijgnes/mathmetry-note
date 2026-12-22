# -*- coding: utf-8 -*-
"""한글 프로그램으로 수식을 넣는 자리. 이 묶음에는 한글이 없어 부르면 멈춘다."""


def insert_equation(*_a, **_k):
    raise RuntimeError("한글 프로그램이 없는 묶음")
