# -*- coding: utf-8 -*-
r"""문항들 → hwpx 를 **한글 COM 없이** XML 로 짓는다(한글 없는 PC 용 조판 경로)."""
from __future__ import annotations

import html
import math
import os
import re

import 경로

빈문서 = os.path.join(경로.양식, "빈문서.hwpx")
_수식틀 = ('<hp:equation id="{id}" zOrder="{z}" numberingType="EQUATION" textWrap="TOP_AND_BOTTOM" '
         'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" version="Equation Version 60" '
         'baseLine="{bl}" textColor="#000000" baseUnit="1000" lineMode="CHAR" font="HYhwpEQ">'
         '<hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" protect="0"/>'
         '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
         'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" '
         'vertOffset="0" horzOffset="0"/><hp:outMargin left="56" right="56" top="0" bottom="0"/>'
         '<hp:shapeComment>수식입니다.</hp:shapeComment><hp:script>{s}</hp:script></hp:equation>')
_표틀 = ('<hp:tbl id="{id}" zOrder="{z}" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
       'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" '
       'rowCnt="1" colCnt="1" cellSpacing="0" borderFillIDRef="{bf}" noAdjust="0">'
       '<hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" protect="0"/>'
       '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
       'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" '
       'vertOffset="0" horzOffset="0"/><hp:outMargin left="283" right="283" top="283" bottom="283"/>'
       '<hp:inMargin left="510" right="510" top="141" bottom="141"/><hp:tr>'
       '<hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
       '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" '
       'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" '
       'hasNumRef="0">{속}</hp:subList><hp:cellAddr colAddr="0" rowAddr="0"/>'
       '<hp:cellSpan colSpan="1" rowSpan="1"/><hp:cellSz width="{w}" height="{h}"/>'
       '<hp:cellMargin left="{cm}" right="{cm}" top="226" bottom="{cb}"/></hp:tc></hp:tr></hp:tbl>')
# 글자처럼 붙는 그림(COM 이 `insert_picture(treat_as_char=True)` 로 저장한 XML 그대로).
# orgSz·sz = 보일 크기(HWPUNIT), imgClip·imgDim = 그림 px × 75(한글이 96dpi 로 셈한 원본 크기).
_그림틀 = ('<hp:pic id="{id}" zOrder="{z}" numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" '
         'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" href="" groupLevel="0" instid="{inst}" '
         'reverse="0"><hp:offset x="0" y="0"/><hp:orgSz width="{w}" height="{h}"/>'
         '<hp:curSz width="0" height="0"/><hp:flip horizontal="0" vertical="0"/>'
         '<hp:rotationInfo angle="0"/><hp:renderingInfo>'
         '<hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
         '<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
         '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
         '<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{w}" y="0"/><hc:pt2 x="{w}" y="{h}"/>'
         '<hc:pt3 x="0" y="{h}"/></hp:imgRect><hp:imgClip left="0" right="{dw}" top="0" bottom="{dh}"/>'
         '<hp:inMargin left="0" right="0" top="0" bottom="0"/><hp:imgDim dimwidth="{dw}" dimheight="{dh}"/>'
         '<hc:img binaryItemIDRef="{bin}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
         '<hp:effects/><hp:sz width="{w}" widthRelTo="ABSOLUTE" height="{h}" heightRelTo="ABSOLUTE" '
         'protect="0"/><hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
         'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" '
         'vertOffset="0" horzOffset="0"/><hp:outMargin left="0" right="0" top="0" bottom="0"/>'
         '<hp:shapeComment>{설명}</hp:shapeComment></hp:pic>')
_탭 = '<hp:tab width="2000" leader="0" type="1"/>'
_줄 = "<hp:lineBreak/>"
_상자테 = ('<hh:borderFill id="{id}" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
         '<hh:slash type="NONE" Crooked="0" isCounter="0"/><hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
         '<hh:leftBorder type="SOLID" width="0.12 mm" color="#000000"/>'
         '<hh:rightBorder type="SOLID" width="0.12 mm" color="#000000"/>'
         '<hh:topBorder type="SOLID" width="0.12 mm" color="#000000"/>'
         '<hh:bottomBorder type="SOLID" width="0.12 mm" color="#000000"/>'
         '<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/></hh:borderFill>')
