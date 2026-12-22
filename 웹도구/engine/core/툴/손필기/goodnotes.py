# -*- coding: utf-8 -*-
r"""굿노트(.goodnotes, zip) 읽기와 획 그리기. 원본은 읽기만 하고 고치지 않는다."""
import io
import math
import struct
import zipfile
from collections import defaultdict

from PIL import Image, ImageDraw

기본크기 = (834.24, 1078.83)


# ── protobuf / lz4 / tpl 밑바닥 ───────────────────────────────
def _varint(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, i


def _칸(b):
    """한 단계만 펼쳐 {번호: [값…]}."""
    out = defaultdict(list)
    i = 0
    while i < len(b):
        k, i = _varint(b, i)
        f, t = k >> 3, k & 7
        if t == 0:
            v, i = _varint(b, i)
        elif t == 1:
            v = b[i:i + 8]
            i += 8
        elif t == 5:
            v = b[i:i + 4]
            i += 4
        elif t == 2:
            n, i = _varint(b, i)
            v = b[i:i + n]
            i += n
        else:
            raise ValueError("wire %d" % t)
        out[f].append(v)
    return out


def _메시지들(b):
    i = 0
    while i < len(b):
        n, i = _varint(b, i)
        yield b[i:i + n]
        i += n


def _lz4_블록(src, size):
    out = bytearray()
    i = 0
    while i < len(src):
        tok = src[i]
        i += 1
        n = tok >> 4
        if n == 15:
            while True:
                x = src[i]
                i += 1
                n += x
                if x != 255:
                    break
        out += src[i:i + n]
        i += n
        if i >= len(src) or len(out) >= size:
            break
        off = src[i] | src[i + 1] << 8
        i += 2
        m = tok & 15
        if m == 15:
            while True:
                x = src[i]
                i += 1
                m += x
                if x != 255:
                    break
        for _ in range(m + 4):
            out.append(out[-off])
    return bytes(out)


def _풀기(b):
    """bv41 <원래 크기> <압축 크기> <블록> … bv4$"""
    out = bytearray()
    i = 0
    while i + 4 <= len(b):
        mg = b[i:i + 4]
        if mg == b"bv4$":
            break
        if mg != b"bv41":
            raise ValueError("bv41 아님")
        dsz, csz = struct.unpack_from("<II", b, i + 4)
        out += _lz4_블록(b[i + 12:i + 12 + csz], dsz)
        i += 12 + csz
    return bytes(out)


_크기 = {"v": 2, "u": 4, "i": 4, "j": 2, "c": 1, "f": 8, "I": 8, "U": 8}


def _틀(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c in "AS":
            깊이, j = 0, i + 1
            while True:
                if s[j] == "(":
                    깊이 += 1
                elif s[j] == ")":
                    깊이 -= 1
                    if 깊이 == 0:
                        break
                j += 1
            out.append((c, _틀(s[i + 2:j])))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return out


def _읽(b, i, it):
    if isinstance(it, tuple):
        종, 안 = it
        if 종 == "S":
            vals = []
            for x in 안:
                v, i = _읽(b, i, x)
                vals.append(v)
            return tuple(vals), i
        n = struct.unpack_from("<I", b, i)[0]
        i += 4
        vals = []
        for _ in range(n):
            v, i = _읽(b, i, 안[0]) if len(안) == 1 else _읽(b, i, ("S", 안))
            vals.append(v)
        return vals, i
    sz = _크기[it]
    return int.from_bytes(b[i:i + sz], "little"), i + sz


def _tpl(b):
    if b[:3] != b"tpl":
        return None, None
    끝 = b.index(b"\0", 8)
    틀 = b[8:끝].decode()
    i = 끝 + 1
    vals = []
    for it in _틀(틀):
        v, i = _읽(b, i, it)
        vals.append(v)
    return 틀, vals


def _f(u):
    return struct.unpack("<f", struct.pack("<I", u))[0]


def _fb(b):
    return struct.unpack("<f", b)[0]


def _벡(b):
    d = _칸(b)
    return (_fb(d[1][0]) if 1 in d else 0.0, _fb(d[2][0]) if 2 in d else 0.0)


def _색(b):
    d = _칸(b)
    return tuple(_fb(d[k][0]) if k in d else 0.0 for k in (1, 2, 3, 4))


def _곡선(p0, c, p1, n=6):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1])
            for t in (i / n for i in range(1, n + 1))]


