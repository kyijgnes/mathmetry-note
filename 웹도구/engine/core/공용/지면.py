# -*- coding: utf-8 -*-
r"""지면 값 **한 벌** — 단 폭 · 본문 경계 · 내어쓰기 · 선지 열 격자."""
import re
import zipfile

기본탭 = 20.0          # 구역 기본 탭 간격(pt) — 한글 기본값
번호틈 = 3.0           # 번호와 본문 사이 최소 틈(pt)


# ────────────────────────────────────── 번호 폭
def 번호폭(pt=12.0, 자릿수=2):
    """`88.` 처럼 찍히는 문항 번호의 폭(pt) 어림.


    숫자 0.6125em · 마침표 0.3em 으로 보면 거의 맞는다. 정확한 값이 필요하면
    `번호폭_재기()` 로 PDF 에서 잰다.
    """
    return pt * (0.6125 * 자릿수 + 0.3)


# ────────────────────────────────────── 지면
class 지면:
    """한 양식의 지면 값. 문서에서 재거나(`재기`) 손으로 준다."""

    def __init__(self, 단폭, 단수=2, 단사이=22.68, 본문pt=10.5, 줄간격=160,
                 번호pt=12.0, 번호글꼴="나눔고딕", 번호굵게=True,
                 본문글꼴=("나눔명조", "Times New Roman"),
                 본문위=None, 본문아래=None, 용지=None, 왼여백=None,
                 내어쓰기=None, 고정열=None, 쪽당문항=5, 왼단문항=None,
                 최소여백=5, 기본탭=기본탭, 이름=""):
        self.이름 = 이름
        self.단폭 = float(단폭)
        self.단수 = int(단수)
        self.단사이 = float(단사이)
        self.본문pt = float(본문pt)
        self.줄간격 = int(줄간격)
        self.번호pt = float(번호pt)
        self.번호글꼴 = 번호글꼴
        self.번호굵게 = 번호굵게
        self.본문글꼴 = 본문글꼴
        self.본문위 = 본문위
        self.본문아래 = 본문아래
        self.용지 = 용지
        self.왼여백 = 왼여백
        self.기본탭 = float(기본탭)
        self.쪽당문항 = 쪽당문항
        self.왼단문항 = 왼단문항 if 왼단문항 is not None else (쪽당문항 + 1) // 2
        self.최소여백 = 최소여백
        self.고정열 = dict(고정열 or {})
        self._내어쓰기 = 내어쓰기

    # 파생값 ---------------------------------------------------------
    def 사본(self, **바꿈):
        """값 몇 개만 바꾼 사본 — 워크북 `문N)` 처럼 내어쓰기가 다른 문단에 쓴다."""
        import copy
        g = copy.copy(self)
        g.고정열 = dict(self.고정열)
        for k, v in 바꿈.items():
            setattr(g, k, v)
        return g

    @property
    def 줄높이(self):
        """빈 줄 한 줄 높이(pt) = 본문 크기 × 줄간격."""
        return self.본문pt * self.줄간격 / 100.0

    @property
    def 내어쓰기(self):
        """본문이 서는 자리(pt). 문단 왼쪽여백은 0, 이 값은 내어쓰기로 준다."""
        if self._내어쓰기 is not None:
            return self._내어쓰기
        return round(번호폭(self.번호pt, 2) + 번호틈, 1)

    @내어쓰기.setter
    def 내어쓰기(self, v):
        self._내어쓰기 = v

    @property
    def 칸줄수(self):
        """한 칸(단 하나)에 들어가는 줄 수. 본문 경계를 모르면 None."""
        if self.본문위 is None or self.본문아래 is None:
            return None
        return int((self.본문아래 - self.본문위) / self.줄높이)

    # 선지 열 --------------------------------------------------------
    def 칸왼쪽(self, 단=0):
        """그 단의 왼쪽 끝(쪽 왼쪽에서 pt)."""
        왼 = 0.0 if self.왼여백 is None else self.왼여백
        return 왼 + 단 * (self.단폭 + self.단사이)

    def 탭자리(self, k):
        """탭 k 칸째가 떨어지는 자리(칸 왼쪽 기준 pt).

        **탭 원점은 문단 왼쪽이 아니라 내어쓰기 자리다**.
        그래서 탭은 `내어쓰기 + k×기본탭` 에만 설 수 있다.

 내어쓰기 19.8 에서는 0.2pt 차이라 둘이 구별되지 않는다.
        """
        return self.내어쓰기 + k * self.기본탭

    def 열(self, 열수):
        """선지 `열수` 개를 한 줄에 놓을 때의 열 자리 [C1, C2, …] (칸 왼쪽 기준 pt).

        C1 은 내어쓰기(본문 자리)다. C2 부터는 단을 등분한 자리에서 가장 가까운
        **탭 자리**로 맞춘다. 탭을 찍어 세우므로 격자 밖에는 못 선다.
        """
        if 열수 in self.고정열:
            return [self.내어쓰기] + list(self.고정열[열수])
        if 열수 <= 1:
            return [self.내어쓰기]
        폭 = (self.단폭 - self.내어쓰기) / 열수
        칸 = [self.내어쓰기]
        for k in range(1, 열수):
            칸.append(self.탭자리(max(1, round(k * 폭 / self.기본탭))))
        return 칸

    @property
    def 가운데(self):
        """두 열짜리 배치(2+2)의 둘째 열 = 단을 4등분한 **셋째 자리**(①③ 은 첫머리, ②④ 는 한가운데).
        `열(4)` 은 [내어쓰기, C2, C3, C4] 이므로 색인 2. (2026-09-24 색인 1 로 잘못 잡혀 2+2 의
        ②④ 가 단 1/4 자리에 서고, 들어갈 문항이 '한 줄에 하나' 로 떨어지던 것을 고침.)"""
        return self.열(4)[2]

    # 배치 -----------------------------------------------------------
    def 열목록(self, 배치, 개수):
        """[열 자리 또는 None] — None 은 '줄 첫머리에서 시작'."""
        c4 = self.열(4)
        c3 = self.열(3)
        가 = self.가운데
        if 배치 == "1row":
            return ([None] + c4[1:])[:개수]
        if 배치 == "32":
            return ([None, c3[1], c3[2], None, c3[1]])[:개수]
        if 배치 in ("22", "221"):
            return ([None, 가, None, 가, None])[:개수]
        return [None] * 개수                      # oneper

    def 사다리(self, 개수, 종류="선지"):
        if 종류 == "보기":
            return ["2열", "oneper"]
        if 개수 >= 5:
            return ["32", "221", "oneper"]
        if 개수 == 4:
            return ["1row", "22", "oneper"]
        return ["1row", "oneper"]

    def 들어가나(self, 배치, 폭들):
        """그 배치로 놓았을 때 어느 열도 겹치지 않고 칸 안에 들어가는가."""
        열 = ([None if i % 2 == 0 else self.가운데 for i in range(len(폭들))]
              if 배치 == "2열" else self.열목록(배치, len(폭들)))
        x = self.내어쓰기
        for i, 목표 in enumerate(열):
            if 목표 is None:
                x = self.내어쓰기
            else:
                if x > 목표 - 6:                 # 앞 항목이 그 열을 이미 먹었다
                    return False
                x = 목표
            x += 폭들[i]
            if x > self.단폭 - 4:
                return False
        return True

    def 첫배치(self, 폭들, 종류="선지"):
        """폭 어림으로 첫 배치를 고른다."""
        사다리 = self.사다리(len(폭들), 종류)
        for 배치 in 사다리:
            if self.들어가나(배치, 폭들):
                return 배치
        return 사다리[-1]

    def 탭수(self, 지금x, 목표열, 여유=None):
        """지금 자리에서 목표 열까지 찍을 탭 개수(최소 1).

        탭은 `내어쓰기 + k×기본탭` 에만 선다. 지금 자리 다음 탭이 몇 번째인지 세고,
        목표가 몇 번째인지 세서 그 차이를 찍는다.

        `여유` 는 지금 자리를 **넉넉히 잡는** 몫이다. 폭 어림이 조금만 모자라도
        지금 자리가 탭 자리를 이미 지났는지 아닌지가 뒤집혀 한 칸을 더 가고,
        그러면 마지막 선지가 칸 밖으로 밀려 줄이 접힌다.
        """
        import math
        여유 = self.기본탭 * 0.3 if 여유 is None else 여유
        목표k = round((목표열 - self.내어쓰기) / self.기본탭)
        다음k = math.floor((지금x + 여유 - self.내어쓰기) / self.기본탭 + 1e-6) + 1
        return max(1, 목표k - 다음k + 1)

    def __repr__(self):
        return (f"<지면 {self.이름} 단폭 {self.단폭:.1f} × {self.단수}단 · "
                f"본문 {self.본문pt}pt/{self.줄간격}% (줄 {self.줄높이:.1f}) · "
                f"내어쓰기 {self.내어쓰기} · 열4 "
                + "·".join(f"{x:.0f}" for x in self.열(4)) + ">")