# 한글이 Times New Roman 에 붙이는 글꼴 정보(COM 결과 header.xml 그대로)
_글꼴정보 = {"Times New Roman": '<hh:typeInfo familyType="FCAT_GOTHIC" weight="6" proportion="3" '
                                'contrast="5" strokeVariation="4" armStyle="5" letterform="2" '
                                'midline="3" xHeight="4"/>'}
_언어 = ("HANGUL", "LATIN", "HANJA", "JAPANESE", "OTHER", "SYMBOL", "USER")


# ───────────────────────────────────────────── header.xml 에 모양 더하기
class _머리:
    """header.xml 문자열에 글꼴·글자모양·문단모양·테두리를 더하고 id 를 돌려준다."""

    def __init__(self, hdr: str):
        self.hdr = hdr
        self._글자 = {}
        self._문단 = {}

    def _세기(self, tag, n=1):
        self.hdr = re.sub(r'(<hh:%s\b[^>]*itemCnt=")(\d+)(")' % tag,
                          lambda m: m.group(1) + str(int(m.group(2)) + n) + m.group(3), self.hdr, count=1)

    def 글꼴(self, lang: str, face: str) -> int:
        m = re.search(r'(<hh:fontface lang="%s" fontCnt=")(\d+)(">)(.*?)(</hh:fontface>)' % lang,
                      self.hdr, re.S)
        for f in re.finditer(r'<hh:font id="(\d+)" face="([^"]*)"', m.group(4)):
            if f.group(2) == face:
                return int(f.group(1))
        n = int(m.group(2))
        첫 = re.search(r"<hh:typeInfo\b[^>]*/>", m.group(4))
        정보 = _글꼴정보.get(face) or (첫.group(0) if 첫 else "")
        새 = (f'<hh:font id="{n}" face="{html.escape(face)}" type="TTF" isEmbedded="0">'
             f'{정보}</hh:font>')
        self.hdr = (self.hdr[:m.start()] + m.group(1) + str(n + 1) + m.group(3) + m.group(4) + 새
                    + m.group(5) + self.hdr[m.end():])
        return n

    def 글자(self, 글꼴, pt: float, 굵게: bool) -> int:
        """글꼴 = 이름 하나 또는 (한글, 영문). charPr id."""
        한, 라 = (글꼴 if isinstance(글꼴, (tuple, list)) else (글꼴, 글꼴))
        열쇠 = (한, 라, round(pt * 100), bool(굵게))
        if 열쇠 in self._글자:
            return self._글자[열쇠]
        refs = {lang: self.글꼴(lang, 라 if lang == "LATIN" else 한) for lang in _언어}
        바탕 = re.search(r'<hh:charPr id="0".*?</hh:charPr>', self.hdr, re.S).group(0)
        새id = max(int(v) for v in re.findall(r'<hh:charPr id="(\d+)"', self.hdr)) + 1
        x = 바탕.replace('id="0"', f'id="{새id}"', 1)
        x = re.sub(r'height="\d+"', f'height="{round(pt * 100)}"', x, count=1)
        x = re.sub(r"<hh:fontRef [^>]*/>", "<hh:fontRef " + " ".join(
            f'{lang.lower()}="{refs[lang]}"' for lang in _언어) + "/>", x, count=1)
        x = x.replace("<hh:bold/>", "")
        if 굵게:
            x = x.replace("<hh:underline", "<hh:bold/><hh:underline", 1)
        self.hdr = self.hdr.replace("</hh:charProperties>", x + "</hh:charProperties>", 1)
        self._세기("charProperties")
        self._글자[열쇠] = 새id
        return 새id

    def 문단(self, 내어쓰기: float, 줄간격: int, 정렬: str = "LEFT", 바탕: int | None = None,
           줄간격고침: bool = False) -> int:
        """왼쪽 여백 0 · 내어쓰기(pt) · 줄간격(%). paraPr id.

        한글은 내어쓰기를 두 벌 적는다: HwpUnitChar 갈래에 실제 값, 기본 갈래에 두 배(COM 결과 그대로).
        바탕: 이 문단모양을 본떠 짓는다(등록한 양식의 문항 문단). 그때는 정렬·줄간격·위아래 간격을 양식대로 두고
        왼쪽 여백·내어쓰기·문단 번호만 고친다(탭 격자는 왼쪽 여백 0 에서 센다). 줄간격고침이면 줄간격도 고친다(손보기).
        """
        열쇠 = (round(내어쓰기 * 100), int(줄간격), 정렬, 바탕, 줄간격고침)
        if 열쇠 in self._문단:
            return self._문단[열쇠]
        본 = re.search(r'<hh:paraPr id="%d"[^>]*>.*?</hh:paraPr>' % (바탕 or 0), self.hdr, re.S).group(0)
        새id = max(int(v) for v in re.findall(r'<hh:paraPr id="(\d+)"', self.hdr)) + 1
        x = re.sub(r'id="\d+"', f'id="{새id}"', 본, count=1)
        if 바탕 is None:
            x = re.sub(r'<hh:align horizontal="\w+"', f'<hh:align horizontal="{정렬}"', x, count=1)
        v = -round(내어쓰기 * 100)
        case, _, default = x.partition("<hp:default>")
        case = re.sub(r'<hc:intent value="-?\d+"', f'<hc:intent value="{v}"', case, count=1)
        default = re.sub(r'<hc:intent value="-?\d+"', f'<hc:intent value="{2 * v}"', default, count=1)
        x = case + ("<hp:default>" + default if _ else "")
        x = re.sub(r'<hc:left value="-?\d+"', '<hc:left value="0"', x)
        if 바탕 is None or 줄간격고침:
            x = re.sub(r'<hh:lineSpacing type="\w+" value="\d+"',
                       f'<hh:lineSpacing type="PERCENT" value="{int(줄간격)}"', x)
        x = re.sub(r'<hh:heading type="\w+" idRef="\d+" level="\d+"/>',
                   '<hh:heading type="NONE" idRef="0" level="0"/>', x, count=1)
        self.hdr = self.hdr.replace("</hh:paraProperties>", x + "</hh:paraProperties>", 1)
        self._세기("paraProperties")
        self._문단[열쇠] = 새id
        return 새id

    def 상자테(self) -> int:
        새id = max([int(v) for v in re.findall(r'<hh:borderFill id="(\d+)"', self.hdr)] or [0]) + 1
        self.hdr = self.hdr.replace("</hh:borderFills>", _상자테.format(id=새id) + "</hh:borderFills>", 1)
        self._세기("borderFills")
        return 새id


