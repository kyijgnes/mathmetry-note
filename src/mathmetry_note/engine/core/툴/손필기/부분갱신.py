# -*- coding: utf-8 -*-
r"""해설 ↔ 손필기 노트 부분 갱신."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from 작업 import 글읽기, 바꿔쓰기
옮김틈 = 1.0                       # 노트 항목 상자가 배치 획 상자와 이보다 벌어지면 사용자가 옮긴 획


# ───────────────────────────────────────────── 배치 저장
def 배치쓰기(경로, 배치: dict, **덧) -> None:
    """노트 배치를 JSON 으로(튜플은 목록이 된다). 덧 = 글씨체·노트양식·seed 처럼 다시 조판할 때 쓸 값."""
    p = Path(경로)
    p.parent.mkdir(parents=True, exist_ok=True)
    바꿔쓰기(p, json.dumps(dict(배치, **덧), ensure_ascii=False))


def 배치읽기(경로) -> dict | None:
    p = Path(경로)
    if not p.is_file():
        return None
    try:
        d = json.loads(글읽기(p))
    except ValueError:
        return None
    if not isinstance(d, dict) or "쪽들" not in d:
        return None
    for 쪽 in d["쪽들"]:
        for s in 쪽["획"]:
            s["color"] = tuple(s["color"])
            s["pts"] = [[tuple(q) for q in pc] for pc in s["pts"]]
    return d


def _상자(s: dict) -> tuple:
    xs = [x for pc in s["pts"] for x, _ in pc]
    ys = [y for pc in s["pts"] for _, y in pc]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 0.0, 0.0)


def _새획id() -> str:
    return str(uuid.uuid4()).upper()


def 항목획(t: dict, 줄=None) -> dict:
    """`goodnotes.항목들` 항목 → 배치 획(굵기 고정 획). 사용자가 덧쓰거나 옮긴 획을 노트에 다시 쓸 때."""
    pcs = [[(x, y) for x, y, _ in p] for p in t["조각"] if p]
    ws = [w for p in t["조각"] for _, _, w in p]
    return {"kind": "const", "pts": pcs, "color": tuple(t["색"]), "w": sum(ws) / len(ws) if ws else 2.0,
            "highlighter": bool(t.get("형광")), "id": t["id"], "줄": 줄, "사용자": True}


# ───────────────────────────────────────────── 노트 → 배치
def 노트읽기(경로, 그림: bool = False):
    """.goodnotes → 쪽마다 항목(`goodnotes.항목들`). 그림=True 면 (항목, 쪽마다 그림 항목 [{"id", "상자"}])."""
    from 툴.손필기 import goodnotes
    z, 쪽들 = goodnotes.열기(str(경로))
    try:
        항목 = [goodnotes.항목들(z, p) for p in 쪽들]
        if not 그림:
            return 항목
        그림들 = []
        for p in 쪽들:
            _, gs = goodnotes._항목(z, p)
            그림들.append([{"id": g["id"], "상자": (g["원점"][0], g["원점"][1], g["원점"][0] + g["크기"][0],
                                                g["원점"][1] + g["크기"][1])} for g in gs if g.get("id")])
        return 항목, 그림들
    finally:
        z.close()


def _그림상자(g: dict) -> tuple:
    return (g["x"], g["y"], g["x"] + g["w"], g["y"] + g["h"])


def _그림합치기(옛: list[dict], 있는: list[dict]) -> list[dict]:
    """배치 그림 + 노트 그림 항목 → 지운 그림은 빼고, 옮긴 그림은 노트 자리로(`옮김: true`)."""
    있는 = {t["id"]: t["상자"] for t in 있는}
    out = []
    for g in 옛:
        b = 있는.get(g["id"])
        if b is None:
            continue
        if max(abs(a - c) for a, c in zip(_그림상자(g), b)) > 옮김틈:
            g = dict(g, x=b[0], y=b[1], w=b[2] - b[0], h=b[3] - b[1], 옮김=True)
        out.append(g)
    return out


def _줄찾기(배치: dict, 쪽: int, 상자: tuple) -> str | None:
    """쪽(1부터)에서 상자 가운데 높이가 든 줄 띠(줄자리 위~아래). 없으면 모눈 반 칸 안의 가장 가까운 줄."""
    y = (상자[1] + 상자[3]) / 2
    x = (상자[0] + 상자[2]) / 2
    칸 = 배치["양식"]["쪽"]["칸"]
    가장, 거리 = None, 칸 / 2
    for 줄id, a in (배치.get("줄자리") or {}).items():
        if a["쪽"] != 쪽 or a["끝쪽"] != 쪽:
            continue
        if a.get("칸") and not a["칸"][0] <= x <= a["칸"][1] + 칸 / 2:
            continue                      # 나란한 칸: 같은 높이 옆 칸 줄은 다른 줄
        if a["위"] <= y <= a["아래"]:
            return 줄id
        d = min(abs(y - a["위"]), abs(y - a["아래"]))
        if d < 거리:
            가장, 거리 = 줄id, d
    return 가장


def 노트합치기(배치: dict, 항목들: list[list[dict]], 줄붙임: bool = False,
            그림들: list[list[dict]] | None = None) -> dict:
    """줄붙임=True 면 덧쓴 획을 띠가 맞는 줄에 붙인다(노트가 정본이 된 줄: 그 줄 획으로 연결에 들어감).
    노트에 쪽이 더 있으면 그 쪽도 더한다(사용자가 덧붙인 쪽).
    그림들(`노트읽기(그림=True)` 의 둘째)을 주면 배치 그림도 얹는다: 지운 그림은 빼고 옮긴 그림은 옮긴 자리(같은 id)."""
    out = dict(배치, 쪽들=[])
    아는 = {s["id"] for 쪽 in 배치["쪽들"] for s in 쪽["획"]}
    for p in range(max(len(배치["쪽들"]), len(항목들))):
        옛쪽 = 배치["쪽들"][p] if p < len(배치["쪽들"]) else {"번호": p + 1, "획": []}
        있는 = {t["id"]: t for t in (항목들[p] if p < len(항목들) else [])}
        획 = []
        for s in 옛쪽["획"]:
            t = 있는.get(s["id"])
            if t is None:
                continue
            if max(abs(a - b) for a, b in zip(_상자(s), t["상자"])) > 옮김틈 + s["w"]:
                획.append(dict(항목획(t, s.get("줄")), 사용자=bool(s.get("사용자"))))
            else:
                획.append(s)
        for t in (항목들[p] if p < len(항목들) else []):
            if t["id"] not in 아는:
                줄 = _줄찾기(배치, p + 1, t["상자"]) if 줄붙임 and p < len(배치["쪽들"]) else None
                획.append(dict(항목획(t, 줄), 사용자=줄 is None))
        쪽 = dict(옛쪽, 번호=p + 1, 획=획)
        if 그림들 is not None and 쪽.get("그림"):
            쪽["그림"] = _그림합치기(쪽["그림"], 그림들[p] if p < len(그림들) else [])
        out["쪽들"].append(쪽)
    out["줄맵"] = 줄맵(out)
    return out


def 줄맵(배치: dict) -> dict:
    """배치 → {줄 id: {"쪽", "획": [항목 id…]}} (노트조판 줄맵과 같은 꼴, 여러 쪽에 걸치면 "쪽들")."""
    out: dict = {}
    for 쪽 in 배치["쪽들"]:
        for s in 쪽["획"]:
            if s.get("줄") and not s.get("사용자"):
                v = out.setdefault(s["줄"], {"쪽": 쪽["번호"], "획": [], "_쪽": set()})
                v["획"].append(s["id"])
                v["_쪽"].add(쪽["번호"])
    for 줄id, a in (배치.get("줄자리") or {}).items():
        out.setdefault(줄id, {"쪽": a["쪽"], "획": [], "_쪽": set()})
    for v in out.values():
        쪽들 = sorted(v.pop("_쪽"))
        if len(쪽들) > 1:
            v["쪽들"] = 쪽들
    return out


# ───────────────────────────────────────────── 문항 쪽만 다시 조판
def _줄표(배치: dict) -> dict[str, tuple] | None:
    """배치의 `줄차례`([[줄 id, 문항]…], 줄 차례대로) → {줄 id: (문항, (문항 안 차례, 딸린 이름))}. 없거나 줄자리와 안 맞으면 None.

    조판이 `줄자리` 에만 만드는 딸린 줄(`<줄 id>~까닭`·`<줄 id>~머리글`)은 본줄 바로 뒤 차례로 넣는다. 본줄은 딸린 이름이 빈 글.
    딸린 이름까지 열쇠에 두어, 까닭이 생기거나 없어진 쪽은 같은 쪽으로 보지 않는다."""
    차례 = 배치.get("줄차례")
    if not 차례:
        return None
    out, 센 = {}, {}
    for i, q in 차례:
        out[i] = (q, (센.get(q, 0), ""))
        센[q] = 센.get(q, 0) + 1
    for i in 배치.get("줄자리") or {}:
        if i in out:
            continue
        본줄, _, 딸린 = i.rpartition("~")
        if 본줄 not in out:
            return None
        q, (n, _) = out[본줄]
        out[i] = (q, (n, 딸린))
    return out


def _쪽줄들(배치: dict) -> dict[int, list[str]]:
    """{쪽 번호: [그 쪽에 걸친 줄 id]}(줄자리의 쪽~끝쪽)."""
    out: dict[int, list[str]] = {}
    for i, a in (배치.get("줄자리") or {}).items():
        for p in range(a["쪽"], a["끝쪽"] + 1):
            out.setdefault(p, []).append(i)
    return out


def 문항배치(옛배치: dict, 새배치: dict, 바뀐문항: set | None) -> tuple[dict, dict]:
    """옛배치(만들 때 것에 결과 노트의 고침·덧쓴 획을 얹은 것)와 새 풀이줄로 통째로 조판한 새배치 → (합친 배치, 보고).

    두 배치에 `줄차례`([[줄 id, 문항]…])가 있어야 쪽을 문항으로 맞춘다. 새 쪽마다 그 쪽에 걸친 줄을 (문항, 문항 안 차례) 로
    보고, 바뀐 문항이 없고 옛 쪽 가운데 똑같은 줄들을 가진 쪽이 있으면 그 옛 쪽의 획·그림을 그대로(같은 항목 id·같은 자리,
    줄 id 만 새 것으로) 옮긴다. 앞 문항이 길어져 쪽이 밀려도 쪽 번호가 아니라 줄로 맞추니 그대로 남는다.
    나머지 쪽은 새배치 획을 새 항목 id 로 넣는다. 바뀐문항=None 이면 모든 쪽을 다시 조판한다.
    사용자 획(연결에 없는 id, `사용자: true`)은 늘 남긴다: 그대로인 쪽은 그 쪽과 같이, 다시 조판한 쪽은 같은 문항의
    같은 차례 쪽(없으면 그 문항 마지막 쪽, 문항이 없어졌으면 같은 쪽 번호)에 같은 자리로. 줄 없는 쪽(패드에서 덧붙인 쪽)은 끝에.
    보고 = {"그대로쪽": [새 쪽], "다시쓴쪽": [새 쪽], "옮긴쪽": {옛 쪽: 새 쪽}, "덧쓴획": {새 쪽: 수}, "쪽수": (옛, 새)}."""
    옛표, 새표 = _줄표(옛배치), _줄표(새배치)
    옛자리, 새자리 = 옛배치.get("줄자리") or {}, 새배치.get("줄자리") or {}
    옛쪽줄 = _쪽줄들(옛배치) if 옛표 else {}
    새쪽줄 = _쪽줄들(새배치) if 새표 else {}
    새id = {v: i for i, v in (새표 or {}).items()}               # (문항, 차례) → 새 줄 id

    def 열쇠(쪽줄, 표, p):
        return tuple(sorted(표[i] for i in 쪽줄.get(p, []))) if 표 else ()
    옛열쇠 = {}
    for p in range(1, len(옛배치["쪽들"]) + 1):
        k = 열쇠(옛쪽줄, 옛표, p)
        if k:
            옛열쇠.setdefault(k, []).append(p)
    # 그대로 둘 쪽: 바뀐 문항이 없고 옛 쪽 하나와 줄이 똑같다
    짝: dict[int, int] = {}                                     # 새 쪽 → 옛 쪽
    if 옛표 and 새표 and 바뀐문항 is not None:
        for p in range(1, len(새배치["쪽들"]) + 1):
            k = 열쇠(새쪽줄, 새표, p)
            if k and not {q for q, _ in k} & set(바뀐문항) and len(옛열쇠.get(k, [])) == 1:
                짝[p] = 옛열쇠[k][0]
        # 한 줄이 두 쪽에 걸쳤는데 한쪽만 그대로면 그 줄 획이 겹치거나 빠진다: 둘 다 다시 조판
        while True:
            뺄 = set()
            for p, o in 짝.items():
                for i in 새쪽줄.get(p, []):
                    a = 새자리[i]
                    for r in range(a["쪽"], a["끝쪽"] + 1):
                        if 짝.get(r) is None or r - p != 짝[r] - o:
                            뺄.add(p)
            if not 뺄:
                break
            for p in 뺄:
                짝.pop(p, None)
    옛to새 = {i: 새id[옛표[i]] for i in (옛표 or {}) if 옛표[i] in 새id}

    def 옮긴획(s):
        if s.get("줄") and not s.get("사용자"):
            return dict(s, 줄=옛to새.get(s["줄"], s["줄"]))
        return s
    # 다시 조판한 옛 쪽의 사용자 획이 갈 새 쪽: (문항 가운데 첫 문항, 그 문항이 첫 문항인 쪽들 가운데 차례)
    def 닻들(배치, 쪽줄, 표):
        out, 센 = {}, {}
        for p in range(1, len(배치["쪽들"]) + 1):
            k = 열쇠(쪽줄, 표, p)
            if k:
                q = k[0][0]
                out[p] = (q, 센.get(q, 0))
                센[q] = 센.get(q, 0) + 1
        return out
    옛닻 = 닻들(옛배치, 옛쪽줄, 옛표)
    새닻 = {v: p for p, v in 닻들(새배치, 새쪽줄, 새표).items()}
    새끝 = {}
    for v, p in 새닻.items():
        새끝[v[0]] = max(새끝.get(v[0], 0), p)
    쓴옛 = set(짝.values())
    덧: dict[int, list[dict]] = {}
    붙일쪽 = []                                               # 줄 없는 옛 쪽(패드에서 덧붙인 쪽)
    for o, 쪽 in enumerate(옛배치["쪽들"], 1):
        if o in 쓴옛:
            continue
        사용자 = [s for s in 쪽["획"] if s.get("사용자")]
        if not 사용자:
            continue
        v = 옛닻.get(o)
        if v:
            p = 새닻.get(v) or 새끝.get(v[0]) or min(o, len(새배치["쪽들"]))
        elif 옛표 or o > len(새배치["쪽들"]):
            붙일쪽.append(사용자)                                # 줄 없는 쪽: 끝에 그대로
            continue
        else:
            p = o                                              # 줄차례 없는 옛 배치: 같은 쪽 번호
        덧.setdefault(p, []).extend(사용자)
    쪽들 = []
    for p, 새쪽 in enumerate(새배치["쪽들"], 1):
        o = 짝.get(p)
        if o is not None:
            옛쪽 = 옛배치["쪽들"][o - 1]
            쪽 = dict(새쪽, 번호=p, 획=[옮긴획(s) for s in 옛쪽["획"]])
            그림 = [dict(g, 줄=옛to새.get(g.get("줄"), g.get("줄"))) for g in 옛쪽.get("그림") or []]
        else:
            쪽 = dict(새쪽, 번호=p, 획=[dict(s, id=_새획id()) for s in 새쪽["획"] if not s.get("사용자")])
            그림 = [dict(g, id=_새획id()) for g in 새쪽.get("그림") or []]
        쪽["획"] += 덧.get(p, [])
        쪽["획"].sort(key=lambda s: not s.get("highlighter"))      # 형광 상자는 글씨 밑에
        if 그림:
            쪽["그림"] = 그림
        else:
            쪽.pop("그림", None)
        쪽들.append(쪽)
    for 사용자 in 붙일쪽:
        쪽들.append({"번호": len(쪽들) + 1, "획": list(사용자)})
    # 줄자리: 그대로인 쪽의 줄은 옛 자리(쪽 번호만 옮김), 나머지는 새 자리
    줄자리 = {}
    새to옛 = {v: k for k, v in 옛to새.items()}
    for i, a in 새자리.items():
        o = 짝.get(a["쪽"])
        옛i = 새to옛.get(i)
        if o is not None and 옛i in 옛자리:
            d = a["쪽"] - o
            줄자리[i] = dict(옛자리[옛i], 쪽=옛자리[옛i]["쪽"] + d, 끝쪽=옛자리[옛i]["끝쪽"] + d)
        else:
            줄자리[i] = a
    out = dict(새배치, 쪽들=쪽들, 줄자리=줄자리)
    out["줄맵"] = 줄맵(out)
    덧쓴 = {p: n for p, 쪽 in enumerate(쪽들, 1) if (n := sum(1 for s in 쪽["획"] if s.get("사용자")))}
    return out, {"그대로쪽": sorted(짝), "다시쓴쪽": [p for p in range(1, len(새배치["쪽들"]) + 1) if p not in 짝],
                 "옮긴쪽": {o: p for p, o in 짝.items() if o != p}, "덧쓴획": 덧쓴,
                 "쪽수": (len(옛배치["쪽들"]), len(쪽들))}
