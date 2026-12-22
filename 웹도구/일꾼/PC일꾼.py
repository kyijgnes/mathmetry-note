# -*- coding: utf-8 -*-
r"""이 PC 에서 도는 변환 일꾼. 창구에 15초마다 묻고, 맡을 것이 있으면 작업마다 새 프로세스(`돌리기.py`)로 하나씩 돌린다.

- 바깥에서 들어오는 문은 열지 않는다. 묻고 받고 올리는 것이 전부 이쪽에서 나간다.
- 자리(묶음 폴더의 한 칸 위, 또는 환경 값 `MATHMETRY_PC`)에 두는 것: `값.dat` · `잠금` · `끄기` · `기록.txt` · `일\`(작업 폴더, 끝나면 지움).
- 이 프로세스가 죽으면 띄운 작업도 같이 죽는다. 다시 켜면 창구가 같은 작업을 새 열쇠로 다시 맡기고, 담아 둔 문항 다음부터 잇는다.
- 기록에는 때·작업 번호 앞자리·상태만 남긴다. 파일 이름·주소·열쇠는 안 남긴다.
설치와 끄기는 `PC설치.py`.
"""
from __future__ import annotations

import ctypes
import json
import msvcrt
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import win32api
import win32crypt
import win32job

여기 = Path(__file__).resolve().parent
sys.path.insert(0, str(여기))
from 창구 import 끊김, 맡는곳, 안닿음, 창구  # noqa: E402

자리 = Path(os.environ.get("MATHMETRY_PC") or 여기.parent.parent)
값파일, 끄기표시, 기록파일, 작업뿌리 = 자리 / "값.dat", 자리 / "끄기", 자리 / "기록.txt", 자리 / "일"
물음초 = float(os.environ.get("MATHMETRY_POLL_S") or 15)
꼴들 = ("hwpx", "pdf")
방식들 = ("copy", "explain")                    # 글씨만 바꾸기 · 설명까지 더하기
역할들 = ("solution", "problem", "both", "unused", "broken", "solution?")     # 마지막은 사람이 해설지 자리에 더 넣은 것
남길말 = ("끝:", "멈춤:", "못 만듦:", "죽음:", "work.zip", "진행을", "창구")     # 작업이 찍은 줄 가운데 기록에 옮길 것(그 밖에는 파일 이름이 섞일 수 있음)


# ── 값 ──
def 값읽기() -> dict:
    try:
        return json.loads(win32crypt.CryptUnprotectData(값파일.read_bytes(), None, None, None, 0)[1].decode("utf-8"))
    except FileNotFoundError:
        return {}


def 값쓰기(값: dict) -> None:
    자리.mkdir(parents=True, exist_ok=True)
    임시 = 값파일.with_suffix(".tmp")
    임시.write_bytes(win32crypt.CryptProtectData(json.dumps(값, ensure_ascii=False).encode("utf-8"), "", None, None, None, 0))
    os.replace(임시, 값파일)


def 적기(말: str) -> None:
    try:
        if 기록파일.exists() and 기록파일.stat().st_size > 500_000:
            os.replace(기록파일, 기록파일.with_name("기록 앞.txt"))
        with open(기록파일, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%m-%d %H:%M:%S} {말}\n")
    except OSError:
        pass


class 잠금:
    """하나만 돌게. 프로세스가 죽으면 윈도우가 푼다."""

    def __init__(self):
        자리.mkdir(parents=True, exist_ok=True)
        self.f = open(자리 / "잠금", "a+b")
        try:
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            self.잡음 = True
        except OSError:
            self.잡음 = False
            self.f.close()

    def 놓기(self) -> None:
        if self.잡음:
            self.f.seek(0)
            msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            self.f.close()
            self.잡음 = False


def 같이죽기():
    """이 프로세스가 어떻게 끝나든 띄운 작업까지 끝나게 묶는다. 돌려준 것을 들고 있어야 한다."""
    j = win32job.CreateJobObject(None, "")
    값 = win32job.QueryInformationJobObject(j, win32job.JobObjectExtendedLimitInformation)
    값["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(j, win32job.JobObjectExtendedLimitInformation, 값)
    win32job.AssignProcessToJobObject(j, win32api.GetCurrentProcess())
    return j


def 안재우기(켬: bool) -> None:
    """작업하는 동안만 PC 가 저절로 잠들지 않게 한다(화면은 꺼져도 됨)."""
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if 켬 else 0x80000000)


def 비우기(폴더: Path) -> None:
    for _ in range(20):                         # 막 죽은 프로세스가 파일을 잠깐 잡고 있을 수 있음
        shutil.rmtree(폴더, ignore_errors=True)
        if not 폴더.exists():
            return
        time.sleep(0.25)
    적기("작업 폴더를 못 비움")


def 살피기(v, base: str) -> dict | None:
    """창구가 준 작업이 약속대로면 쓸 칸만 골라 준다."""
    if not isinstance(v, dict) or not isinstance(v.get("files"), dict):
        return None
    f = {k: v["files"].get(k) for k in ("solution", "problem")}
    맞음 = (all(isinstance(v.get(k), str) for k in ("job", "key")) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", v["job"])
          and re.fullmatch(r"[\x21-\x7e]+", v["key"]) and f["solution"] in 꼴들 and f["problem"] in (*꼴들, None) and v.get("mode") in 방식들)
    if not 맞음:
        return None
    이름, 역할 = (v.get(k) if isinstance(v.get(k), dict) else {} for k in ("names", "roles"))      # 옛 창구는 안 보냄
    return {"job": v["job"], "key": v["key"], "base": base, "files": f, "title": str(v.get("title") or ""), "mode": v["mode"],
            "names": {k: str(이름.get(k) or "")[:200] for k in f}, "roles": {k: 역할[k] for k in f if 역할.get(k) in 역할들}}