# ── 획 하나 → 그릴 점들 ───────────────────────────────────────
def _tpl_조각(틀, v):
    """tpl 형식 세 가지 → [[(x, y, 굵기)]]"""
    조각 = []
    if 틀.startswith("vuA(v)A(S(uu))A(S(uuuu))"):          # 굵기 일정: [2] 마디 종류(0 = 새 경로, 1 = 곡선)
        w = _f(v[1])
        종류 = v[2] or ([0] + [1] * len(v[4]) if v[3] else [])   # 마디가 빈 옛 꼴: 첫 시작점 + 곡선 전부
        si = qi = 0
        for k in 종류:
            if k == 0 and si < len(v[3]):               # 부분 지우기로 끊긴 획은 시작이 여럿(분리 경로)
                s = v[3][si]
                si += 1
                조각.append([(_f(s[0]), _f(s[1]), w)])
            elif k != 0 and qi < len(v[4]):
                cx, cy, ex, ey = (_f(x) for x in v[4][qi])
                qi += 1
                if not 조각:
                    조각.append([(cx, cy, w)])
                p = 조각[-1]
                p += [(x, y, w) for x, y in _곡선(p[-1][:2], (cx, cy), (ex, ey))]
    elif 틀.startswith("vuA(v)A(u)A(u)"):                   # 굵기 변함(동적)
        종류 = v[2]
        A = [_f(x) for x in v[3]]
        B = [_f(x) for x in v[4]]
        ia = ib = 0
        cur = None
        hw = 1.0
        pts = []
        try:
            for k in 종류:
                if k == 2:                       # 시작(x, y, 반폭)
                    if pts:
                        조각.append(pts)
                    cur = (A[ia], A[ia + 1])
                    hw = A[ia + 2]
                    ia += 3
                    pts = [(cur[0], cur[1], 2 * hw)]
                elif k == 3:                     # 굵기 있는 곡선(조절점, 끝, 반폭 둘)
                    cx, cy, ex, ey, h1, h2 = B[ib:ib + 6]
                    ib += 6
                    q = _곡선(cur, (cx, cy), (ex, ey))
                    for j, (x, y) in enumerate(q):
                        pts.append((x, y, 2 * (hw + (h2 - hw) * (j + 1) / len(q))))
                    cur = (ex, ey)
                    hw = h2
                elif k == 0:                     # 옮겨 시작
                    if pts:
                        조각.append(pts)
                    cur = (A[ia], A[ia + 1])
                    ia += 2
                    pts = [(cur[0], cur[1], 2 * hw)]
                elif k == 1:                     # 굵기 그대로 곡선
                    cx, cy, ex, ey = B[ib:ib + 4]
                    ib += 4
                    q = _곡선(cur, (cx, cy), (ex, ey))
                    pts += [(x, y, 2 * hw) for x, y in q]
                    cur = (ex, ey)
        except (IndexError, ValueError, TypeError):
            pass
        if pts:
            조각.append(pts)
    elif 틀.startswith("vuA(v)A(S(uuuuu))A(S(uuuuuuuuuuu))"):  # 연필: 시작 (x, y, 방위, 고도, 힘), 구간 (난수, 조절 5, 끝 5)
        w = _f(v[1])
        si = qi = 0
        for k in v[2]:
            if k == 0 and si < len(v[3]):
                s = v[3][si]
                si += 1
                cur = (_f(s[0]), _f(s[1]))
                조각.append([(cur[0], cur[1], w)])
            elif qi < len(v[4]):
                q = [_f(x) for x in v[4][qi]]
                qi += 1
                if not 조각:
                    조각.append([(q[1], q[2], w)])
                p = 조각[-1]
                p += [(x, y, w) for x, y in _곡선(p[-1][:2], (q[1], q[2]), (q[6], q[7]))]
    elif 틀.startswith("vA(v)A(u)A(u)"):                    # 굵기 점마다(웹판·손가락 펜)
        종류 = v[1]
        A = [_f(x) for x in v[2]]
        B = [_f(x) for x in v[3]]
        n0 = sum(1 for k in 종류 if k == 0)
        # [1] 마디 종류: 0 = [2] 에서 (x, y, 반폭) 새 경로, 1 = [3] 에서 (조절 x, y, 반폭, 끝 x, y, 반폭).
        # 칸 수가 마디와 맞을 때만 마디대로 나누고, 아니면 예전처럼 첫 시작점에서 곡선을 모두 잇는다.
        if 종류 and 종류[0] == 0 and set(종류) <= {0, 1} and n0 * 3 == len(A) and (len(종류) - n0) * 6 == len(B):
            ia = ib = 0
            for k in 종류:
                if k == 0:
                    조각.append([(A[ia], A[ia + 1], 2 * A[ia + 2])])
                    ia += 3
                else:
                    cx, cy, _, ex, ey, h = B[ib:ib + 6]
                    ib += 6
                    p = 조각[-1]
                    p += [(x, y, 2 * h) for x, y in _곡선(p[-1][:2], (cx, cy), (ex, ey))]
        elif len(A) >= 3:
            cur = (A[0], A[1])
            pts = [(A[0], A[1], 2 * A[2])]
            for i in range(0, len(B) - 5, 6):
                cx, cy, _, ex, ey, h = B[i:i + 6]
                pts += [(x, y, 2 * h) for x, y in _곡선(cur, (cx, cy), (ex, ey))]
                cur = (ex, ey)
            조각.append(pts)
    return 조각


