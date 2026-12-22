# -*- coding: utf-8 -*-
r"""PC 일꾼을 설치하고 켜고 끈다. 묶음(고정 사본) 안의 이 파일을 부른다. 관리자 권한은 필요 없다.

    python PC설치.py 준비     파이썬 사본(`파이썬\`)을 만들고 꾸러미를 넣는다.
    python PC설치.py 켜기     로그인하면 저절로 켜지게 등록하고 지금 켠다
    python PC설치.py 끄기     등록을 지우고 끈다. 하던 작업은 기다림으로 돌아간다
    python PC설치.py 상태     등록·도는 중·마지막 기록
"""
from __future__ import annotations

import getpass
import hashlib
import json
import re
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

여기 = Path(__file__).resolve().parent
sys.path.insert(0, str(여기))

작업이름 = "Mathmetry PC 일꾼"


def 등록글(파이썬: Path, 일꾼파일: Path, 누구: str, 로그인때: bool = True) -> str:
    """작업 스케줄러 등록. 로그인 때 켜고, 5분마다 다시 불러 죽어 있으면 살린다(도는 중이면 새로 안 띄움)."""
    로그인 = f"<LogonTrigger><Enabled>true</Enabled><UserId>{escape(누구)}</UserId></LogonTrigger>" if 로그인때 else ""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers>{로그인}<TimeTrigger><StartBoundary>2026-01-01T00:00:00</StartBoundary><Enabled>true</Enabled>
