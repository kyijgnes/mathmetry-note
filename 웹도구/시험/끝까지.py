# -*- coding: utf-8 -*-
"""예시 해설지로 노트까지 끝까지 만들어 보고, 윈도우에서 만든 기준과 대조한다. 클로드는 부르지 않는다(가짜 허브).

    python -I -X utf8 시험/끝까지.py <결과 폴더> [--건 <이름>]… [--기준쓰기] [--나란히]

건마다 새 프로세스로 돌려 걸린 시간과 메모리 최고값을 따로 잰다. 하나라도 다르거나 못 만들면 종료 코드 1.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

여기 = Path(__file__).resolve().parent
뿌리 = 여기.parent
예시 = 뿌리 / "예시"
기준 = 여기 / "기준"
건들 = {"hwpx": ("예시 해설지.hwpx", "예시 문제지.hwpx"),
       "타자PDF": ("예시 해설지.pdf", "예시 문제지.pdf"),
       "스캔PDF": ("예시 스캔 해설지.pdf", ""),
       "스무문항": ("스무 문항 해설지.hwpx", "스무 문항 문제지.hwpx")}
덤건들 = {f"{n}문항": (f"{n} 문항 해설지.hwpx", f"{n} 문항 문제지.hwpx") for n in ("마흔", "여든")}      # 메모리를 잴 때만 `--건` 으로 고른다. 기준은 없음
다른화소상한 = 0.001                 # 쪽 그림에서 밝기가 32 넘게 다른 점의 몫


def 메모리최고() -> float | None:
    """이 프로세스가 쓴 메모리의 최고값(MB)."""
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except ImportError:
        return None


def 내용씨앗(폴더: Path) -> int:
    모음 = hashlib.sha1()
    for f in sorted(폴더.glob("원본.*")):
        if f.suffix == ".hwpx":
            with zipfile.ZipFile(f) as z:
                for n in sorted(z.namelist()):
                    모음.update(n.encode("utf-8") + z.read(n))
        else:
            모음.update(f.read_bytes())
    return int(모음.hexdigest()[:8], 16)


def 한건(이름: str, 놓을: Path) -> dict:
    """이 프로세스에서 한 벌을 만든다."""
    밖 = []

    def 봄(일, 값):
        if 일 == "socket.connect" and str(값[1][0]) != "127.0.0.1" or 일 in ("subprocess.Popen", "os.system"):
            밖.append(f"{일} {값!r}"[:200])
            raise PermissionError("시험에서는 바깥으로 못 나감")      # 진짜 허브·인터넷에 닿기 전에 막는다
    sys.path.insert(0, str(여기))
    sys.path.insert(0, str(뿌리 / "engine"))
    from 가짜허브 import 가짜허브, 토큰
    h = 가짜허브()
    os.environ["MATHMETRY_HUB_TOKEN"] = 토큰
    os.environ.update({"MATHMETRY_DATA": str(놓을 / "자료"), "Mathmetry_허브주소": h.주소, "Mathmetry_결과자리": str(놓을 / "결과")})
    t0, c0 = time.perf_counter(), time.process_time()
    import 경로
    경로.허브주소 = h.주소                        # `경로` 를 누가 먼저 불렀어도 가짜 허브로만
    import 한벌 as H
    # 노트 씨앗(글씨 흔들림)은 해설 파일의 바이트에서 나온다. PDF 해설로 지은 중간 hwpx 는 압축 시각과 압축 라이브러리에 따라
    # 바이트가 달라지므로, 시험에서만 압축을 푼 내용으로 씨앗을 잡는다(내용이 다르면 글씨도 달라져 대조에 걸린다)
    from 툴.손필기 import 파이프라인 as P
    P._씨 = lambda w: 내용씨앗(Path(w.폴더))
    platform.platform()                          # SDK 가 나중에 묻는 운영체제 이름(윈도우는 바쁠 때 `ver` 를 띄워 묻는다)
    sys.addaudithook(봄)
    해설, 문제 = {**건들, **덤건들}[이름]
    걸음 = []
    r = H.한벌(str(예시 / 해설), str(예시 / 문제) if 문제 else "", 진행=lambda *v: 걸음.append(v))
    r.update(초=round(time.perf_counter() - t0, 2), CPU초=round(time.process_time() - c0, 2), 메모리MB=메모리최고(),
             호출=dict(h.센것), 마지막진행=걸음[-1] if 걸음 else None)
    배치 = json.loads((Path(r["작업"]) / "노트배치.json").read_text("utf-8"))
    r["배치열쇠"] = hashlib.sha1(json.dumps(배치, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    r["알림"] = [re.sub(r"결과 .*[\\/].*", "결과", a) for a in r["알림"]]
    h.닫기()
    if h.이상한것 or 밖:
        raise RuntimeError(f"가짜 허브가 모르는 요청 {h.이상한것} · 바깥으로 나감 {밖}")
    return r


def 그림들(pdf: Path, 놓을: Path) -> int:
    import pymupdf
    놓을.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(str(pdf)) as doc:
        for i, p in enumerate(doc, 1):
            k = 900 / p.rect.width
            p.get_pixmap(matrix=pymupdf.Matrix(k, k)).save(str(놓을 / f"{i:02d}.png"))
        return len(doc)


def 다른몫(a: Path, b: Path) -> float:
    from PIL import Image, ImageChops
    with Image.open(a) as x, Image.open(b) as y:
        if x.size != y.size:
            return 1.0
        차 = ImageChops.difference(x.convert("L"), y.convert("L")).histogram()
        return sum(차[33:]) / (x.size[0] * x.size[1])


같을칸 = ("쪽수", "문항수", "알림", "조판흠", "확인할곳", "호출")


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("결과", type=Path)
    a.add_argument("--건", action="append", choices=[*건들, *덤건들])
    a.add_argument("--기준쓰기", action="store_true")
    a.add_argument("--나란히", action="store_true", help="건들을 한꺼번에 돌린다(빠르지만 시간·메모리 값은 못 씀)")
    a.add_argument("--안에서", action="store_true", help=argparse.SUPPRESS)
    a = a.parse_args()
    if a.안에서:
        (a.결과 / "결과.json").write_text(json.dumps(한건(a.건[0], a.결과), ensure_ascii=False, indent=1), "utf-8")
        return 0
    탈, 표 = [], []
    a.결과.mkdir(parents=True, exist_ok=True)
    if a.기준쓰기:
        shutil.rmtree(기준, ignore_errors=True)

    def 돌리기(건):
        d = a.결과.resolve() / 건
        d.mkdir(parents=True)
        return d, subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", str(Path(__file__).resolve()), str(d), "--건", 건, "--안에서"],
                                 capture_output=True, text=True, encoding="utf-8")
    고른 = a.건 or list(건들)
    with ThreadPoolExecutor(len(고른) if a.나란히 else 1) as ex:
        끝난것 = list(ex.map(돌리기, 고른))
    for 건, (d, p) in zip(고른, 끝난것):
        if p.returncode:
            탈.append(f"{건}: 못 만듦\n{p.stdout[-1500:]}\n{p.stderr[-4000:]}")
            continue
        r = json.loads((d / "결과.json").read_text("utf-8"))
        쪽 = 그림들(Path(r["PDF"]), d / "그림")
        if 쪽 != r["쪽수"]:
            탈.append(f"{건}: PDF {쪽}쪽 · 노트 {r['쪽수']}쪽")
        줄 = {k: r[k] for k in ("쪽수", "문항수", "초", "CPU초", "메모리MB", "조판흠", "확인할곳", "호출")}
        q = 기준 / 건
        if a.기준쓰기:
            q.mkdir(parents=True)
            (q / "결과.json").write_text(json.dumps({k: r[k] for k in (*같을칸, "배치열쇠")}, ensure_ascii=False, indent=1) + "\n",
                                       "utf-8", newline="\n")
            for g in sorted((d / "그림").iterdir()):
                shutil.copyfile(g, q / g.name)
        elif q.is_dir():
            b = json.loads((q / "결과.json").read_text("utf-8"))
            탈 += [f"{건}: {k} 가 기준과 다름\n  기준 {b[k]}\n  지금 {r[k]}" for k in 같을칸 if b[k] != r[k]]
            몫 = {g.name: 다른몫(g, q / g.name) if (q / g.name).is_file() else 1.0 for g in sorted((d / "그림").iterdir())}
            줄["배치 같음"], 줄["그림 다른 몫 최대"] = b["배치열쇠"] == r["배치열쇠"], round(max(몫.values()), 6)
            탈 += [f"{건}: {n} 그림이 다름({v:.4%})" for n, v in 몫.items() if v > 다른화소상한]
        elif 건 in 건들:
            탈.append(f"{건}: 기준이 없음")
        표.append({"건": 건, **줄})
    전체 = {"운영체제": platform.platform(), "파이썬": platform.python_version(), "건": 표, "탈": 탈}
    최고 = Path("/sys/fs/cgroup/memory.peak")
    if 최고.is_file():
        전체["컨테이너 메모리 최고 MB"] = round(int(최고.read_text()) / (1 << 20), 1)
    글 = json.dumps(전체, ensure_ascii=False, indent=1)
    (a.결과 / "전체.json").write_text(글, "utf-8")
    print(글)
    return 1 if 탈 else 0


if __name__ == "__main__":
    sys.exit(main())