def _순서(body, 칸=7):
    """겹침 차례 {1: 순번, 2: 난수, 3: 덧번호}. 획 7.7, 채움 9.3."""
    if 칸 in body and body[칸][0]:
        z = _칸(_칸(body[칸][0])[1][0])
        return tuple(z.get(k, [0])[0] for k in (1, 2, 3))
    return (0, 0, 0)


def _모양(shp):
    """도형 모양(획 7.9·채움 9.4): 1 꺾은선, 2 2차 곡선, 3 네모 {가운데, 크기}, 4 타원 → [(x, y)]"""
    if 4 in shp:
        d = _칸(shp[4][0])
        c, r = _벡(d[1][0]), _벡(d[2][0])
        rot = _fb(d[3][0]) if 3 in d else 0.0
        pts = []
        for i in range(41):
            t = 2 * math.pi * i / 40
            ex, ey = r[0] * math.cos(t), r[1] * math.sin(t)
            pts.append((c[0] + ex * math.cos(rot) - ey * math.sin(rot),
                        c[1] + ex * math.sin(rot) + ey * math.cos(rot)))
        return pts
    if 3 in shp:
        d = _칸(shp[3][0])
        c, s = _벡(d[1][0]), _벡(d[2][0])
        x0, y0, x1, y1 = c[0] - s[0] / 2, c[1] - s[1] / 2, c[0] + s[0] / 2, c[1] + s[1] / 2
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    if 2 in shp:
        d = _칸(shp[2][0])
        a, c, b = _벡(d[1][0]), _벡(d[2][0]), _벡(d[3][0])
        return [a] + _곡선(a, c, b, 12)
    if 1 in shp:
        return [_벡(p) for p in _칸(shp[1][0])[1]]
    return []


def _펜획(body):
    col = _색(body[4][0]) if 4 in body else (0, 0, 0, 1)
    if col == (0, 0, 0, 0):
        col = (0, 0, 0, 1)
    형광 = body.get(5, [0])[0] == 1
    dx, dy = _벡(body[6][0]) if 6 in body and body[6][0] else (0.0, 0.0)
    조각 = []
    진하기 = None
    shp = _칸(body[9][0]) if 9 in body and body[9][0] else None
    if shp:                                     # 도형 펜(직선·곡선·네모·타원)
        w = _fb(shp[15][0]) if 15 in shp else 2.0
        pts = _모양(shp)
        if pts:
            조각.append([(x, y, w) for x, y in pts])
    elif 2 in body:
        raw = _풀기(body[2][0])
        틀, v = _tpl(raw)
        if 틀:
            조각 = _tpl_조각(틀, v)
            if 틀.startswith("vuA(v)A(S(uuuuu))"):     # 연필: 힘이 셀수록 진하게
                힘 = [_f(s[4]) for s in v[3]] + [_f(q[10]) for q in v[4]]
                if 힘:
                    진하기 = min(0.9, max(0.08, 0.06 + 0.42 * sum(힘) / len(힘)))
    조각 = [[(x + dx, y + dy, w) for x, y, w in p] for p in 조각]
    return dict(색=col, 형광=형광, 조각=조각, 순서=_순서(body), 진하기=진하기)


