# -*- coding: utf-8 -*-
"""시험용 가짜 허브: `/v1/messages` 를 진짜와 같은 스트림(SSE)으로 답한다. 답은 용도(`x-mm-use`)와 요청 글을 보고 고른다.

지어낸 예시 문항만 안다. 문항이 셋보다 많으면 셋을 되풀이한 것으로 본다(4번 = 1번 꼴).
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

여기 = Path(__file__).resolve().parent
토큰 = "시험".encode().hex()
첫줄 = {1: 1, 2: 5, 3: 8}                          # 예시 해설지에서 문항이 시작하는 줄 번호(대본의 `원문` 이 가리키는 값)
줄수 = {1: 4, 2: 3, 3: 6}
요소칸 = {"점": [], "수": [], "식": "", "글": "", "자리말": "", "점선": False, "화살": False, "채움": False, "닫힘": False,
       "칸": [], "머리행": False}
해설문항 = [
    {"no": "1", "answer": "③", "solution": "완전제곱식으로 고치면 $f(x)=(x-2)^{2}+3$ 이다.\n$(x-2)^{2}\\geq 0$ 이므로 $x=2$ 에서 최소이다.\n"
                                           "따라서 최솟값은 $f(2)=3$ 이다."},
    {"no": "2", "answer": "④", "solution": "$\\int_{0}^{2}\\left(3x^{2}+2x\\right)dx=\\left[x^{3}+x^{2}\\right]_{0}^{2}$\n$=8+4=12$"},
    {"no": "3", "answer": "③", "solution": "ㄱ. $a_{2}=\\frac{1}{2\\times 3}=\\frac{1}{6}$ 이므로 참이다.\n"
                                           "ㄴ. $a_{n}=\\frac{1}{n}-\\frac{1}{n+1}$ 이므로 $\\sum_{k=1}^{n}a_{k}=1-\\frac{1}{n+1}$ 이다.\n"
                                           "$n\\to\\infty$ 일 때 $1$ 로 수렴하므로 참이다.\n"
                                           "ㄷ. $na_{n}=\\frac{1}{n+1}$ 이고 $\\sum_{n=1}^{\\infty}\\frac{1}{n+1}$ 은 발산하므로 거짓이다.\n"
                                           "따라서 옳은 것은 ㄱ, ㄴ 이다."}]
문제문항 = [
    {"no": "1", "stem": "함수 $f(x)=x^{2}-4x+7$ 의 최솟값은?", "choices": ["$1$", "$2$", "$3$", "$4$", "$5$"]},
    {"no": "2", "stem": "정적분 $\\int_{0}^{2}\\left(3x^{2}+2x\\right)dx$ 의 값은?", "choices": ["$6$", "$8$", "$10$", "$12$", "$14$"]},
    {"no": "3", "stem": "수열 $a_{n}=\\frac{1}{n(n+1)}$ 에 대하여 옳은 것만을 〈보기〉에서 있는 대로 고른 것은?",
     "boxed": ["ㄱ. $a_{2}=\\frac{1}{6}$", "ㄴ. $\\sum_{n=1}^{\\infty}a_{n}=1$", "ㄷ. $\\sum_{n=1}^{\\infty}na_{n}$ 은 수렴한다."],
     "choices": ["ㄱ", "ㄴ", "ㄱ, ㄴ", "ㄴ, ㄷ", "ㄱ, ㄴ, ㄷ"]}]


의심글 = "원본은 $\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$, 맞는지 확인"


def _대본들() -> dict[int, dict]:
    d = json.loads((여기 / "예시 대본.json").read_text("utf-8"))
    for v in d.values():
        for g in v["그림"]:
            g["명세"]["요소"] = [{"꼴": e["꼴"], **요소칸, **e} for e in g["명세"]["요소"]]
            g["명세"] = json.dumps(g["명세"], ensure_ascii=False)
    return {int(k): v for k, v in d.items()}


대본들 = _대본들()


def 대본답(글: str) -> dict:
    """요청에 실린 해설 줄 id 로 예시 대본의 `원문` 을 옮긴다. 앞에 발문 줄이 더 있어도 뒤에서부터 맞춘다."""
    번호 = int(re.match(r"문항 (\d+)", 글).group(1))
    k = (번호 - 1) % 3 + 1
    줄들 = json.loads(re.search(r"해설 줄:\n(.*?)\n\n설명 정도", 글, re.S).group(1))
    ids = [x["id"] for x in 줄들][-줄수[k]:]
    return json.loads(re.sub(r'"L(\d{4})"', lambda m: f'"{ids[int(m.group(1)) - 첫줄[k]]}"',
                             json.dumps(대본들[k], ensure_ascii=False)))


def 판독답(글: str) -> dict:
    해설 = "문서 종류: 해설" in 글
    빈 = {"points": None, "stem": "", "boxed": [], "choices": [], "answer": None, "solution": None, "figure": None,
         "figure_box": None, "box": None, "uncertain": None, "questions": [], "의심": []}
    문항들 = [{**빈, **p} for p in (해설문항 if 해설 else 문제문항)]
    if 해설:
        문항들[1]["의심"] = [의심글]
    return {"page": 1, "header": None, "problems": 문항들}


def 줄답() -> dict:
    """스캔한 해설 한 쪽: 줄마다 옮긴 판독."""
    기본 = {"kind": "본문", "to": None, "역할": "본문", "깊이": 0, "답상자": False, "이음": False, "묶음": 0, "왼묶음": 0, "왼묶음꼴": "",
          "왼묶음옆": False, "칸": None, "형광": [], "그림상자": None, "색": "검정", "색항": [], "상자줄": 0, "상자색": "", "문항시작": "", "의심": ""}
    글들 = [t for p in 해설문항 for t in [f"{p['no']}. 정답 {p['answer']}", *p["solution"].split("\n")]]
    줄들 = [dict(기본, text=t, 문항시작=t.split(".")[0] if " 정답 " in t else "") for t in 글들]
    줄들[5]["의심"] = 의심글
    return {"lines": 줄들, "doubt": []}


def 경계답(글: str) -> dict:
    return {"경계": [{"쪽": int(k), "까닭": "", "판정": "새"} for k in re.findall(r"## 경계: 쪽 (\d+)", 글)]}


def 가리기답(글: str) -> dict:
    """그림은 못 보므로 이름으로: 「문제」가 들었으면 문제, 「흐린」이 들었으면 모름, 아니면 해설."""
    return {"파일": [{"번호": int(k), "본것": "", "판정": "문제" if "문제" in n else "모름" if "흐린" in n else "해설"}
                   for k, n in re.findall(r"## 파일 (\d+)\n이름: (.*)", 글)]}


class 가짜허브:
    """`막기` = (이만큼 부른 뒤, 상태 번호, 오류 type) 이면 그 뒤 호출을 허브처럼 거절한다. `늦음` = 답하기 전 쉬는 초.
    `못쓸문항` 의 번호는 늘 읽을 수 없는 답을 준다.
    `클로드키` 를 주면 허브 뒤의 클로드 노릇을 한다: 그 키를 확인하고, 용도 헤더가 없으므로 요청 글로 가른다."""

    def __init__(self, 막기=None, 늦음: float = 0.0, 못쓸문항=(), 클로드키: str = "", 사용=(100, 20)):
        self.센것, self.이상한것, self.쓴문항 = Counter(), [], []
        self.막기, self.늦음, self.못쓸문항, self.남은 = 막기, 늦음, set(못쓸문항), 86.5
        self.클로드키, self.사용 = 클로드키, 사용
        self.잠금 = threading.Lock()
        허브 = self

        class 손(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def 짧은답(self, 번호, 값):
                b = json.dumps(값).encode()
                self.send_response(번호)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                맞음 = self.path == "/v1/hub/me" and self.headers.get("authorization") == "Bearer " + 토큰
                self.짧은답(200 if 맞음 else 401, {"status": "active", "limit_usd": 100, "used_usd": 100 - 허브.남은,
                                               "remaining_usd": 허브.남은} if 맞음 else {"error": {"type": "hub_bad_token"}})

            def do_POST(self):
                본문 = json.loads(self.rfile.read(int(self.headers["content-length"])))
                용도 = urllib.parse.unquote(self.headers.get("x-mm-use") or "")
                글 = "\n".join(b.get("text", "") for b in 본문["messages"][0]["content"] if b["type"] == "text")
                if 허브.클로드키:
                    용도 = "손풀이짓기" if re.match(r"문항 \d+", 글) else "판독" if "문서 종류:" in 글 else "쪽경계" if 글.startswith("쪽 경계") else "파일가리기" if 글.startswith("파일 가리기") else "줄"
                with 허브.잠금:
                    막음 = 허브.막기 and sum(허브.센것.values()) >= 허브.막기[0]
                    if not 막음:
                        허브.센것[용도] += 1
                if 막음:
                    return self.짧은답(허브.막기[1], {"type": "error", "error": {"type": 허브.막기[2], "message": "시험"}})
                time.sleep(허브.늦음)
                if self.path.split("?")[0] != "/v1/messages" or (
                        self.headers.get("x-api-key") != 허브.클로드키 if 허브.클로드키
                        else self.headers.get("authorization") != "Bearer " + 토큰):
                    허브.이상한것.append(self.path)
                번호 = re.match(r"문항 (\d+)", 글) if 용도 == "손풀이짓기" else None
                if 번호:
                    허브.쓴문항.append(int(번호.group(1)))
                    if int(번호.group(1)) in 허브.못쓸문항:
                        return self.짧은답(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "시험"}})
                try:
                    답 = 대본답(글) if 용도.startswith("손풀이") else 판독답(글) if 용도 == "판독" else 경계답(글) if 용도 == "쪽경계" else 가리기답(글) if 용도 == "파일가리기" else 줄답()
                except Exception as e:  # noqa: BLE001
                    허브.이상한것.append(f"{용도}: {type(e).__name__} {e}")
                    return self.send_error(500)
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                사용 = {"input_tokens": 허브.사용[0], "output_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}

                def ev(v):
                    self.wfile.write(f"event: {v['type']}\ndata: {json.dumps(v, ensure_ascii=False)}\n\n".encode("utf-8"))
                ev({"type": "message_start", "message": {
                    "id": "msg_1", "type": "message", "role": "assistant", "model": 본문["model"], "content": [],
                    "stop_reason": None, "stop_sequence": None, "usage": 사용}})
                ev({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})
                글 = json.dumps(답, ensure_ascii=False)
                for i in range(0, len(글), 400):
                    ev({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": 글[i:i + 400]}})
                ev({"type": "content_block_stop", "index": 0})
                ev({"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                    "usage": dict(사용, output_tokens=허브.사용[1])})
                ev({"type": "message_stop"})

        self.서버 = ThreadingHTTPServer(("127.0.0.1", 0), 손)
        self.주소 = f"http://127.0.0.1:{self.서버.server_address[1]}"
        threading.Thread(target=self.서버.serve_forever, daemon=True).start()

    def 닫기(self):
        self.서버.shutdown()
        self.서버.server_close()