class 일꾼:
    def __init__(self, 값: dict):
        self.값 = 값
        self.문 = 맡는곳(값["창구"], 값["열쇠"], 값["이름"])
        self.일 = self.p = self.읽기 = None
        self.끝말 = self.앞말 = ""
        비우기(작업뿌리)                           # 앞서 죽으면서 남긴 것. 자료는 창구의 work.zip 에 있음

    @property
    def 번호(self):
        return self.일["job"] if self.일 else None

    def 말(self, 글: str) -> None:
        """같은 말은 한 번만 적는다(PC 가 밤새 인터넷이 끊겨도 기록이 안 불어남)."""
        if 글 != self.앞말:
            적기(글)
            self.앞말 = 글

    def 시작(self, 일: dict) -> None:
        곳 = 작업뿌리 / 일["job"]
        곳.mkdir(parents=True)
        환경 = {k: v for k, v in os.environ.items() if not k.upper().startswith(("ANTHROPIC_", "MATHMETRY_"))}
        환경.update(MATHMETRY_HUB_URL=self.값["허브"], MATHMETRY_HUB_TOKEN=self.값["토큰"], TEMP=str(곳), TMP=str(곳))
        파이썬 = Path(sys.executable).with_name("python.exe")
        self.p = subprocess.Popen([str(파이썬), "-I", "-B", "-X", "utf8", str(여기 / "돌리기.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=환경, cwd=곳.parent, creationflags=subprocess.CREATE_NO_WINDOW)
        self.일, self.끝말 = 일, ""
        self.읽기 = threading.Thread(target=self.옮겨적기, args=(self.p.stdout, 일["job"][:8]), daemon=True)
        self.읽기.start()
        안재우기(True)
        적기(f"{일['job'][:8]} 시작 {일['mode']}")
        try:
            self.p.stdin.write(json.dumps(dict(일, 자리=str(곳))).encode("utf-8"))
            self.p.stdin.close()
        except OSError:                          # 뜨자마자 죽음: 다음 바퀴에서 거둔다
            pass

    def 옮겨적기(self, 줄들, 앞: str) -> None:
        for b in 줄들:
            글 = b.decode("utf-8", "replace").strip()
            if 글.startswith(남길말):
                self.끝말 = 글
                적기(f"{앞} {글[:300]}")

    def 거두기(self, 죽이기: bool = False) -> int:
        """끝난(또는 멈추라고 한) 작업을 치우고 끝 코드를 돌려준다."""
        일, p = self.일, self.p
        if 죽이기:
            p.kill()
        코드 = p.wait()
        self.읽기.join(5)
        곳 = 작업뿌리 / 일["job"]
        if 코드 == 1 and not 죽이기 and self.끝말.startswith("죽음:"):      # 엔진 오류. 다시 해도 같을 것이라 바로 알린다
            try:
                값 = json.loads((곳 / "진행.json").read_text("utf-8"))
            except (OSError, ValueError):
                값 = {"done": 0, "total": 0, "warnings": [], "notice": "", "remaining_usd": None}
            try:
                창구(일["base"], 일["job"], 일["key"]).알리기(dict(값, state="failed", error="memory" if "MemoryError" in self.끝말 else "crashed"))
            except (끊김, 안닿음) as e:
                적기(str(e))
        elif 코드:                                                  # 밖에서 죽음(PC 를 끄는 중 같은 것). 창구가 다시 맡긴다
            적기(f"{일['job'][:8]} 끊김 {코드}")
        비우기(곳)
        self.일 = self.p = None
        안재우기(False)
        return 코드

    def 묻기(self) -> None:
        v = self.문.묻기(self.번호)
        self.말("창구에 이어짐")
        if self.일:
            if v.get("stop"):
                적기(f"{self.번호[:8]} 멈춤")
                self.거두기(죽이기=True)
            return
        if v.get("job"):
            일 = 살피기(v["job"], self.값["창구"])
            self.시작(일) if 일 else 적기("모르는 꼴의 작업")

    def 돌기(self) -> None:
        다음 = 0.0
        while not 끄기표시.exists():
            try:
                if self.p and self.p.poll() is not None:
                    다음 = 0.0 if self.거두기() == 0 else time.monotonic() + 물음초
                if time.monotonic() >= 다음:
                    다음 = time.monotonic() + 물음초
                    self.묻기()
            except (끊김, 안닿음) as e:
                self.말(str(e))
            except Exception as e:  # noqa: BLE001  한 바퀴가 틀어져도 계속 묻는다
                self.말(f"일꾼 오류 {type(e).__name__}")
            time.sleep(min(1.0, 물음초))
        하던것 = self.번호
        if self.일:
            self.거두기(죽이기=True)
        try:
            self.문.놓기(하던것)
        except (끊김, 안닿음) as e:
            적기(str(e))
        적기("꺼짐")
        끄기표시.unlink(missing_ok=True)


def main() -> int:
    문 = 잠금()
    if not 문.잡음:
        return 3                                 # 이미 돌고 있음
    try:
        값 = 값읽기()
    except Exception as e:  # noqa: BLE001  다른 계정에서 감쌌거나 깨진 파일
        값 = {}
        적기(f"값을 못 풂 {type(e).__name__}")
    if not all(값.get(k) for k in ("창구", "허브", "토큰", "열쇠", "이름")):
        적기("값이 없음 · PC설치.py 값")
        return 2
    끄기표시.unlink(missing_ok=True)
    묶임 = 같이죽기()  # noqa: F841
    적기("켜짐")
    일꾼(값).돌기()
    문.놓기()
    return 0


if __name__ == "__main__":
    sys.exit(main())
