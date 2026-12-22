# -*- coding: utf-8 -*-
from __future__ import annotations
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import 경로

헤더_버전 = "x-mm-version"
헤더_용도 = "x-mm-use"
헤더_작업 = "x-mm-job"
갱신일 = 7                      # 토큰 만료 며칠 전부터 갱신하나
제한초 = 20.0

# error.type → 앱 종류. 없으면 상태 번호로 가른다(429 는 type 이 있어야 전체상한).
# 401 은 셋으로 가른다: 만료(hub_expired) · 토큰 틀림(hub_bad_token·hub_no_token)
# · 허락 전(hub_not_approved). type 이 없는 401 은 허가만료로 본다.
오류종류 = {"hub_limit_reached": "한도참", "hub_paused": "멈춤", "hub_denied": "멈춤", "hub_expired": "허가만료",
           "hub_bad_token": "토큰틀림", "hub_no_token": "토큰틀림", "hub_not_approved": "허가전",
           "hub_update_required": "업데이트필요", "hub_daily_cap": "전체상한",
           "hub_queue_full": "신청참", "hub_too_many_requests": "신청잦음",
           "hub_bad_name": "신청이름", "hub_bad_note": "신청목적", "hub_bad_device": "신청못받음"}
상태종류 = {401: "허가만료", 402: "한도참", 403: "멈춤", 426: "업데이트필요"}
위쪽종류 = ("authentication_error", "permission_error", "billing_error", "invalid_request_error", "not_found_error",
          "request_too_large", "rate_limit_error", "api_error", "overloaded_error", "timeout_error")
서버문제말 = "알파 서버 문제 · 잠시 뒤 다시 하기"
오류말 = {"한도참": "알파 한도를 다 씀", "멈춤": "알파 사용이 멈춤",
         "허가만료": "알파 허락 기간이 끝남", "토큰틀림": "알파 허락이 풀림",
         "허가전": "알파 신청이 아직 허락 전", "업데이트필요": "업데이트해야 이어 쓸 수 있음",
         "전체상한": "오늘 알파 전체 한도를 다 씀",
         "신청참": "지금은 알파 신청이 다 참", "신청잦음": "이 인터넷에서 보낸 신청이 많음",
         "신청이름": "이름은 40자까지", "신청목적": "사용 목적은 100자까지",
         "신청못받음": "알파 서버가 이 앱의 신청을 못 받음"}


def _오류(말: str, 종류: str = "API"):
    import claude_api
    return claude_api.API오류(말, 종류)


def 종류가르기(상태: int, 본문) -> str | None:
    if isinstance(본문, (str, bytes)):
        try:
            본문 = json.loads(본문)
        except ValueError:
            본문 = None
    t = ""
    if isinstance(본문, dict):
        e = 본문.get("error")
        t = (e.get("type") if isinstance(e, dict) else "") or ""
    if t in 오류종류:
        return 오류종류[t]
    if t in 위쪽종류:
        return None
    if int(상태 or 0) == 403 and not isinstance(본문, dict):
        return None
    return 상태종류.get(int(상태 or 0))


def _감싸기(글: str) -> bytes:
    import win32crypt
    return win32crypt.CryptProtectData(글.encode("utf-8"), 경로.앱이름, None, None, None, 0)


def _풀기(덩이: bytes) -> str:
    import win32crypt
    return win32crypt.CryptUnprotectData(덩이, None, None, None, 0)[1].decode("utf-8")


def _읽기(파일: str) -> dict:
    try:
        with open(파일, "rb") as f:
            v = json.loads(_풀기(f.read()))
        return v if isinstance(v, dict) else {}
    except Exception:                  # 없거나 깨졌거나 다른 계정에서 감싼 것
        return {}


def _바꿔치기(임시: str, 파일: str) -> None:
    """tmp → 본 파일. 바이러스 검사·다른 쓰기가 잠깐 잡고 있으면 PermissionError 라 짧게 다시 해 본다."""
    import time
    for 차례 in range(20):
        try:
            os.replace(임시, 파일)
            return
        except PermissionError:
            if 차례 == 19:
                raise
            time.sleep(0.02)


def _설정쓰기(v: dict) -> None:
    """설정을 쓴다. 쓰는 쪽(본 흐름·뒤에서 도는 알림)마다 임시 파일 이름이 달라 서로 안 밟는다."""
    import threading
    os.makedirs(os.path.dirname(경로.설정), exist_ok=True)
    tmp = f"{경로.설정}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    _바꿔치기(tmp, 경로.설정)


