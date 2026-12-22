# -*- coding: utf-8 -*-
r"""문항을 늘어놓는 **공용 코어**. 양식(판형·머리말·제목표·로고)은 모른다."""
import os
import re
import sys

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)

import 폭 as W  # noqa: E402

표지 = "①②③④⑤⑥⑦⑧⑨⑩"
_토큰 = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)

상자여유 = 12.0         # 〈보기〉 상자 오른쪽 테두리가 단 구분선에 닿지 않게 두는 몫(pt)
상자칸여백mm = 1.8      # 상자 안쪽 좌우 여백(mm)
상자내어쓰기 = 14.0     # "ㄱ. " 폭


# ────────────────────────────────────── 한글에 찍기
def 글자(hwp, 글꼴=None, pt=None, 굵게=None):
    p = hwp.HParameterSet.HCharShape
    hwp.HAction.GetDefault("CharShape", p.HSet)
    if 글꼴:
        한, 라 = (글꼴 if isinstance(글꼴, (tuple, list)) else (글꼴, 글꼴))
        for lang in ("Hangul", "Hanja", "Japanese", "Other", "Symbol", "User"):
            setattr(p, "FaceName" + lang, 한)
            setattr(p, "FontType" + lang, 1)
        p.FaceNameLatin, p.FontTypeLatin = 라, 1
    if pt:
        p.Height = hwp.PointToHwpUnit(pt)
    if 굵게 is not None:
        p.Bold = int(굵게)
    hwp.HAction.Execute("CharShape", p.HSet)


def 본문글자(hwp, g):
    글자(hwp, g.본문글꼴, g.본문pt, False)


def 문단(hwp, g, 내어쓰기=None, 정렬="Left", 줄간격=None):
    """R2·R3 — 문단 왼쪽여백 **0**, 내어쓰기로 본문을 민다.

    왼쪽여백을 0 으로 두어야 탭 격자가 칸 왼쪽에서부터 기본탭 배수로 떨어진다.
    COM 의 Indentation 은 절반만 먹으므로 2배로 넣는다.
    """
    행 = g.내어쓰기 if 내어쓰기 is None else 내어쓰기
    p = hwp.HParameterSet.HParaShape
    hwp.HAction.GetDefault("ParagraphShape", p.HSet)
    p.AlignType = hwp.HAlign(정렬)
    p.LineSpacingType = 0                       # 비율(%) — 고정값 상속 방지
    p.LineSpacing = 줄간격 or g.줄간격
    p.LeftMargin = 0
    p.Indentation = -hwp.PointToHwpUnit(행) * 2
    hwp.HAction.Execute("ParagraphShape", p.HSet)


def 수식(hwp, script):
    from build_hwpx import insert_equation
    insert_equation(hwp, script)


# ────────────────────────────────────── 〈보기〉 네모 상자 (R11)
def 상자(hwp, 항목들, g, 쓰개=None):
    """항목 줄들을 **글자처럼 붙는 1×1 표**에 담고 캐럿을 표 뒤로 돌린다.

    항목 하나 = 한 문단(내어쓰기). 줄 나눔으로 이으면 내어쓰기가 첫 줄에만 걸려
    ㄴ·ㄷ 가 ㄱ 과 다른 자리에서 시작한다. 탭은 쓰지 않는다.

    쓰개(hwp, 항목): 항목 하나를 칸 안에 찍는 함수. 안 주면 `글 + $수식$` 로 본다
    (세미파이널처럼 블록열을 든 엔진은 제 쓰개를 넘긴다 — 칸 안에서 수식 뒤 캐럿이
    표 밖으로 튀는 것은 `칸안_수식` 으로 막는다).
    """
    앞자리 = hwp.get_pos()
    # `ColWidth` 는 **칸 안쪽** 치수라 좌우 칸여백만큼 표가 더 넓어진다. 게다가 상자는
    # 문항 본문 자리(내어쓰기 뒤)에서 시작하므로 그만큼도 빼야 단 구분선에 안 닿는다.
    안쪽 = ((g.단폭 - g.내어쓰기 - 2 * 상자칸여백mm * 72.0 / 25.4 - 상자여유)
           * 25.4 / 72.0)                                  # pt → mm
    p = hwp.HParameterSet.HTableCreation
    hwp.HAction.GetDefault("TableCreate", p.HSet)
    p.Rows, p.Cols = 1, 1
    p.WidthType, p.HeightType = 2, 0                     # 임의 폭 · 자동 높이
    p.WidthValue = hwp.MiliToHwpUnit(안쪽)
    p.CreateItemArray("ColWidth", 1)
    p.ColWidth.SetItem(0, hwp.MiliToHwpUnit(안쪽))
    p.CreateItemArray("RowHeight", 1)
    p.RowHeight.SetItem(0, hwp.MiliToHwpUnit(6.0))
    p.TableProperties.TreatAsChar = 1                    # 글자처럼 붙는 표
    hwp.HAction.Execute("TableCreate", p.HSet)
    # 한컴오피스 NEO(버전 8 아님)는 위 TreatAsChar 를 안 듣는다 — 만든 개체의 속성으로 다시 박는다
    # (pyhwpx.create_table 이 하는 것과 같다). 안 하면 템플릿에서 연 문서에서 treatAsChar="0"
    # 으로 떨어져 상자가 문단에 '얹힌' 개체가 되고 변환기가 문항을 표 문단으로 본다(2026-09-24 복습왕).
    try:
        raw = getattr(hwp, "hwp", hwp)
        ctrl = raw.CurSelectedCtrl or raw.ParentCtrl
        ps = raw.CreateSet("Table")
        ps.SetItem("TreatAsChar", True)
        ctrl.Properties = ps
    except Exception as e:
        print("  [주의] 상자 글자처럼 취급 설정 실패:", e)
    hwp.set_cell_margin(상자칸여백mm, 상자칸여백mm, 0.8, 0.8)

    문단(hwp, g, 내어쓰기=상자내어쓰기, 줄간격=140)
    본문글자(hwp, g)
    for i, 줄 in enumerate(항목들):
        if i:
            hwp.Run("BreakPara")
        (쓰개 or _칸안글쓰기)(hwp, 줄)

    _칸테두리(hwp)
    # 표를 문단 중간에 넣으면 한글이 문단을 쪼개 표를 새 문단 맨 앞에 둔다.
    # 넣기 직전 자리로 돌아가 오른쪽 한 번(표가 든 문단) → 문단 끝(표 뒤).
    hwp.set_pos(*앞자리)
    hwp.Run("MoveRight")
    hwp.Run("MoveParaEnd")
    본문글자(hwp, g)


