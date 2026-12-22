# -*- coding: utf-8 -*-
r"""조판 배치 → .goodnotes(zip)."""
from __future__ import annotations

import io
import math
import random
import struct
import time
import uuid
import zipfile

from . import 바탕 as 바탕모듈


# ── protobuf 쓰기 ─────────────────────────────────────────────
def vint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def key(f, t): return vint(f << 3 | t)
def V(f, n): return key(f, 0) + vint(n)


def B(f, b):
    if isinstance(b, str):
        b = b.encode()
    return key(f, 2) + vint(len(b)) + b


def F32(f, x): return key(f, 5) + struct.pack("<f", x)
def F64(f, x): return key(f, 1) + struct.pack("<d", x)
def M(f, *parts): return B(f, b"".join(parts))
def delim(msgs): return b"".join(vint(len(m)) + m for m in msgs)


# ── tpl·LZ4 ───────────────────────────────────────────────────
def u32f(x): return struct.pack("<f", x)


def tpl(fmt, body):
    head = b"tpl\0" + b"\0\0\0\0" + fmt.encode() + b"\0"
    raw = head + body
    return raw[:4] + struct.pack("<I", len(raw)) + raw[8:]


def arr(items): return struct.pack("<I", len(items)) + b"".join(items)


def constant_stroke(pts, width):
    """PConstantWidthStroke: vuA(v)A(S(uu))A(S(uuuu))vA(f). 구간마다 조절점 = 두 점 가운데(곧은 선)."""
    kinds = [0] + [1] * (len(pts) - 1)
    segs = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        segs.append(u32f((x0 + x1) / 2) + u32f((y0 + y1) / 2) + u32f(x1) + u32f(y1))
    body = (struct.pack("<H", 2) + u32f(width) + arr([struct.pack("<H", k) for k in kinds])
            + arr([u32f(pts[0][0]) + u32f(pts[0][1])]) + arr(segs) + struct.pack("<H", 1) + arr([]))
    return tpl("vuA(v)A(S(uu))A(S(uuuu))vA(f)", body)


def lz4_literals(raw):
    """LZ4 블록을 일치 없이 글자만으로(마지막 시퀀스) 만든다."""
    n = len(raw)
    out = bytearray()
    if n >= 15:
        out.append(0xF0)
        m = n - 15
        while m >= 255:
            out.append(255)
            m -= 255
        out.append(m)
    else:
        out.append(n << 4)
    return bytes(out) + raw


def apple(raw):
    blk = lz4_literals(raw)
    return b"bv41" + struct.pack("<II", len(raw), len(blk)) + blk + b"bv4$"


def empty_body(width):
    body = struct.pack("<H", 2) + u32f(width) + arr([]) + arr([]) + arr([]) + struct.pack("<H", 1) + arr([])
    return apple(tpl("vuA(v)A(S(uu))A(S(uuuu))vA(f)", body))


# ── 쪽 차례 열쇠 ─────────────────────
_자릿수 = "-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"