def _선(body):
    """항목 22: 화살표·연결선. 지나는 점을 부드럽게 잇는다."""
    pts = []
    if 20 in body:
        h = _칸(body[20][0])
        if 1 in h:
            pts.append(_벡(_칸(h[1][0])[1][0]))
        for m in h.get(2, []):
            pts.append(_벡(m))
        if 3 in h:
            pts.append(_벡(_칸(h[3][0])[1][0]))
    w, col = 1.5, (0, 0, 0, 1)
    if 32 in body:
        s = _칸(body[32][0])
        if 1 in s:
            w = _fb(s[1][0])
        if 3 in s:
            col = _색(_칸(s[3][0])[1][0])
    sm = []
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        for j in range(8):
            t = j / 8
            sm.append(tuple(0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t
                                   + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t
                                   + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t ** 3) for k in (0, 1)))
    if pts:
        sm.append(pts[-1])
    return dict(색=col, 형광=False, 조각=[[(x, y, w) for x, y in sm]], 순서=_순서(body))


def _채움(body):
    """항목 9: 도형 획 안 채움. 4=모양들(이동 값 안 더함), 6=이동 값, 7=색."""
    dx, dy = _벡(body[6][0]) if 6 in body and body[6][0] else (0.0, 0.0)
    면 = [[(x + dx, y + dy) for x, y in _모양(_칸(s))] for s in body.get(4, []) if s]
    return dict(색=_색(body[7][0]) if 7 in body else (0, 0, 0, 0.1), 면=[p for p in 면 if len(p) >= 3],
                순서=_순서(body, 3))


# ── 파일 열기 ─────────────────────────────────────────────────
def _lww(b):
    """쪽 칸 LWW 값 {1: 값, 2: {1: counter, 2: 난수}} → (값 사전, counter, 난수). 메시지가 아니면 None."""
    if not isinstance(b, bytes):
        return None
    d = _칸(b)
    v = _칸(d[2][0]) if 2 in d and isinstance(d[2][0], bytes) else {}
    return d, v.get(1, [0])[0], v.get(2, [0])[0]


def _묶음후보(pid):
    """쪽 필기 파일 아이디 = 쪽 아이디 + 1."""
    if len(pid) != 36:
        return [pid]
    끝만 = pid[:34] + "%02X" % ((int(pid[34:], 16) + 1) & 0xFF)
    h = "%032X" % ((int(pid.replace("-", ""), 16) + 1) % (1 << 128))
    전체 = f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"
    return [끝만] if 끝만 == 전체 else [끝만, 전체]


