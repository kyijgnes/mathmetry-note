# -*- coding: utf-8 -*-
"""작업 하나를 끝까지: 파일 받기 → 해설지인지 문제지인지 가리기 → 한벌 → 노트·PDF 올리기. 서버가 작업마다 새 프로세스로 띄운다.

표준 입력으로 `/run` 본문에 `자리`(작업 폴더)를 더한 JSON 을 받는다. 끝나면 창구에 끝 상태를 적고 0 으로 끝난다.
풀이가 든 파일이 없거나 어느 쪽인지 모르면 돈 드는 일 앞에서 `stopped` 로 멈추고, 창구 화면에서 고르거나 더 넣으면 다시 불린다.
종료 신호를 받으면 이미 나간 호출만 마저 받아 `work.zip` 으로 올리고, 끝 상태 없이 끝난다(다시 부르면 이어 함).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

여기 = Path(__file__).resolve().parent
sys.path[:0] = [str(여기), str(여기.parent / "engine")]
from 창구 import 끊김, 안닿음, 창구  # noqa: E402

소식초 = 30.0                                  # 바뀐 것이 없어도 이만큼마다 진행을 다시 보낸다
한도물음초 = 10.0
걸음상태 = {"읽기": "reading", "쓰기": "writing", "만들기": "building"}
끝상태 = {"한도참": ("limit", "limit"), "멈춤": ("stopped", "paused"), "허가만료": ("stopped", "expired"),
        "토큰틀림": ("stopped", "bad_token"), "허가전": ("stopped", "bad_token"), "키없음": ("stopped", "bad_token"),
        "전체상한": ("failed", "daily_cap"), "업데이트필요": ("failed", "update_required"), "서버문제": ("failed", "server")}
다시지을것 = ("노트배치.json",)                    # 크고 0원으로 다시 나오는 것. 끝난 뒤에만 담는다


class 멈춤(Exception):
    """종료 신호를 받았거나 창구가 작업을 지움. 새 호출을 안 띄우고 접는다."""


def 담기(자료: Path, zip경로: Path, 다: bool = False) -> None:
    """작업 자료를 통째로 묶는다. 결과 파일은 따로 올리므로 뺀다."""
    with zipfile.ZipFile(zip경로, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in sorted(자료.rglob("*")):
            상대 = p.relative_to(자료)
            if ".tmp" in p.name or "결과" in 상대.parts or "로그" in 상대.parts or (p.name in 다시지을것 and not 다):
                continue
            try:
                if p.is_file():
                    z.write(p, 상대.as_posix())
            except FileNotFoundError:           # 바꿔치는 중인 파일
                pass


def 펴기(zip경로: Path, 자료: Path) -> None:
    """올려 둔 자료를 편다. 깨졌으면 없던 것으로 하고 처음부터 한다."""
    try:
        with zipfile.ZipFile(zip경로) as z:
            z.extractall(자료)
    except (zipfile.BadZipFile, OSError):
        shutil.rmtree(자료, ignore_errors=True)
        자료.mkdir(parents=True)


class 알림이(threading.Thread):
    """진행을 창구에 적는 뒤 실. 쓴 문항은 `work.zip` 을 먼저 올린 뒤에 센다. 밀리면 마지막 것만 보낸다."""

    def __init__(self, 문: 창구, 자리: Path, 한도):
        super().__init__(daemon=True, name="알림이")
        self.문, self.자리, self.한도물음 = 문, 자리, 한도
        self.값 = {"state": "reading", "done": 0, "total": 0, "warnings": [], "notice": "", "remaining_usd": None, "error": ""}
        self.줄 = threading.Condition()
        self.할일 = self.담을것 = self.그만 = self.끊겼나 = False
        self.한도때 = 0.0

    def 바꾸기(self, 담을것: bool = False, **값) -> None:
        with self.줄:
            self.값.update(값)
            self.할일 = True
            self.담을것 |= 담을것
            self.줄.notify()

    def 한도(self, 바로: bool = False) -> None:
        if 바로 or time.monotonic() - self.한도때 >= 한도물음초:
            self.한도때 = time.monotonic()
            v = self.한도물음()
            if v is not None:
                with self.줄:
                    self.값["remaining_usd"] = v

    def 보내기(self, 담을것: bool = False, 다: bool = False) -> None:
        with self.줄:                          # 수를 먼저 떠 두고 담는다: 알린 수만큼은 꼭 담겨 있게
            값 = dict(self.값)
        if 담을것:
            z = self.자리 / "work.zip"
            담기(self.자리 / "자료", z, 다)
            try:
                self.문.올리기("work.zip", str(z))
            except 안닿음 as e:                  # 못 담아도 진행과 결과는 알린다. 담기는 다음 소식 때 다시
                print("work.zip 을 못 올림:", e, flush=True)
                with self.줄:
                    self.담을것 = True
            self.한도()
            값["remaining_usd"] = self.값["remaining_usd"]
        self.문.알리기(값)
        (self.자리 / "진행.json").write_text(json.dumps(값, ensure_ascii=False), "utf-8")

    def run(self) -> None:
        while True:
            with self.줄:
                if not self.할일 and not self.그만:
                    self.줄.wait(소식초)
                if self.그만:
                    return
                담을것, self.할일, self.담을것 = self.담을것, False, False
            try:
                self.보내기(담을것)
            except 끊김:
                self.끊겼나 = True
                return
            except Exception as e:  # noqa: BLE001  다음 소식 때 다시. 담지 못한 것은 이어서 담는다
                print("진행을 못 보냄:", type(e).__name__, flush=True)
                with self.줄:
                    self.담을것 |= 담을것

    def 접기(self) -> None:
        """뒤 실을 멈춘다(보내던 것은 마저). 이 뒤로는 부른 쪽이 `보내기` 를 직접 부른다."""
        with self.줄:
            self.그만 = True
            self.줄.notify()
        if self.ident:
            self.join()


기호 = {"times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠",
      "to": "→", "rightarrow": "→", "Rightarrow": "⇒", "infty": "∞", "int": "∫", "iint": "∬", "oint": "∮", "sum": "Σ", "prod": "Π",
      "partial": "∂", "nabla": "∇", "in": "∈", "cup": "∪", "cap": "∩", "subset": "⊂", "therefore": "∴", "because": "∵", "approx": "≈",
      "equiv": "≡", "sim": "~", "cdots": "…", "ldots": "…", "dots": "…", "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
      "varepsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ",
      "omega": "ω", "Delta": "Δ", "Gamma": "Γ", "Omega": "Ω", "Sigma": "Σ", "quad": " ", "qquad": " ", "degree": "°", "circ": "°", "mid": "|", "Leftrightarrow": "⇔", "notin": "∉",
      "angle": "∠", "perp": "⊥", "parallel": "∥", "forall": "∀", "exists": "∃", "vdots": "⋮", "ddots": "⋱"}
위글 = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
아래글 = str.maketrans("0123456789+-=()ni", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₙᵢ")


쌓은꼴 = {"pmatrix": "()", "bmatrix": "[]", "Bmatrix": "\1\2", "vmatrix": "||", "Vmatrix": "‖‖", "cases": "\1\2"}


def 쌓은것풀기(tex: str) -> str:
    """행렬·행렬식·연립을 한 줄로: 칸은 쉼표, 행은 쌍반점. `(1, 2; 3, 4)` · `|a, b; c, d|` · `{x+y=1; x-y=2}`"""
    def 하나(m):
        행들 = [("" if "align" in m.group(1) else ", ").join(c.strip() for c in 행.split("&") if c.strip()) for 행 in re.split(r"\\\\(?:\[[^\]]*\])?", m.group(2))]
        앞, 뒤 = 쌓은꼴.get(m.group(1).rstrip("*"), ("", ""))
        return 앞 + "; ".join(r for r in 행들 if r) + 뒤
    틀 = re.compile(r"\\begin\{([a-zA-Z]+\*?)\}(?:(?<=\{array\})\s*\{[^{}]*\})?((?:(?!\\begin\{).)*?)\\end\{\1\}", re.S)
    tex = re.sub(r"\\hline", "", tex)
    while (새 := 틀.sub(하나, tex)) != tex:       # 안쪽 것부터
        tex = 새
    return tex


def 읽는식(tex: str) -> str:
    """LaTeX 식을 화면에 한 줄 글로. 못 바꾸는 것은 명령 이름만 남긴다."""
    tex = re.sub(r"\\left\s*\\\{", "\1", re.sub(r"\\right\s*\\\}", "\2", 쌓은것풀기(tex)))
    묶기 = lambda t: t if re.fullmatch(r"-?[\w.]+|\(.*\)", t) else f"({t})"  # noqa: E731
    def 첨자(표, 앞):                          # noqa: E306
        def f(m):
            t = m.group(1) if m.group(1) is not None else m.group(2)
            return t.translate(표) if all(ord(c) in 표 for c in t) else 앞 + 묶기(t)
        return f
    글 = re.sub(r"\\(?:left|right|displaystyle|limits|big|Big)(?![A-Za-z])\.?|\\[,;:! ]", "", tex)
    글 = re.sub(r"\\(?:mathrm|text|mathbf|boldsymbol|operatorname)\s*\{([^{}]*)\}", r"\1", 글)
    글 = re.sub(r"\\([A-Za-z]+)", lambda m: 기호.get(m.group(1), m.group(0)), 글)
    while True:                                # 안쪽 묶음부터 푼다
        새 = re.sub(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", lambda m: f"{묶기(m.group(1))}/{묶기(m.group(2))}", 글)
        새 = re.sub(r"\\sqrt\s*\{([^{}]*)\}", lambda m: "√" + 묶기(m.group(1)), 새)
        새 = re.sub(r"\^(?:\{([^{}]*)\}|(\w))", 첨자(위글, "^"), 새)
        새 = re.sub(r"_(?:\{([^{}]*)\}|(\w))", 첨자(아래글, "_"), 새)
        if 새 == 글:
            return re.sub(r"\s+", " ", re.sub(r"[{}\\]", "", 글)).replace("\1", "{").replace("\2", "}").strip()
        글 = 새


def 읽는글(글: str) -> str:
    def 맨식(m):                                # `$` 없이 적힌 식: 명령에서 한글 앞까지
        return 읽는식(m.group()) + (" " if m.group()[-1].isspace() else "")
    return "".join(읽는식(x) if k % 2 else re.sub(r"\\[A-Za-z][^가-힣「」]*", 맨식, x) for k, x in enumerate(re.split(r"\$([^$]*)\$", 글)))


def 파일이름(제목) -> str:
    글 = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", str(제목 or "")).strip(" .")[:60].strip(" .")
    return 글 or "손풀이"


def 넣은것(문: 창구, 일: dict, 자리: Path) -> dict[str, tuple[str, str]]:
    """{칸: (경로, 올린 이름)}. 칸 이름은 넣은 차례일 뿐 해설지인지 문제지인지와 상관없다. 받지 못하면 FileNotFoundError."""
    out = {}
    for 칸, 없을때 in (("solution", 일.get("title")), ("problem", "문제지")):
        꼴 = (일["files"] or {}).get(칸)
        if not 꼴:
            continue
        이름 = (일.get("names") or {}).get(칸) or f"{없을때}.{꼴}"
        p = 자리 / 칸 / f"{파일이름(os.path.splitext(이름)[0])}.{꼴}"
        p.parent.mkdir(parents=True, exist_ok=True)
        if not 문.받기(칸, str(p)):
            raise FileNotFoundError(칸)
        out[칸] = (str(p), 이름)
    return out


def 가르기(H, 받은: dict, 앞: dict, 이어함: bool) -> tuple[dict, str]:
    if 이어함 and not any(앞.values()):              # 무엇인지 적어 두지 않던 때에 만들다 만 작업: 칸 이름 그대로
        return {칸: 칸 for 칸 in 받은}, ""
    return H.가르기(받은, 앞)


def 돌리기(일: dict, 접나=lambda: False) -> str:
    """작업 하나. 끝 상태 이름을 돌려준다(접었으면 빈 글)."""
    자리 = Path(일["자리"])
    자료 = 자리 / "자료"
    자료.mkdir(parents=True, exist_ok=True)
    os.environ.update({"MATHMETRY_DATA": str(자료), "Mathmetry_결과자리": str(자리 / "결과")})
    import 한벌 as H
    문 = 창구(일["base"], 일["job"], 일["key"])
    알 = 알림이(문, 자리, H.남은한도)

    def 끝(state: str, error: str = "", 담을것: bool = True, **값) -> str:
        알.접기()
        if 알.끊겼나:
            return ""
        알.한도(바로=True)
        알.값.update(state=state, error=error, **값)
        알.보내기(담을것=담을것, 다=state == "done")
        return state

    def 진행(걸음, n, 전체):
        알.바꾸기(담을것=n > 0 and 걸음 != "만들기", state=걸음상태[걸음], done=n, total=전체)
        if 접나() or 알.끊겼나:
            raise 멈춤()

    try:
        문.알리기(알.값)                         # 열쇠가 안 맞으면 파일을 받기 전에 여기서 끝난다
        알.start()
        try:
            받은 = 넣은것(문, 일, 자리)
        except FileNotFoundError:
            return 끝("failed", "no_file", 담을것=False)
        옛 = 자리 / "옛 work.zip"
        if 이어함 := 문.받기("work.zip", str(옛)):
            펴기(옛, 자료)
            옛.unlink()
        알.한도(바로=True)
        앞 = 일.get("roles") or {}
        try:
            역할, 까닭 = 가르기(H, 받은, 앞, 이어함)
        except H.못만듦 as e:                       # 아직 만든 것이 없으니 담지 않는다
            print("못 만듦:", e.코드, e.종류, flush=True)
            return 끝(*끝상태.get(e.종류, ("failed", e.코드)), 담을것=False)
        해설칸 = next((k for k, v in 역할.items() if v in H.풀이역할), None)
        알릴 = {"roles": 역할, **({"title": os.path.splitext(받은[해설칸][1])[0]} if 해설칸 and 해설칸 != "solution" else {})}
        if 까닭:
            print("멈춤:", 까닭, flush=True)
            return 끝("stopped", 까닭, 담을것=False, roles=역할)
        if 역할 != 앞:
            문.알리기({**알.값, **알릴})
        해설 = 받은[해설칸][0]
        문제 = next((받은[k][0] for k, v in 역할.items() if k != 해설칸 and v in ("problem", "both")), "")
        if 접나():
            raise 멈춤()
        try:
            r = H.한벌(해설, 문제, 진행, 일.get("mode") or "explain")
        except H.못만듦 as e:
            print("못 만듦:", e.코드, e.종류, flush=True)     # 까닭 글에는 해설지 내용이 섞일 수 있어 안 찍는다
            return 끝(*끝상태.get(e.종류, ("failed", e.코드)))
        문.올리기("note.goodnotes", r["노트"])
        문.올리기("note.pdf", r["PDF"])
        확인 = [{"item": q, "text": "풀이를 새로 못 써서 해설 줄을 그대로 옮김"} for q in r["못쓴문항"]]
        확인 += [{"item": q, "text": 읽는글(t)} for q, t in r["확인글"]]
        return 끝("done", warnings=확인, notice=r["말"])
    except 멈춤:
        알.접기()
        if not 알.끊겼나:
            알.보내기(담을것=True)
        return ""
    except 끊김:
        return ""
    except 안닿음 as e:
        print(e, flush=True)
        try:
            return 끝("failed", "network")
        except (끊김, 안닿음):
            return ""


def main() -> int:
    일 = json.loads(sys.stdin.buffer.read())
    신호 = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: 신호.set())
    try:
        print("끝:", 돌리기(일, 신호.is_set) or "접음", flush=True)
        return 0
    except Exception as e:  # noqa: BLE001  글 내용은 빼고 어디서 났는지만 적는다
        자국 = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(traceback.extract_tb(e.__traceback__)))
        print("죽음:", type(e).__name__, 자국, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
