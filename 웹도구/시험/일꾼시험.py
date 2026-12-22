# -*- coding: utf-8 -*-
"""PC 일꾼 시험: 진짜 일꾼(`PC일꾼.py`)을 띄우고 가짜 허브·가짜 창구로 끝까지 돌린다. 클로드는 부르지 않는다.

    python -X utf8 시험/일꾼시험.py              # 시험마다 새 프로세스로 넷씩 나란히
    python -X utf8 시험/일꾼시험.py 일꾼시험.<이름>    # 하나만
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

여기 = Path(__file__).resolve().parent
뿌리 = 여기.parent
sys.path.insert(0, str(여기))
from 가짜창구 import PC열쇠, 가짜창구  # noqa: E402
from 가짜허브 import 가짜허브, 토큰  # noqa: E402

예시 = 뿌리 / "예시"
끝난상태 = ("done", "failed", "limit", "stopped")
의심한말 = "원본은 (1, 2; 3, 4), 맞는지 확인"                 # 가짜 허브가 2번에 다는 것(행렬이 글로 바뀌어 옴)


def 끝났나(v):
    return v["state"] in 끝난상태


class 일꾼시험(unittest.TestCase):
    def setUp(self):
        self.임시 = tempfile.TemporaryDirectory(prefix="일꾼 시험 ")
        self.addCleanup(self.임시.cleanup)

    def 차리기(self, 해설="스무 문항 해설지.hwpx", 문제="스무 문항 문제지.hwpx", **허브값):
        self.허브, self.창 = 가짜허브(**허브값), 가짜창구()
        self.addCleanup(self.허브.닫기)
        self.addCleanup(self.창.닫기)
        self.꼴 = {"solution": 해설.rsplit(".", 1)[1], "problem": 문제.rsplit(".", 1)[1] if 문제 else None}
        self.창.파일["solution"] = (예시 / 해설).read_bytes()
        if 문제:
            self.창.파일["problem"] = (예시 / 문제).read_bytes()
        self.켜기()

    @property
    def 자리(self):
        return Path(self.임시.name) / "자리"

    def 환경(self, **더):
        return dict(os.environ, MATHMETRY_PC=str(self.자리), MATHMETRY_POLL_S="0.3", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **더)

    def 파이썬(self, 글, *인자):
        """일꾼 폴더에서 짧은 글을 돌린다."""
        p = subprocess.run([sys.executable, "-c", 글, *인자], env=self.환경(), cwd=뿌리 / "일꾼", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def 켜기(self, **값):
        if getattr(self, "일꾼", None):                              # 앞서 켠 것이 잠금을 쥐고 있으면 새것이 안 돎
            self.죽이기()
        값 = {"창구": self.창.주소, "허브": self.허브.주소, "토큰": 토큰, "열쇠": PC열쇠, "이름": "1" * 16, **값}
        self.파이썬("import json, sys, PC일꾼 as W; W.값쓰기(json.loads(sys.argv[1])); assert W.값읽기() == json.loads(sys.argv[1])", json.dumps(값))
        self.일꾼 = p = subprocess.Popen([sys.executable, str(뿌리 / "일꾼" / "PC일꾼.py")], env=self.환경())
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait()))

    def 죽이기(self):
        """일꾼만 죽인다. 띄운 작업까지 같이 죽어야 한다."""
        self.일꾼.kill()
        self.일꾼.wait()

    def 기록(self):
        return (self.자리 / "기록.txt").read_text("utf-8")

    def 부르기(self, **더):
        with self.창.줄:
            self.창.맡길것.append({"job": "j1", "key": self.창.열쇠, "files": self.꼴, "title": "예시 / 비밀이름", "mode": "explain", **더})

    def 쉬나(self, 초=60):
        self.창.쉬나(초)

    def 끝까지(self, **더):
        self.부르기(**더)
        v = self.창.기다리기(끝났나)
        self.쉬나()
        self.assertEqual(self.창.소식[-1], v)                       # 끝 상태 뒤에 다른 소식이 없음
        self.assertEqual((self.창.탈, self.허브.이상한것), ([], []))
        return v

    def 결과보기(self, 쪽수):
        import pymupdf
        with pymupdf.open(stream=self.창.파일["note.pdf"], filetype="pdf") as d:
            self.assertEqual(len(d), 쪽수)
        with zipfile.ZipFile(io.BytesIO(self.창.파일["note.goodnotes"])) as z:
            self.assertIn("index.events.pb", z.namelist())

    def test_끝까지_돌고_진행을_알림(self):
        self.차리기()
        v = self.끝까지()
        self.assertEqual((v["state"], v["done"], v["total"], v["error"], v["remaining_usd"]), ("done", 21, 21, "", 86.5))
        쓰기 = [x["done"] for x in self.창.소식 if x["state"] == "writing"]
        self.assertEqual(쓰기, sorted(쓰기))
        self.assertGreater(len(set(쓰기)), 1)
        self.assertEqual(self.창.차례[-4:], ["note.goodnotes", "note.pdf", "work.zip", "done"])
        self.결과보기(21)
        self.assertEqual(sorted(self.허브.쓴문항), list(range(1, 22)))
        self.assertEqual(list((self.자리 / "일").iterdir()), [])                 # 올린 파일을 이 PC 에 안 남김
        글 = self.기록()
        self.assertIn("j1 끝: done", 글)
        for x in ("비밀이름", self.창.주소, self.허브.주소, 토큰, PC열쇠, self.임시.name):
            self.assertNotIn(x, 글)
        self.assertNotIn(토큰.encode(), (self.자리 / "값.dat").read_bytes())

    def test_스캔_PDF_도_설명_붙은_풀이까지(self):
        self.차리기("예시 스캔 해설지.pdf", "")
        v = self.끝까지()
        self.assertEqual((v["state"], v["total"]), ("done", 3))
        self.assertEqual(dict(self.허브.센것), {"파일가리기": 1, "판독": 1, "손풀이짓기": 3})
        self.assertIn("문제지 없이", v["notice"])
        self.결과보기(3)
        with zipfile.ZipFile(io.BytesIO(self.창.파일["work.zip"])) as z:
            대본 = [json.loads(z.read(n)) for n in z.namelist() if "/대본/" in n]
        self.assertEqual(len(대본), 3)
        self.assertTrue(all(any(x.get("덧") or x.get("까닭") for x in d["줄"]) for d in 대본))      # 해설에 없던 설명이 붙음

    def test_원본이_틀려_보이면_확인할_곳에_남음(self):
        self.차리기("예시 스캔 해설지.pdf", "")
        v = self.끝까지()
        self.assertIn({"item": "2", "text": 의심한말}, v["warnings"])

    def test_그대로_hwpx_는_클로드를_안_부름(self):
        self.차리기()
        v = self.끝까지(mode="copy")
        self.assertEqual((v["state"], v["total"], v["warnings"], v["error"]), ("done", 21, [], ""))
        self.assertEqual(sum(self.허브.센것.values()), 0)
        self.결과보기(21)

    def test_그대로_PDF_는_읽기만_하고_설명을_안_붙임(self):
        for 해설 in ("예시 스캔 해설지.pdf", "예시 해설지.pdf"):
            with self.subTest(해설):
                self.차리기(해설, "")
                v = self.끝까지(mode="copy")
                self.assertEqual((v["state"], v["total"], v["notice"]), ("done", 3, ""))
                self.assertEqual(set(self.허브.센것), {"손필기판독"} | ({"파일가리기"} if "스캔" in 해설 else set()))
                self.assertIn({"item": "2", "text": 의심한말}, v["warnings"])
                self.결과보기(3)

    def test_거꾸로_넣어도_해설지를_찾음(self):
        for 길 in ("copy", "explain"):
            with self.subTest(길):
                self.차리기("스무 문항 문제지.hwpx", "스무 문항 해설지.hwpx")
                v = self.끝까지(mode=길, names={"solution": "첫째.hwpx", "problem": "둘째 / 것.hwpx"})
                self.assertEqual((v["state"], v["done"], v["total"]), ("done", 21, 21))
                알린 = [x for x in self.창.소식 if "roles" in x]
                self.assertEqual([(x["roles"], x["title"]) for x in 알린], [({"solution": "problem", "problem": "solution"}, "둘째 / 것")])
                self.assertEqual(sum(self.허브.센것.values()), 0 if 길 == "copy" else 21)      # 가리는 데는 안 부름
                self.결과보기(21)

    def test_문제지만_넣으면_돈_들기_전에_멈추고_해설지를_더하면_이어_감(self):
        for 길 in ("copy", "explain"):
            with self.subTest(길):
                self.차리기("스무 문항 문제지.hwpx", "")
                v = self.끝까지(mode=길)
                self.assertEqual((v["state"], v["error"], v["roles"]), ("stopped", "need_solution", {"solution": "problem"}))
                self.assertEqual((sum(self.허브.센것.values()), "work.zip" in self.창.파일), (0, False))
                self.창.파일["problem"] = (예시 / "스무 문항 해설지.hwpx").read_bytes()
                self.꼴 = {"solution": "hwpx", "problem": "hwpx"}
                self.창.소식.clear()
                v = self.끝까지(mode=길, roles={"solution": "problem", "problem": "solution?"})
                self.assertEqual((v["state"], v["total"]), ("done", 21))
                self.결과보기(21)

    def test_모르는_스캔은_고르게_하고_고른_대로_만듦(self):
        for 길 in ("copy", "explain"):
            with self.subTest(길):
                self.차리기("예시 스캔 해설지.pdf", "")
                v = self.끝까지(mode=길, names={"solution": "흐린 것.pdf"})
                self.assertEqual((v["state"], v["error"], v["roles"]), ("stopped", "choose", {"solution": ""}))
                self.assertEqual(dict(self.허브.센것), {"파일가리기": 1})
                self.창.소식.clear()
                v = self.끝까지(mode=길, names={"solution": "흐린 것.pdf"}, roles={"solution": "solution"})
                self.assertEqual((v["state"], v["total"], self.허브.센것["파일가리기"]), ("done", 3, 1))      # 다시 안 물음

    def test_끊긴_뒤_다시_부르면_남은_문항만(self):
        self.차리기(늦음=0.4)
        self.부르기()
        n = self.창.기다리기(lambda x: x["state"] == "writing" and x["done"] >= 5)["done"]
        self.assertEqual(self.파이썬("import PC일꾼 as W; print(W.main())").strip(), "3")      # 하나 더 켜도 하나만 돔
        self.죽이기()
        앞 = len(self.허브.쓴문항)
        time.sleep(1)
        with zipfile.ZipFile(io.BytesIO(self.창.파일["work.zip"])) as z:
            담긴 = {int(x.rsplit("/q", 1)[1][:3]) for x in z.namelist() if "/대본/" in x}
        self.assertGreaterEqual(len(담긴), n)                         # 알린 수만큼은 담겨 있음
        time.sleep(1.5)
        self.assertLessEqual(len(self.허브.쓴문항) - 앞, 8)             # 띄운 작업도 같이 죽어 새 호출이 없음(떠 있던 것뿐)
        self.허브.쓴문항.clear()
        self.허브.늦음 = 0
        self.창.소식.clear()
        self.assertTrue(list((self.자리 / "일").iterdir()))
        self.켜기()
        self.assertEqual(self.끝까지()["state"], "done")
        self.assertEqual(sorted(self.허브.쓴문항), sorted(set(range(1, 22)) - 담긴))
        self.결과보기(21)

    def test_한도가_차면_limit_늘린_뒤_이어서(self):
        self.차리기(막기=(6, 402, "hub_limit_reached"))
        self.허브.남은 = 0
        v = self.끝까지()
        self.assertEqual((v["state"], v["error"], v["remaining_usd"], v["done"] < 21), ("limit", "limit", 0, True))
        self.assertEqual(len(self.허브.쓴문항), 6)
        self.assertNotIn("note.pdf", self.창.파일)
        self.허브.막기, self.허브.남은 = None, 50
        self.창.소식.clear()
        self.assertEqual(self.끝까지()["state"], "done")
        self.assertEqual(sorted(self.허브.쓴문항), list(range(1, 22)))      # 두 번 쓴 문항이 없음

    def test_허브에서_멈추면_stopped(self):
        self.차리기(막기=(3, 403, "hub_paused"))
        v = self.끝까지()
        self.assertEqual((v["state"], v["error"]), ("stopped", "paused"))

    def test_하루_전체_한도는_daily_cap(self):
        self.차리기(막기=(0, 429, "hub_daily_cap"))
        v = self.끝까지()
        self.assertEqual((v["state"], v["error"]), ("failed", "daily_cap"))

    def test_한_문항을_못_써도_노트는_나옴(self):
        self.차리기(못쓸문항=[4])
        v = self.끝까지()
        self.assertEqual(v["state"], "done")
        self.assertIn("4", [x["item"] for x in v["warnings"]])
        self.assertEqual(self.허브.쓴문항.count(4), 2)                 # 한 번 더 해 본 뒤 포기

    def test_작업이_지워지면_새_호출을_멈춤(self):
        self.차리기(늦음=0.3)
        self.부르기()
        self.창.기다리기(lambda x: x["state"] == "writing" and x["done"] >= 3)
        self.창.지움 = True
        self.쉬나()
        self.assertLess(len(self.허브.쓴문항), 21)
        self.assertNotIn("note.pdf", self.창.파일)

    def test_못_여는_파일과_틀린_부름(self):
        self.차리기()
        self.창.파일["solution"] = b"PK garbage"
        v = self.끝까지()
        self.assertEqual((v["state"], v["error"]), ("failed", "bad_file"))
        self.창.소식.clear()
        for 틀림 in ({"job": "../x"}, {"mode": "other"}, {"files": {"solution": "exe", "problem": None}}):
            self.부르기(**틀림)
            self.쉬나()
        self.assertEqual(self.창.소식, [])
        self.assertIn("모르는 꼴의 작업", self.기록())
        del self.창.파일["solution"]
        self.assertEqual(self.끝까지()["error"], "no_file")

    def test_끄라면_하던_것을_내려놓고_꺼짐(self):
        self.차리기(늦음=0.4)
        self.부르기()
        self.창.기다리기(lambda x: x["state"] == "writing" and x["done"] >= 3)
        (self.자리 / "끄기").write_text("", "utf-8")
        self.assertEqual(self.일꾼.wait(30), 0)
        self.assertEqual(self.창.놓음, ["j1"])
        self.assertFalse(any(map(끝났나, self.창.소식)))              # 실패로 알리지 않음
        self.assertEqual(list((self.자리 / "일").iterdir()), [])
        self.assertFalse((self.자리 / "끄기").exists())

    def test_작업만_죽으면_실패로_안_알리고_다시_물음(self):
        self.차리기(늦음=0.4)
        self.부르기()
        self.창.기다리기(lambda x: x["state"] == "writing" and x["done"] >= 3)
        자식 = subprocess.run(["powershell", "-NoProfile", "-Command", f"$a = Get-CimInstance Win32_Process; $w = @({self.일꾼.pid}) + ($a | Where-Object ParentProcessId -eq {self.일꾼.pid}).ProcessId; "      # venv 파이썬은 한 단 더 띄움
                               "($a | Where-Object { $_.ParentProcessId -in $w -and $_.CommandLine -like '*돌리기.py*' }).ProcessId"],
                            capture_output=True, text=True).stdout.split()
        self.assertEqual(len(자식), 1)
        subprocess.run(["taskkill", "/F", "/PID", 자식[0]], capture_output=True)
        self.쉬나()
        self.assertFalse(any(map(끝났나, self.창.소식)))
        self.assertEqual(self.끝까지()["state"], "done")

    def test_창구가_안_닿아도_계속_묻고_열쇠가_틀리면_기록(self):
        self.차리기()
        self.쉬나()
        self.죽이기()
        self.켜기(열쇠="x" * 64)
        끝 = time.monotonic() + 20
        while "열쇠를 모름" not in self.기록():
            self.assertLess(time.monotonic(), 끝)
            time.sleep(0.2)
        time.sleep(1)
        self.assertEqual(self.기록().count("열쇠를 모름"), 1)          # 같은 말로 기록을 안 불림
        self.assertIsNone(self.일꾼.poll())

    def test_큰_파일은_나눠_올림(self):
        self.차리기()
        self.파이썬("""
