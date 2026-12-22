# -*- coding: utf-8 -*-
r"""손풀이 짓기: 해설지 풀이줄(원문) → 손풀이 대본."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import 경로
import claude_api as API
from 작업 import 글읽기, 바꿔쓰기
from 툴.손필기 import 풀이줄 as L
from 툴.손필기 import 항등식

기본모델 = ("claude-opus-5-5", "high")
모델들 = {"Opus 5.5 · 높음": ("claude-opus-5-5", "high"),
        "Sonnet 5.5 · 보통": ("claude-sonnet-5-5", "medium")}
표시최대 = 4                       # 문항(= 노트 한 쪽)마다 강조 상한
# 표시 꼴·뜻. 정본 enum 은 `풀이줄.표시꼴`·`표시뜻`(배치 덩어리가 더함),
# 아직 없으면 여기서 붙여 지침·스키마·정리가 먼저 쓴다.
#   강조꼴 상자·동그라미·밑선: 두르는 모양, 문항마다 표시최대 · 한 줄 하나
#   글자: 모양 없이 항 글자만 뜻 색(조건 빨강·핵심 초록·답·갈래 파랑), 문항마다 글자최대 · 한 줄 둘
#   갈래: 갈래 결과 줄(머리에서 `[→` 로 가름) · 이음: `$\Rightarrow$` 로 시작하는 계단 이음 줄. 한 줄 하나, 상한 없음
강조꼴 = ("상자", "동그라미", "밑선")
자리꼴 = ("갈래", "이음")
표시꼴들 = tuple(dict.fromkeys(L.표시꼴 + 강조꼴 + ("글자",) + 자리꼴))
표시뜻들 = tuple(dict.fromkeys(L.표시뜻 + ("조건", "핵심", "작은값", "갈래", "답")))
글자최대 = 6
# 구조 대본(생각 포함)은 긴 문항에서 16000 에 닿는다. 호출은 스트림이라 높여도 됨
최대출력 = 32000
지침토큰배 = 1.2
글자토큰배 = 0.72
출력어림 = {"claude-opus-5-5": (1000, 5.5), "claude-sonnet-5-5": (170, 3.4)}
보완율 = {"claude-opus-5-5": 0.03, "claude-sonnet-5-5": 0.25}
보완배 = 1.2
원문칸 = ("id", "kind", "text", "to", "역할", "깊이", "들여쓰기")
검산기본 = True
검산지침 = """

