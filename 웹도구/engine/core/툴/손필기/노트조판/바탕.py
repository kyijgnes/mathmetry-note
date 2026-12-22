# -*- coding: utf-8 -*-
r"""노트 바탕 PDF 한 쪽을 앱이 직접 그린다."""
from __future__ import annotations

from . import 양식꼴

선색 = (0.80, 0.84, 0.92)
선굵기 = 0.5


def _pdf(w, h, 내용: bytes) -> bytes:
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Contents 4 0 R /Resources << >> >>" % (w, h),
            b"<< /Length %d >>\nstream\n" % len(내용) + 내용 + b"\nendstream"]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return bytes(out)


def 만들기(양식=None) -> bytes:
    y = 양식꼴.읽기(양식)
    W, H = y["쪽"]["크기"]
    G = y["쪽"]["칸"]
    바탕 = y["쪽"]["바탕"]
    if 바탕 == "PDF":
        with open(y["쪽"]["바탕pdf"], "rb") as f:
            return f.read()
    선 = []
    if 바탕 == "모눈":
        for i in range(int(W / G) + 1):
            선.append(b"%.3f 0 m %.3f %.3f l" % (i * G, i * G, H))
    if 바탕 in ("모눈", "줄"):
        for i in range(int(H / G) + 1):
            yy = H - i * G
            선.append(b"0 %.3f m %.3f %.3f l" % (yy, W, yy))
    내용 = b""
    if 선:
        내용 = b"%.3f %.3f %.3f RG %.2f w\n" % (선색 + (선굵기,)) + b"\n".join(선) + b"\nS"
    return _pdf(W, H, 내용)
