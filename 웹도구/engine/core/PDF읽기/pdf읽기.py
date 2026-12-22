# -*- coding: utf-8 -*-
"""PDF 수식·문제 데이터화 — 토큰 절약형 판독 준비·검증·합치기"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)
import 경로  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):          # cp949 콘솔에서도 ≈·⚠ 가 죽지 않게
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MAX_PIXELS = 1_150_000
MAX_EDGE = 1568             # 긴 변 한계
TOKENS_PER_PIXEL = 1 / 750


# ============================================================ 공용
def _sha1(path: Path, n: int = 4 << 20) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(n)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def parse_pages(spec: str, total: int) -> list[int]:
    """'1-3,5' → 1-based 쪽 번호 목록."""
    if not spec:
        return list(range(1, total + 1))
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return sorted(p for p in out if 1 <= p <= total)


def data_dir_for(target: str, name: str | None = None) -> Path:
    """PDF 경로나 데이터 폴더 경로 → 데이터 폴더."""
    p = Path(target)
    if p.is_dir():
        return p.resolve()                      # 에이전트에 줄 경로라 절대경로로
    if p.suffix.lower() == ".pdf":
        return (Path(경로.PDF데이터) / (name or p.stem)).resolve()
    cand = Path(경로.PDF데이터) / target
    if cand.is_dir():
        return cand.resolve()
    raise SystemExit(f"데이터 폴더를 찾을 수 없습니다: {target}")


def est_tokens(w: int, h: int) -> int:
    """모델이 실제로 치르는 토큰(축소 반영)."""
    scale = min(1.0, (MAX_PIXELS / (w * h)) ** 0.5, MAX_EDGE / max(w, h))
    return int(w * h * scale * scale * TOKENS_PER_PIXEL)


# ============================================================ 준비
def _runs(mask, min_len: int) -> list[tuple[int, int]]:
    """True 가 이어지는 구간 [시작, 끝) 목록(길이 min_len 이상)."""
    import numpy as np
    idx = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(np.int8), [0]))))
    out = []
    for s, e in zip(idx[::2], idx[1::2]):
        if e - s >= min_len:
            out.append((int(s), int(e)))
    return out


def _content_bbox(ink, frac: float = 0.002):
    import numpy as np
    h, w = ink.shape
    m = max(4, int(min(h, w) * 0.012))          # 스캔 테두리 검은 띠 무시
    core = ink[m:h - m, m:w - m]
    rows = core.mean(axis=1) > frac
    cols = core.mean(axis=0) > frac
    if not rows.any() or not cols.any():
        return None
    y0, y1 = int(np.argmax(rows)), int(len(rows) - np.argmax(rows[::-1]))
    x0, x1 = int(np.argmax(cols)), int(len(cols) - np.argmax(cols[::-1]))
    return x0 + m, y0 + m, x1 + m, y1 + m


def _is_tab(ink, y0, y1, xa, xb, dpi: int) -> bool:
    """세로 딱지인가 — 잉크가 (글자 사이 0.15in 이하 틈만 두고) 0.9in 넘게 이어져야 딱지.
    문항 번호는 0.2in 짜리 덩어리가 문항 간격(0.5in 이상)으로 떨어져 있어 안 이어진다."""
    if xb <= xa:
        return False
    rows = ink[y0:y1, xa:xb].mean(axis=1) > 0.002
    if not rows.any():
        return False
    tol = max(2, int(0.15 * dpi))
    best = cur = 0
    gap = 0
    for r in rows:
        if r:
            cur += gap + 1
            gap = 0
        else:
            gap += 1
            if gap > tol:
                best = max(best, cur)
                cur = 0
                gap = 0
    best = max(best, cur)
    return best >= 0.9 * dpi


def _trim_side_tabs(ink, bbox, dpi: int):
    """지면 가장자리의 세로 딱지(학교명·전형 띠)를 본문에서 뗀다 — 본문과 0.15in 넘게 떨어진 좁은 띠 중
    잉크가 0.9in 넘게 세로로 이어진 것만(문항 번호 열은 남긴다)."""
    import numpy as np
    x0, y0, x1, y1 = bbox
    w = x1 - x0
    colden = ink[y0:y1, x0:x1].mean(axis=0)
    gap_w = max(6, int(0.15 * dpi))
    blank = colden < 0.0008
    edge = int(w * 0.2)
    # 오른쪽 띠
    for s, e in reversed(_runs(blank[w - edge:], gap_w)):
        strip_x0 = x0 + w - edge + e
        if (x1 - strip_x0) < int(w * 0.15) and _is_tab(ink, y0, y1, strip_x0, x1, dpi):
            x1 = x0 + w - edge + s
            break
    # 왼쪽 띠
    for s, e in _runs(blank[:edge], gap_w):
        if s < int(w * 0.15) and _is_tab(ink, y0, y1, x0, x0 + s, dpi):
            x0 = x0 + e
            break
    # 잘라낸 뒤 가장자리 빈 열 정리
    sub = ink[y0:y1, x0:x1].mean(axis=0) > 0.0008
    if sub.any():
        a = int(np.argmax(sub)); b = int(len(sub) - np.argmax(sub[::-1]))
        x0, x1 = x0 + a, x0 + b
    return x0, y0, x1, y1


def _split_columns(ink, bbox, mode: str, dpi: int) -> list[tuple[int, int]]:
    """[(x0,x1), …] — 2단이면 두 구간, 아니면 한 구간.
    진짜 2단: 골이 0.2in 넘게 비고 · 두 단 폭이 비슷하고(0.7 이상) · 둘 다 본문 높이의 30% 넘게 차 있고 · 줄이 6줄 넘는다(오른단이 짧게 끝나는 쪽도 2단).
    (발문이 짧은 쪽에선 선지 ③ 열 앞 골이 2단처럼 보인다 — 폭·높이 조건이 그걸 거른다.)"""
    import numpy as np
    x0, y0, x1, y1 = bbox
    if mode == "1":
        return [(x0, x1)]
    w = x1 - x0
    colden = ink[y0:y1, x0:x1].mean(axis=0)
    lo, hi = int(w * 0.35), int(w * 0.65)
    blank = colden[lo:hi] < 0.0015
    runs = _runs(blank, max(6, int(0.2 * dpi)))
    if mode == "2":
        if runs:
            s, e = max(runs, key=lambda r: r[1] - r[0])
            mid = x0 + lo + (s + e) // 2
        else:
            mid = x0 + w // 2
        return [(x0, mid), (mid, x1)]
    if not runs:
        return [(x0, x1)]
    s, e = max(runs, key=lambda r: r[1] - r[0])
    mid = x0 + lo + (s + e) // 2

    def _extent(sub):
        cols = sub.mean(axis=0) > 0.001
        rows = sub.mean(axis=1) > 0.0008
        if not cols.any() or not rows.any():
            return 0, 0, 0
        cw = int(len(cols) - np.argmax(cols[::-1])) - int(np.argmax(cols))
        rh = int(len(rows) - np.argmax(rows[::-1])) - int(np.argmax(rows))
        return cw, rh, len(_runs(rows, 2))

    lw, lh, ll = _extent(ink[y0:y1, x0:mid])
    rw, rh, rl = _extent(ink[y0:y1, mid:x1])
    H = y1 - y0
    if min(lw, rw) < 0.7 * max(lw, rw) or min(lh, rh) < 0.3 * H or min(ll, rl) < 6:
        return [(x0, x1)]
    return [(x0, mid), (mid, x1)]


def _segments(ink_col, gap_min: int) -> list[tuple[int, int]]:
    """세로 방향 잉크 덩어리 [(y0,y1), …] — gap_min 이상 빈 줄로 나눈다."""
    rowden = ink_col.mean(axis=1)
    blank = rowden < 0.0008
    gaps = _runs(blank, gap_min)
    h = len(rowden)
    segs, cur = [], 0
    for s, e in gaps:
        if s > cur:
            segs.append((cur, s))
        cur = e
    if cur < h:
        segs.append((cur, h))
    # 덩어리 안쪽의 실제 잉크 범위로 다듬기
    out = []
    for s, e in segs:
        sub = rowden[s:e] > 0.0008
        if not sub.any():
            continue
        import numpy as np
        a = int(np.argmax(sub))
        b = int(len(sub) - np.argmax(sub[::-1]))
        out.append((s + a, s + b))
    return out


def _pack(segs: list[tuple[int, int]], width: int, keep: int, pad: int) -> list[list[tuple[int, int]]]:
    """덩어리들을 1.15MP·긴변 1568 안에 들도록 묶는다(순서 유지)."""
    max_h = min(MAX_EDGE, MAX_PIXELS // max(1, width))
    groups: list[list[tuple[int, int]]] = []
    cur: list[tuple[int, int]] = []
    cur_h = 0
    for s, e in segs:
        sh = (e - s) + 2 * pad
        add = sh if not cur else sh + keep
        if cur and cur_h + add > max_h:
            groups.append(cur)
            cur, cur_h = [], 0
            add = sh
        cur.append((s, e))
        cur_h += add
    if cur:
        groups.append(cur)
    return groups


def cmd_prepare(a) -> int:
    import pymupdf as fitz
    import numpy as np
    from PIL import Image

    pdf = Path(a.pdf)
    if not pdf.is_file():
        raise SystemExit(f"PDF 없음: {pdf}")
    ddir = Path(a.출력).resolve() if a.출력 else data_dir_for(str(pdf), a.이름)
    (ddir / "조각").mkdir(parents=True, exist_ok=True)
    (ddir / "json").mkdir(exist_ok=True)

    doc = fitz.open(pdf)
    pages = parse_pages(a.쪽, doc.page_count)
    sha = _sha1(pdf)
    meta_p = ddir / "원본.json"
    old = json.loads(meta_p.read_text("utf-8")) if meta_p.is_file() else {}
    if old and old.get("sha1") != sha:
        print(f"⚠ 같은 이름의 다른 PDF 가 이미 데이터화돼 있다: {ddir}\n  --이름 으로 폴더명을 달리 주거나 옛 폴더를 치울 것.")
        return 2
    manifest_p = ddir / "조각목록.json"
    manifest = json.loads(manifest_p.read_text("utf-8")) if manifest_p.is_file() else {"pages": {}}

    dpi = a.dpi
    zoom = dpi / 72.0
    gap_min = max(8, int(a.빈틈 * dpi))          # 이보다 긴 빈 줄 = 덩어리 경계
    keep = max(6, int(0.10 * dpi))               # 경계에 남겨 둘 흰 띠
    pad = max(3, int(0.03 * dpi))
    has_text_layer = False
    total_tokens = 0
    total_pieces = 0
    done_pages = 0
    for pno in pages:
        key = str(pno)
        if key in manifest["pages"] and not a.다시:
            total_tokens += sum(pc["tokens"] for pc in manifest["pages"][key]["pieces"])
            total_pieces += len(manifest["pages"][key]["pieces"])
            continue
        page = doc[pno - 1]
        text = page.get_text().strip()
        if len(text) > 80:
            has_text_layer = True
            (ddir / "글자층").mkdir(exist_ok=True)
            (ddir / "글자층" / f"p{pno:03d}.txt").write_text(text, "utf-8")
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False, colorspace=fitz.csGRAY)
        g = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
        ink = g < 170
        bbox = _content_bbox(ink)
        pieces = []
        if bbox is None:
            manifest["pages"][key] = {"pieces": [], "blank": True}
            print(f"  p{pno:>3}: 빈 쪽")
            continue
        bbox = _trim_side_tabs(ink, bbox, dpi)
        cols = _split_columns(ink, bbox, a.열, dpi)
        for ci, (cx0, cx1) in enumerate(cols):
            col_ink = ink[bbox[1]:bbox[3], cx0:cx1]
            # 단 안쪽 실제 잉크 폭으로 다시 좁히기
            cden = col_ink.mean(axis=0) > 0.001
            if not cden.any():
                continue
            ax = int(np.argmax(cden)); bx = int(len(cden) - np.argmax(cden[::-1]))
            cx0, cx1 = cx0 + ax, cx0 + bx
            col_ink = ink[bbox[1]:bbox[3], cx0:cx1]
            segs = [(bbox[1] + s, bbox[1] + e) for s, e in _segments(col_ink, gap_min)]
            crumb = int(0.11 * dpi)                      # 쪽번호·머리글 같은 잔글씨 한 줄
            while segs and segs[-1][1] - segs[-1][0] < crumb:
                segs.pop()
            while segs and segs[0][1] - segs[0][0] < crumb:
                segs.pop(0)
            if not segs:
                continue
            width = (cx1 - cx0) + 2 * pad
            # 폭이 긴 변 한계를 넘으면 미리 줄여 둔다(세로가 더 길어질 여유 확보)
            scale = min(1.0, MAX_EDGE / width, (MAX_PIXELS / (width * max(1, width // 2))) ** 0.5)
            for gi, grp in enumerate(_pack(segs, int(width * scale), int(keep * scale), int(pad * scale))):
                strips = [g[s - pad:e + pad, cx0 - pad:cx1 + pad] for s, e in grp]
                h = sum(st.shape[0] for st in strips) + keep * (len(strips) - 1)
                canvas = np.full((h, width), 255, dtype=np.uint8)
                y = 0
                띠 = []                                   # [조각 y, 쪽 y, 높이] (줄이기 전 px)
                for (s, _e), st in zip(grp, strips):
                    hh, ww = st.shape
                    canvas[y:y + hh, 0:min(ww, width)] = st[:, :width]
                    띠.append([y, s - pad, hh])
                    y += hh + keep
                im = Image.fromarray(canvas)
                if scale < 1.0:
                    im = im.resize((int(width * scale), int(h * scale)), Image.LANCZOS)
                tag = f"p{pno:03d}_{ci + 1}{chr(97 + gi)}" if len(cols) > 1 else f"p{pno:03d}_{chr(97 + gi)}"
                fn = f"{tag}.png"
                im.save(ddir / "조각" / fn, optimize=True)
                tk = est_tokens(im.width, im.height)
                pieces.append({"file": fn, "w": im.width, "h": im.height, "tokens": tk,
                               "y": [int(grp[0][0] / zoom), int(grp[-1][1] / zoom)],
                               # 조각 px → 쪽 자리(그림 자르기용, `그림자르기.쪽자리`)
                               "map": {"zoom": zoom, "scale": scale, "x0": cx0 - pad, "strips": 띠}})
        manifest["pages"][key] = {"pieces": pieces, "cols": len(cols)}
        tks = sum(p["tokens"] for p in pieces)
        total_tokens += tks
        total_pieces += len(pieces)
        done_pages += 1
        print(f"  p{pno:>3}: {len(cols)}단 · 조각 {len(pieces)}개 · ≈{tks}토큰  "
              + " ".join(f"{p['file']}({p['w']}x{p['h']})" for p in pieces))

    meta = {"pdf": str(pdf.resolve()), "sha1": sha, "pages": doc.page_count, "dpi": dpi,
            "text_layer": has_text_layer or old.get("text_layer", False)}
    meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    manifest_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    doc.close()
    full = est_tokens(int(595 * zoom), int(842 * zoom)) * len(pages)
    print(f"\n데이터 폴더: {ddir}")
    print(f"쪽 {len(pages)}개 · 조각 {total_pieces}개 · 그림 토큰 ≈{total_tokens:,} "
          f"(전면 그대로 주면 ≈{full:,}, 유효 해상도는 조각 쪽이 높다)")
    if meta["text_layer"]:
        print("글자층 있음 → 글자층\\pNNN.txt 를 초안으로 쓸 수 있다(수식은 깨져 있으니 그림으로 확인).")
    else:
        print("글자층 없음(스캔본) → 그림 판독만.")
    print("다음: python pdf읽기.py 상태 \"%s\" --다음 3" % ddir)
    return 0


# ============================================================ 상태
def _page_status(ddir: Path):
    manifest = json.loads((ddir / "조각목록.json").read_text("utf-8"))
    pages = sorted(int(k) for k in manifest["pages"])
    done, todo, blank = [], [], []
    for p in pages:
        info = manifest["pages"][str(p)]
        if info.get("blank") or not info["pieces"]:
            blank.append(p)
        elif (ddir / "json" / f"p{p:03d}.json").is_file():
            done.append(p)
        else:
            todo.append(p)
    return manifest, done, todo, blank


def cmd_status(a) -> int:
    ddir = data_dir_for(a.대상)
    manifest, done, todo, blank = _page_status(ddir)
    meta = json.loads((ddir / "원본.json").read_text("utf-8"))
    print(f"데이터 폴더: {ddir}\nPDF: {meta['pdf']} (dpi {meta['dpi']}, 글자층 {'있음' if meta.get('text_layer') else '없음'})")
    print(f"완료 {len(done)}쪽 · 남음 {len(todo)}쪽 · 빈쪽 {len(blank)}쪽")
    if not todo:
        print("남은 쪽 없음 → 검증 → 합치기.")
        return 0
    n = a.다음 or len(todo)
    batch = todo[:n]
    tks = 0
    print(f"\n다음 {len(batch)}쪽(서브에이전트 하나 몫):")
    for p in batch:
        pcs = manifest["pages"][str(p)]["pieces"]
        tks += sum(x["tokens"] for x in pcs)
        print(f"  p{p:03d}: " + " ".join(x["file"] for x in pcs))
    print(f"  그림 토큰 ≈{tks:,}")
    print("\n에이전트에 줄 줄:")
    print(f"  조각 폴더: {ddir / '조각'}")
    print(f"  쪽: {','.join(str(p) for p in batch)}")
    print(f"  결과: {ddir / 'json'}\\pNNN.json")
    return 0


# ============================================================ 검증
_CMD = re.compile(r"\\([A-Za-z]+)")

# 한글 수식이 그대로 아는 이름(latex2hwp 를 안 거쳐도 되는 것) — 나머지는 latex2hwp 표에서 가져온다
_NATIVE = set("""
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho
sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
sin cos tan sec csc cot sinh cosh tanh log ln exp lim sum prod int times cdot div pm cap cup in notin subset
supset subseteq supseteq forall exists therefore because cdots vdots ddots prime hbar ell emptyset varnothing
equiv approx sim simeq cong propto perp parallel angle triangle neg not det max min sup inf gcd deg arg
ker dim Re Im mod bmod pmod top bot wedge vee oplus otimes circ bullet star ast dagger infty partial nabla
""".split())


def _known_commands() -> set[str]:
    try:
        import latex2hwp as L  # 스킬\PDF변환 — 경로.py 가 sys.path 에 올려 둔다
        known = set(L.SYMBOL_MAP) | set(L.ACCENTS) | set(L.TEXT_CMDS) | set(L.FUNC_ROMAN) | set(L.FUNC_NAMES)
    except Exception:
        known = set()
    return known | _NATIVE | {"frac", "dfrac", "tfrac", "cfrac", "sqrt", "mathbb", "mathcal", "mathscr",
                              "begin", "end", "left", "right", "overrightarrow", "vec", "hat", "bar",
                              "overline", "underline", "boldsymbol", "text", "mathrm", "mathbf"}


def _check_string(s: str, where: str, known: set[str], out: list[str], allow_newline: bool) -> None:
    if s.count("$") % 2:
        out.append(f"{where}: $ 짝이 안 맞음")
    if s.count("{") != s.count("}"):
        out.append(f"{where}: 중괄호 짝이 안 맞음 ({s.count('{')} vs {s.count('}')})")
    if s.count("\\left") != s.count("\\right"):
        out.append(f"{where}: \\left/\\right 짝이 안 맞음")
    for m in re.finditer(r"\\begin\{(\w+)\}", s):
        if f"\\end{{{m.group(1)}}}" not in s:
            out.append(f"{where}: \\begin{{{m.group(1)}}} 에 \\end 없음")
    if "\n" in s and not allow_newline:
        out.append(f"{where}: 줄바꿈(\\n) 있음 — 지면 줄꺾임을 옮긴 것이면 지울 것")
    if re.search(r"<-(?![-])", s) or "->" in s or "<=" in s or ">=" in s:
        out.append(f"{where}: <- -> <= >= 리터럴 — 한글 수식에서 화살표·부등호로 바뀜(\\langle, \\le 등으로)")
    unknown = sorted({c for c in _CMD.findall(s) if c not in known})
    if unknown:
        out.append(f"{where}: latex2hwp 가 모르는 명령 {unknown} — 조판 때 글자로 노출됨(확인)")
    # $ 밖에 LaTeX 명령이 있으면 수식 구분을 빠뜨린 것
    outside = re.sub(r"\$[^$]*\$", "", s)
    if _CMD.search(outside):
        out.append(f"{where}: $ 밖에 LaTeX 명령 — 수식 구분 $…$ 빠짐")


def validate_page(path: Path, known: set[str]) -> tuple[list[str], list[str]]:
    """(문제 번호 목록, 이상 목록)"""
    issues: list[str] = []
    try:
        data = json.loads(path.read_text("utf-8"))
    except Exception as e:  # noqa: BLE001
        return [], [f"{path.name}: JSON 파싱 실패 — {e}"]
    probs = data.get("problems")
    if not isinstance(probs, list):
        if isinstance(data.get("solutions"), list):
            return _validate_solutions(path, data, known)
        return [], [f"{path.name}: problems/solutions 배열 없음"]
    nos: list[str] = []
    for i, pr in enumerate(probs):
        no = str(pr.get("no", f"#{i + 1}"))
        nos.append(no)
        w = f"{path.stem} 문{no}"
        stem = pr.get("stem", "")
        if not isinstance(stem, str) or not stem.strip():
            issues.append(f"{w}: stem 비어 있음")
            continue
        _check_string(stem, w + " stem", known, issues, allow_newline=False)
        for k, item in enumerate(pr.get("boxed") or []):
            _check_string(str(item), f"{w} boxed[{k}]", known, issues, allow_newline=False)
        ch = pr.get("choices") or []
        if ch and len(ch) not in (4, 5):
            issues.append(f"{w}: 선지 {len(ch)}개(4·5 아님)")
        for k, item in enumerate(ch):
            _check_string(str(item), f"{w} 선지{k + 1}", known, issues, allow_newline=False)
        if "answer" in pr and pr["answer"] not in (None, "") and ch:
            from 조판 import 정답값
            ans = 정답값(pr["answer"])
            if ans.isdigit() and not (1 <= int(ans) <= len(ch)):
                issues.append(f"{w}: answer {ans} 가 선지 범위 밖")
        fb = pr.get("figure_box")
        if fb is not None:
            from 그림자르기 import _상자
            if _상자(fb) is None or not str(fb.get("piece") or ""):
                issues.append(f"{w}: figure_box 꼴 이상({json.dumps(fb, ensure_ascii=False)[:60]})")
        sol = pr.get("solution")
        if sol:
            _check_string(str(sol), w + " solution", known, issues, allow_newline=True)
        if pr.get("uncertain"):
            issues.append(f"{w}: 판독 의심 — {pr['uncertain']}")
    return nos, issues


def _validate_solutions(path: Path, data: dict, known: set[str]) -> tuple[list[str], list[str]]:
    issues: list[str] = []
    nos: list[str] = []
    answers = data.get("answers") or []
    sols = data["solutions"]
    if answers and len(answers) != len(sols):
        issues.append(f"{path.stem}: 정답표 {len(answers)}개 vs 해설 {len(sols)}개")
    for i, so in enumerate(sols):
        no = str(so.get("no", f"#{i + 1}"))
        nos.append(no)
        w = f"{path.stem} 문{no}"
        if answers and i < len(answers) and str(so.get("answer", "")) != str(answers[i]):
            issues.append(f"{w}: 정답표 {answers[i]} ≠ 문항 머리 {so.get('answer')}")
        if not so.get("unit"):
            issues.append(f"{w}: unit 비어 있음(검산에 필요)")
        lines = so.get("lines") or []
        if not lines:
            issues.append(f"{w}: lines 비어 있음")
        for k, ln in enumerate(lines):
            _check_string(str(ln), f"{w} 줄{k + 1}", known, issues, allow_newline=True)
        if so.get("uncertain"):
            issues.append(f"{w}: 판독 의심 — {so['uncertain']}")
    return nos, issues


_BARE_MATH = re.compile(r"\\[A-Za-z]+|[\^_]\{?|=|\\frac")


def _wrap_bare(s: str) -> str:
    """`$` 없이 적힌 수식 선지(`\\frac{1}{2}`, `x+2y-z=7`)를 `$…$` 로 감싼다. 한글이 섞였거나 이미 $ 가 있으면 그대로."""
    if not isinstance(s, str) or "$" in s:
        return s
    t = s.strip()
    if not t or re.search(r"[가-힣ㄱ-ㅎ]", t):
        return s
    if _BARE_MATH.search(t) or re.fullmatch(r"[-+0-9./()\s]+[0-9)]", t):
        return f"${t}$"
    return s


# 별행 수식 뒤 발문 꼬리(「을 구하면?」「에 대하여 …」): 조사로 시작하는 짧은 글
_TAIL = re.compile(r"(을|를|이|가|은|는|의|에|에서|와|과|으로|로)\s+[가-힣$]")
_ONLY_MATH = re.compile(r"\s*\$[^$]+\$\s*")


def _merge_tail(pr: dict) -> bool:
    """보기 칸 끝에 따로 떨어진 발문 꼬리를 발문에 붙인다.
    꼬리 앞 보기 칸이 수식 하나뿐이면 그 수식은 문장 안 별행 수식이라(판독 지침) 보기 칸에서 빼고
    발문의 꼬리 앞 빈자리(「정의할 때, 을 구하면?」)나 끝에 넣는다. 발문에 이미 있으면 빼기만 한다.
    새 문장(「이때, …」)과 라벨 없는 보기 문장(앞이 수식 칸이 아니고 발문이 끝맺음)은 그대로."""
    b = list(pr.get("boxed") or [])
    if not b or str(pr.get("no") or "").startswith("("):
        return False
    tail = str(b[-1]).strip()
    if len(tail) > 80 or not _TAIL.match(tail):
        return False
    stem = str(pr.get("stem") or "").rstrip()
    eq = str(b[-2]).strip() if len(b) >= 2 and _ONLY_MATH.fullmatch(str(b[-2])) else None
    i = stem.rfind(tail)
    if eq is None and i < 0 and stem.endswith((".", "?", ")")):
        return False
    if i < 0:
        stem = " ".join(x for x in (stem, None if eq and eq in stem else eq, tail) if x)
    elif eq and eq not in stem and not stem[:i].rstrip().endswith("$"):
        stem = stem[:i].rstrip() + " " + eq + " " + stem[i:]
    pr["stem"], pr["boxed"] = stem.strip(), b[:-2] if eq else b[:-1]
    return True


# 발문 속 빈자리: 조사 「을/를」 은 앞말에 붙어야 하는데 한글 낱말 뒤에 띄어 홀로 있으면 그 자리에 있던 별행 수식을
# 보기 칸으로 빼 간 것이다.
# 「에/에서/으로」 도 같다.
# 「이/가/은/는/의/와/과」 는 「이 직사각형」「과 목」처럼 낱말일 수 있어 넣지 않는다.
_HOLE = re.compile(r"(?<=[가-힣.,])\s+(?=(?:을|를|에서|에|으로)\s)")
# 수식으로 감싼 영어 낱말 묶음(`$matrix\ representation$`): 한글 수식에서 기운 글자로 찍혀 글로 푼다(가톨릭25 37번)
_WORDS_IN_MATH = re.compile(r"\$\s*([a-z]{3,}(?:(?:\\[ ,;]|~|\s)+[a-z]{3,})+)\s*\$")


def _fill_hole(pr: dict) -> bool:
    """발문의 빈자리(「때 을 만족시키고」) 하나와 수식뿐인 보기 칸 하나가 있으면 그 수식을 빈자리로 옮긴다."""
    b = list(pr.get("boxed") or [])
    stem = str(pr.get("stem") or "")
    holes = list(_HOLE.finditer(stem))
    eqs = [i for i, x in enumerate(b) if _ONLY_MATH.fullmatch(str(x))]
    if len(holes) != 1 or len(eqs) != 1 or str(b[eqs[0]]).strip() in stem:
        return False
    h = holes[0]
    pr["stem"] = stem[:h.start()] + " " + str(b[eqs[0]]).strip() + " " + stem[h.end():]
    pr["boxed"] = b[:eqs[0]] + b[eqs[0] + 1:]
    return True


# 보기 칸 라벨(ㄱ. · (가) · ㉠ · 가.): 이런 항목이 하나라도 있으면 진짜 상자다
_LABEL = re.compile(r"\s*(?:[ㄱ-ㅎ]\s*[.)．]|\(\s*[ㄱ-ㅎ가-하]\s*\)|[㉠-㉭㈀-㈍]|[가-하]\s*[.)．](?=\s))")


def _merge_sentence(pr: dict) -> bool:
    """라벨 없는 보기 칸 가운데에 조사로 시작하는 항목(「에 대하여 벡터 … 라 하자.」)이 있으면 문장이 이어진 것이다.
    그 항목(바로 앞 수식뿐인 항목까지)부터 끝까지를 발문 뒤에 붙인다.
    끝 항목 하나만 꼬리인 것은 `_merge_tail` 이 맡는다."""
    b = [str(x) for x in pr.get("boxed") or []]
    if len(b) < 2 or str(pr.get("no") or "").startswith("(") or any(_LABEL.match(x) for x in b):
        return False
    i = next((k for k, x in enumerate(b[:-1]) if _TAIL.match(x.strip())), None)
    if i is None:
        return False
    k = i - 1 if i >= 1 and _ONLY_MATH.fullmatch(b[i - 1]) else i
    stem = str(pr.get("stem") or "").rstrip()
    pr["stem"] = " ".join(x for x in [stem] + [y.strip() for y in b[k:]] if x)
    pr["boxed"] = b[:k]
    return True


_REL = re.compile(r"=|<|>|\\le|\\ge|\\leq|\\geq|\\neq|\\ne\b|\\in\b")


def _split_math(s):
    """긴 수식 하나에 「식, 식, 식」이 이어 있으면 수식을 쉼표에서 나눈다. 나눈 조각이 모두 관계식(= < ≤ …)일 때만, 괄호·중괄호 안 쉼표는 그대로."""
    if not isinstance(s, str) or "$" not in s:
        return s

    def 나눔(m):
        안 = m.group(1)
        if len(안) < 40:
            return m.group(0)
        조각, 깊이, 시작 = [], 0, 0
        for j, ch in enumerate(안):
            if ch in "({[":
                깊이 += 1
            elif ch in ")}]":
                깊이 -= 1
            elif ch == "," and 깊이 == 0 and 안[j - 1:j] != "\\":
                조각.append(안[시작:j])
                시작 = j + 1
        조각.append(안[시작:])
        조각 = [re.sub(r"^(?:\s|\\[ ,;:]|~)+|(?:\s|\\[ ,;:]|~)+$", "", x) for x in 조각]
        if len(조각) < 2 or not all(x and _REL.search(x) for x in 조각):
            return m.group(0)
        return ", ".join(f"${x}$" for x in 조각)
    return re.sub(r"(?<!\$)\$([^$]+)\$(?!\$)", 나눔, s)


def _unwrap_words(s):
    if not isinstance(s, str) or "$" not in s:
        return s
    return _WORDS_IN_MATH.sub(lambda m: re.sub(r"(?:\\[ ,;]|~|\s)+", " ", m.group(1)), s)


def tidy_problems(problems: list[dict]) -> int:
    """서브에이전트가 흔히 빠뜨리는 것을 기계적으로 정리. 고친 개수 반환."""
    n = 0
    for pr in problems:
        if _merge_tail(pr):
            n += 1
        if _fill_hole(pr):
            n += 1
        if _merge_sentence(pr):
            n += 1
        for k in ("stem", "boxed", "choices"):
            v = pr.get(k)
            new = [_split_math(_unwrap_words(x)) for x in v] if isinstance(v, list) else _split_math(_unwrap_words(v))
            if new != v:
                pr[k] = new
                n += 1
        ch = pr.get("choices") or []
        new = [_wrap_bare(c) for c in ch]
        if new != ch:
            pr["choices"] = new
            n += 1
        for k in ("stem",):
            v = pr.get(k)
            if isinstance(v, str) and v != v.strip():
                pr[k] = v.strip()
    return n


def cmd_tidy(a) -> int:
    target = Path(a.대상)
    files = [target] if target.suffix.lower() == ".json" else sorted((data_dir_for(a.대상) / "json").glob("p*.json"))
    total = 0
    for f in files:
        d = json.loads(f.read_text("utf-8"))
        if not isinstance(d.get("problems"), list):
            continue
        n = tidy_problems(d["problems"])
        if n:
            f.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
            print(f"  {f.name}: 선지 $ 감싸기 {n}문항")
            total += n
    print(f"정리 {total}건.")
    return 0


def cmd_validate(a) -> int:
    known = _known_commands()
    target = Path(a.대상)
    if target.suffix.lower() == ".json" and target.is_file():      # 프로젝트 JSON 한 파일
        nos, issues = validate_page(target, known)
        print(f"{target.name}: 문항 {len(nos)}개")
        if not issues:
            print("이상 없음.")
            return 0
        print(f"이상 {len(issues)}건:")
        for x in issues:
            print("  - " + x)
        return 1
    ddir = data_dir_for(a.대상)
    files = sorted((ddir / "json").glob("p*.json"))
    if a.쪽:
        want = set(parse_pages(a.쪽, 10_000))
        files = [f for f in files if int(f.stem[1:]) in want]
    if not files:
        print("검증할 json 이 없다.")
        return 1
    all_issues: list[str] = []
    seq: list[tuple[str, str]] = []
    for f in files:
        nos, issues = validate_page(f, known)
        all_issues += issues
        seq += [(f.stem, n) for n in nos]
    # 번호 연속성(숫자 번호만)
    prev = None
    for stem, no in seq:
        if not no.isdigit():
            continue
        n = int(no)
        if prev is not None and n != prev + 1:
            all_issues.append(f"{stem} 문{no}: 번호 건너뜀/중복 (앞이 {prev})")
        prev = n
    manifest, done, todo, blank = _page_status(ddir)
    print(f"json {len(files)}개 · 문항 {len(seq)}개 · 남은 쪽 {len(todo)}개")
    if not all_issues:
        print("이상 없음.")
        return 0
    print(f"이상 {len(all_issues)}건:")
    for s in all_issues:
        print("  - " + s)
    return 1


# ============================================================ 합치기
def cmd_merge(a) -> int:
    ddir = data_dir_for(a.대상)
    meta = json.loads((ddir / "원본.json").read_text("utf-8"))
    files = sorted((ddir / "json").glob("p*.json"))
    problems, pages_done = [], []
    for f in files:
        d = json.loads(f.read_text("utf-8"))
        pno = int(f.stem[1:])
        pages_done.append(pno)
        for pr in d.get("problems", []):
            pr = dict(pr)
            pr.setdefault("page", pno)
            problems.append(pr)
    tidied = tidy_problems(problems)
    if tidied:
        print(f"선지 $ 감싸기 등 자동 정리 {tidied}문항")
    out = {"pdf": Path(meta["pdf"]).name, "sha1": meta["sha1"], "pages": pages_done,
           "count": len(problems), "problems": problems}
    (ddir / "전체.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    lines = [f"# {Path(meta['pdf']).stem}", f"문항 {len(problems)}개 · 쪽 {pages_done[0] if pages_done else '-'}~{pages_done[-1] if pages_done else '-'}", ""]
    for pr in problems:
        head = f"## {pr.get('no', '?')}"
        if pr.get("points"):
            head += f" [{pr['points']}점]"
        head += f"  (p.{pr.get('page')})"
        lines.append(head)
        lines.append(pr.get("stem", ""))
        for b in pr.get("boxed") or []:
            lines.append(f"> {b}")
        ch = pr.get("choices") or []
        if ch:
            lines.append("  ".join(f"{'①②③④⑤'[i]} {c}" for i, c in enumerate(ch[:5])))
        if pr.get("answer") not in (None, ""):
            lines.append(f"답: {pr['answer']}")
        if pr.get("solution"):
            lines.append(f"풀이: {pr['solution']}")
        if pr.get("figure"):
            lines.append(f"[그림] {pr['figure']}")
        lines.append("")
    (ddir / "전체.md").write_text("\n".join(lines), "utf-8")
    print(f"전체.json · 전체.md 작성 — 문항 {len(problems)}개, 쪽 {len(pages_done)}개 → {ddir}")
    return 0


# ============================================================ 내보내기 (pdf2hwpx blocks)
_INLINE = re.compile(r"\$([^$]+)\$")


def _line_blocks(text: str, blocks: list[dict]) -> None:
    """`$…$` 가 섞인 한 줄을 text/eq 블록으로 갈라 넣는다(줄 끝 개행은 호출자가)."""
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            blocks.append({"type": "text", "text": text[pos:m.start()]})
        blocks.append({"type": "eq", "latex": m.group(1).strip()})
        pos = m.end()
    if pos < len(text):
        blocks.append({"type": "text", "text": text[pos:]})


def problems_to_blocks(problems: list[dict], title: str = "", renumber: bool = False) -> dict:
    blocks: list[dict] = []
    for i, pr in enumerate(problems):
        no = str(i + 1) if renumber else str(pr.get("no", i + 1))
        head = f"{no}. "
        if pr.get("points"):
            head = f"{no}. [{pr['points']}점] "
        _line_blocks(head + (pr.get("stem") or ""), blocks)
        blocks.append({"type": "text", "text": "\n"})
        for b in pr.get("boxed") or []:
            _line_blocks("  " + str(b), blocks)
            blocks.append({"type": "text", "text": "\n"})
        ch = pr.get("choices") or []
        if ch:
            for k, c in enumerate(ch):
                _line_blocks(f"{'①②③④⑤'[k]} {c}", blocks)
                blocks.append({"type": "text", "text": "    " if k < len(ch) - 1 else "\n"})
        if pr.get("solution"):
            _line_blocks("풀이: " + str(pr["solution"]).replace("\n", " "), blocks)
            blocks.append({"type": "text", "text": "\n"})
        blocks.append({"type": "text", "text": "\n"})
    return {"title": title, "blocks": blocks}


def cmd_export(a) -> int:
    target = Path(a.대상)
    if target.suffix.lower() == ".json" and target.is_file():
        data = json.loads(target.read_text("utf-8"))
        problems = data.get("problems") or []
        title = data.get("university") or target.stem
    else:
        ddir = data_dir_for(a.대상)
        full = ddir / "전체.json"
        if not full.is_file():
            print("전체.json 이 없다 — 먼저 합치기.")
            return 1
        data = json.loads(full.read_text("utf-8"))
        problems = data["problems"]
        title = Path(data["pdf"]).stem
    out = Path(a.blocks)
    out.write_text(json.dumps(problems_to_blocks(problems, a.제목 or title, a.번호다시),
                              ensure_ascii=False, indent=1), "utf-8")
    print(f"blocks JSON → {out}  (문항 {len(problems)}개) — build_hwpx.py 로 조립")
    return 0


# ============================================================ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("준비", help="조각 그림 만들기")
    p.add_argument("pdf")
    p.add_argument("--쪽", default="", help='예 "1-20,25"  (없으면 전부)')
    p.add_argument("--dpi", type=int, default=170, help="렌더 해상도(조각이 1.15MP 안에 들면 이 값이 그대로 유효 해상도)")
    p.add_argument("--열", choices=["auto", "1", "2"], default="auto", help="단 나누기")
    p.add_argument("--빈틈", type=float, default=0.22, help="이 길이(인치) 넘는 빈 줄을 덩어리 경계로(기본 0.22)")
    p.add_argument("--이름", default=None, help="데이터 폴더 이름(기본: PDF 이름)")
    p.add_argument("--출력", default=None, help="데이터 폴더를 이 경로로(자료\\PDF데이터 대신 — 임시 렌더 대조 등)")
    p.add_argument("--다시", action="store_true", help="이미 만든 쪽도 다시 자른다")
    p.set_defaults(fn=cmd_prepare)
    p = sub.add_parser("상태", help="남은 쪽·다음 묶음")
    p.add_argument("대상")
    p.add_argument("--다음", type=int, default=0, help="다음 묶음 쪽 수")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("검증", help="json 형식·수식 짝·번호 연속 검사 (데이터폴더 또는 프로젝트 json 한 파일)")
    p.add_argument("대상", help="데이터폴더 | PDF | NN_대학.json(problems 또는 해설 solutions 스키마)")
    p.add_argument("--쪽", default="")
    p.set_defaults(fn=cmd_validate)
    p = sub.add_parser("합치기", help="쪽 json → 전체.json·전체.md")
    p.add_argument("대상")
    p.set_defaults(fn=cmd_merge)
    p = sub.add_parser("정리", help="선지 $ 빠짐 등 기계적 정리(파일을 고친다)")
    p.add_argument("대상", help="데이터폴더 | NN_대학.json")
    p.set_defaults(fn=cmd_tidy)
    p = sub.add_parser("내보내기", help="problems → pdf2hwpx blocks JSON")
    p.add_argument("대상", help="데이터폴더 | 전체.json 같은 problems json")
    p.add_argument("--blocks", required=True, help="출력 blocks json 경로")
    p.add_argument("--제목", default=None)
    p.add_argument("--번호다시", action="store_true", help="문항 번호를 1부터 다시 매김")
    p.set_defaults(fn=cmd_export)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