def 열기(경로):
    """돌려줌: (zip, [쪽 사전…]) 쪽은 화면 순서대로, 지운 쪽 뺌.

    쪽 상태(차례·바탕·지움·회전)는 칸마다 LWW: counter 가 크면 이기고, 같으면 난수, 그것도 같으면 파일에서 나중 것.
    """
    z = zipfile.ZipFile(경로)
    이름들 = set(z.namelist())
    쪽들, 틀들 = {}, {}
    칸번호 = {55: "위치", 3: "틀", 56: "지움", 59: "지움", 63: "회전"}

    def 놓기(상태, 칸, b):
        new = _lww(b)
        if new is None:
            return
        cur = 상태["칸"].get(칸)
        if cur is None or (new[1], new[2]) >= (cur[1], cur[2]):
            상태["칸"][칸] = new

    for m in _메시지들(z.read("index.events.pb")):
        f = _칸(m)
        종류 = next((k for k in f if k != 1), 0)
        if 종류 == 2:
            d = _칸(f[2][0])
            if 2 in d:
                틀들[d[2][0].decode()] = dict(
                    배경=d[4][0].decode() if 4 in d else None, 번호=d.get(5, [1])[0],
                    크기=_벡(d[8][0]) if 8 in d else 기본크기)
            continue
        if 종류 != 54 and 종류 not in 칸번호:
            continue
        d = _칸(f[종류][0]) if isinstance(f[종류][0], bytes) else {}
        if 2 not in d:
            continue
        pid = d[2][0].decode()
        상태 = 쪽들.setdefault(pid, dict(만듦=False, 칸={}))
        if 종류 == 54:
            상태["만듦"] = True
            놓기(상태, "틀", d.get(3, [None])[0])
            놓기(상태, "위치", d.get(4, [None])[0])
        elif 종류 == 59 and 3 in d and not isinstance(d[3][0], bytes):
            cur = 상태["칸"].get("지움")             # LWW 꼴이 아닌 되살리기는 파일 차례로 이긴다
            상태["칸"]["지움"] = ({}, cur[1] if cur else 0, cur[2] if cur else 0)
        else:
            놓기(상태, 칸번호[종류], d.get(3, [None])[0])

    def 값(상태, 칸, 문자=False):
        c = 상태["칸"].get(칸)
        if not c or 1 not in c[0]:
            return "" if 문자 else 0
        v = c[0][1][0]
        return v.decode() if 문자 else v

    순서 = []
    for pid, s in 쪽들.items():
        if not s["만듦"] or 값(s, "지움"):
            continue
        순서.append(dict(id=pid, 틀=값(s, "틀", True) or None, 위치=값(s, "위치", True), 회전=값(s, "회전") & 3))
    순서.sort(key=lambda p: (p["위치"], p["id"]))
    for p in 순서:
        후보 = _묶음후보(p["id"])
        p["묶음"] = next((h for h in 후보 if "notes/" + h in 이름들), 후보[0])
        p["틀정보"] = 틀들.get(p["틀"])
    return z, 순서


def _짝들(b):
    """필기 파일 → [(descriptor 칸, 항목 메시지)]. 같은 아이디는 버전(descriptor 2)이 큰 것 하나만, 처음 나온 자리에."""
    ms = list(_메시지들(b))
    if len(ms) % 2:
        return [(None, m) for m in ms]              # 짝이 안 맞는 옛 꼴: 항목만 있다고 본다
    자리, 짝 = {}, []
    for i in range(0, len(ms), 2):
        d = _칸(ms[i])
        아이디 = d[1][0] if 1 in d else None
        v = _칸(d[2][0]) if 2 in d and isinstance(d[2][0], bytes) else {}
        버전 = (v.get(1, [0])[0], v.get(2, [0])[0])
        if 아이디 is not None and 아이디 in 자리:
            j = 자리[아이디]
            if 버전 >= 짝[j][2]:
                짝[j] = (d, ms[i + 1], 버전)
            continue
        if 아이디 is not None:
            자리[아이디] = len(짝)
        짝.append((d, ms[i + 1], 버전))
    return [(d, m) for d, m, _ in 짝]


def _아이디(d):
    """descriptor → 항목 id 글(없으면 None)."""
    v = d.get(1, [None])[0] if d is not None else None
    if isinstance(v, bytes):
        try:
            return v.decode()
        except UnicodeDecodeError:
            return v.hex()
    return None if v is None else str(v)


def _항목(z, 쪽, 채움들=None):
    """쪽 하나의 (획, 그림). [채움들] 목록을 주면 채움(항목 9)을 거기 담는다.
    획·채움마다 `id`(항목 id, descriptor 1) 가 붙는다.

    가림 테이프(7.20 이 찬 획)는 그리지 않는다: 판독용이라 아래 글씨를 가리면 안 된다.
    """
    획, 그림 = [], []
    이름 = "notes/" + 쪽["묶음"]
    if 이름 not in z.namelist():
        return 획, 그림
    for d, m in _짝들(z.read(이름)):
        if d is not None and d.get(3, [0])[0] == 1:
            continue
        f = _칸(m)
        if len(f) != 1:
            continue
        k = list(f)[0]
        body = _칸(f[k][0])
        아이디 = _아이디(d)
        if k == 7:
            if body.get(14) or (20 in body and body[20][0]):
                continue
            try:
                획.append(dict(_펜획(body), id=아이디))
            except Exception:
                pass
        elif k == 9:
            if body.get(14) or 채움들 is None:
                continue
            try:
                채움들.append(dict(_채움(body), id=아이디))
            except Exception:
                pass
        elif k == 22:
            if body.get(4):
                continue
            try:
                획.append(dict(_선(body), id=아이디))
            except Exception:
                pass
        elif k == 1:
            if body.get(14):
                continue
            r = _칸(body[2][0])
            그림.append(dict(첨부=body[4][0].decode() if 4 in body else None,
                             원점=_벡(r[1][0]), 크기=_벡(r[2][0]), id=아이디))
    획.sort(key=lambda s: s["순서"])
    return 획, 그림


