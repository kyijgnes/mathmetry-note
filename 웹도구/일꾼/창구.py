# -*- coding: utf-8 -*-
"""창구(파일과 진행을 맡은 워커)와 주고받는 한 곳. 작업 이야기에는 그 작업 전용 열쇠를, 맡을 것을 물을 때만 PC 열쇠를 싣는다."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import time
import urllib.error
import urllib.request

제한초 = 60.0
쉬는초 = (1, 3, 8, 20)                         # 잠깐 안 닿으면 이만큼 쉬고 다시
받을때쉬는초 = (*쉬는초, 35, 60)                 # 막 올라온 파일은 다른 곳에서 1분쯤 안 보일 수 있음
물음제한초 = 20.0
조각 = 24 << 20                                # 창구가 한 번에 25MiB 까지만 받음
최대조각 = 4
종류들 = {".zip": "application/zip", ".pdf": "application/pdf"}


class 끊김(RuntimeError):
    """창구가 이 작업을 더 안 받음(지워졌거나 열쇠가 바뀜)."""


class 안닿음(RuntimeError):
    """여러 번 해도 창구에 못 닿음."""


class _안옮김(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a):              # 열쇠가 다른 주소로 따라가지 않게
        return None


_열개 = urllib.request.build_opener(_안옮김)


class 창구:
    def __init__(self, base: str, job: str, key: str):
        self.뿌리, self._열쇠 = f"{base.rstrip('/')}/worker/jobs/{job}", key

    def _부르기(self, 방법: str, 길: str, *, 본문=None, 덩이: bytes = b"", 종류: str = "", 받을곳: str = "", 없어도: bool = False) -> bool:
        쉼들 = 받을때쉬는초 if 방법 == "GET" else 쉬는초
        헤더 = {"authorization": "Bearer " + self._열쇠, "user-agent": "mathmetry-note-worker"}
        for 번째 in range(len(쉼들) + 1):
            try:
                data = None
                if 덩이:
                    data = 덩이
                    헤더["content-type"] = 종류
                elif 본문 is not None:
                    data = json.dumps(본문, ensure_ascii=False).encode("utf-8")
                    헤더["content-type"] = "application/json"
                req = urllib.request.Request(self.뿌리 + 길, data=data, method=방법, headers=헤더)
                with _열개.open(req, timeout=제한초) as r:
                    if 받을곳:
                        with open(받을곳, "wb") as g:
                            shutil.copyfileobj(r, g, 1 << 20)
                        if r.headers.get("content-length") and int(r.headers["content-length"]) != os.path.getsize(받을곳):
                            raise OSError("받다가 끊김")
                    return True
            except urllib.error.HTTPError as e:
                e.close()
                if e.code == 404 and 없어도:
                    return False
                if e.code in (401, 403, 404, 410):
                    raise 끊김(f"창구가 거절함({e.code})") from None
                까닭 = f"창구 오류({e.code})"
                if e.code == 507 or (e.code < 500 and e.code not in (408, 409, 425, 429)):      # 507: 오늘 넣을 수 있는 만큼 다 넣음
                    raise 안닿음(까닭) from None
            except (OSError, ValueError) as e:
                까닭 = f"창구에 못 닿음({type(e).__name__})"
            if 번째 < len(쉼들):
                time.sleep(쉼들[번째])
        raise 안닿음(까닭)

    def 받기(self, 이름: str, 놓을곳: str) -> bool:
        """파일 하나를 받는다. 창구에 없으면 거짓."""
        return self._부르기("GET", f"/files/{이름}", 받을곳=놓을곳, 없어도=True)

    def 올리기(self, 이름: str, 파일: str) -> None:
        종류 = 종류들.get(os.path.splitext(파일)[1], "application/octet-stream")
        몇 = max(1, -(-os.path.getsize(파일) // 조각))
        if 몇 > 최대조각:
            raise 안닿음("파일이 너무 큼")
        이번 = secrets.token_hex(8)
        with open(파일, "rb") as f:
            for i in range(몇):
                self._부르기("PUT", f"/files/{이름}?rev={이번}&part={i}&of={몇}", 덩이=f.read(조각), 종류=종류)

    def 알리기(self, 값: dict) -> None:
        self._부르기("POST", "/progress", 본문=값)


class 맡는곳:
    """PC 가 창구에 「맡을 것 있나」 를 묻는 곳. 다시 해 보기는 부르는 쪽이 다음 차례에 한다."""

    def __init__(self, base: str, 열쇠: str, 이름: str):
        self.뿌리, self._열쇠, self.이름 = base.rstrip("/"), 열쇠, 이름

    def _부르기(self, 길: str, job) -> dict:
        req = urllib.request.Request(f"{self.뿌리}/pc/{길}", method="POST", data=json.dumps({"pc": self.이름, "job": job}).encode("utf-8"), headers={
            "authorization": "Bearer " + self._열쇠, "content-type": "application/json", "user-agent": "mathmetry-note-worker"})
        try:
            with _열개.open(req, timeout=물음제한초) as r:
                v = json.loads(r.read())
            if not isinstance(v, dict):
                raise ValueError
            return v
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in (401, 403, 404):
                raise 끊김("창구가 이 PC 의 열쇠를 모름") from None
            raise 안닿음(f"창구 오류({e.code})") from None
        except (OSError, ValueError) as e:
            raise 안닿음(f"창구에 못 닿음({type(e).__name__})") from None

    def 묻기(self, job: str | None) -> dict:
        return self._부르기("next", job)

    def 놓기(self, job: str | None) -> None:
        """끄면서 알린다. 하던 작업은 기다림으로 돌아간다."""
        self._부르기("release", job)
