# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime

import 경로

판독모델 = "claude-sonnet-5-5"
판독effort = "medium"
검수모델 = "claude-opus-5-5"
검수effort = "high"
가벼운검수effort = "low"         # 그림 없이 JSON 만 보는 검수
대조모델 = "claude-haiku-5-5"
대조effort = "medium"
렌더대조모델 = "claude-opus-5-5"   # 만든 한글 쪽 그림 ↔ 원본 조각(선택, 기본 끔). 그림 검수와 같은 값
렌더대조effort = "high"
해설검산모델 = "claude-opus-5-5"   # 해설 문서의 풀이 ↔ 정답 검산(글만)
해설검산effort = "high"

# $/백만 토큰: 입력 · 캐시 쓰기(5분) · 캐시 읽기 · 출력
가격 = {
    "claude-sonnet-5-5": (2.00, 2.50, 0.20, 10.00),
    "claude-opus-5-5": (4.00, 5.00, 0.20, 20.00),
    "claude-sonnet-5": (2.00, 2.50, 0.20, 10.00),
    "claude-opus-5": (5.00, 6.25, 0.50, 25.00),
    "claude-opus-4-8": (5.00, 6.25, 0.50, 25.00),
    "claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50),     # 캐시 값은 입력의 1.25배·0.1배로 어림
}
환율 = 1400

_대체헤더 = "server-side-fallback-2026-07-01"
_기록잠금 = threading.Lock()
_강제시험 = False                # 키가 있어도 시험 모드로(설정에서 켬)
허브오류들 = ("한도참", "멈춤", "허가만료", "토큰틀림", "허가전", "업데이트필요", "전체상한")   # 창이 카드를 띄우는 종류


class API오류(RuntimeError):

    def __init__(self, 말: str = "", 종류: str = "API"):
        super().__init__(말)
        self.종류 = 종류


# ───────────────────────────────────────────── 키
def _감싸기(글: str) -> bytes:
    import win32crypt
    return win32crypt.CryptProtectData(글.encode("utf-8"), 경로.앱이름, None, None, None, 0)


def _풀기(덩이: bytes) -> str:
    import win32crypt
    return win32crypt.CryptUnprotectData(덩이, None, None, None, 0)[1].decode("utf-8")


def 키() -> str:
    try:
        with open(경로.키파일, "rb") as f:
            return _풀기(f.read()).strip()
    except (OSError, Exception):          # 없거나 다른 계정에서 감싼 것
        return ""


def 키있음() -> bool:
    """「내 키」가 있나. 부를 수 있는지는 `열쇠있음()`."""
    return bool(키())


def 열쇠종류() -> str:
    """지금 쓰는 열쇠: "key"(내 키) · "hub" · ""(둘 다 없음).
    둘 다 있으면 고른 쪽, 고른 적이 없으면 내 키가 먼저."""
    import 허브
    있음 = {"key": 키있음(), "hub": 허브.토큰있음()}
    고름 = 허브.고른열쇠()
    if 고름 and 있음[고름]:
        return 고름
    return "key" if 있음["key"] else ("hub" if 있음["hub"] else "")


def 열쇠있음() -> bool:
    return bool(열쇠종류())


def 허브열쇠() -> bool:
    return 열쇠종류() == "hub"


def 묶음됨() -> bool:
    """묶음(Batch, 반값)을 쓸 수 있나."""
    return not 허브열쇠()


def 시험모드() -> bool:
    """키도 토큰도 없을 때만 참(또는 설정에서 켬). 토큰이 있는데 한도가 찬 것은 시험 모드가 아니다."""
    return _강제시험 or not 열쇠있음()


# ───────────────────────────────────────────── 원가
def 원가(모델: str, 사용: dict, 반값: bool = False) -> float:
    """가격표에 없는 모델은 Opus 5.5 값으로 셈한다(모자라게 안 적으려고)."""
    p = 가격.get(모델) or 가격[검수모델]
    n = lambda k: int(사용.get(k) or 0)         # noqa: E731
    달러 = (n("input_tokens") * p[0] + n("cache_creation_input_tokens") * p[1]
           + n("cache_read_input_tokens") * p[2] + n("output_tokens") * p[3]) / 1e6
    return 달러 / 2 if 반값 else 달러