import os, sys
from 창구 import 창구
with open(sys.argv[2], 'wb') as f: f.write(os.urandom(30 << 20))
창구(sys.argv[1], 'j1', 'k1').올리기('work.zip', sys.argv[2])
창구(sys.argv[1], 'j1', 'k1').받기('work.zip', sys.argv[2] + '.2')
assert open(sys.argv[2], 'rb').read() == open(sys.argv[2] + '.2', 'rb').read()
""", self.창.주소, str(Path(self.임시.name) / "큰.zip"))
        self.assertEqual((len(self.창.조각들), self.창.탈), (1, []))


class 설치시험(unittest.TestCase):
    def test_등록글이_맞는_꼴(self):
        import xml.dom.minidom as D
        sys.path.insert(0, str(뿌리 / "일꾼"))
        import PC설치 as S
        for 로그인 in (True, False):
            글 = S.등록글(Path("Z:/가 & 나/pythonw.exe"), Path("Z:/가 & 나/PC일꾼.py"), "PC\\나", 로그인)
            d = D.parseString(글.encode("utf-16"))
            self.assertEqual(len(d.getElementsByTagName("LogonTrigger")), int(로그인))
            self.assertEqual(d.getElementsByTagName("Command")[0].firstChild.data, str(Path("Z:/가 & 나/pythonw.exe")))
            self.assertEqual(d.getElementsByTagName("ExecutionTimeLimit")[0].firstChild.data, "PT0S")


def 나란히() -> int:
    이름들 = [f"{c.__name__}.{n}" for c in (일꾼시험, 설치시험) for n in unittest.TestLoader().getTestCaseNames(c)]
    with ThreadPoolExecutor(4) as ex:
        끝난 = list(ex.map(lambda n: subprocess.run([sys.executable, "-X", "utf8", "-B", __file__, n], capture_output=True,
                                                  text=True, encoding="utf-8", errors="replace"), 이름들))
    탈 = [(n, p) for n, p in zip(이름들, 끝난) if p.returncode]
    for n, p in 탈:
        print(f"── {n}\n{p.stdout[-1500:]}\n{p.stderr[-3000:]}")
    print(f"일꾼 시험 {len(이름들)}개 · 통과 {len(이름들) - len(탈)} · 건너뜀 {sum('skipped=' in p.stderr for p in 끝난)} · 탈 {len(탈)}")
    return bool(탈)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        unittest.main(verbosity=2)
    sys.exit(나란히())