# ────────────────────────────────────── 문서에서 재기
def _sec(hwpx_path, 이름="Contents/section0.xml"):
    with zipfile.ZipFile(hwpx_path) as z:
        return z.read(이름).decode("utf-8")


def 재기(hwpx_path, **덮어쓰기):
    """조판된 .hwpx 에서 지면 값을 읽어 `지면` 을 만든다.

    단 폭·용지·본문 경계는 문서가 답을 들고 있다. 상수로 적지 않는다.
    번호·본문 글자 크기는 안 읽는다(문서마다 run 이 섞여 있어 못 믿는다) —
    `덮어쓰기` 로 준다.
    """
    덮어쓰기.setdefault("이름", hwpx_path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1])
    return 재기_xml(_sec(hwpx_path), **덮어쓰기)


def 재기_xml(sec, **덮어쓰기):
    """section0.xml 문자열에서 지면 값을 읽는다(파일로 저장하기 전에 재는 변환기용)."""
    pw = int(re.search(r'<hp:pagePr[^>]*width="(\d+)"', sec).group(1)) / 100.0
    ph = int(re.search(r'<hp:pagePr[^>]*height="(\d+)"', sec).group(1)) / 100.0
    m = re.search(r'<hp:margin\b[^>]*/>', sec).group(0)

    def _여(이름):
        g = re.search(rf'{이름}="(\d+)"', m)
        return int(g.group(1)) / 100.0 if g else 0.0

    좌, 우 = _여("left"), _여("right")
    위, 아래 = _여("top"), _여("bottom")
    머리, 꼬리 = _여("header"), _여("footer")

    # 한 문서에 단 설정이 여럿 있다(제목 블록은 1단, 본문은 2단, 부품칸은 1단…).
    # **가장 많이 가른 것**이 본문 단이다. 첫 번째를 집으면 세미파이널이 1단으로 읽힌다.
    단수, 사이 = 1, 0.0
    for m in re.finditer(r'<hp:colPr[^>]*colCount="(\d+)"[^>]*sameGap="(\d+)"', sec):
        n = int(m.group(1))
        if n > 단수:
            단수, 사이 = n, int(m.group(2)) / 100.0
    단폭 = (pw - 좌 - 우 - 사이 * (단수 - 1)) / 단수

    값 = dict(단폭=단폭, 단수=단수, 단사이=사이, 용지=(pw, ph), 왼여백=좌,
              본문위=위 + 머리, 본문아래=ph - 아래 - 꼬리, 이름="")
    값.update(덮어쓰기)
    return 지면(**값)