def 원(달러: float) -> int:
    """사용 기록(로그)에만 남기는 원 어림."""
    return int(round(달러 * 환율))


# ───────────────────────────────────────────── 부르기
@dataclass
class 응답:
    글: str
    모델: str
    사용: dict = field(default_factory=dict)
    달러: float = 0.0
    가짜: bool = False
    반값: bool = False
    경유: str = ""                 # "key"(내 키) · "hub" · ""(가짜)

    def json(self):
        return json.loads(self.글)


def 그림블록(png_bytes: bytes) -> dict:
    import base64
    return {"type": "image",
            "source": {"type": "base64", "media_type": "image/png",
                       "data": base64.standard_b64encode(png_bytes).decode("ascii")}}


def _사용합(resp, 반값: bool = False, iters=None) -> tuple[dict, float, str]:
    """대체가 일어났으면 usage.iterations 가 시도마다의 장부다. 없으면 맨 위 usage.
    iters: 스트림의 message_delta 에서 따로 건진 iterations(SDK 누적기가 최종 메시지에 안 옮길 때)."""
    u = resp.usage
    키들 = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    합 = {k: int(getattr(u, k, 0) or 0) for k in 키들}
    달러 = 원가(resp.model, 합, 반값)
    iters = getattr(u, "iterations", None) or iters or []
    if iters:
        합 = {k: 0 for k in 키들}
        달러 = 0.0
        for it in iters:
            d = it if isinstance(it, dict) else (it.model_dump() if hasattr(it, "model_dump") else vars(it))
            몫 = {k: int(d.get(k) or 0) for k in 키들}
            for k in 키들:
                합[k] += 몫[k]
            달러 += 원가(d.get("model") or resp.model, 몫, 반값)
    return 합, 달러, resp.model