def 차례열쇠(lo=None, hi=None):
    if lo is None and hi is None:
        return "a"
    a = lo or ""
    out = []
    upper = hi
    for i in range(64):
        da = _자릿수.index(a[i]) if i < len(a) else 0
        db = len(_자릿수) if upper is None else (_자릿수.index(upper[i]) if i < len(upper) else 0)
        if db - da > 1:
            out.append(_자릿수[(da + db) // 2])
            return "".join(out)
        out.append(_자릿수[da])
        if db != da:
            upper = None
    raise ValueError("차례 열쇠를 만들 수 없음")


# ── 획 → 도형 칸 ──────────────────────────────────────────────
def pt(f, x, y): return M(f, F32(1, x), F32(2, y))


def color(c):
    return M(4, *[F32(i + 1, v) for i, v in enumerate(c) if v])


def shape_of(s, 도형펜=True):
    """돌려줌: (도형 칸 바이트 또는 None, 굵기 고정 획 점 목록들)"""
    k = s["kind"]
    pcs = [pc for pc in s["pts"] if pc]
    if not pcs:
        return None, []
    p = pcs[0]
    if 도형펜 or s.get("highlighter"):
        if k == "polyline" and len(pcs) == 1 and len(p) >= 2:
            return M(1, *[pt(1, x, y) for x, y in p]), []
        if k == "quad" and len(p) == 13:
            (ax, ay), (mx, my), (bx, by) = p[0], p[6], p[-1]
            cx, cy = 2 * mx - (ax + bx) / 2, 2 * my - (ay + by) / 2
            return M(2, pt(1, ax, ay), pt(2, cx, cy), pt(3, bx, by)), []
        if k == "rect" and len(p) == 5:
            xs = [x for x, _ in p]
            ys = [y for _, y in p]
            return M(3, pt(1, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), pt(2, max(xs) - min(xs), max(ys) - min(ys))), []
        if k == "ellipse" and len(p) == 41:
            cx = sum(x for x, _ in p[:40]) / 40
            cy = sum(y for _, y in p[:40]) / 40
            rx = math.hypot(p[0][0] - cx, p[0][1] - cy)
            ry = math.hypot(p[10][0] - cx, p[10][1] - cy)
            rot = math.atan2(p[0][1] - cy, p[0][0] - cx)
            return M(4, pt(1, cx, cy), pt(2, max(rx, 0.05), max(ry, 0.05)), F32(3, rot) if abs(rot) > 1e-6 else b""), []
    return None, pcs


# ── 문서 ─────────────────────────────────────────────────────
def 쓰기(배치, 경로, 제목=None, seed=None) -> dict:
    import os
    rng = random.Random(seed)

    def U():
        return str(uuid.UUID(int=rng.getrandbits(128), version=4)).upper()

    def 쪽U():
        while True:
            u = U()
            if not u.endswith("FF"):
                return u

    def inc(u):
        return str(uuid.UUID(int=(uuid.UUID(u).int + 1) % (1 << 128))).upper()

    def ts(counter=1):
        return V(1, counter) + V(2, rng.getrandbits(32))     # LWW 시각 {counter, 난수}

    y = 배치["양식"]
    W, H = 배치["쪽크기"]
    도형펜 = bool(y["펜"].get("도형펜", True))
    제목 = 제목 or os.path.splitext(os.path.basename(경로))[0]
    replica = rng.getrandbits(63)
    clock = [int(time.time() * 1000)]

    def lt():
        clock[0] += 1
        return clock[0]

    now = time.time() * 1000

    def common(schema=True):  # 10 시각 11 이벤트ID (12 userId 비움) 13 복제본 14 논리시각 15 스키마
        out = F64(10, now) + B(11, U()) + V(13, replica) + V(14, lt())
        return out + V(15, 24) if schema else out

    D, A = U(), U()
    events = [B(1, D) + M(30, B(1, D), M(2, B(1, 제목), M(2, ts())), M(3, B(1, U()), M(2, ts())), M(6, B(1, "P"), M(2, ts())),
                          M(7, B(1, U()), M(2, ts())), B(9, "ko_KR"), common(False), B(17, b""), B(18, b""), M(19, M(2, ts())),
                          V(20, 24))]
    pdf = 바탕모듈.만들기(y)
    events.append(B(1, A) + M(6, B(1, A), B(2, A), V(5, len(pdf)), B(6, D), F64(10, now), B(11, U()),
                              B(12, b""), V(14, replica), V(15, lt()), V(16, 24)))
    files = {"schema.pb": V(1, 24), "document.info.pb": b"", "index.search.pb": b""}
    묶음들 = []
    첨부들 = [A]
    열쇠 = None
    for 쪽 in 배치["쪽들"]:
        P, T = 쪽U(), U()
        G = inc(P)
        열쇠 = 차례열쇠(열쇠, None)
        events.append(B(1, T) + M(2, B(1, D), B(2, T), B(4, A), V(5, 1), V(6, 1), F64(7, 30.0), M(8, F32(1, W), F32(2, H)),
                                  F64(10, now), B(11, U()), M(12, F64(1, 30.0), M(2, ts())), M(13, V(1, 1), M(2, ts())),
                                  V(15, replica), V(16, lt()), M(17, M(2, ts())), M(19, M(2, ts())), V(21, 24)))
        events.append(B(1, P) + M(54, B(1, D), B(2, P), M(3, B(1, T), M(2, ts())), M(4, B(1, 열쇠), M(2, ts())), common(),
                                  M(17, M(1, M(2, M(1, F32(1, .8667), F32(2, .8667), F32(3, .8667), F32(4, 1)),
                                              M(2, F32(1, 1), F32(2, 1), F32(3, 1), F32(4, 1)))), M(2, ts()))))
        events.append(B(1, G) + M(102, B(1, G), common(), B(16, D)))
        notes = []
        order = 0
        for g in 쪽.get("그림") or ():
            try:
                with open(g["파일"], "rb") as f:
                    png = f.read()
            except OSError:
                continue
            att = U()
            events.append(B(1, att) + M(6, B(1, att), B(2, att), V(5, len(png)), B(6, D), F64(10, now), B(11, U()),
                                        B(12, b""), V(14, replica), V(15, lt()), V(16, 24)))
            files["attachments/" + att] = png
            첨부들.append(att)
            order += 1
            gid, ver = g["id"], ts()
            x, yy, w, h = (float(g[n]) for n in ("x", "y", "w", "h"))
            desc = [B(1, gid), M(2, ver), B(4, att), V(8, replica), V(9, order), V(14, 5381), V(16, 24)]
            body = [B(1, gid), M(2, pt(1, x, yy), pt(2, w, h)), M(3, pt(1, x + w / 2, yy + h / 2), pt(2, w, h)), B(4, att),
                    M(5, M(1, V(1, order), V(2, rng.getrandbits(32)))), M(15, ver), V(18, 24)]
            notes += [b"".join(desc), M(1, *body)]
        for s in 쪽["획"]:
            shp, free = shape_of(s, 도형펜)
            hl = bool(s.get("highlighter"))
            col = list(s["color"])
            width = float(s["w"])
            if shp is not None:
                body, ninth = empty_body(width), M(9, shp, M(5, V(2, 1)), F32(15, width))
            else:
                pc = [p for pc in free for p in pc]        # 조판 획은 한 조각
                if len(pc) == 1:
                    pc = pc * 2
                body, ninth = apple(constant_stroke(pc, width)), B(9, b"")
            order += 1
            sid = s["id"]
            ver = ts()
            desc = [B(1, sid), M(2, ver), V(8, replica), V(9, order), V(14, 5381), V(16, 24)]
            st = [B(1, sid), B(2, body), color(col)]
            if hl:
                st.append(V(5, 1))
            st += [B(6, b""), M(7, M(1, V(1, order), V(2, rng.getrandbits(32)), V(3, 1))), ninth,
                   M(15, ver), B(20, b""), V(21, 24)]
            notes += [b"".join(desc), M(7, *st)]
        files["notes/" + G] = delim(notes)
        묶음들.append(G)
    files["index.events.pb"] = delim(events)
    files["index.notes.pb"] = delim([B(1, G) + B(2, "notes/" + G) for G in 묶음들])
    files["index.attachments.pb"] = delim([B(1, a) + B(2, "attachments/" + a) for a in 첨부들])
    files["attachments/" + A] = pdf
    files["thumbnail.jpg"] = _썸네일(배치)
    with zipfile.ZipFile(경로, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
    return 배치["줄맵"]


def _썸네일(배치):
    from .조판 import 그리기
    b = io.BytesIO()
    im = 그리기(배치, 1, 배율=0.25)
    im.save(b, "JPEG", quality=80)
    return b.getvalue()