<Repetition><Interval>PT5M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition></TimeTrigger></Triggers>
<Principals><Principal id="Author"><UserId>{escape(누구)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><ExecutionTimeLimit>PT0S</ExecutionTimeLimit></Settings>
<Actions Context="Author"><Exec><Command>{escape(str(파이썬))}</Command><Arguments>-I -B -X utf8 "{escape(str(일꾼파일))}"</Arguments>
<WorkingDirectory>{escape(str(일꾼파일.parent))}</WorkingDirectory></Exec></Actions>
</Task>"""


def 스케줄러(*인자) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *인자], capture_output=True)


def 자리() -> Path:
    return 여기.parent.parent


def 준비() -> None:
    곳 = 자리() / "파이썬"
    if not (곳 / "Scripts" / "python.exe").exists():
        subprocess.run([sys.executable, "-m", "venv", str(곳)], check=True)
    subprocess.run([str(곳 / "Scripts" / "python.exe"), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--only-binary=:all:",
                    "-r", str(여기.parent / "requirements.txt")], check=True)
    print("준비됨")


def 주소묻기(말: str, 앞: str) -> str:
    while True:
        v = (input(f"{말}{f' (그대로면 엔터: {앞})' if 앞 else ''}: ").strip() or 앞).rstrip("/")
        if re.fullmatch(r"https://[^/\s]+|http://(127\.0\.0\.1|localhost)(:\d+)?", v):
            return v
        print("https:// 로 시작하고 끝에 다른 길이 없는 주소")


def 값() -> None:
    import PC일꾼 as W
    try:
        앞 = W.값읽기()
    except Exception:  # noqa: BLE001  못 푸는 파일이면 새로 만든다
        앞 = {}
    새 = {"창구": 주소묻기("창구 주소", 앞.get("창구", "")), "허브": 주소묻기("허브 주소", 앞.get("허브", ""))}
    새["토큰"] = getpass.getpass("허브 토큰(화면에 안 보임" + (", 그대로면 엔터" if 앞.get("토큰") else "") + "): ").strip() or 앞.get("토큰", "")
    if not 새["토큰"]:
        sys.exit("토큰이 없음")
    새["열쇠"] = 앞.get("열쇠") if 앞.get("열쇠") and "--새열쇠" not in sys.argv else secrets.token_hex(32)
    새["이름"] = 앞.get("이름") or secrets.token_hex(8)
    W.값쓰기(새)
    print("묶어 둠. 창구 폴더에서 `npx wrangler secret put PC_KEY_HASH` 를 부르고 아래 줄을 붙여 넣기(해시라 보여도 됨)")
    print(hashlib.sha256(새["열쇠"].encode()).hexdigest())


def 확인() -> bool:
    import PC일꾼 as W
    from 창구 import 끊김, 맡는곳, 안닿음
    v = W.값읽기()
    if not v:
        print("값이 없음 · 값 부터")
        return False
    됨 = True
    if not 도는중():                             # 도는 중에 부르면 화면에 잠깐 꺼진 것으로 보인다
        try:
            맡는곳(v["창구"], v["열쇠"], v["이름"]).놓기(None)
            print("창구: 이 PC 를 알아봄")
        except (끊김, 안닿음) as e:
            됨 = False
            print("창구:", e)
    try:
        req = urllib.request.Request(v["허브"] + "/v1/hub/me", headers={"authorization": "Bearer " + v["토큰"], "user-agent": "mathmetry-note-worker"})
        with urllib.request.urlopen(req, timeout=20) as r:
            b = json.loads(r.read())
        print(f"허브: {b.get('status')} · 남은 한도 {b.get('remaining_usd')}달러")
    except (OSError, ValueError) as e:
        됨 = False
        print("허브:", f"거절함({e.code})" if isinstance(e, urllib.error.HTTPError) else f"못 닿음({type(e).__name__})")
    return 됨


def 도는중() -> bool:
    import PC일꾼 as W
    문 = W.잠금()
    잡음 = 문.잡음
    문.놓기()
    return not 잡음


def 켜기() -> None:
    import win32api
    import PC일꾼 as W
    파이썬 = 자리() / "파이썬" / "Scripts" / "pythonw.exe"
    if not 파이썬.exists():
        sys.exit("파이썬 사본이 없음 · 준비 부터")
    if not W.값읽기():
        sys.exit("값이 없음 · 값 부터")
    W.끄기표시.unlink(missing_ok=True)
    누구 = win32api.GetUserNameEx(2)              # PC이름\계정
    for 로그인때 in (True, False):                 # 로그인 방아쇠를 막아 둔 PC 면 5분마다 부르는 것만으로 켠다
        with tempfile.TemporaryDirectory() as d:
            x = Path(d) / "등록.xml"
            x.write_text(등록글(파이썬, 여기 / "PC일꾼.py", 누구, 로그인때), "utf-16")
            r = 스케줄러("/Create", "/TN", 작업이름, "/XML", str(x), "/F")
        if r.returncode == 0:
            break
    else:
        sys.exit("등록 못 함 · " + r.stderr.decode("mbcs", "replace").strip())
    스케줄러("/Run", "/TN", 작업이름)
    for _ in range(20):
        if 도는중():
            print("켜짐 · 로그인하면 저절로 켜짐" if 로그인때 else "켜짐 · 로그인하고 5분 안에 저절로 켜짐")
            return
        time.sleep(1)
    sys.exit("등록은 했지만 안 켜짐 · 상태 로 기록 보기")


def 끄기() -> None:
    import PC일꾼 as W
    스케줄러("/Change", "/TN", 작업이름, "/DISABLE")
    if 도는중():
        W.끄기표시.write_text("", "utf-8")
        for _ in range(90):
            if not 도는중():
                break
            time.sleep(1)
        else:
            스케줄러("/End", "/TN", 작업이름)
    스케줄러("/Delete", "/TN", 작업이름, "/F")
    W.끄기표시.unlink(missing_ok=True)
    print("아직 안 꺼짐 · 작업 관리자에서 끝내기" if 도는중() else "꺼짐")


def 상태() -> None:
    import PC일꾼 as W
    print("등록:", "됨" if 스케줄러("/Query", "/TN", 작업이름).returncode == 0 else "안 됨")
    print("지금:", "도는 중" if 도는중() else "꺼짐")
    if W.기록파일.exists():
        print(*W.기록파일.read_text("utf-8").splitlines()[-8:], sep="\n")


명령들 = {f.__name__: f for f in (준비, 값, 확인, 켜기, 끄기, 상태)}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in 명령들:
        sys.exit(__doc__)
    if 명령들[sys.argv[1]]() is False:
        sys.exit(1)