def _쓰기(파일: str, 값: dict) -> None:
    os.makedirs(os.path.dirname(파일), exist_ok=True)
    임시 = 파일 + ".tmp"
    with open(임시, "wb") as f:
        f.write(_감싸기(json.dumps(값, ensure_ascii=False)))
    _바꿔치기(임시, 파일)


def _지우기(파일: str) -> None:
    """지운다. 뒤에서 도는 쓰기가 잠깐 잡고 있으면(PermissionError) 짧게 다시 해 본다."""
    import time
    for 차례 in range(20):
        try:
            os.remove(파일)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if 차례 == 19:
                raise
            time.sleep(0.02)


# ───────────────────────────────────────────── 토큰
def _환경토큰() -> str:
    """저장·지우기·갱신은 안 한다."""
    return os.environ.get("MATHMETRY_HUB_TOKEN", "").strip()


def 토큰() -> str:
    if _환경토큰():
        return _환경토큰()
    return str(_읽기(경로.토큰파일).get("token") or "").strip()


def 토큰있음() -> bool:
    return bool(토큰())


def 토큰만료() -> datetime | None:
    if _환경토큰():
        return None
    return _시각(_읽기(경로.토큰파일).get("token_expires_at"))


def 토큰저장(값: str, 만료: str = "") -> None:
    if _환경토큰():
        return
    값 = (값 or "").strip()
    if not 값:
        토큰지우기()
        return
    _쓰기(경로.토큰파일, {"token": 값, "token_expires_at": 만료 or ""})
    _막힘.clear()


def 토큰지우기() -> None:
    if _환경토큰():
        return
    _지우기(경로.토큰파일)