## 10. 검산 `검산`
- 줄마다 `검산` 칸을 둔다. 거의 모든 줄은 null 이다.
- 옮기면서 눈에 띄는 어긋남만 적는다: 그 줄의 값·식이 **앞 줄들과 문제 조건에서 나올 수 없으면** 까닭 한 줄(「앞 줄 $2x=6$ 에서 $x=4$ 는 안 나옴」).
- 줄마다 따로 다시 풀지 않는다. 한두 단계 암산으로 확실히 어긋날 때만 적는다. 건너뛴 단계가 많은 줄, 말만 있는 줄, 그림 줄은 null.
- 식은 원문 그대로 둔다. 틀려 보여도 고치지 않고 이 칸에만 적는다.
- **메움 줄(`덧: true`)은 하나도 빼지 않고 본다**: 앞 줄에서 그 식이 나오고 그 식에서 뒷줄이 나오는지. 어긋나면 까닭을 적는다.
"""

유형들 = ("극한", "미분", "적분계산", "넓이길이", "급수", "미방", "선형대수", "다변수", "벡터", "판정", "그밖")
설명정도들 = ("간단", "보통", "자세히")
설명기본 = "보통"
메움최대 = {"간단": 0, "보통": 2, "자세히": 4}      # 문항마다 메움 줄 상한(설명 줄 `역할: 덧말` 도 따로 같은 상한)
까닭비 = 0.4                                      # 까닭 꼬리는 원문 줄 수의 40% 안(2-1), 적어도 하나
짝최대 = 3
단계최대 = 5
조건최대 = 3
표최대칸 = 6                                       # 표는 6행 6열 안(머리행 포함)
구조출력배 = {"간단": 1.12, "보통": 1.35, "자세히": 1.45}
문제칸 = ("번호", "발문", "보기", "선지", "정답", "그림")

_S = {"anyOf": [{"type": "string"}, {"type": "null"}]}
대본스키마 = {
    "type": "object",
    "properties": {"줄": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["본문", "주석", "그림"]},
            "text": {"type": "string"}, "to": _S,
            "역할": {"type": "string", "enum": ["본문", "갈래머리", "덧말", "강조", "결론"]},
            "깊이": {"type": "integer"}, "답상자": {"type": "boolean"}, "이음": {"type": "boolean"},
            "묶음": {"type": "integer"}, "왼묶음": {"type": "integer"},
            "왼묶음꼴": {"type": "string", "enum": ["", "(", "[", "{"]},
            "칸": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "띄움": {"type": "integer"},
            "표시": {"type": "array", "items": {
                "type": "object",
                "properties": {"항": {"type": "string"}, "꼴": {"type": "string", "enum": list(표시꼴들)},
                               "뜻": {"type": "string", "enum": list(표시뜻들)}},
                "required": ["항", "꼴", "뜻"], "additionalProperties": False}},
            "원문": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["kind", "text", "to", "역할", "깊이", "답상자", "이음", "묶음", "왼묶음", "왼묶음꼴", "칸",
                     "띄움", "표시", "원문"],
        "additionalProperties": False,
    }}},
    "required": ["줄"],
    "additionalProperties": False,
}


def _검산스키마() -> dict:
    s = json.loads(json.dumps(대본스키마))
    줄 = s["properties"]["줄"]["items"]
    줄["properties"]["검산"] = _S
    줄["required"].append("검산")
    return s


검산스키마 = _검산스키마()
_글 = {"type": "string"}
_정수 = {"type": "integer"}
_줄칸 = 대본스키마["properties"]["줄"]["items"]["properties"]
선택칸 = {"to": _글, "kind": _줄칸["kind"], "왼묶음꼴": _줄칸["왼묶음꼴"], "칸": _정수, "왼묶음": _정수, "묶음": _정수, "띄움": _정수}


def 구조스키마(검산: bool = False) -> dict:
    """구조 대본 스키마: 단계 줄 = 지금 대본줄 칸 + `까닭`·`덧`·`짝앞`·`짝`(검산이면 + `검산`). 그림 명세는 그림 읽기 명세 그대로."""
    from 툴.손필기 import 그림읽기 as G
    줄 = json.loads(json.dumps((검산스키마 if 검산 else 대본스키마)["properties"]["줄"]["items"]))
    줄["properties"].update(까닭=_S, 덧={"type": "boolean"}, 짝앞=_S, 짝=_S)
    줄["required"] += ["까닭", "덧", "짝앞", "짝"]
    for k, 꼴 in 선택칸.items():
        if k in 줄["properties"]:
            줄["properties"][k] = 꼴
            줄["required"].remove(k)
    문자들 = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "유형": {"type": "string", "enum": list(유형들)},
            "머리": {"type": "object", "properties": {"구하는것": _S, "조건": 문자들, "쓰는것": _S, "공식": _S},
                   "required": ["구하는것", "조건", "쓰는것", "공식"], "additionalProperties": False},
            "단계": {"type": "array", "items": {"type": "object", "properties": {"제목": _S, "줄": {"type": "array", "items": 줄}},
                                             "required": ["제목", "줄"], "additionalProperties": False}},
            "그림": {"type": "array", "items": {"type": "object", "properties": {"자리": {"type": "string"},
                                                                              "명세": {"type": "string"}},
                                             "required": ["자리", "명세"], "additionalProperties": False}},
            "표": {"type": "array", "items": {"type": "object", "properties": {
                "자리": {"type": "string"}, "칸": {"type": "array", "items": 문자들}, "머리행": {"type": "boolean"}},
                "required": ["자리", "칸", "머리행"], "additionalProperties": False}},
            "다른풀이": {"type": "array", "items": {"type": "object", "properties": {"text": {"type": "string"}, "원문": 문자들},
                                                 "required": ["text", "원문"], "additionalProperties": False}},
        },
        "required": ["유형", "머리", "단계", "그림", "표", "다른풀이"],
        "additionalProperties": False,
    }


def _P():
    from 툴.손필기 import 파이프라인 as P
    return P


# ───────────────────────────────────────────── 지침 · 모델
def 지침(검산: bool = False) -> str:
    글 = Path(경로.자료("core", "툴", "손필기", "지침", "손풀이짓기.md")).read_text("utf-8")
    return 글.rstrip("\n") + "\n" + 검산지침 if 검산 else 글


def 지침열쇠(검산: bool = False) -> str:
    return hashlib.sha1(지침(검산).encode("utf-8")).hexdigest()


def 검산켬(w) -> bool:
    i = (getattr(w, "정보", None) or {}) if w is not None else {}
    v = i.get("손풀이검산")
    if not isinstance(v, bool):
        v = _P()._앱설정().get("손필기_손풀이검산")
    return v if isinstance(v, bool) else 검산기본


def 설명정도(w) -> str:
    """작업.json 「설명정도」 → 설정.json 「손필기_설명정도」 → 「보통」."""
    i = (getattr(w, "정보", None) or {}) if w is not None else {}
    v = i.get("설명정도")
    if v not in 설명정도들:
        v = _P()._앱설정().get("손필기_설명정도")
    return v if v in 설명정도들 else 설명기본


# 고치기 화면 칩: 그 요청만 설명 정도를 한 단 올리거나 내린다. 모델에 보낼 뜻은 `칩뜻`.
설명칩 = {"설명 더": 1, "설명 덜": -1}


def _고칠조각(고칠점: str) -> list[str]:
    return [s.strip() for s in re.split(r"[,\n]", 고칠점 or "") if s.strip()]


def 설명칩고르기(고칠점: str) -> str | None:
    """고칠 점에 든 설명 칩. 둘 다 있으면 뒤에 적은 것(전체 요청 뒤에 이 문항 요청이 붙는다)."""
    return next((s for s in reversed(_고칠조각(고칠점)) if s in 설명칩), None)


def 요청정도(w, q: int, 고칠점: str = "") -> str:
    """이 요청의 설명 정도. 설명 칩이 있으면 지금 대본의 정도(없으면 설정값)에서 한 단, 없으면 설정값."""
    칩 = 설명칩고르기(고칠점)
    if not 칩:
        return 설명정도(w)
    d = 대본(w, q) or {}
    지금 = d.get("설명정도") if d.get("원문열쇠") == 원문열쇠(문항들(w)[q - 1][1]) else None
    i = 설명정도들.index(지금 if 지금 in 설명정도들 else 설명정도(w))
    return 설명정도들[max(0, min(len(설명정도들) - 1, i + 설명칩[칩]))]


def 모델(w) -> tuple[str, str]:
    """작업.json 「손풀이모델」 → 설정.json 「손필기_손풀이모델」 → Opus 5.5 high."""
    i = w.정보 if w is not None else {}
    앱 = _P()._앱설정()
    m = i.get("손풀이모델") or 앱.get("손필기_손풀이모델") or 기본모델[0]
    e = i.get("손풀이effort") or 앱.get("손필기_손풀이effort") or (
        기본모델[1] if m == 기본모델[0] else next((v[1] for v in 모델들.values() if v[0] == m), "medium"))
    return m, e


# ───────────────────────────────────────────── 원문 · 문항
def 해설입력(w) -> bool:
    """원본이 해설지(hwpx·hwp)인가(손풀이를 끈 작업도 참)."""
    try:
        return _P()._원본종류(w) == "hwpx"
    except AttributeError:                      # 원본이 없는 대역
        return False


def 해설지(w) -> bool:
    """손풀이를 지을 해설지 입력 작업인가. `작업.json` 의 「손풀이」 가 false 면 끈다(옛 작업처럼 원문 그대로)."""
    return 해설입력(w) and (getattr(w, "정보", None) or {}).get("손풀이", True) is not False


def 원문줄들(w) -> list[dict]:
    """읽은 쪽들의 줄(판독 꼴) 차례대로, 줄마다 원문 id(L0001…)·쪽."""
    out, n = [], 0
    for k in w.차례들():
        for x in (w.읽은쪽(k) or {}).get("lines") or []:
            n += 1
            out.append(dict(x, id=f"L{n:04d}", 쪽=k))
    return out


def 문항들(w) -> list[tuple[str | None, list[dict]]]:
    """원문 줄을 문항으로 나눈다: 줄의 `문항`(해설읽기가 단 번호 글)이 바뀌면 새 문항. 없으면 통째로 한 문항."""
    out: list[tuple[str | None, list[dict]]] = []
    for x in 원문줄들(w):
        번호 = x.get("문항")
        번호 = str(번호) if 번호 not in (None, "") else None
        if out and out[-1][0] == 번호:
            out[-1][1].append(x)
        else:
            out.append((번호, [x]))
    return out


def 원문열쇠(원문: list[dict]) -> str:
    return hashlib.sha1(json.dumps([{k: x.get(k) for k in 원문칸} for x in 원문], ensure_ascii=False,
                                   sort_keys=True).encode("utf-8")).hexdigest()


def 대본경로(w, q: int) -> Path:
    return w.폴더 / "대본" / f"q{q:03d}.json"


def 대본(w, q: int) -> dict | None:
    p = 대본경로(w, q)
    try:
        return json.loads(글읽기(p)) if p.is_file() else None
    except ValueError:
        return None


def 문제경로(w, q: int) -> Path | None:
    r"""문항 q 의 문제 자료: 작업 폴더 `문제\q<번호>.json`(번호 글 그대로, 다음 세 자리 채움).
    번호 없는 문항은 차례로 `q001.json`. 없으면 None. 작업의 「문제밀기」(문제 번호 = 해설 번호 + 밀기, 10-4)를 따른다."""
    번호 = 문항들(w)[q - 1][0]
    밀기 = int((getattr(w, "정보", None) or {}).get("문제밀기") or 0)
    if 번호 and 밀기 and str(번호).isdigit():
        번호 = str(int(번호) + 밀기)
    후보 = []
    if 번호:
        후보.append(f"q{번호}.json")
        if str(번호).isdigit():
            후보.append(f"q{int(번호):03d}.json")
    else:
        후보.append(f"q{q:03d}.json")
    for 이름 in 후보:
        p = w.폴더 / "문제" / 이름
        if p.is_file():
            return p
    return None


def 문제(w, q: int) -> dict | None:
    """문항 q 의 문제(10-3 꼴, 읽을 칸만). 없거나 깨졌으면 None."""
    p = 문제경로(w, q)
    try:
        d = json.loads(글읽기(p)) if p else None
    except (OSError, ValueError):
        return None
    return 보낼문제(d) if isinstance(d, dict) else None


def 보낼문제(d: dict) -> dict:
    """요청에 실을 문제 칸(번호·발문·보기·선지·정답·그림 설명). 그림 파일·원본 자리는 안 보낸다."""
    out = {}
    for k in 문제칸:
        v = d.get(k)
        if k == "그림":
            v = [str(g.get("설명") or "") for g in v if isinstance(g, dict) and g.get("설명")] if isinstance(v, list) else []
        if v not in (None, "", []):
            out[k] = v
    return out


def 문제글(문제값: dict | None) -> str:
    """문제의 글 전체(발문·보기·선지·그림 설명). 머리 식 대조와 그림 글 근거에 쓴다."""
    if not 문제값:
        return ""
    조각 = [str(문제값.get("발문") or "")]
    for k in ("보기", "선지", "그림"):
        조각 += [str(v) for v in 문제값.get(k) or []]
    return " ".join(c for c in 조각 if c)


def 남은문항(w) -> list[int]:
    """지을 문항 차례(1부터): 대본이 없거나 원문이 바뀐 것."""
    out = []
    for q, (_, 원문) in enumerate(문항들(w), 1):
        d = 대본(w, q)
        if not d or d.get("원문열쇠") != 원문열쇠(원문):
            out.append(q)
    return out


# ───────────────────────────────────────────── 요청 · 가짜
def _보낼줄(x: dict) -> dict:
    return {k: x[k] for k in 원문칸 if k in x and x[k] not in (None, "")}


# 다시 짓기 요청: 시스템 지침은 그대로 두고 사용자 메시지에 덧붙인다
지금칸 = tuple(대본스키마["properties"]["줄"]["items"]["properties"]) + L.구조칸
덧규칙 = ("고칠 점을 먼저 따른다.", "`고침: true` 줄은 글·식을 그대로 둔다.", "고칠 점과 상관없는 줄은 될수록 그대로 둔다.")
칩뜻 = {
    "더 짧게": "줄 수를 지금 대본의 70% 이하로(10줄이면 7줄 이하) 줄인다. 식은 빼지 말고 말을 줄인다. "
              "바로 이어지는 계산 단계는 한 줄로 합치고(`$a=b=c$`), 앞 줄을 되풀이하는 줄과 덧말은 뺀다. "
              "조건 정리 첫 줄과 결론 줄은 남긴다.",
    "계산 단계 더 자세히": "건너뛴 식 변형을 한 줄에 하나씩 풀어 쓴다. 결론과 답은 그대로 둔다.",
    "말을 풀어서": "식만 있는 줄에 무엇을 왜 하는지 짧은 말을 붙인다. 식과 줄 차례는 그대로 둔다.",
    "강조 줄이기": "지금 대본의 줄을 그대로 옮기고 `표시` 칸만 고친다: 줄 수·차례·`text`·`원문` 은 한 글자도 바꾸지 않고, "
               "줄을 합치거나 나누지 않는다. `표시` 는 결론 줄의 답 하나(`뜻: 답`)만 남기고, 나머지 줄의 "
               "`상자`·`동그라미`·`밑선`·`글자` 표시는 모두 비운다(`표시: []`). `갈래`·`이음` 표시는 자리 표시라 그대로 둔다. "
               "`역할: 강조` 줄은 `본문` 으로.",
    "나란한 풀이 세로로": "`칸` 0·1·2 로 나란히 놓은 풀이 줄을 모두 `칸: null` 로 바꿔 위에서 아래로 차례대로 놓는다. "
                     "경우 나눔이면 머리 줄 아래에 `깊이` 를 하나 더 주어 잇는다. 그림 옆에 둔 줄(그림 줄 `칸: 0`, "
                     "풀이 `칸: 1`)은 그대로 둔다. 글·식은 바꾸지 않는다.",
    "설명 더": "해설 줄에서 온 줄(`덧: false`)의 글·식·차례는 그대로 두고 설명만 늘린다. 건너뛴 계산은 메움 줄(`덧: true`)로 "
             "펴고, 공식·성질·조건을 쓴 줄에는 `까닭` 을 붙인다. 요청의 설명 정도를 따른다.",
    "설명 덜": "해설 줄에서 온 줄(`덧: false`)의 글·식·차례는 그대로 두고 설명만 줄인다. 설명 줄과 메움 줄(`덧: true`)을 "
             "빼고, 보면 아는 줄의 `까닭` 은 지운다. 머리와 단계 제목은 남긴다. 요청의 설명 정도를 따른다.",
}
칩뜻["경우 나눔 세로로"] = 칩뜻["나란한 풀이 세로로"]       # 1.3.0 의 칩 이름(옛 작업의 「모든 문항 요청」에 남은 것)


def 고칠점펼침(고칠점: str) -> str:
    """고칠 점의 칩 이름마다 할 일을 붙인다(「더 짧게: 줄 수를 …」). 적은 말은 그대로, 쉼표·줄바꿈으로 나눈 조각 단위."""
    칩 = 설명칩고르기(고칠점)                  # 더·덜이 같이 있으면 뒤의 것만 보낸다
    return "\n".join(f"- {s}: {칩뜻[s]}" if s in 칩뜻 else f"- {s}"
                     for s in _고칠조각(고칠점) if s not in 설명칩 or s == 칩)


def 지금대본(w, q: int) -> list[dict]:
    """지금 쓰는 대본줄을 보낼 꼴로(스키마 칸 + 직접 고친 줄은 `고침: true`). 안 지었거나 원문이 바뀐 문항은 빈 목록."""
    d = 대본(w, q)
    원문 = 문항들(w)[q - 1][1]
    if not d or d.get("원문열쇠") != 원문열쇠(원문) or not d.get("줄"):
        return []
    out = []
    for z in d["줄"]:
        x = {k: z[k] for k in 지금칸 if k in z}
        if z.get("고침"):
            x["고침"] = True
        out.append(x)
    return out


def 덧글(w, q: int, 고칠점: str = "") -> str:
    """해설 줄 뒤에 덧붙일 글. 고칠 점도 직접 고친 줄도 없으면 빈 글(처음 짓기와 같은 요청)."""
    고칠점 = (고칠점 or "").strip()
    지금 = 지금대본(w, q)
    고친 = any(z.get("고침") for z in 지금)
    if not 고칠점 and not 고친:
        return ""
    조각 = []
    if 지금:
        조각.append("지금 대본(사용자가 직접 고친 줄은 고침: true):\n" + json.dumps(지금, ensure_ascii=False))
    if 고칠점:
        조각.append("고칠 점:\n" + 고칠점펼침(고칠점))
    규칙 = [r for r in 덧규칙 if (고칠점 or "고칠 점" not in r) and (고친 or "고침" not in r)]
    조각.append("다시 짓는 규칙:\n" + "\n".join(f"- {r}" for r in 규칙))
    return "\n\n".join(조각)


def 첫글(w, q: int, 정도: str | None = None) -> str:
    """요청 첫 조각: 문제(있으면) · 해설 줄 · 설명 정도. 처음 짓기와 다시 짓기가 같다(고칠 점은 둘째 조각,
    설명 칩이 있는 요청만 설명 정도가 한 단 다름)."""
    번호, 원문 = 문항들(w)[q - 1]
    머리 = f"문항 {번호}" if 번호 else "문항 하나"
    문 = 문제(w, q)
    글 = (머리 + " 문제:\n" + json.dumps(문, ensure_ascii=False) if 문 else 머리 + " 문제: 없음") + "\n\n"
    글 += 머리 + " 해설 줄:\n" + json.dumps([_보낼줄(x) for x in 원문], ensure_ascii=False)
    return 글 + f"\n\n설명 정도: {정도 or 설명정도(w)}"


def 요청(w, q: int, 고칠점: str = "") -> dict:
    m, e = 모델(w)
    정도 = 요청정도(w, q, 고칠점)
    내용 = [{"type": "text", "text": 첫글(w, q, 정도)}]
    덧 = 덧글(w, q, 고칠점)
    if 덧:
        내용.append({"type": "text", "text": 덧})
    검 = 검산켬(w)
    return {"지침": 지침(검), "내용": 내용, "모델": m, "effort": e, "스키마": 구조스키마(검), "정도": 정도, "검산": 검}


def 보완글(응답, 빠짐: list[tuple[str, str]]) -> str:
    """한 번 더 짓기(자기 점검)에 덧붙일 글: 앞서 낸 대본 + 빠지거나 바뀐 원문 식(원문 글자 그대로)."""
    줄 = 응답 if 구조인가(응답) else 응답.get("줄") if isinstance(응답, dict) else None
    return ("앞서 낸 대본:\n" + json.dumps(줄 or [], ensure_ascii=False) +
            "\n\n앞서 낸 대본에서 해설 식이 빠지거나 바뀌었다. 아래 식을 숫자·부호·가운데 단계까지 글자 그대로 그 원문 줄을 "
            "가리키는 원문 줄(`덧: false`)에 넣고, 나머지 줄은 그대로 두어 대본 전체를 다시 낸다:\n" +
            "\n".join(f"- {i}: ${식}$" for i, 식 in 빠짐))


def _합성(원문: list[dict]) -> dict:
    """시험 응답이 없을 때: 원문 줄을 그대로 대본줄로(말투는 안 바꿈). 끝 줄 앞 띄움 1, 끝 줄 첫 식에 핵심 상자 하나."""
    줄들 = []
    for x in 원문:
        줄들.append({"kind": x.get("kind") or "본문", "text": x.get("text") or "", "to": x.get("to"),
                   "역할": x.get("역할") or "본문", "깊이": x.get("깊이", 0) or 0, "답상자": bool(x.get("답상자")),
                   "이음": False, "묶음": 0, "왼묶음": x.get("왼묶음") or 0, "왼묶음꼴": x.get("왼묶음꼴") or "",
                   "칸": None, "띄움": 0, "표시": [], "원문": [x["id"]]})
    본문 = [z for z in 줄들 if z["kind"] == "본문"]
    if len(본문) >= 2:
        본문[-1]["띄움"] = 1
        m = re.search(r"\$([^$]+)\$", 본문[-1]["text"])
        if m:
            본문[-1]["표시"] = [{"항": m.group(1).strip(), "꼴": "상자", "뜻": "핵심"}]
    return {"줄": 줄들}


def 가짜(w, q: int, 원문: list[dict], 보완: bool = False):
    """시험 응답: `시험응답\\qNNN.json`(보완 짓기는 `qNNN_보완.json` 이 있으면 그것), 없으면 합성 대본."""
    def 만들기():
        폴더 = w.폴더 / "시험응답"
        for 이름 in ([f"q{q:03d}_보완.json"] if 보완 else []) + [f"q{q:03d}.json"]:
            if (폴더 / 이름).is_file():
                return (폴더 / 이름).read_text("utf-8")
        return _합성(원문)
    return 만들기


# ───────────────────────────────────────────── 식 보존
_식 = re.compile(r"\$([^$]+)\$")
_지울명령 = re.compile(r"\\(?:left|right|displaystyle|textstyle)(?![A-Za-z])|\\[,;:! ]|~")
_같은명령 = ((re.compile(r"\\[dt]frac(?![A-Za-z])"), r"\\frac"), (re.compile(r"\\leq(?![A-Za-z])"), r"\\le"),
          (re.compile(r"\\geq(?![A-Za-z])"), r"\\ge"), (re.compile(r"\\neq(?![A-Za-z])"), r"\\ne"),
          (re.compile(r"\\to(?![A-Za-z])"), r"\\rightarrow"))


def 식열쇠(t: str) -> str:
    """식 글 → 맞춰 볼 열쇠: `$`·빈칸·중괄호·`\\left`·`\\right`·간격 명령을 빼고 같은 뜻 명령을 하나로."""
    P = _P()
    t = P.확률기호(P.낱자수식(t or ""))
    t = _지울명령.sub("", t.replace("$", ""))
    for r, v in _같은명령:
        t = r.sub(v, t)
    return re.sub(r"[\s{}]+", "", t)


def _원문식(x: dict) -> list[str]:
    P = _P()
    if x.get("kind") == "그림":
        return []
    t = P.확률기호(P.낱자수식(x.get("text") or ""))
    return [k for k in (식열쇠(m.group(1)).rstrip(",.") for m in _식.finditer(t)) if k]   # 끝 쉼표·마침표는 문장 부호


# 열쇠는 빈칸을 뺀 글이라(`\thereforeA=…`) 명령 뒤 글자 검사를 못 한다. 긴 이름부터 맞춘다.
_머리이음 = re.compile(r"(?:\\(?:therefore|because|Longrightarrow|Rightarrow|implies)|[∴∵⟹⇒])+")


def 실렸나(k: str, 전부: str) -> bool:
    r"""원문 식 열쇠 k 가 대본 글 열쇠(줄을 이어 붙인 것)에 있나. 통째로 없어도 `=` 가 둘 이상인 사슬이면 조각이 저마다
    `A=B` 하나는 통째로만 본다. 쉼표로 이은 식 둘(`C_{21}=…=-4,~C_{31}=…=-1`)은 둘로 나눠 본다.
    식 머리의 잇는 기호(∴·∵·⟹)는 떼고도 본다. 모델이 `∴A=…` 를 `⟹ A=…` 로 바꿔 쓰면 같은 식이다."""
    if k in 전부:
        return True
    m = _머리이음.match(k)
    if m and k[m.end():] and 실렸나(k[m.end():], 전부):
        return True
    if "=" in k and k.count(",") == 1:
        앞, 뒤 = k.split(",")
        if "=" in 앞 and "=" in 뒤:
            return 실렸나(앞, 전부) and 실렸나(뒤, 전부)
    조각 = [c for c in k.split("=") if c]
    return k.count("=") >= 2 and len(조각) >= 2 and all(c in 전부 for c in 조각)


_관계 = re.compile(r"[=<>+\-]|\\(?:le|ge|ne|times|div|cdot|frac|sqrt|Rightarrow|rightarrow|therefore|sum|int|lim)(?![A-Za-z])")


def 계산식(k: str) -> bool:
    """식 열쇠가 풀이 단계인가(관계·연산이 있거나 길다). 채점은 둘 다 하고 덧붙이기는 계산식만."""
    return bool(_관계.search(k)) or len(k) > 8


def 식보존(원문: list[dict], 줄들: list[dict]) -> dict:
    """원문 줄의 `$…$` 식마다 대본 글 전체(줄을 이어 붙인 열쇠)에 들어 있나.
    {"전체", "보존", "빠짐": [(id, 식)], "계산식": [전체, 보존]}. 등호 잇기로 두 줄에 나뉜 식도 이어 붙인 글에서 찾는다."""
    전부 = "".join(식열쇠(z.get("text") or "") for z in 줄들 if z.get("kind") != "그림")
    빠짐, 전체, 계 = [], 0, [0, 0]
    for x in 원문:
        for k in _원문식(x):
            전체 += 1
            있음 = 실렸나(k, 전부)
            if not 있음:
                빠짐.append((x["id"], k))
            if 계산식(k):
                계[0] += 1
                계[1] += 있음
    return {"전체": 전체, "보존": 전체 - len(빠짐), "빠짐": 빠짐, "계산식": 계}


# ───────────────────────────────────────────── 자기 점검
# 짓기 뒤 0원 검사. 원문 식이 빠진 자리에 모델이 줄이거나(`z=f(1,-1)=-1` → `z=-1`) 바꿔 쓴(숫자 하나 다름) 식이 있으면
# 그 식을 원문 식으로 바꿔 넣는다. 옛 길은 원문 줄을 통째로 덧붙여 같은 내용이 두 번 나오고 틀린 줄도 남았다
#. 짝이 없을 때만 빠진 식만 담은 줄을 덧붙인다.
_머리이음글 = re.compile(r"^\s*(?:(?:\\(?:therefore|because|Longrightarrow|Rightarrow|implies)(?![A-Za-z])|[∴∵⟹⇒])\s*)+")
닮음문턱 = 0.6


def _머리떼기(k: str) -> str:
    m = _머리이음.match(k)
    return k[m.end():] if m else k


def 원문식들(x: dict) -> list[tuple[str, str]]:
    """원문 줄의 `$…$` 식 [(원문 글자, 열쇠)]. 끝 쉼표·마침표는 문장 부호라 뗀다. 그림 줄은 빈 목록."""
    if x.get("kind") == "그림":
        return []
    out = []
    for m in _식.finditer(x.get("text") or ""):
        글 = m.group(1).strip().rstrip(",.").strip()
        k = 식열쇠(글).rstrip(",.")
        if k:
            out.append((글, k))
    return out


def _원문전부(원문: list[dict]) -> str:
    return "".join(식열쇠(x.get("text") or "") for x in 원문 if x.get("kind") != "그림")


def 새식인가(k: str, 원문전부: str) -> bool:
    """대본 식 열쇠 k 가 원문 어디에도 없는 계산식인가(잇는 기호만 있는 식·이름 하나는 뺀다)."""
    본 = _머리떼기(k)
    return bool(본) and 계산식(본) and not 실렸나(k, 원문전부)


_관계식 = re.compile(r"[=<>]|\\(?:le|ge|ne|leq|geq|neq|Leftrightarrow|Rightarrow|rightarrow|to)(?![A-Za-z])")
_이름아님 = re.compile(r"[+\-]|\\(?:times|cdot|div)(?![A-Za-z])")


def 확인할새식(식: str, 원문전부: str) -> bool:
    r"""새 식(`새식들`) 가운데 「확인할 곳」(대본 줄 `의심`)에 올릴 것인가. 셋은 뺀다: 관계(=·<·⇒)가 없는 식(`$\triangle$`·`$\times$`), `\mathrm` 표기만 다른 식,
    원문에 `=값` 으로 있는 값을 「이름=값」 으로 되풀이한 결론(`∴ d=6`, 이름에 +·−·곱이 없을 때). `=S_x` 처럼 이름만 가리키는
    조각도 뺀다. 채점(`새식` 수)은 그대로."""
    k = _머리떼기(식열쇠(식)).replace(r"\mathrm", "")
    전부 = 원문전부.replace(r"\mathrm", "")
    if not k or not _관계식.search(k) or 실렸나(k, 전부):
        return False
    마디 = k.split("=")
    이름 = re.sub(r"\([^()]*\)", "", 마디[0])                # 이름의 괄호 안(`f'(-1)` 의 -1)은 연산이 아니다
    if len(마디) == 2 and 마디[1] and ("=" + 마디[1]) in 전부 and 이름 and not _이름아님.search(이름):
        return False
    return not (len(마디) == 2 and not 마디[0] and _이름만.fullmatch(마디[1]))


_이름만 = re.compile(r"[A-Za-z](?:_[A-Za-z]+)?")
_대입말 = re.compile(r"\s*(?:를|을|로|으로)?\s*(?:다시\s*)?(?:대입|치환|되돌)")


def 확인할설명식(식: str, 뒷말: str, 줄글: str, 근거전부: str) -> bool:
    """설명 글(까닭·단계 제목)의 식을 「확인할 곳」에 올릴 것인가. `확인할새식` 에 더해 둘을 뺀다:
    늘 참인 식(`항등식.참인가`), 그리고 「$x=2$ 대입」 처럼 한 일을 알리는 말인데 넣은 것이 그 줄에 실제로 보이는 것."""
    if not 확인할새식(식, 근거전부) or 항등식.참인가(식):
        return False
    마디 = 식열쇠(식).split("=")
    if _대입말.match(뒷말) and len(마디) == 2 and 마디[1] and any(re.fullmatch(r"[a-z]", m) for m in 마디):
        줄식 = " ".join(식열쇠(f) for f in _식들(줄글))                # 왼쪽 자리에 오른쪽을 넣는다: 오른쪽이 줄에 보여야 함
        return not re.search(r"(?<![0-9A-Za-z\\])" + re.escape(마디[1]) + r"(?![0-9A-Za-z])", 줄식)
    return True


def 원문식인가(f: str, 원문키들) -> bool:
    """대본 식 열쇠 f 가 원문 식 하나 그대로이거나 그 식의 `=`·`,` 마디를 이은 조각인가."""
    f = _머리떼기(f)
    for k in 원문키들:
        for 덩이 in [_머리떼기(k)] + _머리떼기(k).split(","):
            마디 = 덩이.split("=")
            if any("=".join(마디[a:b]) == f for a in range(len(마디)) for b in range(a + 1, len(마디) + 1)):
                return True
    return False


def 닮음(f: str, k: str) -> float:
    """대본 식 열쇠 f 가 원문 식 열쇠 k 를 줄이거나 바꿔 쓴 것인가(0~1). f 가 k 의 조각이면 1(줄여 씀),
    `=` 의 맨 왼쪽이나 맨 오른쪽이 같으면 0.8(가운데 단계를 뺌·한쪽 값이 바뀜), 그 밖은 글자 닮음 비율."""
    from difflib import SequenceMatcher
    f = _머리떼기(f)
    if not f or not k:
        return 0.0
    if len(f) >= 3 and f in k:
        return 1.0
    s = SequenceMatcher(None, f, k).ratio()
    if "=" in f and "=" in k:
        fa, ka = f.split("="), k.split("=")
        if (fa[0] and fa[0] == ka[0]) or (fa[-1] and fa[-1] == ka[-1]):
            s = max(s, 0.8)
    return s


def 빠진식들(원문: list[dict], 줄들: list[dict], 뺀=(), 지킬=()) -> list[tuple[str, str, str]]:
    """대본에 안 실린 원문 계산식 [(원문 id, 원문 글자, 열쇠)]. 뺀 원문 줄·직접 고친 줄(지킬 = 그 글)이 가리킨 원문 줄은 뺀다."""
    전부 = "".join(식열쇠(z.get("text") or "") for z in 줄들 if z.get("kind") != "그림")
    지킨id = {i for z in 줄들 if z.get("text") in set(지킬) for i in z.get("원문") or []}
    out = []
    for x in 원문:
        if x["id"] in set(뺀) or x["id"] in 지킨id:
            continue
        for 글, k in 원문식들(x):
            if 계산식(k) and not 실렸나(k, 전부):
                out.append((x["id"], 글, k))
    return out


def _줄식들(t: str) -> list[tuple[re.Match, str]]:
    return [(m, 식열쇠(m.group(1)).rstrip(",.")) for m in _식.finditer(t or "")]


def 바꿔넣기(줄들: list[dict], 원문: list[dict], 지킬=()) -> list[tuple[str, str, str]]:
    """빠진 원문 식마다, 그 원문 줄을 가리킨 대본줄에서 그 식을 줄이거나 바꿔 쓴 식을 찾아 원문 식으로 바꾼다(제자리).
    줄들은 고쳐 쓴다. 바꾼 것 [(원문 id, 옛 대본 식 글자, 넣은 원문 식 글자)]."""
    원문키들 = [k for x in 원문 for _, k in 원문식들(x)]
    짝들 = []
    for 원id, 글, k in 빠진식들(원문, 줄들, 지킬=지킬):
        for j, z in enumerate(줄들):
            if z.get("kind") == "그림" or 원id not in (z.get("원문") or []) or z.get("text") in set(지킬):
                continue
            for n, (m, f) in enumerate(_줄식들(z.get("text"))):
                s = 닮음(f, k)
                조각 = s == 1.0                      # 원문 식의 조각(줄여 씀)이면 원문 식으로 넓혀도 잃는 것이 없다
                if 조각 or (not 원문식인가(f, 원문키들) and s >= 닮음문턱):
                    짝들.append((s, 원id, 글, k, j, n))
    바꾼, 쓴식, 찬k = [], set(), set()
    for s, 원id, 글, k, j, n in sorted(짝들, key=lambda v: -v[0]):
        if (j, n) in 쓴식 or (원id, k) in 찬k:
            continue
        쓴식.add((j, n))
        찬k.add((원id, k))
        바꾼.append((원id, j, n, 글))
    out = []
    for j in sorted({b[1] for b in 바꾼}):                 # 한 줄 안에서는 뒤 식부터 바꿔야 자리가 안 밀린다
        z = 줄들[j]
        t = z.get("text") or ""
        식들 = _줄식들(t)
        for 원id, _, n, 글 in sorted((b for b in 바꾼 if b[1] == j), key=lambda b: -b[2]):
            m = 식들[n][0]
            옛 = m.group(1)
            머리 = _머리이음글.match(옛)
            새 = (머리.group(0) if 머리 and not _머리이음글.match(글) and not 글.startswith("=") else "") + 글
            t = t[:m.start(1)] + 새 + t[m.end(1):]
            out.append((원id, 옛.strip(), 글))
        z["text"] = t
    return out


def 새식들(원문: list[dict], 줄들: list[dict], 지킬=()) -> list[tuple[int, str]]:
    """원문 어디에도 없는 대본 계산식 [(줄 차례, 식 글자)]. 직접 고친 줄은 뺀다."""
    원문전부 = _원문전부(원문)
    out = []
    for j, z in enumerate(줄들):
        if z.get("kind") == "그림" or z.get("text") in set(지킬):
            continue
        for m, f in _줄식들(z.get("text")):
            if 새식인가(f, 원문전부):
                out.append((j, m.group(1).strip()))
    return out


def 겹친덧붙임(원문: list[dict], 줄들: list[dict]) -> int:
    """덧붙인(`보충`) 줄 가운데 내용이 다른 줄과 겹치는 수: 그 줄의 계산식이 다른 줄에 이미 있거나, 다른 줄의 식이
    그 식을 줄이거나 바꿔 쓴 것(`바꿔넣기` 가 짝짓는 기준과 같음: 조각이거나, 원문 식이 아니면서 닮음 문턱 이상)이면 겹침."""
    원문키들 = [k for x in 원문 for _, k in 원문식들(x)]
    n = 0
    for j, z in enumerate(줄들):
        if not z.get("보충") or z.get("kind") == "그림":
            continue
        남 = [y for i, y in enumerate(줄들) if i != j and y.get("kind") != "그림"]
        남전부 = "".join(식열쇠(y.get("text") or "") for y in 남)
        남식 = [f for y in 남 for _, f in _줄식들(y.get("text"))]
        for _, k in _줄식들(z.get("text")):
            본 = _머리떼기(k)
            if not 본 or not 계산식(본):
                continue
            if 실렸나(k, 남전부) or any((s := 닮음(f, k)) == 1.0 or (s >= 닮음문턱 and not 원문식인가(f, 원문키들))
                                         for f in 남식):
                n += 1
                break
    return n


# ───────────────────────────────────────────── 구조 펴기
def 구조인가(data) -> bool:
    """구조 대본(`단계` 가 있음)인가. 옛 응답(`줄` 만)은 거짓."""
    return isinstance(data, dict) and isinstance(data.get("단계"), list)


# 정답 표시: 해설의 「1. 정답 ③」 줄은 노트에 따로 옮기지 않고, 정답 기호를 결론 줄 끝에 한 번 붙인다.
# 모델이 그 줄을 위·끝·안 옮김으로 들쭉날쭉 놓고, 번호 동그라미 옆에 「1. 정답 ③」 이 또 나왔다.
_정답줄 = re.compile(r"\s*(?:\d{1,3}\s*[.)]\s*)?[\[【〈<(]?\s*정\s*답\s*[\]】〉>)]?\s*[:：]?\s*([①-⑩])\s*[.。]?\s*$")


def 정답줄인가(t) -> bool:
    """「정답 ③」·「1. 정답 ③」·「[정답] ③」 처럼 정답 기호만 있는 줄."""
    return bool(_정답줄.match(str(t or "")))


def 정답기호(원문: list[dict], 문제값: dict | None = None) -> str:
    """문항의 정답 기호(①~⑩): 문제의 `정답` 이 먼저, 없으면 해설의 정답 줄. 기호가 아니면 빈 글."""
    v = str((문제값 or {}).get("정답") or "").strip()
    if len(v) == 1 and v in "①②③④⑤⑥⑦⑧⑨⑩":
        return v
    for x in 원문:
        m = _정답줄.match(str(x.get("text") or ""))
        if m:
            return m.group(1)
    return ""


def 결론줄(줄들: list[dict]) -> dict | None:
    """답상자·역할 결론인 끝 줄(해설에 답 줄이 없어 더한 `덧` 결론도), 없으면 마지막 원문 본문 줄."""
    본문 = [x for x in 줄들 if x.get("kind", "본문") == "본문" and x.get("역할") not in ("머리", "단계머리")]
    결론 = [x for x in 본문 if x.get("답상자") or x.get("역할") == "결론"]
    return (결론 or [x for x in 본문 if not 제외줄(x)] or [None])[-1]


def 답상자하나로(줄들: list[dict]) -> None:
    """답 형광은 마지막 답에만: 끝 결론보다 앞선 답상자 줄 가운데 답이라 짚은 항이 없는 줄(중간 식)은 보통 줄로 돌린다(제자리)."""
    답줄 = [x for x in 줄들 if x.get("답상자")]
    for x in 답줄[:-1]:
        if not any(isinstance(v, dict) and v.get("뜻") == "답" for v in x.get("표시") or []):
            x["답상자"] = False


def 답붙이기(줄들: list[dict], 답: str) -> None:
    """정답 기호를 결론 줄(답상자·역할 결론, 없으면 마지막 원문 본문 줄) 끝에 붙인다(제자리). 이미 있으면 그대로."""
    대상 = 결론줄(줄들) if 답 else None
    if 대상 is not None and 답 not in str(대상.get("text") or ""):
        대상["text"] = str(대상.get("text") or "").rstrip() + " " + 답


def 제외줄(x: dict) -> bool:
    """식 보존 채점·바꿔 넣기·새 식 경보에서 빼는 줄: 덧(메움·설명 줄·더한 그림·표)과 머리·단계머리 줄."""
    return bool(x.get("덧")) or x.get("역할") in ("머리", "단계머리")


def _글(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _식들(t: str) -> list[str]:
    return [m.group(1).strip() for m in _식.finditer(t or "")]


def _있는식(식: str, 전부: str) -> bool:
    k = 식열쇠(식).rstrip(",.")
    return not k or 실렸나(k, 전부) or 실렸나(_머리떼기(k), 전부)


def _줄칸(z: dict, **더) -> dict:
    """모델 줄(빠진 칸은 기본값) + 구조 칸."""
    x = {"kind": "본문", "to": None, "역할": "본문", "깊이": 0, "답상자": False, "이음": False, "묶음": 0, "왼묶음": 0,
         "왼묶음꼴": "", "칸": None, "띄움": 0, "표시": [], "원문": []}
    x.update({k: v for k, v in z.items() if v is not None})
    if x.pop("덧글", None):
        x["덧"], x["역할"] = True, "덧말"
    x.update(더)
    for k in ("까닭", "짝앞", "짝"):
        if not _글(x.get(k)):
            x.pop(k, None)
    if not x.get("덧"):
        x.pop("덧", None)
    return x


def _그림글(원문: list[dict], 문제값: dict | None) -> tuple[str, list[str]]:
    """그림 명세 글 대조(`그림읽기.정리`)의 근거: (설명 글, 식 목록) = 문제 글 + 해설 식."""
    식들 = [k for x in 원문 for k in _식들(x.get("text") or "")]
    return 문제글(문제값) + " " + " ".join(str(x.get("text") or "") for x in 원문), 식들


_다른풀이머리 = re.compile(r"^\s*[\[［(<〈]?\s*다른\s*풀이\s*[\]］)>〉]?\s*:?\s*$")


_다른풀이앞 = re.compile(r"^\s*[\[［(<〈]\s*다른\s*풀이\s*[\]］)>〉]")


def 축맞추기(명세):
    """JSON 글로 받은 그림 명세의 `축`·`틀` 을 그림 읽기 꼴로 맞춘다. 글 명세는 스키마가 안 묶어 모델이 줄인 꼴을 낸다."""
    if not isinstance(명세, dict):
        return 명세
    a = 명세.get("축")
    if isinstance(a, dict):
        새 = {k: a.get(k) for k in ("x이름", "y이름", "원점") if isinstance(a.get(k), str)}
        for 옛, k in (("x", "x이름"), ("y", "y이름")):
            if k not in 새 and isinstance(a.get(옛), str):
                새[k] = a[옛] if a[옛].startswith("$") or not a[옛] else f"${a[옛]}$"
        if "원점" not in 새:
            새["원점"] = "$O$" if a.get("원점") is True else ""
        눈금, 글들 = a.get("눈금") or [], a.get("눈금글") or []
        새["눈금"] = []
        for i, t in enumerate(눈금 if isinstance(눈금, list) else []):
            if isinstance(t, dict):
                새["눈금"].append(t)
            elif isinstance(t, (int, float)) and not isinstance(t, bool):
                글 = 글들[i] if i < len(글들) and isinstance(글들[i], str) else f"${t:g}$"
                새["눈금"].append({"축": "x", "값": t, "글": 글})
        명세 = dict(명세, 축=새)
    return 명세


# ── 표 칸의 근거. 그림 글 대조(`그림읽기.글맞나`)는 원문에 그대로 있는 낱말만 둬서 모델이 쓴 판정 말(참·거짓·옳음)과
# 동작 말(양변 변환)까지 지웠다. 판정은 정답과, 동작은 아래 닫힌 낱말 목록과 대조한다.
_맞음말 = {"○", "⭕", "O", "참", "옳음", "맞음"}
_틀림말 = {"×", "❌", "X", "거짓", "틀림", "옳지 않음"}
_부정발문 = re.compile(r"옳지\s*않|틀린|거짓인|잘못|성립하지\s*않|참이\s*아닌")
_보기표지 = re.compile(r"\(([a-h]|[가-하]|i{1,3}|iv|v)\)|([ㄱ-ㅎ])\s*[.)]?")
_선지기호 = "①②③④⑤⑥⑦⑧⑨⑩"
_일머리 = re.compile(r"하는\s*일|방법")
# 동작 말 → 원문·문제에 있어야 할 흔적(None = 어느 풀이에나 있는 손질이라 흔적을 안 봄)
_동작말 = {"변환": r"변환|\\mathcal", "역변환": r"역변환|\\mathcal\{?L\}?\^\{-1\}", "미분": r"미분|도함수|'|\\frac\{d",
        "적분": r"적분|\\int", "대입": None, "나누기": None, "곱하기": None, "더하기": None, "빼기": None, "묶기": None,
        "정리": None, "전개": None, "통분": None, "약분": None, "이항": None, "계산": None, "인수분해": None}
_대상말 = {"양변", "분자", "분모", "좌변", "우변", "항", "항마다", "각", "각각", "식", "괄호", "변환표", "공식", "나눠", "쪼개", "묶어"}


def _보기들(t: str) -> list[str]:
    return [m.group(1) or m.group(2) for m in _보기표지.finditer(str(t or "").replace("$", ""))]


def _해설정답(원문: list[dict]) -> str:
    from 툴.손필기 import 문제읽기 as Q
    return next((v for v in (Q.정답글(str(x.get("text") or "")) for x in 원문 if x.get("kind") != "그림") if v), "")


def 판정근거(원문: list[dict], 문제값: dict | None) -> tuple[str, str]:
    """표의 판정 칸을 믿을 정답: (정답 글, 어긋난 까닭). 문제의 정답이 먼저, 없으면 해설에 적힌 정답.
    둘 다 있는데 서로 다르면 정답은 빈 글이고 까닭이 있다. 선지 번호와 값(「③」과 「$8$」)은 선지 글로 대조한다."""
    문, 해 = str((문제값 or {}).get("정답") or "").strip(), _해설정답(원문)
    if not 문 or not 해:
        return 문 or 해, ""
    선지 = [str(c) for c in (문제값 or {}).get("선지") or []]

    def 값(v: str) -> str:
        return 식열쇠(v.replace("$", "")).rstrip(",.")

    def 꼴들(v: str) -> set[str]:
        n = _선지기호.find(v) + 1 if len(v) == 1 else 0
        if n:
            return {값(v), str(n)} | ({값(선지[n - 1])} if n <= len(선지) else set())
        return {값(v)}
    if 꼴들(문) & 꼴들(해):
        return 문, ""
    return "", f"문제의 정답 {문} 과 해설의 정답 {해} 가 다름"


def _판정대조(행들: list[list[str]], j: int, 정답: str, 문제값: dict | None) -> bool:
    """판정 열 j 의 참·거짓이 정답 선지와 맞나. 선지가 보기 묶음(「(b), (d)」)이거나 행이 선지(①~)일 때만 가리고,
    가릴 수 없으면 참(지금처럼 정답이 있다는 것만 근거)."""
    n = _선지기호.find(정답) if len(정답) == 1 else -1
    if n < 0:
        return True
    발문 = str((문제값 or {}).get("발문") or "")
    뒤집음 = bool(_부정발문.search(발문))
    if not 뒤집음 and re.search(r"않|아닌", 발문):             # 「수렴하지 않는 것」: 판정 말이 무엇을 뜻하는지 못 가림
        return True
    선지 = [str(c) for c in (문제값 or {}).get("선지") or []]
    고른 = 선지[n] if n < len(선지) else ""
    묶음 = set(_보기들(고른)) if not re.sub(r"[\s,·$와과]", "", _보기표지.sub("", 고른.replace("$", ""))) else set()
    for r in 행들:
        말 = r[j].strip() if j < len(r) else ""
        if 말 not in _맞음말 | _틀림말:
            continue
        머리 = r[0].strip()
        표지 = _보기들(머리)
        if 머리[:1] and 머리[:1] in _선지기호:
            든 = 머리[:1] == 정답
        elif 묶음 and len(표지) == 1:
            든 = 표지[0] in 묶음
        else:
            continue
        if (말 in _맞음말) != (든 != 뒤집음):
            return False
    return True


# ── 보기 문제(「ㄴ, ㅁ」처럼 선지가 보기 묶음)의 결론
_동그라미자음 = dict(zip("㉠㉡㉢㉣㉤㉥㉦㉧㉨㉩㉪㉫㉬㉭", "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"))
_결론표지 = re.compile(r"(?<![A-Za-z}\\\d'])\(([a-h]|[가-하]|i{1,3}|iv|v)\)|(?<![ㄱ-ㅎㅏ-ㅣ])([ㄱ-ㅎ])(?![ㄱ-ㅎㅏ-ㅣ])")


def _결론표지들(t: str) -> list[re.Match]:
    return list(_결론표지.finditer("".join(_동그라미자음.get(c, c) for c in str(t or ""))))


def 답보기(원문: list[dict], 문제값: dict | None) -> tuple[list[str], dict[str, str]]:
    """정답 선지가 보기 묶음이면 (맞는 보기 이름들, {문제의 모든 보기 이름: 보기 글}), 아니면 ([], {})."""
    정답 = 판정근거(원문, 문제값)[0]
    선지 = [str(c) for c in (문제값 or {}).get("선지") or []]
    n = _선지기호.find(정답) if len(정답) == 1 else -1
    if not 0 <= n < len(선지):
        return [], {}
    고른 = 선지[n].replace("$", "")
    표지 = _보기들(고른)
    if not 표지 or re.sub(r"[\s,·와과]", "", _보기표지.sub("", 고른)):
        return [], {}
    전체 = {k: "" for c in 선지 for k in _보기들(c)}
    for v in (문제값 or {}).get("보기") or []:
        m = _보기표지.match(str(v).strip())
        if m:
            전체[m.group(1) or m.group(2)] = str(v).strip()[m.end():].strip()
    return 표지, 전체


def _보기식(글: str) -> str:
    """보기 글이 식 하나(「$y=\\frac{1}{2}$」)면 그 열쇠, 아니면 빈 글."""
    m = re.fullmatch(r"\$([^$]+)\$\s*[.]?", 글)
    return 식열쇠(m.group(1)) if m else ""


def 결론흠(줄들: list[dict], 원문: list[dict], 문제값: dict | None) -> str:
    """결론 줄에 적힌 보기가 정답 선지의 보기와 다르면 까닭 한 줄, 맞거나 가릴 수 없으면 빈 글.
    보기 이름 대신 보기의 식을 모두 적은 결론(「y=1/2 과 y=3/2」)도 맞다."""
    답, 전체 = 답보기(원문, 문제값)
    줄 = 결론줄(줄들) if 답 else None
    if 줄 is None:
        return ""
    글 = str(줄.get("text") or "")
    적힌 = {m.group(1) or m.group(2) for m in _결론표지들(글)} & set(전체)
    if not 적힌:
        열 = 식열쇠(글)
        든 = {k for k, v in 전체.items() if (식 := _보기식(v)) and 실렸나(식, 열)}
        if 든 == set(답):
            return ""
    if 적힌 == set(답):
        return ""
    빠짐, 넘침 = [k for k in 답 if k not in 적힌], sorted(적힌 - set(답))
    return "정답의 보기는 " + ", ".join(답) + " 인데 결론 줄에 " + " · ".join(
        ([", ".join(빠짐) + " 빠짐"] if 빠짐 else []) + ([", ".join(넘침) + " 잘못 들어감"] if 넘침 else []))


def _표지글(이름: str) -> str:
    return 이름 if "ㄱ" <= 이름 <= "ㅎ" else f"({이름})"


def 결론고치기(줄들: list[dict], 원문: list[dict], 문제값: dict | None, 지킬=()) -> bool:
    """결론이 정답 선지의 보기와 다르면 바로 뒤에 「∴ 정답 : ㄴ, ㅁ」 줄을 더하고 앞 결론은 보통 줄로 돌린다(제자리).
    보기는 문제의 정답 선지에서만 온다. 사용자가 직접 고친 결론은 그대로 둔다."""
    줄 = 결론줄(줄들)
    if 줄 is None or 줄.get("text") in 지킬 or not 결론흠(줄들, 원문, 문제값):
        return False
    답 = ", ".join(_표지글(k) for k in 답보기(원문, 문제값)[0])
    새 = dict(줄, text="$\\therefore$ 정답 : " + 답, 역할="결론", 답상자=True, 깊이=0, 이음=False, 묶음=0, 왼묶음=0, 띄움=0,
             원문=list(줄.get("원문") or []), 표시=[{"항": 답, "꼴": "글자", "뜻": "답"}], _검산="")
    for k in ("까닭", "짝", "짝앞"):
        새.pop(k, None)
    줄["text"] = re.sub(r"\s*[①-⑩]\s*$", "", str(줄.get("text") or ""))
    줄["답상자"] = False
    if 줄.get("역할") == "결론":
        줄["역할"] = "본문"
    줄["표시"] = [v for v in 줄.get("표시") or [] if not (isinstance(v, dict) and v.get("뜻") == "답")]
    i = next(i for i, x in enumerate(줄들) if x is 줄)
    빈결론 = not re.sub(r"\\therefore|정\s*답|[\s$∴:.→]", "", 줄["text"])      # 「∴ 정답 ②」 처럼 내용이 없던 결론은 그 자리에
    줄들[i + (not 빈결론):i + 1] = [새]
    return True


def 답표시맞추기(줄: dict, 원문: list[dict], 문제값: dict | None) -> None:
    """결론 줄의 `답` 글자 표시가 정답이 아닌 데 붙었으면 정답 자리로 옮긴다(제자리).
    보기 묶음이면 적힌 보기 이름들, 아니면 정답 선지의 식이 결론 글에 그대로 있을 때 그 식."""
    글 = str(줄.get("text") or "")
    표시 = [v for v in 줄.get("표시") or [] if isinstance(v, dict)]
    답들 = [str(v.get("항") or "") for v in 표시 if v.get("뜻") == "답"]
    답, 전체 = 답보기(원문, 문제값)
    if 답:
        자리 = [m for m in _결론표지들(글) if (m.group(1) or m.group(2)) in 전체]
        if not 자리:
            return
        항 = 글[자리[0].start():자리[-1].end()]
        if "$" in 항 or 답들 == [항]:
            return
    else:
        정답 = 판정근거(원문, 문제값)[0]
        if 정답 in 답들:
            return
        n = _선지기호.find(정답) if len(정답) == 1 else -1
        선지 = [str(c) for c in (문제값 or {}).get("선지") or []]
        m = re.fullmatch(r"\s*\$([^$]+)\$\s*", 선지[n]) if 0 <= n < len(선지) else None
        항 = m.group(1).strip() if m else ""
        열 = 식열쇠(항)
        if not 열 or 항 not in 글 or not 답들 or any(열 in 식열쇠(d) or 식열쇠(d).strip("=") in 열 for d in 답들):
            return
    줄["표시"] = [v for v in 표시 if v.get("뜻") != "답"] + [{"항": 항, "꼴": "글자", "뜻": "답"}]


def 보기이름맞추기(data, 원문: list[dict], 문제값: dict | None, 지킬=()):
    """문제지가 ㄱ·ㄴ·ㄷ 이라 부르는 보기를 ㉠·㉡·㉢ 으로 바꿔 쓴 응답을 문제지 이름으로 되돌린 사본(줄 머리는 「ㄱ. 」)."""
    근거 = 문제글(문제값) + " ".join(str(x.get("text") or "") for x in 원문)
    if not re.search(r"(?<![ㄱ-ㅎㅏ-ㅣ])[ㄱ-ㅎ]\s*[.),]", 근거) or any(c in 근거 for c in _동그라미자음):
        return data

    def 돌(v, 칸=""):
        if isinstance(v, dict):
            return v if v.get("text") in 지킬 else {k: 돌(x, k) for k, x in v.items()}
        if isinstance(v, list):
            return [돌(x) for x in v]
        if not isinstance(v, str):
            return v
        if 칸 == "text":
            v = re.sub(r"^\s*([㉠-㉭])\s*[.)]?\s*(?=[^\s,·:㉠-㉭])", lambda m: m.group(1) + ". ", v)
        return "".join(_동그라미자음.get(c, c) for c in v)
    return 돌(data)


def 동작글인가(글: str, 근거: str) -> bool:
    """「양변 변환」·「분자 나누기」처럼 계산 동작만 부르는 짧은 글인가. 식·수·로마자·사실 주장(성립·수렴·존재 …)이 들면 거짓."""
    낱들 = 글.split()
    if not 낱들 or len(낱들) > 4 or re.search(r"[^가-힣\s]", 글) or 낱들[-1] not in _동작말:
        return False
    for 낱 in 낱들:
        if 낱 in _동작말:
            if _동작말[낱] and not re.search(_동작말[낱], 근거):
                return False
        elif 낱 == "라플라스":
            if not re.search(r"라플라스|\\mathcal", 근거):
                return False
        elif 낱 not in _대상말 and re.sub(r"(을|를|에|의)$", "", 낱) not in _대상말:
            return False
    return True


_끝동작 = {"확인", "대입", "비교", "보기", "들기", "찾기", "구하기", "계산", "나눔", "바꿈", "조사", "적용", "이용"}
_이름난까닭 = re.compile(r"(정리|판정법|판정|정의|법칙|공식|성질|미분법|적분법|치환|적분|미분)$")
_표지뒤 = r"\s*[.):]?(?![가-힣A-Za-z0-9])\s*"


def 보기줄들(단계들: list[dict], 이름들: list[str]) -> dict[str, tuple[str, list[dict]]]:
    """표의 보기 이름(ㄱ·가·①) → (그 보기를 푼 단계 제목에서 이름을 뗀 글, 그 보기를 푼 줄들)."""
    표지 = {k: re.compile(r"^[\s$]*(?:보기\s*)?\(?" + re.escape(k) + _표지뒤) for k in 이름들 if k}
    out = {k: ("", []) for k in 표지}
    for s in 단계들:
        제목 = _글(s.get("제목"))
        지금 = next((k for k, 꼴 in 표지.items() if 꼴.match(제목)), None)
        if 지금:
            out[지금] = (표지[지금].sub("", 제목).strip(), out[지금][1])
        for z in s.get("줄") or []:
            if not isinstance(z, dict):
                continue
            지금 = next((k for k, 꼴 in 표지.items() if 꼴.match(_글(z.get("text")))), 지금)
            if 지금:
                out[지금][1].append(z)
    return out


def 하는일채우기(옛글: str, 제목: str, 줄들: list[dict], 근거: str, 식전부: str) -> str:
    """원문에 글자 그대로 없어 비운 「하는 일」 칸에 넣을 근거 한 마디. 그 보기를 푼 줄에 이미 적힌 말에서만 고른다. 없으면 빈 글.
    차례: 모델 글이 원문 낱말 + 동작이면 그대로 · 반례 · 모델 글과 낱말이 겹치는 까닭 · 이름난 까닭(정리·판정법) · 단계 제목 · 남은 까닭."""
    근거 += " " + " ".join(_글(z.get("text")) for z in 줄들 if not z.get("덧"))
    낱들 = _식.sub(" ", 옛글).split()
    if 낱들 and 낱들[-1] in _끝동작 and all(_있는식(f, 식전부) for f in _식들(옛글)) and all(
            re.fullmatch(r"[가-힣]+", 낱) and re.sub(r"(을|를|에|의|로|으로)$", "", 낱) in 근거 for 낱 in 낱들[:-1]):
        return 옛글
    if "반례" in 근거 and ("반례" in 옛글 or "반례" in 제목):
        return "반례"
    까닭 = [c for c in (_글(z.get("까닭")) for z in 줄들) if c and len(re.sub(r"\\\\[A-Za-z]+|[\s${}]", "", c)) <= 14]
    뜻낱 = [낱[:3] for 낱 in re.findall(r"[가-힣]{2,}", 옛글)]
    겹친 = [c for c in 까닭 if any(낱 in c for 낱 in 뜻낱)]
    이름난 = [c for c in 까닭 if _이름난까닭.search(c)]
    제목 = "" if re.fullmatch(r"(보기|판정|답|결론|정답|풀이)?", 제목) else 제목
    return (겹친 + 이름난 + ([제목] if 제목 else []) + 까닭 + [""])[0]


def 줄인부정인가(글: str, 표지글: str, 원문: list[dict]) -> bool:
    """「일반적으로 성립 안 함」이 그 보기의 해설 줄 「(a) 일반적으로 성립하지 않는다」를 줄인 말인가."""
    m = re.fullmatch(r"([가-힣\s]+?)\s*안\s*(함|됨)", 글)
    표지 = _보기들(표지글)
    if not m or len(표지) != 1:
        return False
    찾을 = re.sub(r"\s", "", m.group(1)) + ("하지않" if m.group(2) == "함" else "되지않")
    return any(찾을 in re.sub(r"\s", "", str(x.get("text") or "")) and _보기들(x.get("text"))[:1] == 표지 for x in 원문)


def 빈열빼기(행들: list[list[str]], 머리행: bool) -> tuple[list[list[str]], int]:
    """몸통이 다 빈 열(머리 글만 남은 열)을 뺀 (행들, 뺀 수)."""
    몸통 = 행들[1:] if 머리행 else 행들
    폭 = max(len(r) for r in 행들)
    남김 = [j for j in range(폭) if any(j < len(r) and r[j].strip() for r in 몸통)]
    return [[r[j] if j < len(r) else "" for j in 남김] for r in 행들], 폭 - len(남김)


def 구조펴기(data: dict, 정도: str = 설명기본, 문제값: dict | None = None, 원문: list[dict] | None = None
         ) -> tuple[list[dict], dict]:
    r"""구조 대본 → (대본줄 목록(정리 전 모델 줄 꼴 + 구조 칸), 기록). 순수 함수.
    머리 → 줄 1~3개(`역할: 머리`, 「구하는 것 : …」「조건 : …」「쓰는 것 : …」) + 공식 줄(`자리: 옆`),
    단계 제목 → 줄 하나(`역할: 단계머리`, `단계: n`), 단계 줄 → 그대로 + `단계`·`까닭`·`덧`·`짝앞`·`짝`,
    그림·표 → `kind: 그림` 줄(`그림명세`·`자리`·`덧`), 다른 풀이 → 뒤에 이어 붙임(첫 줄 띄움 1).
    거르기: 머리 구하는것·조건의 식이 문제 글에 없으면 그 항목을 뺌(기록 `머리뺌`), 조건 3개,
    단계 5개(넘치면 마지막 단계에 붙임), 덧 줄 `메움최대[정도]`, 까닭 원문 줄 수의 `까닭비`, 그림 큰 것 하나 + 수직선 하나
    (해설에 원본 그림이 있으면 수직선만), 표 하나·6행 6열 안, 간단이면 그림·표 없음. 그림 명세는 `그림읽기.정리` 로 검증해
    실패한 것만 뺀다(원문을 주면). 판정 칸은 정답(문제 것, 없으면 해설 것)이 없거나, 둘이 다르거나, 정답 선지와 어긋나면
    비운다(어긋남은 기록 `판정까닭`). 다 빈 열은 빼고(`열뺌`), 열이 하나만 남으면 표를 뺀다."""
    from 툴.손필기 import 그림읽기 as G
    정도 = 정도 if 정도 in 설명정도들 else 설명기본
    원문 = list(원문 or [])
    기록 = {"머리뺌": [], "까닭뺌": 0, "덧뺌": 0, "그림뺌": 0, "표뺌": 0, "단계합침": 0, "열뺌": 0}
    문제전부 = 식열쇠(문제글(문제값))
    out: list[dict] = []
    # 머리 띠
    머리 = data.get("머리") if isinstance(data.get("머리"), dict) else {}

    def 문제식(글: str) -> bool:
        나쁜 = [f for f in _식들(글) if not _있는식(f, 문제전부)]
        기록["머리뺌"] += 나쁜
        return not 나쁜
    구할 = _글(머리.get("구하는것"))
    if 구할 and 문제식(구할):
        out.append(_줄칸({"text": "구하는 것 : " + 구할, "역할": "머리"}))
    조건 = [c for c in (_글(c) for c in (머리.get("조건") or [])[:조건최대] if isinstance(머리.get("조건"), list)) if c]
    조건 = [c for c in 조건 if 문제식(c)]
    if 조건:
        out.append(_줄칸({"text": "조건 : " + ", ".join(조건), "역할": "머리"}))
    쓸 = _글(머리.get("쓰는것"))
    if 쓸:
        out.append(_줄칸({"text": "쓰는 것 : " + 쓸, "역할": "머리"}))
    공식 = _글(머리.get("공식"))
    if 공식:
        out.append(_줄칸({"text": 공식, "역할": "머리", "자리": "옆"}))
    # 단계
    단계들 = [s for s in data.get("단계") or [] if isinstance(s, dict) and isinstance(s.get("줄"), list)]
    if len(단계들) > 단계최대:
        기록["단계합침"] = len(단계들) - 단계최대
        끝 = dict(단계들[단계최대 - 1], 줄=[z for s in 단계들[단계최대 - 1:] for z in s["줄"]])
        단계들 = 단계들[:단계최대 - 1] + [끝]
    원문줄 = sum(1 for s in 단계들 for z in s["줄"] if isinstance(z, dict) and not (z.get("덧") or z.get("덧글")))
    까닭한도 = max(1, int(원문줄 * 까닭비 + 0.5))
    덧한도 = 메움최대[정도]                             # 메움 줄(식)과 설명 줄(`역할: 덧말`)에 따로
    까닭수 = 0
    덧수 = {"메움": 0, "설명": 0}
    번호 = 0
    for s in 단계들:
        제목 = _글(s.get("제목"))
        if 제목:
            번호 += 1
            out.append(_줄칸({"text": 제목, "역할": "단계머리", "띄움": 1 if out else 0}, 단계=번호))
        for z in s["줄"]:
            if not isinstance(z, dict) or not _글(z.get("text")):
                continue
            x = _줄칸(z, **({"단계": 번호} if 제목 else {}))
            if x.get("덧"):
                갈 = "설명" if x.get("역할") == "덧말" or x.get("kind") == "주석" else "메움"
                if 덧수[갈] >= 덧한도:
                    기록["덧뺌"] += 1
                    continue
                덧수[갈] += 1
            if x.get("까닭"):
                if 까닭수 >= 까닭한도:
                    기록["까닭뺌"] += 1
                    x.pop("까닭")
                else:
                    까닭수 += 1
            out.append(x)
    # 그림·표(간단이면 없음). 해설에 원본 그림이 있으면 그것이 그림이고, 모델 그림은 수직선만 더한다
    원본그림 = any(x.get("kind") == "그림" for x in 원문)
    설명, 식목록 = _그림글(원문, 문제값)
    큰, 수직 = 0, 0
    for g in data.get("그림") or []:
        명세 = g.get("명세") if isinstance(g, dict) else None
        if isinstance(명세, str):                       # 스키마는 JSON 글로 받는다
            try:
                명세 = json.loads(명세)
            except ValueError:
                명세 = None
            명세 = 축맞추기(명세)
        if 정도 == "간단" or not isinstance(명세, dict):
            기록["그림뺌"] += 1
            continue
        선 = 명세.get("종류") == "수직선"
        if (선 and 수직) or (not 선 and (큰 or 원본그림)):
            기록["그림뺌"] += 1
            continue
        if 원문 or 문제값:
            명세 = G.정리(명세, 설명, 식목록)
            if 명세 is None:
                기록["그림뺌"] += 1
                continue
        수직 += 선
        큰 += not 선
        out.append(_줄칸({"kind": "그림", "text": "그림 : " + str(명세.get("종류") or "그림"), "칸": None,
                         "그림명세": 명세, "자리": _글(g.get("자리")) or "옆", "덧": True}))
    정답, 어긋남 = 판정근거(원문, 문제값)
    if 어긋남:
        기록["판정까닭"] = 어긋남
    for n, t in enumerate(data.get("표") or []):
        칸 = t.get("칸") if isinstance(t, dict) else None
        if 정도 == "간단" or n or not isinstance(칸, list) or not 칸 or len(칸) > 표최대칸 or any(
                not isinstance(r, list) or len(r) > 표최대칸 for r in 칸):
            기록["표뺌"] += 1
            continue
        행들 = [[str(c) if c is not None else "" for c in r] for r in 칸]
        머리행 = bool(t.get("머리행"))
        판정열 = [j for j, h in enumerate(행들[0]) if "판정" in h] if 머리행 else []
        일열 = [j for j, h in enumerate(행들[0]) if j and j not in 판정열 and _일머리.search(h)] if 머리행 else []
        for j in 판정열:
            맞음 = bool(정답) and _판정대조(행들[1:], j, 정답, 문제값)
            if 정답 and not 맞음:
                기록["판정까닭"] = f"표의 판정이 정답 {정답} 와 다름"
            if not 맞음:
                for r in 행들[1:]:
                    if j < len(r):
                        r[j] = ""
        명세 = {"종류": "표", "신뢰": 1.0, "틀": {}, "축": None, "요소": [{"꼴": "표", "칸": 행들, "머리행": 머리행}]}
        if 원문 or 문제값:
            # 정답과 맞는 판정 말·동작 말은 원문에 글자 그대로 없어도 된다. 글 대조에서 빼 두었다가 제자리에 되돌린다
            둘것 = {}
            일글 = {(i, j): r[j].strip() for i, r in enumerate(행들) for j in 일열 if i and j < len(r)}
            for i, r in enumerate(행들[1:] if 머리행 else [], 1):
                for j, c in enumerate(r):
                    c = c.strip()
                    if (j in 판정열 and c in _맞음말 | _틀림말) or (
                            j in 일열 and (동작글인가(c, 설명) or 줄인부정인가(c, r[0], 원문))):
                        둘것[i, j], r[j] = c, ""
            이름표 = " ".join(행들[0] if 머리행 else [])              # 머리행 글은 이름표라 근거로 둔다
            명세 = G.정리(명세, 설명 + " " + 이름표, 식목록)
            if 명세 is None:
                기록["표뺌"] += 1
                continue
            for (i, j), c in 둘것.items():
                명세["요소"][0]["칸"][i][j] = c
            # 원문에 글자 그대로 없어 비워진 「하는 일」 칸: 그 보기를 푼 줄의 근거로 채우고, 못 채우는 칸이 남으면 열을 뺀다
            칸들 = 명세["요소"][0]["칸"]
            푼줄 = 보기줄들(단계들, [r[0].strip(" $().") for r in 칸들[1:]]) if 일열 else {}
            for j in 일열:
                for i, r in enumerate(칸들[1:], 1):
                    if j < len(r) and not r[j].strip():
                        제목, 푼 = 푼줄.get(r[0].strip(" $()."), ("", []))
                        r[j] = 하는일채우기(일글.get((i, j), ""), 제목, 푼, 설명, "".join(식열쇠(f) for f in 식목록))
                if any(j >= len(r) or not r[j].strip() for r in 칸들[1:]):
                    for r in 칸들[1:]:
                        r[j:j + 1] = [""]
        표 = 명세["요소"][0]
        표["칸"], 뺀열 = 빈열빼기(표["칸"], 머리행)
        기록["열뺌"] += 뺀열
        if len(표["칸"][0]) < 2:                              # 이름표 열 하나만 남으면 표가 아니다(그 식은 본문 줄에 있음)
            기록["표뺌"] += 1
            continue
        out.append(_줄칸({"kind": "그림", "text": "표", "칸": None, "그림명세": 명세,
                         "자리": _글(t.get("자리")) or "옆", "덧": True}))
    # 다른 풀이(원문 줄, 채점 대상)
    다른 = [z for z in data.get("다른풀이") or [] if isinstance(z, dict) and _글(z.get("text"))]
    # 원문의 「[다른 풀이]」 머리 줄은 모델이 자주 빼먹는다. 원문 그대로 앞에 붙인다
    머리글 = next((x for x in 원문 or () if x.get("kind") != "그림" and _다른풀이머리.match(str(x.get("text") or ""))), None)
    # 「[다른 풀이] $식…$」 처럼 식과 한 줄이면 머리만 떼어 붙인다
    앞머리 = 머리글 or next((x for x in 원문 or () if x.get("kind") != "그림" and _다른풀이앞.match(str(x.get("text") or ""))), None)
    if 다른 and 앞머리 is not None and not any(
            _다른풀이머리.match(_글(z.get("text"))) or _다른풀이앞.match(_글(z.get("text"))) for z in 다른):
        글 = 앞머리["text"] if 머리글 is not None else _다른풀이앞.match(앞머리["text"]).group(0).strip()
        다른 = [{"text": 글, "원문": [앞머리["id"]]}] + 다른
    for i, z in enumerate(다른):
        out.append(_줄칸(z, **({"띄움": 1} if i == 0 and out else {})))
    return out, 기록


# ───────────────────────────────────────────── 정리
def _표시갈래(꼴: str) -> str:
    return "강조" if 꼴 in 강조꼴 else 꼴


def 표시거르기(표시, text: str, 쓴: dict) -> list[dict]:
    """한 줄의 `표시` 를 거른다: 모르는 꼴·뜻, 글에 없는 항은 뺀다. 한 줄에 강조 하나·글자 둘·갈래 하나·이음 하나,
    문항(쓴 = 문항 안에서 센 수, 여기서 늘림)마다 강조 `표시최대`·글자 `글자최대`(뜻 `답` 글자는 문항 한도에 안 셈)."""
    P = _P()
    한도 = {"강조": 1, "글자": 2, "갈래": 1, "이음": 1}
    문항한도 = {"강조": 표시최대, "글자": 글자최대}
    줄수 = dict.fromkeys(한도, 0)
    out = []
    for v in 표시 if isinstance(표시, list) else []:
        if not isinstance(v, dict) or v.get("꼴") not in 표시꼴들 or v.get("뜻") not in 표시뜻들:
            continue
        g = _표시갈래(v["꼴"])
        답 = g == "글자" and v["뜻"] == "답"           # 결론 줄 답 글자는 문항 한도에 안 센다
        if 줄수[g] >= 한도[g] or (not 답 and 쓴.get(g, 0) >= 문항한도.get(g, 1 << 30)):
            continue
        항 = P.형광거르기([v.get("항")], text)
        if not 항 or any(o["항"] == 항[0] and _표시갈래(o["꼴"]) == g for o in out):
            continue
        out.append({"항": 항[0], "꼴": v["꼴"], "뜻": v["뜻"]})
        줄수[g] += 1
        쓴[g] = 쓴.get(g, 0) + (not 답)
    return out


_왼묶음이음 = re.compile(r"\$\s*\\Rightarrow(?![A-Za-z])\s*(\$\s*)?")   # 무리 1: ⟹ 가 따로 `$…$` 인가
_이음글 = re.compile(r"\s*(?:\$\s*\\(?:Rightarrow|Longrightarrow|implies)(?![A-Za-z])|⟹|⇒)")


def _넣을자리(줄들: list[dict], 원문: list[dict], i: int) -> int:
    """원문 i 번째 줄을 덧붙일 대본 자리: 그 줄이나 그보다 앞 원문 줄을 가리킨 마지막 대본줄 바로 뒤(없으면 맨 앞).
    뒤 원문 줄도 가리킨 대본줄(답 줄이 머리 「20. 정답 ②」와 끝 줄을 같이 가리킴)은 건너뛴다. 아니면 결론 뒤에 붙는다."""
    앞id = {x["id"] for x in 원문[:i + 1]}
    뒤id = {x["id"] for x in 원문[i + 1:]}
    자리 = 넓게 = 0
    for j, z in enumerate(줄들):
        가리킨 = set(z.get("원문") or [])
        if 앞id & 가리킨:
            넓게 = j + 1
            if not 뒤id & 가리킨:
                자리 = j + 1
    return 자리 or 넓게


def 정리(data, 원문: list[dict], 뺀=(), 지킬=(), 문제값: dict | None = None, 정도: str = 설명기본
       ) -> tuple[list[dict], dict]:
    """모델 응답(구조 대본 또는 옛 `{"줄": [...]}`) → (대본줄 목록, 채점 {"식보존": 덧붙이기 전 채점, "보충": 덧붙인 줄 수,
    구조 대본은 `구조펴기` 로 편 뒤 같은 길을 돈다. 덧 줄·머리·단계머리 줄(`제외줄`)은 식 보존 채점·바꿔 넣기·새 식 경보에서
    빠진다. 까닭·단계 제목·쓰는 것에 원문·문제에 없는 식이 있으면 그 줄 `의심`. 짝(`짝앞`·`짝`)은
    앞 줄·이 줄 text 안 글자일 때만 남긴다(문항에 `짝최대`). 채점에 `구조`(펴기 기록 + 짝뺌) 가 붙는다.
    "바꿈": 원문 식으로 바꿔 넣은 [(원문 id, 옛 식, 원문 식)], "새식": 남은 새 식 수}).
    뺀 = 사용자가 지운 줄의 원문 id(대본 `뺀원문`). 그 원문 줄은 식이 빠져도 덧붙이지 않는다.
    지킬 = 사용자가 직접 고친 줄의 글. 그 줄은 바꿔 넣기·새 식 검사에서 뺀다.
    빠진 계산식은 먼저 그 원문 줄을 가리킨 대본줄의 줄이거나 바꿔 쓴 식 자리에 원문 식으로 바꿔 넣고(`바꿔넣기`),
    그래도 빠진 식만 담은 줄을 제자리 근처에 덧붙인다. 원문에 없는 계산식이 남은 줄과 모델이 `검산` 에 까닭을 적은 줄은
    `의심`(까닭 한 줄). 대본줄은 판독 정리 꼴(`파이프라인.정리`) + `띄움`·`표시`·`원문`(+ 그림 줄은 원문의 `그림파일`·`그림크기`)."""
    P = _P()
    ids = {x["id"]: x for x in 원문}
    data = 보기이름맞추기(data, 원문, 문제값, set(지킬 or ()))
    구조 = 구조인가(data)
    if 구조:
        펼친, 구조기록 = 구조펴기(data, 정도, 문제값, 원문)
    else:
        펼친, 구조기록 = (data.get("줄") if isinstance(data, dict) else None) or [], None
    날 = [dict(x) for x in 펼친 if isinstance(x, dict) and str(x.get("text") or "").strip()]
    for x in 날:
        x["원문"] = [i for i in (x.get("원문") if isinstance(x.get("원문"), list) else []) if i in ids]
        if x.get("kind") == "그림":                  # 그림 설명 글은 원문 그대로
            본 = next((ids[i] for i in x["원문"] if ids[i].get("kind") == "그림"), None)
            if 본 is not None:
                x["text"] = 본.get("text") or x["text"]
    지킬 = set(지킬 or ())
    답 = 정답기호(원문, 문제값)
    if 답:                                          # 정답 줄은 결론 줄 끝 기호로(아래 `답붙이기`)
        날 = [x for x in 날 if not 정답줄인가(x.get("text")) or x.get("text") in 지킬]
    채점 = 식보존(원문, [x for x in 날 if not 제외줄(x)])
    검산 = [str(x.get("검산") or "").strip() for x in 날]
    for x, g in zip(날, 검산):
        x["_검산"] = g
    바꿈 = 바꿔넣기([x for x in 날 if not 제외줄(x)], 원문, 지킬)
    # 그래도 계산식·그림이 어디에도 안 실린 원문 줄은 빠진 식만(원문 글자 그대로) 덧붙인다(조용히, 식 보존 보장).
    # 원문 글에서 식을 못 짚으면(낱자 수식 등) 옛 길대로 원문 줄 그대로.
    보충 = 0
    뺀 = set(뺀 or ())
    for i, x in enumerate(원문):
        if x["id"] in 뺀:
            continue
        새글 = x.get("text")
        if x.get("kind") == "그림":
            실림 = any(z.get("kind") == "그림" and (x["id"] in z["원문"] or z.get("text") == x.get("text")) for z in 날)
        else:
            있는 = "".join(식열쇠(z.get("text") or "") for z in 날 if z.get("kind") != "그림" and not 제외줄(z))
            없는 = [k for k in _원문식(x) if 계산식(k) and not 실렸나(k, 있는)]
            실림 = not 없는
            글들 = dict((k, 글) for 글, k in 원문식들(x))
            if 없는 and all(k in 글들 for k in 없는):
                새글 = ", ".join(f"${글들[k]}$" for k in dict.fromkeys(없는))
        if 실림:
            continue
        새 = {k: x[k] for k in ("kind", "text", "to", "역할", "깊이", "답상자") if k in x}
        새.update(text=새글, 원문=[x["id"]], 띄움=0, 표시=[], 보충=True, _검산="")
        자리 = _넣을자리(날, 원문, i)
        while 자리 < len(날) and 날[자리].get("역할") == "머리":       # 머리 띠 앞에는 안 붙인다
            자리 += 1
        날.insert(자리, 새)
        보충 += 1
    결론고침 = 결론고치기(날, 원문, 문제값, 지킬)
    if (끝 := 결론줄(날)) is not None and 끝.get("text") not in 지킬:
        답표시맞추기(끝, 원문, 문제값)
    답붙이기(날, 답)
    답상자하나로(날)
    셀 = [j for j, x in enumerate(날) if not 제외줄(x)]
    새 = [(셀[j], 식) for j, 식 in 새식들(원문, [날[j] for j in 셀], 지킬)]
    원문전부 = _원문전부(원문)
    for j, 식 in 새:
        if 확인할새식(식, 원문전부):
            날[j]["_새식"] = 날[j].get("_새식", []) + [식]
    # 설명 글(까닭·단계 제목·쓰는 것)의 식은 원문·문제에 있는 식이어야 한다. 공식 줄(`자리: 옆` 머리)은 이름난 공식 자리라 뺀다
    근거전부 = 원문전부 + 식열쇠(문제글(문제값))
    for x in 날:
        if x.get("역할") == "머리" and x.get("자리"):
            continue
        글들 = [x.get("까닭") or ""] + ([x.get("text") or ""] if x.get("역할") in ("머리", "단계머리") else [])
        for 식, 뒷말 in ((m.group(1).strip(), 글[m.end():]) for 글 in 글들 for m in _식.finditer(글)):
            if 확인할설명식(식, 뒷말, x.get("text") or "", 근거전부):
                x["_설명식"] = x.get("_설명식", []) + [식]
    if 구조기록 and 구조기록["머리뺌"] and 날:
        날[0]["_머리뺌"] = list(구조기록["머리뺌"])
    if 구조기록 and 구조기록.get("판정까닭") and (끝줄 := 결론줄(날)) is not None:
        끝줄["_판정까닭"] = 구조기록["판정까닭"]
    바꿈 = [list(b) for b in 바꿈]
    # 왼묶음 줄 머리의 ⟹ 는 판독 정리(`왼묶음정리`)가 앞 줄 끝으로 옮긴다(손글씨 괄호 자리 규칙). 손풀이에서는 계단 이음이라
    # 머리에 둬야 하니 떼었다가 정리 뒤에 다시 붙인다.
    이음머리 = []
    for x in 날:
        t = str(x.get("text") or "")
        m = _왼묶음이음.match(t) if x.get("왼묶음") and x.get("kind") != "그림" else None
        이음머리.append(bool(m and t[m.end():].strip("$ ")))
        if 이음머리[-1]:
            x["text"] = ("" if m.group(1) else "$") + t[m.end():]
    줄들 = P.정리({"lines": 날})["lines"]               # 빈 줄은 이미 뺐으니 차례가 같다
    for z, x, 머리 in zip(줄들, 날, 이음머리):
        if 머리:
            z["text"] = "$\\Rightarrow$ " + z["text"]
            x["text"] = z["text"]
    쓴 = {"강조": 0, "글자": 0}
    짝수 = 짝뺌 = 0
    앞줄 = None                                       # 짝앞을 찾을 앞 줄: 머리·단계머리·그림·주석을 뺀 바로 앞 본문 줄
    for k, (z, x) in enumerate(zip(줄들, 날)):
        if x.get("역할") in ("머리", "단계머리"):       # 판독 정리는 모르는 역할을 지운다
            z["역할"] = x["역할"]
        for 칸 in ("단계", "까닭", "자리"):
            if x.get(칸) not in (None, ""):
                z[칸] = x[칸]
        if x.get("덧"):
            z["덧"] = True
        if x.get("그림명세") and z["kind"] == "그림":
            z["그림명세"] = x["그림명세"]
        if x.get("짝") or x.get("짝앞"):
            a = P.형광거르기([x.get("짝앞")], 앞줄["text"]) if 앞줄 is not None else []
            b = P.형광거르기([x.get("짝")], z["text"])
            if a and b and a[0] != b[0] and 짝수 < 짝최대:
                z["짝앞"], z["짝"] = a[0], b[0]
                짝수 += 1
            else:
                짝뺌 += 1
        if z["kind"] == "본문" and z.get("역할") not in ("머리", "단계머리"):
            앞줄 = z
        띄움 = x.get("띄움")
        z["띄움"] = 0 if k == 0 or not isinstance(띄움, int) or isinstance(띄움, bool) else max(0, min(L.띄움최대, 띄움))
        표시 = 표시거르기(x.get("표시"), z["text"], 쓴)
        m = _이음글.match(z["text"])                  # `⟹` 로 시작하는 줄인데 이음 표시를 빠뜨렸으면 채움
        if m and not any(v["꼴"] == "이음" for v in 표시):
            항 = P.형광거르기([m.group(0).strip().lstrip("$").strip()], z["text"])
            if 항:
                표시.insert(0, {"항": 항[0], "꼴": "이음", "뜻": "핵심"})
        z["표시"] = 표시
        z["원문"] = list(x["원문"])
        if x.get("보충"):
            z["보충"] = True
        까닭 = ([x["_검산"]] if x.get("_검산") else []) + [f"원문에 없는 식 ${s}$" for s in x.get("_새식", [])] + [
            f"설명에 원문에 없는 식 ${s}$" for s in x.get("_설명식", [])] + [
            f"문제에 없는 머리 식 ${s}$ 뺌" for s in x.get("_머리뺌", [])] + (
            [x["_판정까닭"]] if x.get("_판정까닭") else [])
        if 까닭:
            z["의심"] = " · ".join(까닭)
        if z["kind"] == "그림":
            그림 = next((ids[i] for i in z["원문"] if ids[i].get("kind") == "그림"), None) or next(
                (y for y in 원문 if y.get("kind") == "그림" and y.get("text") == z["text"]), None)
            for 칸 in ("그림파일", "그림크기", "그림상자"):
                if 그림 and 그림.get(칸):
                    z[칸] = 그림[칸]
            if 그림 and 그림.get("text"):
                z["text"] = 그림["text"]          # 판독 정리의 낱자수식이 그림 설명 글을 식으로 바꾸지 않게
    for z in 줄들:
        z.pop("_검산", None)
        z.pop("_새식", None)
    out = {"식보존": 채점, "보충": 보충, "바꿈": 바꿈, "새식": len(새), "겹침": 겹친덧붙임(원문, [z for z in 줄들 if not 제외줄(z)])}
    if 결론고침:
        out["결론고침"] = True
    if 구조기록 is not None:
        out["구조"] = dict(구조기록, 짝뺌=짝뺌, 짝=짝수, 덧=sum(1 for z in 줄들 if z.get("덧") and z["kind"] != "그림"),
                         그림=sum(1 for z in 줄들 if z.get("그림명세") and z.get("덧")),
                         단계=max([z.get("단계") or 0 for z in 줄들] or [0]))
    return 줄들, out


# ───────────────────────────────────────────── 짓기
def _날줄(응답) -> list[dict]:
    """모델 응답의 줄(글 있는 것만), 정리 전. 자기 점검이 빠진 식을 셀 때 쓴다. 구조 대본은 펴서 덧·머리 줄을 뺀 것."""
    줄들 = [x for x in 구조펴기(응답, "자세히")[0] if not 제외줄(x)] if 구조인가(응답) else (
        응답.get("줄") if isinstance(응답, dict) else None) or []
    return [x for x in 줄들 if isinstance(x, dict) and str(x.get("text") or "").strip()]


def 이어받기(w, q: int) -> tuple[list[str], set]:
    """같은 원문의 옛 대본에서 이어받을 것: (사용자가 지운 줄의 원문 id, 직접 고친 줄의 글)."""
    _, 원문 = 문항들(w)[q - 1]
    옛 = 대본(w, q) or {}
    if 옛.get("원문열쇠") != 원문열쇠(원문):
        return [], set()
    ids = {x["id"] for x in 원문}
    return [i for i in 옛.get("뺀원문") or [] if i in ids], {z.get("text") for z in 옛.get("줄") or [] if z.get("고침")}


def 응답빠짐(w, q: int, 응답, 이어: tuple | None = None) -> list[tuple[str, str, str]]:
    """자기 점검: 이 응답에서 빠지거나 바뀐 계산식 [(원문 id, 식 글, 열쇠)]."""
    뺀, 지킬 = 이어 or 이어받기(w, q)
    return 빠진식들(문항들(w)[q - 1][1], _날줄(응답), 뺀, 지킬)


def 응답쓰기(w, q: int, 응답, 고칠점: str, r: dict, *, 모델: str, 가짜: bool = False, 달러: float = 0.0,
         사용: dict | None = None, 보완: dict | None = None, 이어: tuple | None = None) -> dict:
    """받은 응답을 정리·검증해 대본 파일로 쓴다. r = 그 응답을 받은 `요청`. 돌려줌: 대본."""
    번호, 원문 = 문항들(w)[q - 1]
    뺀, 지킬 = 이어 or 이어받기(w, q)
    검 = r["검산"]
    정도 = r["정도"]                           # 요청에 실은 것과 같은 상한으로 거른다
    줄들, 채점 = 정리(응답, 원문, 뺀, 지킬, 문제(w, q), 정도)
    d = {"문항": 번호, "원문열쇠": 원문열쇠(원문), "_지침열쇠": 지침열쇠(검), "모델": 모델, "가짜": 가짜,
         "달러": round(달러, 6), "사용": 사용 or {}, "원문": [_보낼줄(x) for x in 원문], "응답": 응답, "줄": 줄들, **채점}
    if 구조인가(응답):
        d["설명정도"] = 정도
    if 보완:
        d["보완"] = 보완
    if 검:
        d["검산"] = True
    if 고칠점:
        d["요청"] = 고칠점
    if 뺀:
        d["뺀원문"] = 뺀
    p = 대본경로(w, q)
    p.parent.mkdir(exist_ok=True)
    바꿔쓰기(p, json.dumps(d, ensure_ascii=False, indent=1))
    return d


def 문항짓기(w, q: int, 고칠점: str = "") -> dict:
    """한 문항을 짓는다. 고칠점·직접 고친 줄은 사용자 메시지에 덧붙인다(`덧글`).
    같은 원문의 옛 대본이 있으면 `뺀원문` 을 이어받아 덧붙이기에서 건너뛴다(`이어받기`)."""
    원문 = 문항들(w)[q - 1][1]
    이어 = 이어받기(w, q)
    고칠점 = (고칠점 or "").strip()
    r = 요청(w, q, 고칠점)
    응 = API.부르기(r["지침"], r["내용"], 모델=r["모델"], effort=r["effort"], 최대출력=최대출력, 스키마=r["스키마"],
                  작업=w.이름, 용도="손풀이짓기", 가짜=가짜(w, q, 원문))
    if not 응.가짜:
        캐시적기(r["모델"], r["검산"])
    응답 = 응.json()
    달러 = 응.달러
    # 자기 점검: 계산식이 빠진(줄이거나 바꿔 쓴 것 포함) 문항만 앞 대본과 빠진 식을 덧붙여 한 번 더 짓는다.
    # 나아진(빠진 식이 준) 쪽을 쓰고, 남은 것은 `정리` 의 바꿔 넣기·덧붙이기가 맡는다.
    보완 = None
    빠짐 = 응답빠짐(w, q, 응답, 이어)
    if 빠짐:
        내용 = r["내용"] + [{"type": "text", "text": 보완글(응답, [(i, 글) for i, 글, _ in 빠짐])}]
        응2 = API.부르기(r["지침"], 내용, 모델=r["모델"], effort=r["effort"], 최대출력=최대출력, 스키마=r["스키마"],
                       작업=w.이름, 용도="손풀이보완", 가짜=가짜(w, q, 원문, 보완=True))
        달러 += 응2.달러
        응답2 = 응2.json()
        빠짐2 = 응답빠짐(w, q, 응답2, 이어)
        보완 = {"빠짐전": len(빠짐), "빠짐후": len(빠짐2), "씀": len(빠짐2) < len(빠짐), "달러": round(응2.달러, 6),
              "사용": 응2.사용}
        if 보완["씀"]:
            보완["앞응답"] = 응답
            응답 = 응답2
    return 응답쓰기(w, q, 응답, 고칠점, r, 모델=응.모델, 가짜=응.가짜, 달러=달러, 사용=응.사용, 보완=보완, 이어=이어)


def 짓기(w, 진행=None, 일꾼: int = 0) -> list[str]:
    """안 지은 문항을 짓는다. 진행(끝난 수, 전체, 문항 차례). 실패 까닭 목록(키 문제는 예외로 올림).
    첫 문항은 혼자 불러 지침 캐시를 쓰고 나머지는 동시에(한글 변환기 `_쪽마다`).
    원문이 긴 문항부터 띄운다. 요청 내용은 그대로."""
    from 툴.한글변환 import 파이프라인 as HP
    if not 해설지(w):
        return []
    목록 = 문항들(w)
    전체 = len(목록)
    길이 = {q: sum(len(str(x.get("text") or "")) for x in 목록[q - 1][1]) for q in range(1, 전체 + 1)}
    남은 = sorted(남은문항(w), key=lambda q: (-길이.get(q, 0), q))
    if 진행:
        진행(전체 - len(남은), 전체, None)
    return HP._쪽마다(문항짓기, w, 남은, 전체 - len(남은), 전체, 진행, 일꾼)


def 대본줄들(w) -> list[tuple[int, list[dict]]]:
    """풀이줄로 올릴 [(쪽, 줄들)]. 지은 문항은 대본줄(+`문항` 번호), 안 지었거나 원문이 바뀐 문항은 원문 줄 그대로.
    쪽은 그 문항 첫 원문 줄의 쪽(해설 hwpx 는 한 쪽). 같은 쪽 문항들은 한 묶음으로 잇는다."""
    out: list[tuple[int, list[dict]]] = []
    for q, (번호, 원문) in enumerate(문항들(w), 1):
        d = 대본(w, q)
        if d and d.get("원문열쇠") == 원문열쇠(원문) and d.get("줄"):
            줄들 = [dict(z) for z in d["줄"]]
            ids = {x["id"]: x for x in 원문}
            for z in 줄들:                       # 원본자리 = 첫 원문 줄 것, 나머지 원문 줄은 `묶음`(풀이줄 `_합치기` 꼴)
                자리들 = [ids[i].get("원본자리") for i in z.get("원문") or [] if ids[i].get("원본자리")]
                if 자리들:
                    z["원본자리"] = dict(자리들[0], **({"묶음": 자리들[1:]} if len(자리들) > 1 else {}))
        else:
            줄들 = [{k: v for k, v in x.items() if k not in ("id", "쪽")} for x in 원문]
        for z in 줄들:
            z.pop("보충", None)
            if 번호:
                z["문항"] = 번호
        쪽 = 원문[0].get("쪽", 1)
        if out and out[-1][0] == 쪽:
            out[-1][1].extend(줄들)
        else:
            out.append((쪽, 줄들))
    # 고치기가 대본에 풀이줄 id 를 박은 뒤로는(줄을 지우거나 끼우면 쪽 안 차례가 밀림) 차례로 잇는 옛 id 가 박힌 id 와
    # 겹칠 수 있다. 그래서 id 가 하나라도 박혀 있으면 나머지 줄에도 겹치지 않는 id 를 여기서 준다.
    if any(z.get("id") for _, 줄들 in out for z in 줄들):
        쓴 = {z["id"] for _, 줄들 in out for z in 줄들 if z.get("id")}
        for 쪽, 줄들 in out:
            for i, z in enumerate(줄들):
                if not z.get("id"):
                    z["id"] = L._id(쪽, i, 쓴)
    return out


def 지었나(w) -> bool:
    return 해설지(w) and any(대본(w, q) for q in range(1, len(문항들(w)) + 1))


# ───────────────────────────────────────────── 예상
def _캐시열쇠(모델: str) -> str:
    return "손풀이:" + 모델


def 캐시적기(모델: str, 검산: bool = False) -> None:
    """손풀이 지침 캐시를 지금 썼다고 적는다(판독 지침과 같은 기록 파일, 다른 열쇠)."""
    try:
        p = Path(_P()._캐시기록경로())
        옛 = json.loads(글읽기(p)) if p.is_file() else {}
        import time
        옛[_캐시열쇠(모델)] = {"지침": 지침열쇠(검산), "때": time.time()}
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(옛, ensure_ascii=False), "utf-8")
    except (OSError, ValueError):
        pass


def 캐시살았나(모델: str, 검산: bool = False) -> bool:
    import time
    try:
        r = json.loads(Path(_P()._캐시기록경로()).read_text("utf-8")).get(_캐시열쇠(모델)) or {}
    except (OSError, ValueError):
        return False
    return r.get("지침") == 지침열쇠(검산) and 0 <= time.time() - float(r.get("때") or 0) < _P().캐시살이


def _짓기달러(w, 차례들: list[int], 덧=lambda q: 0, 출력배: float = 1.0, 정도=None) -> float:
    m, _ = 모델(w)
    p = API.가격.get(m) or API.가격[API.검수모델]
    검 = 검산켬(w)
    지침토큰 = int(len(지침(검)) * 지침토큰배)
    무리 = 문항들(w)
    정도 = 정도 or (lambda q, v=설명정도(w): v)       # 문항마다 설명 정도(다시 짓기의 설명 칩)
    달러 = 0.0
    살았나 = 캐시살았나(m, 검)
    for n, q in enumerate(차례들):
        원문 = 무리[q - 1][1]
        글자 = len(json.dumps([_보낼줄(x) for x in 원문], ensure_ascii=False))
        문 = 문제(w, q)
        문제글자 = len(json.dumps(문, ensure_ascii=False)) if 문 else 0
        입력 = int(글자 * 글자토큰배) + 30 + int(문제글자 * 글자토큰배) + int(덧(q) * 글자토큰배)
        기본, 글자당 = 출력어림.get(m, 출력어림[기본모델[0]])
        본문글자 = sum(len(x.get("text") or "") for x in 원문)
        출력 = int((기본 + int(본문글자 * 글자당)) * 구조출력배[정도(q)] * 출력배)
        달러 += (입력 * p[0] + 지침토큰 * (p[2] if n or 살았나 else p[1]) + 출력 * p[3]) / 1e6
    return 달러 * 점검배(m)


def 점검배(모델: str) -> float:
    """자기 점검(한 번 더 짓기)까지 넣은 예상 배수: 1 + 보완율 × 보완배. Opus 1.036 · Sonnet 1.3."""
    return 1 + 보완율.get(모델, 보완율[기본모델[0]]) * 보완배


def 예상(w) -> float:
    if not 해설지(w):
        return 0.0
    from 툴.손필기 import 그림읽기 as G       # 그림 다시 그리기(옵션 켬): Σ그림(그림 + 글 + 지침 캐시 + 출력 어림)
    return _짓기달러(w, 남은문항(w)) + G.예상(w)
