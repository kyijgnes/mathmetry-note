# -*- coding: utf-8 -*-
"""시험용 가짜 창구: PC 가 묻는 길과 일꾼이 부르는 길(파일 받기·올리기·진행)을 약속대로 받고 적어 둔다."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

받을것 = ("note.goodnotes", "note.pdf", "work.zip")
PC열쇠 = "p" * 64
상태들 = ("reading", "writing", "building", "done", "failed", "limit", "stopped")


class 가짜창구:
    def __init__(self, 열쇠: str = "k1"):
        self.열쇠, self.파일, self.소식, self.탈, self.차례 = 열쇠, {}, [], [], []
        self.맡길것, self.물음, self.놓음, self.조각들, self.멈추라 = [], [], [], {}, False
        self.지움 = False                       # 참이면 작업이 지워진 것처럼 404
        self.줄 = threading.Condition()
        창 = self

        class 손(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def 답(self, 번호, b=b"{}"):
                self.send_response(번호)
                self.send_header("content-length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def 갈래(self):
                길 = unquote(urlsplit(self.path).path).split("/")          # "", worker, jobs, <job>, files|progress, <이름>
                if self.headers.get("authorization") != "Bearer " + 창.열쇠:
                    self.답(401)
                    return None
                if 길[1:3] != ["worker", "jobs"] or len(길) < 5 or 창.지움:
                    self.답(404)
                    return None
                return 길[4:]

            def do_GET(self):
                길 = self.갈래()
                if 길:
                    b = 창.파일.get(길[1])
                    self.답(200, b) if b is not None else self.답(404)

            def do_PUT(self):
                b = self.rfile.read(int(self.headers["content-length"]))
                길 = self.갈래()
                if 길:
                    if 길[0] != "files" or 길[1] not in 받을것:
                        창.탈.append(self.path)
                    q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
                    칸 = 창.조각들.setdefault((길[1], q["rev"]), {})
                    칸[int(q["part"])] = b
                    if len(b) > 25 << 20:
                        창.탈.append("조각이 큼")
                    with 창.줄:
                        if len(칸) == int(q["of"]):
                            창.파일[길[1]] = b"".join(칸[i] for i in sorted(칸))
                            창.차례.append(길[1])
                    self.답(200)

            def do_POST(self):
                v = json.loads(self.rfile.read(int(self.headers["content-length"])))
                if self.path in ("/pc/next", "/pc/release"):
                    return self.묻는답(v)
                길 = self.갈래()
                if 길:
                    if 길 != ["progress"] or set(v) - {"roles", "title"} != {"state", "done", "total", "warnings", "notice", "remaining_usd", "error"} \
                            or v["state"] not in 상태들:
                        창.탈.append([self.path, v])
                    with 창.줄:
                        창.소식.append(v)
                        창.차례.append(v["state"])
                        창.줄.notify_all()
                    self.답(200)

            def 묻는답(self, v):
                if self.headers.get("authorization") != "Bearer " + PC열쇠:
                    return self.답(404)
                with 창.줄:
                    if self.path == "/pc/release":
                        창.놓음.append(v["job"])
                        답 = {"ok": True}
                    else:
                        답 = {"job": 창.맡길것.pop(0) if 창.맡길것 and not v["job"] else None, "stop": bool(v["job"]) and (창.멈추라 or 창.지움)}
                    창.물음.append((v["job"], bool(답.get("job"))))
                    창.줄.notify_all()
                self.답(200, json.dumps(답).encode("utf-8"))

        self.서버 = ThreadingHTTPServer(("127.0.0.1", 0), 손)
        self.주소 = f"http://127.0.0.1:{self.서버.server_address[1]}"
        threading.Thread(target=self.서버.serve_forever, daemon=True).start()

    def 기다리기(self, 맞나, 초: float = 120) -> dict:
        """맞는 소식이 올 때까지."""
        with self.줄:
            if not self.줄.wait_for(lambda: any(map(맞나, self.소식)), 초):
                raise TimeoutError(f"소식이 안 옴: {self.소식[-3:]}")
            return next(filter(맞나, self.소식))

    def 쉬나(self, 초: float = 60) -> None:
        """PC 가 하던 것 없이 다시 물을 때까지(맡긴 것이 다 끝남)."""
        with self.줄:
            self.물음.clear()
            if not self.줄.wait_for(lambda: not self.맡길것 and self.물음 and self.물음[-1] == (None, False), 초):
                raise TimeoutError(f"일이 안 끝남: {self.물음[-3:]}")

    def 닫기(self):
        self.서버.shutdown()
        self.서버.server_close()
