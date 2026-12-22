# -*- coding: utf-8 -*-
r"""판독이 짚은 문항 그림 영역을 **원본 PDF 에서** 잘라 PNG 로 만든다."""
from __future__ import annotations

import json


def _상자(v) -> list[float] | None:
    if not isinstance(v, dict):
        return None
    b = v.get("box")
    if not (isinstance(b, (list, tuple)) and len(b) == 4):
        return None
    try:
        x0, y0, x1, y1 = (float(t) for t in b)
    except (TypeError, ValueError):
        return None
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)] if x1 != x0 and y1 != y0 else None