def _시각(글) -> datetime | None:
    if not 글:
        return None
    try:
        t = datetime.fromisoformat(str(글).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# ───────────────────────────────────────────── 어느 열쇠를 쓰나
def _설정읽기() -> dict:
    try:
        with open(경로.설정, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def 고른열쇠() -> str:
    """설정에 고른 열쇠: "key"(내 키) · "hub" · ""(고른 적 없음)."""
    if _환경토큰():
        return "hub"
    설정 = _설정읽기()
    v = 설정.get("열쇠")
    if v == "key":
        내키로씀알림(설정=설정)
    return v if v in ("key", "hub") else ""


# ───────────────────────────────────────────── 내 키로 씀 알림
알림간격초 = 20 * 3600            # 내 키로 쓰는 동안 이만큼 지나면 다시 알림
_알림재시도 = 600.0               # 실패하면 이만큼 뒤에야 다시 해 봄
_알림막음 = {"until": 0.0}


def 내키로씀알림(*, 설정: dict | None = None, 뒤에서: bool = True) -> bool:
    """키·키 일부는 보내지 않고 빈 본문만 보낸다. 토큰이 없거나 하루 안에 이미 알렸으면 아무것도 안 한다.
    실패는 조용히 넘기고 작업을 막지 않는다. 알림을 시작했으면 참."""
    import time
    if not 토큰있음():
        return False
    지금 = time.time()
    if 지금 < _알림막음["until"]:
        return False
    설정 = _설정읽기() if 설정 is None else 설정
    try:
        마지막 = float(설정.get("내키알림") or 0)
    except (TypeError, ValueError):
        마지막 = 0.0
    if 지금 - 마지막 < 알림간격초:
        return False
    _알림막음["until"] = 지금 + _알림재시도

    def 보내기():
        try:
            _부르기("POST", "/v1/hub/own-key", {}, 토큰값=토큰())
        except Exception:
            return
        _알림막음["until"] = 0.0
        try:
            v = _설정읽기()
            v["내키알림"] = time.time()
            _설정쓰기(v)
        except OSError:
            pass
    if 뒤에서:
        import threading
        threading.Thread(target=보내기, daemon=True, name="허브내키알림").start()
    else:
        보내기()
    return True


# ───────────────────────────────────────────── 막힘 · 신청 취소
_막힘: dict = {}


def 막힘기록(종류: str) -> None:
    """다른 종류는 무시."""
    if 종류 in ("토큰틀림", "허가만료", "멈춤", "허가전"):
        _막힘["종류"] = 종류


# ───────────────────────────────────────────── HTTP
def _부르기(방법: str, 길: str, 본문: dict | None = None, *, 토큰값: str = "", 헤더: dict | None = None) -> dict:
    주소 = 경로.허브주소.rstrip("/") + 길
    h = {"content-type": "application/json", "accept": "application/json", 헤더_버전: 경로.버전,
         "user-agent": f"{경로.앱이름}/{경로.버전}"}
    if 토큰값:                        # SDK 2.1 도 키를 이 꼴로 싣는다(x-api-key 아님)
        h["authorization"] = "Bearer " + 토큰값
    h.update(헤더 or {})
    data = json.dumps(본문, ensure_ascii=False).encode("utf-8") if 본문 is not None else None
    req = urllib.request.Request(주소, data=data, method=방법, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=제한초) as r:
            글 = r.read()
    except urllib.error.HTTPError as e:
        try:
            글 = e.read()
        except Exception:
            글 = b""
        종류 = 종류가르기(e.code, 글)
        if 종류:
            raise _오류(오류말[종류], 종류)
        if e.code == 404:
            raise _오류("허브에 없는 신청·주소(404)")
        if e.code == 429:
            raise _오류("요청이 너무 많음(잠시 뒤 다시)")
        if e.code >= 500:
            raise _오류(서버문제말, "서버문제")
        raise _오류(f"허브 오류({e.code})")
    except (urllib.error.URLError, OSError):
        raise _오류("허브에 못 닿음(인터넷 확인)")
    try:
        v = json.loads(글 or b"{}")
    except ValueError:
        raise _오류("허브 응답을 못 읽음")
    return v if isinstance(v, dict) else {}


# 마지막으로 읽은 내 상태(화면이 네트워크 없이 남은 한도를 보일 때). 내상태·결과가 채운다.
_마지막: dict = {}


def _기억(v: dict, **덧) -> dict:
    v = dict(v, **덧)
    try:
        남은 = max(0.0, float(v.get("limit_usd") or 0) - float(v.get("used_usd") or 0))
    except (TypeError, ValueError):
        남은 = 0.0
    v["남은달러"] = 남은
    try:
        v["한도달러"] = float(v.get("limit_usd") or 0)
    except (TypeError, ValueError):
        v["한도달러"] = 0.0
    _마지막.clear()
    _마지막.update(v)
    return v


def 내상태() -> dict:
    """상태·한도·쓴 금액·만료일·최소 버전. 화면용 값을 더해 준다.
    토큰이 만료 7일 안이면 먼저 갱신한다(실패해도 상태는 읽음)."""
    t = 토큰()
    if not t:
        raise _오류("허브 토큰 없음", "키없음")
    try:
        필요하면갱신()
        t = 토큰()
    except Exception:
        pass
    try:
        v = _부르기("GET", "/v1/hub/me", 토큰값=t)
    except Exception as e:
        막힘기록(getattr(e, "종류", ""))
        raise
    _막힘.clear()
    if v.get("token_expires_at"):
        _읽은 = _읽기(경로.토큰파일)
        # 그새 토큰이 바뀌었거나 지워졌으면 옛 토큰을 되살리지 않는다.
        if _읽은.get("token") == t and _읽은.get("token_expires_at") != v["token_expires_at"]:
            토큰저장(t, v["token_expires_at"])
    if 토큰() != t:
        raise _오류("알파 신청이 바뀜", "키없음")
    return _기억(v)


def 갱신() -> str:
    """토큰을 새로 받는다(만료 7일 전부터)."""
    t = 토큰()
    if not t:
        raise _오류("허브 토큰 없음", "키없음")
    if _환경토큰():
        return t
    v = _부르기("POST", "/v1/hub/token", {}, 토큰값=t)
    새것 = str(v.get("token") or "")
    if not 새것:
        raise _오류("허브가 새 토큰을 안 줌")
    토큰저장(새것, v.get("token_expires_at") or "")
    return 새것


def 필요하면갱신(지금: datetime | None = None) -> bool:
    """토큰 만료가 7일 안이면 갱신한다. 갱신했으면 참."""
    끝 = 토큰만료()
    if not 토큰() or 끝 is None:
        return False
    지금 = 지금 or datetime.now(timezone.utc)
    if 끝 - 지금 > timedelta(days=갱신일):
        return False
    갱신()
    return True


def 호출헤더(용도: str = "", 작업: str = "") -> dict:
    """/v1/messages 에 더 실을 헤더. 워커 헤더에 한글을 못 실어 퍼센트 인코딩한다."""
    h = {헤더_버전: 경로.버전, "user-agent": f"{경로.앱이름}/{경로.버전}"}
    if 용도:
        h[헤더_용도] = urllib.parse.quote(용도, safe="")
    if 작업:
        h[헤더_작업] = urllib.parse.quote(작업, safe="")
    return h