def 항목들(z, 쪽) -> list[dict]:
    """쪽 하나의 획 항목(펜 획·선) 목록. 항목마다 {id, 색, 형광, 조각, 상자: (x0, y0, x1, y1)} (쪽 pt).
    풀이줄의 원본자리(획 id)를 정하고, 그림 줄에 원본 획을 옮겨 넣을 때 쓴다."""
    획, _ = _항목(z, 쪽)
    out = []
    for s in 획:
        xs = [x for p in s["조각"] for x, _, _ in p]
        ys = [y for p in s["조각"] for _, y, _ in p]
        if s.get("id") and xs:
            out.append(dict(s, 상자=(min(xs), min(ys), max(xs), max(ys))))
    return out


def 그리기(z, 쪽, 배율=2.0):
    """쪽 하나를 RGB 그림으로. 배경 pdf 가 있으면 깔고 그 위에 채움, 획. 돌린 쪽은 돌린 채로."""
    import pymupdf as fitz
    정보 = 쪽["틀정보"]
    크기 = 정보["크기"] if 정보 else 기본크기
    W, H = int(크기[0] * 배율), int(크기[1] * 배율)
    img = Image.new("RGB", (W, H), "white")
    if 정보 and 정보["배경"] and ("attachments/" + 정보["배경"]) in z.namelist():
        try:
            doc = fitz.open(stream=z.read("attachments/" + 정보["배경"]), filetype="pdf")
            pg = doc[정보["번호"] - 1]
            pix = pg.get_pixmap(matrix=fitz.Matrix(W / pg.rect.width, H / pg.rect.height))
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).resize((W, H))
        except Exception:
            pass
    채움들 = []
    획, 그림 = _항목(z, 쪽, 채움들)
    for g in 그림:
        try:
            pic = Image.open(io.BytesIO(z.read("attachments/" + g["첨부"]))).convert("RGBA")   # 투명 PNG 는 바탕이 비쳐 보이게
            sw, sh = g["크기"]
            pic = pic.resize((max(1, int(sw * 배율)), max(1, int(sh * 배율))))
            img.paste(pic, (int(g["원점"][0] * 배율), int(g["원점"][1] * 배율)), pic)
        except Exception:
            pass
    for c in sorted(채움들, key=lambda c: c["순서"]):
        층 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        rgba = tuple(int(255 * max(0, min(1, x))) for x in c["색"])
        for p in c["면"]:
            ImageDraw.Draw(층).polygon([(x * 배율, y * 배율) for x, y in p], fill=rgba)
        img = Image.alpha_composite(img.convert("RGBA"), 층)
    from .노트조판.획그림 import 칠하기       # 앤티앨리어싱·굵기와 같은 지름의 이음 원
    위 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    형광 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    연필 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    층별 = {id(위): [], id(형광): [], id(연필): []}
    for s in 획:
        진하기 = s.get("진하기")
        rgba = tuple(int(255 * max(0, min(1, x))) for x in s["색"][:3]) + (
            255 if 진하기 is None else int(255 * 진하기 * max(0, min(1, s["색"][3]))),)
        층 = 연필 if 진하기 is not None else 형광 if s["형광"] else 위
        층별[id(층)].append((rgba, [p for p in s["조각"] if p]))
    for 층 in (위, 형광, 연필):
        칠하기(층, 층별[id(층)], 배율)
    if 형광.getbbox():
        형광.putalpha(형광.split()[3].point(lambda v: v // 2))
        img = Image.alpha_composite(img.convert("RGBA"), 형광)
    if 연필.getbbox():
        img = Image.alpha_composite(img.convert("RGBA"), 연필)
    img = Image.alpha_composite(img.convert("RGBA"), 위).convert("RGB")
    if 쪽.get("회전"):
        img = img.rotate(-90 * 쪽["회전"], expand=True)
    return img
