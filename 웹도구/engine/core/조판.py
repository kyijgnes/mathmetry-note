# -*- coding: utf-8 -*-
"""양식 프로필(JSON) + 공용 코어 → hwpx (한글 COM, 숨김 모드 · 한글이 없으면 `xml조판`)."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import 경로

용지들 = {"A4": (595.28, 841.86), "B4": (728.5, 1031.81)}


# ───────────────────────────────────────────── 양식 프로필
def 양식목록() -> list[dict]:
    """기본 양식 + 사용자 양식.

    사용자 양식에는 `상태` 를 붙여 돌려준다(저장은 안 함): "" 이면 쓸 수 있고, "다시 등록" 이면
    원본 hwpx·분석이 없는 옛 꼴이라 고르면 기본 모양으로 나온다(`양식상태`).
    """
    out = []
    for d in (경로.양식, 경로.내양식):
        if os.path.isdir(d):
            for f in sorted(Path(d).glob("*.json")):
                try:
                    p = json.loads(f.read_text("utf-8"))
                    if p.get("종류") == "노트":          # 손필기 노트 양식(`툴.양식.노트양식`)은 hwpx 양식이 아님
                        continue
                    p.setdefault("이름", f.stem)
                    if d == 경로.내양식:
                        p["상태"] = 양식상태(p)
                    out.append(p)
                except ValueError:
                    pass
    return out


def 양식상태(p: dict) -> str:
    """사용자 양식 프로필의 상태. 원본 hwpx 사본이나 분석(AI·기계)이 없으면 "다시 등록", 아니면 "".

 그대로 고르면 빈 문서에
    기본 모양으로 지어져 「양식이 안 먹는다」가 된다. 카드는 이 값을 보고 「다시 등록 필요」로 보인다.
    """
    원본 = p.get("원본")
    if not 원본 or not os.path.isfile(원본) or not (p.get("분석") or p.get("기계분석")):
        return "다시 등록"
    return ""


_선택지표 = "~"


def 선택지이름(이름: str, 질문id: str, k: int) -> str:
    """질문 하나의 선택지 k 로 답했다 치고 찍을 견본의 양식 이름(`양식` 이 알아듣는다, 저장은 안 함)."""
    return f"{이름}{_선택지표}{질문id}{_선택지표}{k}"


def 양식(이름: str) -> dict:
    목록 = 양식목록()
    for p in 목록:
        if p.get("이름") == 이름:
            return p
    m = re.fullmatch(r"(.+)%s([^%s]+)%s(\d+)" % ((re.escape(_선택지표),) * 3), 이름 or "")
    if m:
        p = next((p for p in 목록 if p.get("이름") == m.group(1)), None)
        if p is not None:
            q = 선택지양식(p, m.group(2), int(m.group(3)))
            if q is not None:
                return q
    return 목록[0]


def _답넣은틀(p: dict, 칸: str, 답) -> tuple[str, dict | None, dict]:
    """프로필 p 의 분석 틀에 답 하나를 넣은 (열쇠, 바로잡은 틀, 다시 읽은 프로필 숫자). p 는 안 바꾼다."""
    import 양식분석 as Y
    열쇠 = "분석" if p.get("분석") else "기계분석"
    t = json.loads(json.dumps(p.get(열쇠) or {}))
    Y.칸넣기(t, 칸, 답)
    원본 = p.get("원본")
    if not 원본 or not os.path.isfile(원본):
        return 열쇠, t, {}
    sec, hdr = Y.읽기(원본)
    t = Y.바로잡기(t, p.get("기계분석") or t, hdr, len(Y.문단표(sec, hdr)))
    t.pop("질문", None)
    return 열쇠, t, Y.프로필값(원본, t)


def 선택지양식(p: dict, 질문id: str, k: int) -> dict | None:
    """질문 질문id 를 선택지 k 로 답한 모양의 프로필(견본 그리기용, 저장 안 함). 없는 질문·선택지는 None."""
    q = next((q for q in p.get("질문") or [] if q.get("id") == 질문id), None)
    선택지 = (q or {}).get("선택지") or []
    if q is None or not 0 <= k < len(선택지):
        return None
    열쇠, t, 값 = _답넣은틀(p, q["칸"], 선택지[k].get("값"))
    out = json.loads(json.dumps(p))
    out[열쇠] = t
    out.update(값)
    빼기 = 손보기묶음.get(q["칸"], ())             # 이 질문이 정하는 칸은 선택지 값이 보이게
    out["손보기"] = {k_: v for k_, v in (out.get("손보기") or {}).items() if k_ not in 빼기}
    _손보기넣기(out)
    out["이름"] = 선택지이름(p.get("이름", ""), 질문id, k)
    return out
# 양식 질문 칸 → 그 칸이 정하는 손보기 열쇠들(그 질문에 새로 답하면 손본 값은 내려놓는다)
손보기묶음 = {"글자.본문": ("본문글꼴", "본문pt"), "글자.번호": ("번호글꼴", "번호pt", "번호굵게"),
          "문단.문항": ("줄간격",), "문항사이빈줄": ("문항사이빈줄",)}


def _손보기넣기(p: dict, 빼기: tuple = ()) -> None:
    """프로필 p 에 손본 값(`손보기`)을 덧씌운다(분석에서 다시 읽은 숫자보다 앞선다). 빼기 열쇠는 안 씌운다."""
    for k, v in (p.get("손보기") or {}).items():
        if k in 빼기:
            continue
        if k == "본문글꼴":
            옛 = p.get("본문글꼴")
            영 = 옛[1] if isinstance(옛, (list, tuple)) and len(옛) > 1 else v
            p[k] = [v, 영]
        else:
            p[k] = v


# ───────────────────────────────────────────── 등록한 양식 사본 위에 짓기
def 틀(p: dict) -> dict | None:
    """그 프로필이 등록한 hwpx 사본 위에 짓는 양식이면 틀(분석 결과 + 원본 경로). 아니면 None(빈 문서에 짓는다)."""
    원본 = p.get("원본")
    t = p.get("분석") or p.get("기계분석")
    if not 원본 or not t or not os.path.isfile(원본):
        return None
    return dict(t, 원본=원본, 번호형식=p.get("번호형식") or t.get("번호형식") or "^1.",
                채울칸=p.get("채울칸") if "채울칸" in p else (t.get("채울칸") or []),
                손보기=dict(p.get("손보기") or {}))


def _머리채우기(원sec: str, 문: list, 채울칸: list, 값: dict) -> str:
    """머리 부분 문단(제목표 칸 포함)의 그 글을 머리값으로 바꾼다. 한 `<hp:t>` 안에 있는 글만 바꾼다."""
    import html as H
    고침 = {}
    for c in 채울칸 or []:
        새 = 값.get(c.get("칸"))
        i = c.get("문단")
        if not 새 or not isinstance(i, int) or not 0 <= i < len(문) or not c.get("글"):
            continue
        a, b = 문[i]
        p = 고침.get(i, 원sec[a:b])
        옛 = H.escape(c["글"], quote=False)
        한번 = [False]

        def 바꿈(m, 옛=옛, 새=H.escape(새, quote=False)):
            if 한번[0] or 옛 not in m.group(2):
                return m.group(0)
            한번[0] = True
            return m.group(1) + m.group(2).replace(옛, 새, 1) + m.group(3)
        고침[i] = re.sub(r"(<hp:t(?:\s[^>]*)?>)(.*?)(</hp:t>)", 바꿈, p, flags=re.S)
    if not 고침:
        return 원sec
    조각, 자리 = [], 0
    for i in sorted(고침):
        a, b = 문[i]
        조각 += [원sec[자리:a], 고침[i]]
        자리 = b
    return "".join(조각) + 원sec[자리:]


_몸표지 = "§몸시작§"


def _빈조종문단(여는: str, 글자: str, 조종: list[str], 글: str = "") -> str:
    return (여는 + f'<hp:run charPrIDRef="{글자}">' + "".join(조종)
            + (f"<hp:t>{글}</hp:t>" if 글 else "<hp:t/>") + "</hp:run></hp:p>")


def _틀몸(t: dict, out: str) -> dict:
    """원본 사본을 `out` 에 놓고 **문항만 지을 몸 문서**로 줄인다. 합칠 때 쓸 정보를 돌려준다.

    몸 문서 = [구역 설정·단만 남긴 첫 문단] + [견본 자리의 단 설정과 표지 글(`_몸표지`)] (+ 지을 문항).
    표지 글을 두는 까닭: 한글은 글 없는 빈 문단을 저장하며 지워 버려 몸이 몇째 문단부터인지 흔들린다.
    머리 부분(제목표·머리말 …)을 빼 두는 까닭: 후처리(합치기·선지 열·문단 번호)는 번호 글자로
    문항 문단을 찾는데, 머리 부분에 `2025.` 같은 글이 있으면 문항으로 잘못 잡는다.
    합칠 때(`_틀합치기`) 원본 문단들 사이 견본 자리에 지은 문항을 끼운다.
    """
    import 양식분석 as Y
    import 후처리 as A
    shutil.copy2(t["원본"], out)
    sec, hdr = A.읽기(out)
    문 = A.문단들(sec)
    n = len(문)
    s = max(0, min(int(t.get("견본시작", n)), n))
    e = max(s, min(int(t.get("견본끝", n)), n))
    p0 = sec[문[0][0]:문[0][1]]
    여는0 = re.match(r"<hp:p\b[^>]*>", p0).group(0)
    글자0 = (re.search(r'<hp:run\b[^>]*charPrIDRef="(\d+)"', p0) or [0, "0"])[1]
    몸0 = _빈조종문단(여는0, 글자0, [x for x in Y.조종들(p0) if "<hp:secPr" in x or Y.단조종(x)])
    # 견본 자리에서 살아 있는 단 설정 = 첫 문단 뒤 ~ 견본 끝 사이의 마지막 단 설정
    단 = [x for i in range(1, e) for x in Y.조종들(sec[문[i][0]:문[i][1]]) if Y.단조종(x)]
    견본조종 = [x for i in range(max(s, 1), e) for x in Y.조종들(sec[문[i][0]:문[i][1]])]
    본 = (t.get("글자") or {}).get("본문")
    문단 = (t.get("문단") or {}).get("문항")
    # 우리 엔진이 지은 문서를 양식으로 쓰면 「이미 문단 번호로 바꿈」 자국이 있다. 지우지 않으면 새 문항 번호를 안 바꾼다
    import 번호 as N
    hdr = hdr.replace(N.자국, "")
    # 표지 문단은 문항 문단모양을 문단 번호 없이 본뜬다. 한글 조판은 이 문단 뒤에서 입력하므로 모양이 뒤로 이어진다
    #
    바탕 = re.search(r'<hh:paraPr id="%s"[^>]*>.*?</hh:paraPr>' % (문단 if 문단 is not None else 0), hdr, re.S)
    if 바탕:
        새 = max(int(v) for v in re.findall(r'<hh:paraPr id="(\d+)"', hdr)) + 1
        x = re.sub(r'id="\d+"', f'id="{새}"', 바탕.group(0), count=1)
        x = re.sub(r"<hh:heading\b[^>]*/>", '<hh:heading type="NONE" idRef="0" level="0"/>', x, count=1)
        hdr = A.세기올리기(hdr.replace("</hh:paraProperties>", x + "</hh:paraProperties>", 1), "paraProperties")
        문단 = 새
    몸1 = _빈조종문단(f'<hp:p id="0" paraPrIDRef="{문단 if 문단 is not None else 0}" styleIDRef="0" '
                  f'pageBreak="0" columnBreak="0" merged="0">', str(본 if 본 is not None else 0), 단[-1:],
                  _몸표지)
    A.쓰기(out, sec[:문[0][0]] + 몸0 + 몸1 + sec[문[-1][1]:], hdr)
    번호들 = [int(x) for x in re.findall(r'<hh:numbering id="(\d+)"', hdr)]
    return {"원본": t["원본"], "s": s, "e": e, "견본조종": 견본조종, "번호최대": max(번호들 or [0]),
            "번호형식": t.get("번호형식") or "^1.", "채울칸": list(t.get("채울칸") or []), "머리값": {}}


def _모양옮기기(몸: str, 몸hdr: str, 원hdr: str) -> tuple[str, str]:
    """몸 문단들이 쓰는 글자·문단모양·테두리·문단 번호를 원본 header 로 옮겨 붙이고 참조를 바꾼다.

    `서식이식.import_formats` 는 문단 번호(heading)를 떼어 버리므로, 번호 머리를 잠시 닫는 태그 꼴로
    숨겨 두었다가 옮긴 뒤 번호 정의를 새 id 로 따라 옮긴다.
    """
    import 서식이식 as S
    숨김 = re.sub(r'<hh:heading type="NUMBER" idRef="(\d+)" level="(\d+)"/>',
                r'<hh:heading type="NUMBER" idRef="\1" level="\2"></hh:heading>', 몸hdr)
    # 번호 정의가 쓰는 번호 글자모양은 문단에 안 나오므로(번호 글자를 뗐다) 자국으로 달아 같이 옮긴다
    번호글자 = sorted({c for 정의 in re.findall(r"<hh:numbering\b.*?</hh:numbering>", 몸hdr, re.S)
                   for c in re.findall(r'charPrIDRef="(\d+)"', 정의) if c != "4294967295"})
    자국 = "".join(f'<번호글자 charPrIDRef="{c}"/>' for c in 번호글자)
    몸, 원hdr = S.import_formats(몸 + 자국, 숨김, 원hdr)
    새글자 = dict(zip(번호글자, re.findall(r'<번호글자 charPrIDRef="(\d+)"/>', 몸)))
    몸 = re.sub(r'<번호글자 charPrIDRef="\d+"/>', "", 몸)
    import 번호 as N
    원hdr = N._번호표_준비(원hdr)
    숨은 = re.compile(r'<hh:heading type="NUMBER" idRef="(\d+)" level="(\d+)"></hh:heading>')
    새번호 = {}
    for k in dict.fromkeys(m.group(1) for m in 숨은.finditer(원hdr)):
        정의 = re.search(r'<hh:numbering id="%s".*?</hh:numbering>' % k, 몸hdr, re.S).group(0)
        정의 = re.sub(r'charPrIDRef="(\d+)"', lambda mm: f'charPrIDRef="{새글자.get(mm.group(1), mm.group(1))}"', 정의)
        새id = max([int(v) for v in re.findall(r'<hh:numbering id="(\d+)"', 원hdr)] or [0]) + 1
        원hdr = 원hdr.replace("</hh:numberings>", re.sub(r'id="\d+"', f'id="{새id}"', 정의, count=1)
                            + "</hh:numberings>", 1)
        원hdr = N.세기올리기(원hdr, "numberings", 1)
        새번호[k] = 새id
    원hdr = 숨은.sub(lambda m: f'<hh:heading type="NUMBER" idRef="{새번호[m.group(1)]}" level="{m.group(2)}"/>', 원hdr)
    return 몸, 원hdr


def _틀합치기(정보: dict, out: str, 옮기기: bool = False) -> None:
    """몸 문서(`out`, 후처리까지 마친 것)의 지은 문항을 원본 section 의 견본 자리에 끼워 `out` 을 완성본으로.

    옮기기=False(XML 조판): 몸 문서의 header 가 원본 header 에 더하기만 한 것이라 그대로 쓴다.
    옮기기=True(한글 조판): 한글이 몸 문서를 다시 저장하며 안 쓰는 모양을 지우고 id 를 새로 매기므로,
    원본 사본에 문항 문단과 그 모양·그림을 옮겨 붙인다.
    """
    import 양식분석 as Y
    import 후처리 as A
    몸sec, hdr = A.읽기(out)
    몸문 = A.문단들(몸sec)
    표지 = next(k for k, (a, b) in enumerate(몸문) if _몸표지 in 몸sec[a:b])
    몸 = 몸sec[몸문[표지 + 1][0]:몸문[-1][1]] if len(몸문) > 표지 + 1 else ""
    몸 = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", 몸, flags=re.S)   # 줄 배치는 한글이 다시 잰다(R16)
    원sec, 원hdr = Y.읽기(정보["원본"])
    if 정보.get("채울칸") and 정보.get("머리값"):
        원sec = _머리채우기(원sec, A.문단들(원sec), 정보["채울칸"], 정보["머리값"])
    최종 = out
    if 옮기기:
        최종 = out + ".final.hwpx"
        shutil.copy2(정보["원본"], 최종)
        몸, hdr = _모양옮기기(몸, hdr, 원hdr)
        몸 = _그림옮기기(몸, out, 최종)
    문 = A.문단들(원sec)
    s, e = 정보["s"], 정보["e"]
    조종 = 정보["견본조종"]
    첫견본 = s == 0 and e > 0 and bool(몸)
    if 첫견본:
        # 첫 문단이 견본이면 그 구역 설정·조종을 첫 문항 문단 머리로 옮긴다. 따로 빈 문단으로 남기면
        # 견본의 문단모양(문단 번호)을 물고 있어 맨 위에 빈 「1.」 이 찍힌다
        조종 = Y.조종들(원sec[문[0][0]:문[0][1]]) + 조종
    if 조종 and 몸:                   # 견본 문단에 달려 있던 단 설정·머리말 등은 첫 문항 문단 머리로
        m = re.match(r"(<hp:p\b[^>]*>\s*<hp:run\b[^>]*?)(/?)>", 몸)
        if m:
            몸 = m.group(1) + ">" + "".join(조종) + ("</hp:run>" if m.group(2) else "") + 몸[m.end():]
    조각 = [원sec[:문[0][0]]]
    for i, (a, b) in enumerate(문):
        if i == s:
            조각.append(몸)
        if s <= i < e:
            if i == 0 and not 첫견본:   # 지을 문항이 없으면 구역 설정·조종만 남긴 빈 문단으로
                p0 = 원sec[a:b]
                글자0 = (re.search(r'<hp:run\b[^>]*charPrIDRef="(\d+)"', p0) or [0, "0"])[1]
                조각.insert(len(조각) - 1, _빈조종문단(re.match(r"<hp:p\b[^>]*>", p0).group(0), 글자0,
                                                 Y.조종들(p0)))
            continue
        조각.append(원sec[a:b])
    if s >= len(문):
        조각.append(몸)
    조각.append(원sec[문[-1][1]:])
    A.쓰기(최종, A.기본탭("".join(조각)), hdr)
    if 최종 != out:
        os.replace(최종, out)


def _그림옮기기(몸: str, 몸hwpx: str, 최종hwpx: str) -> str:
    """몸 문단이 쓰는 그림(BinData)을 최종 문서로 옮기고 content.hpf 에 올린다. 이름은 안 겹치게 새로."""
    import zipfile
    ids = sorted(set(re.findall(r'binaryItemIDRef="([^"]+)"', 몸)))
    if not ids:
        return 몸
    with zipfile.ZipFile(몸hwpx) as z:
        몸hpf = z.read("Contents/content.hpf").decode("utf-8")
        몸자료 = {n: z.read(n) for n in z.namelist() if n.startswith("BinData/")}
    with zipfile.ZipFile(최종hwpx) as z:
        것들 = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    hpf = dict(것들)["Contents/content.hpf"].decode("utf-8")
    쓰임 = set(re.findall(r'<opf:item id="([^"]+)"', hpf))
    새것 = []
    for 옛 in ids:
        m = re.search(r'<opf:item id="%s"[^>]*href="([^"]+)"[^>]*media-type="([^"]+)"' % re.escape(옛), 몸hpf)
        if not m or m.group(1) not in 몸자료:
            continue
        n = 1
        while f"image{n}" in 쓰임:
            n += 1
        새 = f"image{n}"
        쓰임.add(새)
        확장 = os.path.splitext(m.group(1))[1]
        새것.append((f"BinData/{새}{확장}", 몸자료[m.group(1)]))
        hpf = hpf.replace("</opf:manifest>", f'<opf:item id="{새}" href="BinData/{새}{확장}" '
                          f'media-type="{m.group(2)}" isEmbeded="1"/></opf:manifest>', 1)
        몸 = 몸.replace(f'binaryItemIDRef="{옛}"', f'binaryItemIDRef="{새}"')
    tmp = 최종hwpx + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for 이름, 자료 in 것들:
            if 이름 == "Contents/content.hpf":
                자료 = hpf.encode("utf-8")
            z.writestr(이름, 자료, compress_type=zipfile.ZIP_STORED if 이름 == "mimetype" else zipfile.ZIP_DEFLATED)
        for 이름, 자료 in 새것:
            z.writestr(이름, 자료, compress_type=zipfile.ZIP_STORED)
    os.replace(tmp, 최종hwpx)
    return 몸


def _용지(p: dict):
    v = p.get("용지", "A4")
    if isinstance(v, (list, tuple)) and len(v) == 2:
        return float(v[0]), float(v[1])
    return 용지들.get(v, 용지들["A4"])


def _지면값(p: dict) -> dict:
    return dict(단사이=p.get("단사이", 22.68), 본문pt=p.get("본문pt", 10.5),
                줄간격=p.get("줄간격", 160), 번호pt=p.get("번호pt", 12.0),
                번호글꼴=p.get("번호글꼴", "나눔고딕"), 번호굵게=p.get("번호굵게", True),
                본문글꼴=tuple(p.get("본문글꼴") or ("나눔명조", "Times New Roman")),
                최소여백=p.get("문항사이빈줄", 4), 내어쓰기=p.get("내어쓰기"))


# ───────────────────────────────────────────── 문항 → 코어 IR
def _배점(v) -> str:
    s = str(v if v is not None else "").strip()
    if not s or s in ("None", "0"):
        return ""
    if re.fullmatch(r"\d+(\.\d+)?", s):
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s + "점"
    return s if s.endswith("점") else s


# ───────────────────────────────────────────── 해설 정답
_원문자 = "①②③④⑤⑥⑦⑧⑨⑩"


def 정답값(v) -> str:
    """판독 정답을 한 꼴로. `③`·`3`·`(3)`·`3번`·`정답 ③` → "3"(선지 번호),
    번호가 아닌 답(주관식 `$\\frac{1}{2}$` 등)은 앞뒤 공백만 걷어 그대로, 없으면 ""."""
    s = str(v if v is not None else "").strip()
    if not s or s == "None":
        return ""
    t = re.sub(r"^\s*(\[?정답\]?|답)\s*[:：]?\s*", "", s)
    if len(t) == 1 and t in _원문자:
        return str(_원문자.index(t) + 1)
    m = re.fullmatch(r"[(（]?\s*(\d{1,2})\s*[)）]?\s*번?", t)
    if m:
        return str(int(m.group(1)))
    return t


def 정답글(v) -> str:
    """해설에 찍을 정답 글. 선지 번호면 원문자(`③`), 아니면 정답값 그대로."""
    s = 정답값(v)
    return _원문자[int(s) - 1] if s.isdigit() and 1 <= int(s) <= len(_원문자) else s


def 해설줄들(p: dict) -> list[str]:
    """해설 문단에 줄 나눔으로 이어 찍을 줄들: `[정답] ③` 과 풀이 줄."""
    줄들 = [f"[정답] {정답글(p.get('answer'))}"] if 정답값(p.get("answer")) else []
    return 줄들 + [줄.strip() for 줄 in str(p.get("solution") or "").split("\n") if 줄.strip()]


# ───────────────────────────────────────────── 쪽당 문항 배치
def 쪽당문항(p: dict) -> int:
    """양식 프로필의 쪽당 문항 수. 0 = 자동(흘려 찍기)."""
    try:
        return max(0, int(p.get("쪽당문항") or 0))
    except (TypeError, ValueError):
        return 0