def 칸안_수식(hwp, script):
    """칸 안에서는 수식 뒤 캐럿이 표 밖으로 튄다(insert_equation 의 MoveRight) — 되돌린다."""
    칸, 문, _ = hwp.get_pos()
    수식(hwp, script)
    if hwp.get_pos()[0] != 칸:
        hwp.set_pos(칸, 문, 0)
        hwp.Run("MoveParaEnd")


def _칸안글쓰기(hwp, 글):
    from latex2hwp import convert as tex
    자리 = 0
    for m in _토큰.finditer(글):
        앞 = 글[자리:m.start()]
        if 앞:
            hwp.insert_text(re.sub(r"[\r\n]+", " ", 앞))
        칸안_수식(hwp, tex(m.group(1) or m.group(2)))
        자리 = m.end()
    남 = 글[자리:]
    if 남:
        hwp.insert_text(re.sub(r"[\r\n]+", " ", 남))


# ────────────────────────────────────── 그림 (발문 아래, 단 가운데)
그림여유 = 6.0          # 그림 오른쪽이 단 구분선에 닿지 않게 두는 몫(pt)


def 그림폭mm(원폭pt, g):
    """원본에서 차지하던 폭(pt) 그대로, 단 폭(내어쓰기 뺀 본문 자리) 안으로 줄인다. 모르면 55mm."""
    자리 = g.단폭 - g.내어쓰기 - 그림여유
    폭 = min(float(원폭pt), 자리) if 원폭pt else min(55.0 * 72.0 / 25.4, 자리)
    return round(폭 * 25.4 / 72.0, 1)


def 그림(hwp, path, g, 폭mm=55.0):
    """발문 아래 새 줄에 그림을 **글자처럼** 넣는다(문단을 쪼개지 않는다 — R1).

    글자처럼 붙는 개체는 문단 정렬을 못 바꾸므로 앞에 전각 빈칸을 넣어 단 가운데에
    근사한다(별행 수식과 같은 방식). 파일이 없으면 알리고 지나간다.
    """
    if not os.path.exists(path):
        print("  [주의] 그림 파일 없음:", os.path.basename(path))
        return False
    from PIL import Image
    w, h = Image.open(path).size
    hwp.Run("BreakLine")
    폭pt = 폭mm * 72.0 / 25.4
    밀기 = (g.단폭 - 폭pt) / 2 - g.내어쓰기
    n = max(0, int(밀기 // g.본문pt))
    if n:
        본문글자(hwp, g)
        hwp.insert_text("　" * n)
    hwp.insert_picture(path, treat_as_char=True, sizeoption=1,
                       width=폭mm, height=round(폭mm * h / w, 1))
    return True


def _칸테두리(hwp, 굵기="0.12mm"):
    """칸 블록을 잡고 사방 테두리를 그린다(세미파이널_양식과 같은 방식)."""
    hwp.Run("TableCellBlock")
    hwp.Run("TableCellBlockExtend")
    hwp.Run("TableCellBlockExtend")
    p = hwp.HParameterSet.HCellBorderFill
    hwp.HAction.GetDefault("CellBorderFill", p.HSet)
    for 쪽 in ("Top", "Bottom", "Left", "Right"):
        setattr(p, "BorderType" + 쪽, hwp.HwpLineType("Solid"))
        setattr(p, "BorderWidth" + 쪽, hwp.HwpLineWidth(굵기))
    hwp.HAction.Execute("CellBorderFill", p.HSet)
    hwp.Run("Cancel")


# ────────────────────────────────────── 선지 (R5~R8)
def 선지폭들(선지, g):
    """표지 포함 선지별 폭 어림(pt)."""
    표지폭 = W.글자폭("①", g.본문pt) + W.글자폭(" ", g.본문pt)
    return [표지폭 + W.거리(c, g.본문pt) for c in 선지]
