# -*- coding: utf-8 -*-
"""글자·수식 폭 재기 **한 벌**."""
import re

# 전각(한 칸을 통째로 먹는 글자) — 한글·한자·전각기호·원숫자
_전각 = re.compile(r"[ᄀ-ᇿ⺀-鿿가-힯"
                   r"︰-﹏＀-￯　-〿"
                   r"㈀-㋿①-⓿]")


def 글자폭(ch, pt=10.5):
    """글자 하나의 폭(pt). 전각은 한 칸, 로마자·숫자는 반 칸, 빈칸은 1/4 칸."""
    if ch in " \t":
        return pt * 0.26
    if ch == "　":                       # 전각 빈칸
        return pt
    return pt if _전각.match(ch) else pt * 0.5


def 글폭(s, pt=10.5):
    return sum(글자폭(c, pt) for c in s)