# ───────────────────────────────────────────── 본문 짓기
class _짓개:
    """문단 XML 을 모은다. 글·수식·줄바꿈·탭을 run 안 조각으로 쌓는다."""

    def __init__(self, g, 머리: _머리, 틀: dict | None = None):
        """틀: 등록한 양식의 분석(`조판.틀`). 주면 그 양식의 글자모양 id 를 그대로 쓰고 문항 문단모양을 본뜬다.

        틀의 `손보기`(사용자가 숫자로 고친 칸)에 본문·번호 글자가 있으면 그 글자모양은 양식 것 대신 지면 값으로 새로
        짓고(본문을 따르던 선지·해설도 새 본문을 따름), 줄간격이 있으면 본뜬 문단모양의 줄간격도 고친다.
        """
        import 수식크기
        import 조판
        from latex2hwp import convert
        self.g = g
        self.머리 = 머리
        self._크기 = 수식크기.크기
        self._tex = convert
        self.id = 1227600000
        self.z = 0
        self.그림앞 = 0                                  # 양식에 이미 있는 그림 수(BinData 이름이 안 겹치게)
        글 = {k: v for k, v in ((틀 or {}).get("글자") or {}).items() if _있나(머리.hdr, "charPr", v)}
        손 = set((틀 or {}).get("손보기") or {})
        if 손 & set(조판.손보기묶음["글자.본문"]):
            옛 = 글.pop("본문", None)
            글 = {k: v for k, v in 글.items() if v != 옛}
        번호고침 = bool(손 & set(조판.손보기묶음["글자.번호"]))
        문 = ((틀 or {}).get("문단") or {}).get("문항")
        문 = 문 if _있나(머리.hdr, "paraPr", 문) else None
        self.본문 = 글.get("본문")
        if self.본문 is None:
            self.본문 = 머리.글자(g.본문글꼴, g.본문pt, False)
        self.번호 = None if 번호고침 else 글.get("번호", self.본문 if 글.get("본문") is not None else None)
        if self.번호 is None:
            self.번호 = 머리.글자(g.번호글꼴, g.번호pt, g.번호굵게)
        self.선지글자 = 글.get("선지") if 글.get("선지") not in (None, self.본문) else None
        self.해설글자 = 글.get("해설", self.본문)
        줄고침 = "줄간격" in 손
        self.문항 = 머리.문단(g.내어쓰기, g.줄간격, 바탕=문, 줄간격고침=줄고침)
        self.맨 = 머리.문단(0, g.줄간격, 바탕=문, 줄간격고침=줄고침)
        self._상자 = None
        self.문단들: list[str] = []
        self.그림파일들: list[tuple[str, str]] = []      # (BinData id, 원본 파일)

    # 조각 ------------------------------------------------------------
    def _새id(self):
        self.id += 1
        self.z += 1
        return self.id, self.z - 1

    def 수식(self, script: str) -> str:
        w, h, bl = self._크기(script)
        i, z = self._새id()
        return _수식틀.format(id=i, z=z, bl=bl, w=w, h=h, s=html.escape(script, quote=False))

    def 글(self, 글: str) -> list:
        """`글 + $수식$` → [('t', 글) | ('x', 수식XML)]. 줄바꿈 글자는 빈칸으로(R9)."""
        from 문항조판 import _토큰
        out, 자리 = [], 0
        for m in _토큰.finditer(글 or ""):
            if m.start() > 자리:
                out.append(("t", re.sub(r"[\r\n]+", " ", 글[자리:m.start()])))
            out.append(("x", self.수식(self._tex(m.group(1) or m.group(2)))))
            자리 = m.end()
        if 자리 < len(글 or ""):
            out.append(("t", re.sub(r"[\r\n]+", " ", 글[자리:])))
        return out

    @staticmethod
    def run(charpr: int, 조각들: list) -> str:
        """조각들 → `<hp:run>`. 이어진 글·줄바꿈·탭은 한 `<hp:t>` 에 담는다(한글이 쓰는 꼴)."""
        if not 조각들:
            return f'<hp:run charPrIDRef="{charpr}"/>'
        속, 글 = [], []
        for 종, v in 조각들:
            if 종 == "x":
                if 글:
                    속.append("<hp:t>" + "".join(글) + "</hp:t>")
                    글 = []
                속.append(v)
            elif 종 == "t":
                글.append(html.escape(v, quote=False))
            else:                                   # 'raw': 줄바꿈·탭 태그
                글.append(v)
        if 글:
            속.append("<hp:t>" + "".join(글) + "</hp:t>")
        return f'<hp:run charPrIDRef="{charpr}">' + "".join(속) + "</hp:run>"

    @staticmethod
    def 문단(parapr: int, runs: str) -> str:
        return (f'<hp:p id="0" paraPrIDRef="{parapr}" styleIDRef="0" pageBreak="0" '
                f'columnBreak="0" merged="0">{runs}</hp:p>')

    def 빈(self, parapr=None):
        self.문단들.append(self.문단(self.문항 if parapr is None else parapr, self.run(self.본문, [])))

    # 〈보기〉 상자 ----------------------------------------------------
    def 상자(self, 항목들: list[str]) -> str:
        """글자처럼 붙는 1×1 표. 항목 하나 = 칸 안 문단 하나(내어쓰기 14pt · 줄간격 140%)."""
        import 문항조판 as Q
        import 폭 as W
        g = self.g
        if self._상자 is None:
            self._상자 = (self.머리.상자테(), self.머리.문단(Q.상자내어쓰기, 140))
        bf, pp = self._상자
        여백 = round(Q.상자칸여백mm * 7200 / 25.4)            # 510
        안쪽 = g.단폭 - g.내어쓰기 - 2 * Q.상자칸여백mm * 72 / 25.4 - Q.상자여유   # pt
        w = round(안쪽 * 100) + 2 * 여백
        속, h = [], 2 * 226
        글높 = round(g.본문pt * 100)
        for k, 항목 in enumerate(항목들):
            조각 = self.글(항목)
            속.append(self.문단(pp, self.run(self.본문, 조각)))
            # 높이 어림: 줄마다 (글자·수식 중 큰 높이) + 줄 사이(글자 크기 × 40%, 마지막 줄 빼고).
            # 한글은 표 높이도 다시 재지 않는다: 적은 값대로 자리를 잡는다.
            폭 = sum(W.글폭(v, g.본문pt) if 종 == "t" else
                    int(re.search(r'width="(\d+)"', v).group(1)) / 100 for 종, v in 조각)
            줄수 = 1 if 폭 <= 안쪽 else 1 + math.ceil((폭 - 안쪽) / max(1.0, 안쪽 - Q.상자내어쓰기))
            키 = max([글높] + [int(re.search(r'height="(\d+)"', v).group(1)) for 종, v in 조각 if 종 == "x"])
            사이 = round(글높 * 0.4)
            h += 키 + 글높 * (줄수 - 1) + 사이 * (줄수 - (1 if k == len(항목들) - 1 else 0))
        # 줄 사이 몫은 줄 위에 붙어 마지막 줄 아래에는 없다. 아래 여백에 그만큼 더해야 위아래가 맞고
        # 마지막 줄이 아래 테두리에 붙지 않는다
        아래 = 226 + round(글높 * 0.4)
        h += 아래 - 226
        i, z = self._새id()
        return _표틀.format(id=i, z=z, bf=bf, w=w, h=h, 속="".join(속), cm=여백, cb=아래)

    # 그림 ------------------------------------------------------------
    def 그림(self, path: str, 폭mm: float, 설명: str | None = None, 들임: float | None = None) -> list:
        """발문 아래 새 줄, 단 가운데에 글자처럼 붙는 그림(`문항조판.그림` 과 같은 자리).
        설명: 개체 설명(`shapeComment`, 없으면 「그림입니다.」). 들임: 문단 왼쪽 들임 pt(없으면 내어쓰기)."""
        from PIL import Image
        if not os.path.isfile(path):
            print("  [주의] 그림 파일 없음:", os.path.basename(path))
            return []
        with Image.open(path) as im:
            px, py = im.size
        g = self.g
        폭pt = 폭mm * 72.0 / 25.4
        w = round(폭pt * 100)
        h = round(w * py / px)
        bin_id = f"image{self.그림앞 + len(self.그림파일들) + 1}"
        self.그림파일들.append((bin_id, path))
        i, z = self._새id()
        pic = _그림틀.format(id=i, z=z, inst=i - 1073741824, w=w, h=h, dw=px * 75, dh=py * 75, bin=bin_id,
                          설명=html.escape(설명 or "그림입니다.", quote=False))
        n = max(0, int(((g.단폭 - 폭pt) / 2 - (g.내어쓰기 if 들임 is None else 들임)) // g.본문pt))
        return [("raw", _줄)] + ([("t", "　" * n)] if n else []) + [("x", pic)]

    # 문항 ------------------------------------------------------------
    def 선지(self, 선지: list[str]) -> list:
        """`문항조판.선지찍기` 와 같은 배치·탭 수로 선지를 늘어놓는다."""
        import 문항조판 as Q
        g = self.g
        폭들 = Q.선지폭들(선지, g)
        배치 = g.첫배치(폭들, "선지")
        열 = g.열목록(배치, len(선지))
        out = [("raw", _줄)]
        x = g.내어쓰기
        for i, c in enumerate(선지):
            if i:
                if 열[i] is None:
                    out.append(("raw", _줄))
                    x = g.내어쓰기
                else:
                    out.append(("raw", _탭 * g.탭수(x, 열[i])))
                    x = 열[i]
            out.append(("t", Q.표지[i] + " "))
            out += self.글(c)
            x += 폭들[i]
        return out

    def 찍기(self, 문항: dict, 해설: dict | None = None) -> None:
        """한 문항 = 한 문단: 번호<탭> 발문 (배점) → 〈보기〉 → 선지. 해설이면 뒤에 정답·풀이 문단."""
        본 = self.글(문항["발문"])
        if 문항.get("배점"):
            본.append(("t", " (%s)" % 문항["배점"]))
        if 문항.get("그림"):
            import 문항조판 as Q
            본 += self.그림(문항["그림"], 문항.get("그림폭") or Q.그림폭mm(문항.get("그림폭pt"), self.g))
        보기 = 문항.get("보기") or []
        if len(보기) >= 2:
            본 += [("raw", _줄), ("x", self.상자(보기))]
        elif 보기:
            본 += [("raw", _줄)] + self.글(보기[0])
        선 = self.선지(문항["선지"]) if 문항.get("선지") else []
        if self.선지글자 is None:
            본, 선 = 본 + 선, []
        번호 = self.run(self.번호, [("t", "%s." % 문항["번호"]), ("raw", _탭)])
        self.문단들.append(self.문단(self.문항, 번호 + self.run(self.본문, 본)
                                     + (self.run(self.선지글자, 선) if 선 else "")))
        if 해설:
            self.해설(해설)

    def 해설(self, p: dict) -> None:
        """정답·풀이는 문항 뒤 제 문단(탭 머리, 줄 나눔으로 이음). 까닭은 `조판._해설찍기`."""
        import 조판
        줄들 = 조판.해설줄들(p)
        if not 줄들:
            return
        본 = [("raw", _탭)]
        for i, 줄 in enumerate(줄들):
            본 += ([("raw", _줄)] if i else []) + self.글(줄)
        self.문단들.append(self.문단(self.문항, self.run(self.해설글자, 본)))

    def 제목(self, 글: str, pt: float) -> None:
        c = self.머리.글자(self.g.번호글꼴, pt, True)
        self.문단들.append(self.문단(self.맨, self.run(c, [("t", 글)])))
        self.빈(self.맨)


# ───────────────────────────────────────────── 한 벌
def _있나(hdr: str, 태그: str, i) -> bool:
    return i is not None and bool(re.search(r'<hh:%s id="%s"[\s>/]' % (태그, i), hdr))


def _캐럿처음(path: str, 그림파일들=()) -> None:
    """settings.xml 의 캐럿 자리를 문서 맨 앞으로(빈 문서의 자리가 남지 않게).

    그림파일들 [(BinData id, 파일)] 은 `BinData/<id>.png` 로 담고 content.hpf 목록에 올린다
    (한글이 저장한 꼴: 그림은 압축 안 함, 목록 항목은 header 다음).
    """
    import zipfile
    with zipfile.ZipFile(path) as z:
        것들 = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    항목 = "".join(f'<opf:item id="{b}" href="BinData/{b}.png" media-type="image/png" isEmbeded="1"/>'
                 for b, _ in 그림파일들)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for 이름, 자료 in 것들:
            if 이름 == "settings.xml":
                자료 = re.sub(rb'paraIDRef="\d+" pos="\d+"', b'paraIDRef="0" pos="0"', 자료)
            elif 이름 == "Contents/content.hpf" and 항목:
                자료 = 자료.decode("utf-8").replace("</opf:manifest>", 항목 + "</opf:manifest>", 1).encode("utf-8")
            z.writestr(이름, 자료,
                       compress_type=zipfile.ZIP_STORED if 이름 == "mimetype" else zipfile.ZIP_DEFLATED)
            if 이름 == "Contents/header.xml":
                for b, 파일 in 그림파일들:
                    z.write(파일, f"BinData/{b}.png", compress_type=zipfile.ZIP_STORED)
    os.replace(tmp, path)