def _요청(지침: str, 내용: list, 모델: str, effort: str, 최대출력: int, 스키마: dict | None) -> dict:
    """즉시 호출과 묶음이 같이 쓰는 요청 본문. 지침(시스템 프롬프트)은 캐시에 올린다."""
    출력설정 = {"effort": effort}
    if 스키마:
        출력설정["format"] = {"type": "json_schema", "schema": 스키마}
    return dict(model=모델, max_tokens=최대출력,
                system=[{"type": "text", "text": 지침, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": 내용}],
                output_config=출력설정)


def _클라이언트(종류: str = "", 용도: str = "", 작업: str = ""):
    """열쇠 종류에 맞는 SDK 클라이언트."""
    import anthropic
    종류 = 종류 or 열쇠종류()
    if 종류 == "hub":
        import 허브
        return anthropic.Anthropic(api_key=허브.토큰(), base_url=경로.허브주소.rstrip("/"),
                                   max_retries=3, timeout=600.0,
                                   default_headers=허브.호출헤더(용도, 작업))
    return anthropic.Anthropic(api_key=키(), max_retries=3, timeout=600.0)


def _허브종류(e) -> str:
    import 허브
    try:
        본문 = e.response.json()
    except Exception:
        본문 = getattr(e, "body", None)
    return 허브.종류가르기(e.status_code, 본문) or ""


def 허브오류(e) -> bool:
    return bool(_허브종류(e))


def _다시말라(e) -> bool:
    """서버가 다시 시도하지 말라고 했나."""
    try:
        return str(e.response.headers.get("x-should-retry", "")).lower() == "false"
    except AttributeError:
        return False


def _기다릴초(e) -> float:
    """429 의 retry-after(초), 없으면 5초. 30초에서 자른다."""
    try:
        return max(1.0, min(30.0, float(e.response.headers.get("retry-after") or 5)))
    except (AttributeError, TypeError, ValueError):
        return 5.0


def _API오류로(e, 종류: str) -> "API오류":
    import anthropic
    if 종류 == "hub" and isinstance(e, anthropic.APIStatusError):
        import 허브
        h = _허브종류(e)
        if h:
            허브.막힘기록(h)
            return API오류(허브.오류말[h], h)
        if e.status_code in (401, 402, 403) or "credit balance" in str(e.message).lower():
            return API오류(허브.서버문제말, "서버문제")
    if isinstance(e, anthropic.AuthenticationError):
        return API오류("키가 맞지 않음", "키잘못")
    if isinstance(e, anthropic.RateLimitError):
        return API오류("요청이 너무 많음 · 잠시 뒤 다시 하기")
    if isinstance(e, anthropic.BadRequestError):
        return API오류(f"요청 오류: {e.message}")
    if isinstance(e, anthropic.APIStatusError):
        return API오류(f"API 오류({e.status_code})")
    if isinstance(e, anthropic.APIConnectionError):
        return API오류("알파 서버에 연결 안 됨 · 인터넷 확인" if 종류 == "hub" else "AI 서버에 연결 안 됨 · 인터넷 확인")
    return API오류(str(e))


_상한 = {"key": 8, "hub": 4}
_자리 = threading.Condition()
_떠있음 = {"key": 0, "hub": 0}

# 캐시 문: 같은 지침(모델·effort·출력 틀까지 같은 앞부분)을 여럿이 한꺼번에 부르면 저마다 캐시를 새로 쓴다
#. 처음 하나가 응답을 시작하면(=앞부분을 다 읽어 캐시를 씀) 나머지가 들어가 읽는다.
# 캐시는 마지막으로 읽은 뒤 5분 살아 있어 그 안에 다시 부르면 기다리지 않는다.
캐시살이 = 270.0
_문잠금 = threading.Lock()
_문: dict = {}                    # 열쇠 → {"때": 마지막 응답 시작(monotonic), "쓰는중": Event | None}
_시작알림 = threading.Condition()
_시작수 = 0                       # 응답이 시작된 호출 수(파이프라인이 「첫 쪽 혼자」를 언제 끝낼지 본다)


def 동시(종류: str = "") -> int:
    """지금 열쇠로 한 번에 띄울 호출 수(파이프라인 일꾼 수)."""
    return _상한.get(종류 or 열쇠종류() or "key", 4)


def 응답시작수() -> int:
    return _시작수


def 응답시작기다리기(n0: int, 끝남, 제한: float = 120.0) -> None:
    """응답 시작 수가 n0 보다 커지거나 끝남() 이 참일 때까지(첫 쪽이 실패해 일찍 끝나도 풀림)."""
    import time
    끝 = time.monotonic() + 제한
    with _시작알림:
        while _시작수 <= n0 and not 끝남():
            남 = 끝 - time.monotonic()
            if 남 <= 0:
                return
            _시작알림.wait(min(0.2, 남))


def _문열쇠(요청: dict, 종류: str) -> tuple:
    import hashlib
    지침 = "".join(b.get("text", "") for b in 요청.get("system") or [])
    틀 = json.dumps(요청.get("output_config") or {}, ensure_ascii=False, sort_keys=True)
    h = lambda s: hashlib.sha1(s.encode("utf-8")).hexdigest()   # noqa: E731
    return 종류, 요청.get("model"), h(지침), h(틀)


def _문들기(열쇠: tuple, 제한: float = 60.0) -> threading.Event | None:
    """캐시가 살아 있으면 바로. 다른 호출이 쓰는 중이면 그 응답이 시작될 때까지 기다린다.
    아무도 안 쓰고 있으면 내가 쓴다: 돌려준 Event 를 응답이 시작될 때(또는 실패할 때) 세운다."""
    import time
    while True:
        with _문잠금:
            s = _문.get(열쇠)
            if s and s["때"] and time.monotonic() - s["때"] < 캐시살이:
                return None
            if s and s["쓰는중"] is not None and not s["쓰는중"].is_set():
                기다림 = s["쓰는중"]
            else:
                e = threading.Event()
                _문[열쇠] = {"때": s["때"] if s else 0.0, "쓰는중": e}
                return e
        if not 기다림.wait(제한):            # 너무 오래 걸리면 기다리지 않고 들어간다(캐시를 또 써도 결과는 같음)
            return None
        with _문잠금:
            s = _문.get(열쇠)
            if not (s and s["때"] and time.monotonic() - s["때"] < 캐시살이):
                return None               # 앞 호출이 응답 없이 실패: 기다린 것끼리 다시 다투지 않고 그냥 부른다


def _응답시작(열쇠: tuple, 내문: threading.Event | None) -> None:
    import time
    global _시작수
    with _문잠금:
        s = _문.setdefault(열쇠, {"때": 0.0, "쓰는중": None})
        s["때"] = time.monotonic()
    if 내문 is not None:
        내문.set()
    with _시작알림:
        _시작수 += 1
        _시작알림.notify_all()


class _한자리:
    """열쇠마다 동시 상한 안에서 한 자리를 잡는다(with)."""

    def __init__(self, 종류: str):
        self.종류 = 종류 if 종류 in _떠있음 else "key"

    def __enter__(self):
        with _자리:
            while _떠있음[self.종류] >= _상한[self.종류]:
                _자리.wait()
            _떠있음[self.종류] += 1
        return self

    def __exit__(self, *a):
        with _자리:
            _떠있음[self.종류] -= 1
            _자리.notify_all()


def _한도닿음(종류: str) -> None:
    """요청 한도(429)에 닿았다: 내 키는 동시 상한을 반으로(2 아래로는 안 내림)."""
    if 종류 == "key":
        with _자리:
            _상한["key"] = max(2, _상한["key"] // 2)


def _스트림(client, 요청: dict, 시작=None):
    """스트림으로 부르고 최종 메시지를 받는다. message_delta 의 usage.iterations 도 건져 둔다
    (SDK 2.1 누적기는 input·output·cache 칸만 최종 메시지로 옮긴다). 시작(): 첫 사건(message_start)을 받았을 때 한 번."""
    iters = None
    with client.messages.stream(**요청, extra_headers={"anthropic-beta": _대체헤더},
                                extra_body={"fallbacks": "default"}) as s:
        for ev in s:
            if 시작 is not None:
                시작()
                시작 = None
            if getattr(ev, "type", "") == "message_delta":
                u = getattr(ev, "usage", None)
                it = getattr(u, "iterations", None) if u is not None else None
                if it is None and u is not None and getattr(u, "model_extra", None):
                    it = u.model_extra.get("iterations")
                if it:
                    iters = it
        return s.get_final_message(), iters


def _가짜응답(가짜, 모델: str) -> 응답:
    if 가짜 is None:
        raise API오류("키 없음(시험 모드에 가짜 응답이 없음)", "키없음")
    글 = 가짜()
    return 응답(글=글 if isinstance(글, str) else json.dumps(글, ensure_ascii=False), 모델=모델, 가짜=True)


def _받은글(msg, r: 응답) -> 응답:
    """stop_reason 을 보고 글을 꺼낸다."""
    if msg.stop_reason == "refusal":
        raise API오류("모델이 이 쪽 읽기를 거절함")
    r.글 = "".join(b.text for b in msg.content if b.type == "text")
    if msg.stop_reason == "max_tokens":
        raise API오류("응답이 길어 잘림(최대 출력 초과)", "잘림")
    return r


def 부르기(지침: str, 내용: list, *, 모델: str, effort: str, 최대출력: int = 16000,
          스키마: dict | None = None, 작업: str = "", 용도: str = "", 가짜=None) -> 응답:
    """한 번 묻는다. 지침(시스템 프롬프트)은 캐시에 올린다.

    스키마를 주면 구조화 출력(JSON)으로 받는다. 가짜: 시험 모드에서 돌려줄 글을 만드는 함수.
    """
    if 시험모드():
        r = _가짜응답(가짜, 모델)
        _기록(r, 작업, 용도)
        return r

    import anthropic
    import time
    종류 = 열쇠종류()
    client = _클라이언트(종류, 용도, 작업)
    요청 = _요청(지침, 내용, 모델, effort, 최대출력, 스키마)
    열쇠 = _문열쇠(요청, 종류)
    for 번째 in range(2):                 # 요청 한도(429)는 SDK 다시 시도 뒤에도 남으면 한 번 더(상한을 줄이고)
        내문 = _문들기(열쇠)
        try:
            with _한자리(종류):
                시작 = time.monotonic()
                resp, iters = _스트림(client, 요청, 시작=lambda: _응답시작(열쇠, 내문))
            break
        except anthropic.RateLimitError as e:
            if 번째 or (종류 == "hub" and 허브오류(e)) or _다시말라(e):
                raise _API오류로(e, 종류)
            _한도닿음(종류)
            time.sleep(_기다릴초(e))
        except anthropic.APIError as e:
            raise _API오류로(e, 종류)
        finally:
            if 내문 is not None:          # 응답 없이 끝나도 기다리는 호출을 풀어 준다
                내문.set()

    사용, 달러, 쓴모델 = _사용합(resp, iters=iters)
    r = 응답(글="", 모델=쓴모델, 사용=사용, 달러=달러, 경유=종류)
    _기록(r, 작업, 용도, time.monotonic() - 시작)
    return _받은글(resp, r)


def 묶음부르기(요청들: list[dict], *, 작업: str = "", 용도: str = "", 묶음id: str = "",
              새id=None, 진행=None, 간격: float = 15.0) -> dict:
    """요청들: [{"id", "지침", "내용", "모델", "effort", "최대출력"(생략 16000), "스키마", "가짜"}].
    id 는 영문·숫자·`_-` 64자 이내.
    묶음id: 전에 맡긴 묶음(창을 닫았다 열면 그것을 이어 기다린다). 새id(id): 새로 맡긴 묶음 id 를 알림.
    진행(끝난 수, 전체): 기다리는 동안 부른다.
    """
    if 시험모드():
        out = {}
        for q in 요청들:
            try:
                r = _가짜응답(q.get("가짜"), q["모델"])
                r.반값 = True
                _기록(r, 작업, 용도)
                out[q["id"]] = r
            except API오류 as e:
                out[q["id"]] = e
        return out

    if not 묶음됨():
        from concurrent.futures import ThreadPoolExecutor
        out, 끝, 막힘 = {}, [0], []
        잠금 = threading.Lock()

        def 하나(q):
            if 막힘:
                return
            try:
                out[q["id"]] = 부르기(q["지침"], q["내용"], 모델=q["모델"], effort=q["effort"],
                                    최대출력=q.get("최대출력", 16000), 스키마=q.get("스키마"),
                                    작업=작업, 용도=용도, 가짜=q.get("가짜"))
            except API오류 as e:
                if e.종류 in 허브오류들:
                    막힘.append(e)      # 남은 쪽도 다 막힘. 부른 쪽이 카드를 띄움
                    return
                out[q["id"]] = e
            with 잠금:
                끝[0] += 1
                n = 끝[0]
            if 진행:
                진행(n, len(요청들))
        with ThreadPoolExecutor(max_workers=max(1, 동시())) as ex:
            for f in [ex.submit(하나, q) for q in 요청들]:
                f.result()
        if 막힘:
            raise 막힘[0]
        return out

    import time
    import anthropic
    client = _클라이언트("key")
    out = {}
    try:
        batch = None
        if 묶음id:
            try:
                batch = client.messages.batches.retrieve(묶음id)
            except anthropic.NotFoundError:
                batch = None
        if batch is None:
            batch = client.messages.batches.create(requests=[
                {"custom_id": q["id"],
                 "params": _요청(q["지침"], q["내용"], q["모델"], q["effort"],
                                q.get("최대출력", 16000), q.get("스키마"))}
                for q in 요청들])
            if 새id:
                새id(batch.id)
        while batch.processing_status != "ended":
            if 진행:
                c = batch.request_counts
                진행(c.succeeded + c.errored + c.canceled + c.expired, len(요청들))
            time.sleep(간격)
            batch = client.messages.batches.retrieve(batch.id)
        for 결과 in client.messages.batches.results(batch.id):
            종류 = 결과.result.type
            if 종류 != "succeeded":
                까닭 = getattr(getattr(결과.result, "error", None), "error", None)
                out[결과.custom_id] = API오류(f"묶음 {종류}" + (f": {까닭.message}" if 까닭 else ""))
                continue
            msg = 결과.result.message
            사용, 달러, 쓴모델 = _사용합(msg, 반값=True)
            r = 응답(글="", 모델=쓴모델, 사용=사용, 달러=달러, 반값=True, 경유="key")
            _기록(r, 작업, 용도)
            try:
                out[결과.custom_id] = _받은글(msg, r)
            except API오류 as e:
                out[결과.custom_id] = e
    except anthropic.AuthenticationError:
        raise API오류("키가 맞지 않음", "키잘못")
    except anthropic.RateLimitError:
        raise API오류("요청이 너무 많음 · 잠시 뒤 다시 하기")
    except anthropic.BadRequestError as e:
        raise API오류(f"요청 오류: {e.message}")
    except anthropic.APIStatusError as e:
        raise API오류(f"API 오류({e.status_code})")
    except anthropic.APIConnectionError:
        raise API오류("AI 서버에 연결 안 됨 · 인터넷 확인")
    for q in 요청들:
        out.setdefault(q["id"], API오류("묶음 결과에 없음"))
    return out


# ───────────────────────────────────────────── 사용량 기록
def _기록(r: 응답, 작업: str, 용도: str, 초: float = 0.0) -> None:
    n = lambda k: int(r.사용.get(k) or 0)       # noqa: E731
    try:                                        # 앱.log 에는 요약만(키·내용 없음)
        import 로그
        로그.api호출(r.모델, n("input_tokens"), n("output_tokens"), 원(r.달러), 초, 용도, 작업, r.가짜, r.반값)
    except Exception:
        pass
    줄 = {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "who": 용도 or "기타",
          "job": 작업, "model": r.모델, "in": n("input_tokens"), "out": n("output_tokens"),
          "cw": n("cache_creation_input_tokens"), "cr": n("cache_read_input_tokens"),
          "usd": round(r.달러, 6), "fake": r.가짜, "batch": r.반값, "via": "" if r.가짜 else (r.경유 or "key")}
    try:
        os.makedirs(경로.사용자, exist_ok=True)
        with _기록잠금, open(경로.사용량, "a", encoding="utf-8") as f:
            f.write(json.dumps(줄, ensure_ascii=False) + "\n")
    except OSError:
        pass


def 기록들(작업: str = "", 달: str = "") -> list[dict]:
    """사용량 jsonl 을 읽는다. 작업(이름)·달(YYYY-MM)로 거른다. 가짜 호출은 뺀다."""
    out = []
    try:
        with open(경로.사용량, encoding="utf-8") as f:
            for 줄 in f:
                try:
                    d = json.loads(줄)
                except ValueError:
                    continue
                if d.get("fake"):
                    continue
                if 작업 and d.get("job") != 작업:
                    continue
                if 달 and not str(d.get("at", "")).startswith(달):
                    continue
                out.append(d)
    except OSError:
        pass
    return out


쪽당어림 = {
    #          덧입력, 출력, 지침
    "판독":   (1700, 2450, 5250),
    "그림":   (3700, 450, 2950),      # 그림 검수: 조각 + 판독 JSON
    "가볍게": (2270, 450, 2250),      # 가벼운 검수: 판독 JSON 만(effort low)
    "대조":   (1700, 6000, 5250),     # 이중 판독(Haiku): 생각이 늘어 출력이 Sonnet 의 약 2.5배
    "렌더대조": (5600, 300, 1850),
    "해설검산": (3000, 1500, 900),    # 판독 JSON 만. 검산은 생각이 길다
}


def 예상(쪽수: int, 그림토큰: int, 검수방식: str = "그림", 반값: bool = False, 이중판독: bool = False,
        렌더대조: bool = False, 해설검산: bool = False) -> float:
    """검수방식 "" 이면 검수 없이.
    렌더대조·해설검산은 반값이어도 즉시 부른다(값 그대로)."""
    def 한가지(모델, 덧, 출력, 지침, 그림):
        p = 가격[모델]
        읽기 = 0 if 반값 else max(0, 쪽수 - 1)
        달러 = ((그림 + 덧 * 쪽수) * p[0] + 지침 * (쪽수 - 읽기) * p[1] + 지침 * 읽기 * p[2]
                + 출력 * 쪽수 * p[3]) / 1e6
        return 달러 / 2 if 반값 else 달러
    달러 = 한가지(판독모델, *쪽당어림["판독"], 그림토큰)
    if 이중판독:
        달러 += 한가지(대조모델, *쪽당어림["대조"], 그림토큰)
    if 검수방식:
        달러 += 한가지(검수모델, *쪽당어림[검수방식], 0 if 검수방식 == "가볍게" else 그림토큰)
    반값 = False                     # 아래 둘은 묶음으로 안 보낸다(한글로 그린 뒤 바로 부름)
    if 렌더대조:
        달러 += 한가지(렌더대조모델, *쪽당어림["렌더대조"], 그림토큰)
    if 해설검산:
        달러 += 한가지(해설검산모델, *쪽당어림["해설검산"], 0)
    return 달러
