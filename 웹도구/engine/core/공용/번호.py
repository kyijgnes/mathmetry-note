# -*- coding: utf-8 -*-
r"""조판이 끝난 .hwpx 의 문항 번호를 **글자("7." · "문37)") → 문단 번호(자동 번호)** 로 바꾼다."""
import os
import re
import shutil
import sys
import zipfile

_d = os.path.dirname(os.path.abspath(__file__))
while _d != os.path.dirname(_d) and not os.path.isfile(os.path.join(_d, "경로.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, _d)

자국 = "<!--__문단번호__-->"

_아래수준 = ('<hh:paraHead start="1" level="%d" align="LEFT" useInstWidth="1" '
           'autoIndent="0" widthAdjust="0" textOffsetType="PERCENT" '
           'textOffset="50" numFormat="DIGIT" charPrIDRef="4294967295" '
           'checkable="0">^%d. </hh:paraHead>')

# 문단 맨 앞 = <hp:p …><hp:run charPrIDRef="…"><hp:t>7.  또는  문37)
# 첫 문단이면 run 안에 구역 설정(secPr)·단 나눔(ctrl)이 번호 앞에 끼어 있다 — 건너뛰되 남긴다.
# 끼어 있는 개체는 `(?:(?!닫는태그).)*` 로 하나씩만 먹는다 — `.*?` 를 반복 묶음에 두면 개체가 많은
# 문단(영어 원본 첫 문단 등)에서 되돌이가 폭발해 멈춘다.
_머리 = re.compile(r'\A(<hp:p\b[^>]*>)\s*(<hp:run\b[^>]*charPrIDRef="(\d+)"[^>]*>)'
                  r"((?:\s*<hp:secPr\b(?:(?!</hp:secPr>).)*</hp:secPr>"
                  r"|\s*<hp:ctrl>(?:(?!</hp:ctrl>).)*</hp:ctrl>)*)"
                  r"\s*<hp:t>\s*(문(\d+)\)|(\d{1,3})\s*[.．])", re.S)


def 번호정의(num_id, char_pr, 시작, 꼴):
    """수준1이 `꼴`(예 `^1. `·`문^1) `)인 문단 번호 정의 XML."""
    lv1 = ('<hh:paraHead start="%d" level="1" align="LEFT" useInstWidth="1" '
           'autoIndent="0" widthAdjust="0" textOffsetType="HWPUNIT" '
           'textOffset="0" numFormat="DIGIT" charPrIDRef="%s" '
           'checkable="0">%s</hh:paraHead>' % (시작, char_pr, 꼴))
    rest = "".join(_아래수준 % (lv, lv) for lv in range(2, 8))
    return '<hh:numbering id="%d" start="%d">%s%s</hh:numbering>' % (
        num_id, 시작, lv1, rest)


def 세기올리기(xml, tag, n=1):
    m = re.search(r'(<hh:%s\b[^>]*itemCnt=")(\d+)(")' % tag, xml)
    if not m:
        return xml
    return xml[:m.start(2)] + str(int(m.group(2)) + n) + xml[m.end(2):]


def 바깥문단(sec):
    out, 깊이, 시작 = [], 0, None
    for m in re.finditer(r"<hp:p(?=[ />])[^>]*>|</hp:p>", sec):
        if m.group(0).startswith("</"):
            깊이 -= 1
            if 깊이 == 0:
                out.append((시작, m.end()))
        else:
            if 깊이 == 0:
                시작 = m.start()
            if not m.group(0).endswith("/>"):
                깊이 += 1
    return out


def 찾기(sec):
    """[(시작, 끝, 종류, 번호, paraPr, charPr), …] — 번호로 시작하는 최상위 문단."""
    out = []
    for a, b in 바깥문단(sec):
        m = _머리.match(sec[a:b])
        if not m:
            continue
        종류 = "원" if m.group(6) else "유사"
        번호 = int(m.group(6) or m.group(7))
        pr = re.match(r'<hp:p\b[^>]*paraPrIDRef="(\d+)"', sec[a:b])
        out.append((a, b, 종류, 번호, pr.group(1) if pr else "0", m.group(3)))
    return out


def 번호떼기(frag):
    """앞머리의 번호 글자와 **뒤따르는 탭·빈칸**을 지운다. 빈 run 은 통째로 없앤다."""
    m = _머리.match(frag)
    if not m:
        return frag, False
    뒤 = frag[m.end():]
    뒤 = re.sub(r"\A\s*<hp:tab\b[^>]*/>", "", 뒤, count=1)
    뒤 = re.sub(r"\A[ 　]+", "", 뒤)
    if re.match(r"\A</hp:t></hp:run>", 뒤):
        나머지 = 뒤[len("</hp:t></hp:run>"):]
        # 번호가 제 run 이면 간격은 다음 run 머리에 있다 — 거기서도 뗀다
        나머지 = re.sub(r"\A(\s*<hp:run\b[^>]*>\s*<hp:t>)(?:\s*<hp:tab\b[^>]*/>|[ 　]+)", r"\1",
                      나머지, count=1)
        if not m.group(4).strip():
            return m.group(1) + 나머지, True
        return m.group(1) + m.group(2) + m.group(4) + "</hp:run>" + 나머지, True
    return m.group(1) + m.group(2) + m.group(4) + "<hp:t>" + 뒤, True


def _번호표_준비(hdr):
    """번호 정의 표(`<hh:numberings>`)가 없거나 비어 닫힌 문서(새 빈 문서)에 빈 표를 둔다."""
    if re.search(r"<hh:numberings\b[^>]*/>", hdr):
        return re.sub(r"<hh:numberings\b([^>]*)/>", r"<hh:numberings\1></hh:numberings>", hdr, count=1)
    if "<hh:numberings" not in hdr:
        표 = '<hh:numberings itemCnt="0"></hh:numberings>'
        if "<hh:paraProperties" in hdr:
            return hdr.replace("<hh:paraProperties", 표 + "<hh:paraProperties", 1)
        return hdr.replace("</hh:refList>", 표 + "</hh:refList>", 1)
    return hdr


def 문항번호로(path, 시작=None, 문항수=None):
    """글자 번호 → 문단 번호. 바꾼 문단 수를 돌려준다(0 이면 안 바꿈).

    시작: 첫 `N.` 계열의 시작 번호를 못 박는다(없으면 글자 번호 그대로).
    문항수: 주면 첫 계열이 그 수와 다를 때 실패로 본다.
    """
    with zipfile.ZipFile(path) as z:
        hdr = z.read("Contents/header.xml").decode("utf-8")
        sec = z.read("Contents/section0.xml").decode("utf-8")
    if 자국 in hdr:
        print("  이미 문단 번호로 바뀐 문서 — 건너뜀")
        return 0

    대상 = 찾기(sec)
    if not 대상:
        print("  [실패] 번호 문단을 못 찾음")
        return 0
    if 문항수:
        첫계열 = 0
        for _a, _b, 종류, 번호, _p, _c in 대상:
            if 종류 == "유사" and 번호 == 첫계열 + 1:
                첫계열 += 1
            elif 종류 == "유사":
                break
        if 첫계열 != 문항수:
            print("  [실패] 문항 %d개 예상, %d개 인식" % (문항수, 첫계열))
            return 0

    # ── 어느 문단이 어느 번호 정의를 쓸지
    #    `N.` 은 앞 번호 + 1 이 아닐 때마다 정의를 새로 만든다(자동 번호는 하나씩만 센다).
    hdr = _번호표_준비(hdr)
    다음번호id = max([int(x) for x in re.findall(r'<hh:numbering id="(\d+)"', hdr)] or [0]) + 1
    다음파라id = max(int(x) for x in re.findall(r'<hh:paraPr id="(\d+)"', hdr)) + 1
    쓰는정의, 새파라 = [], {}
    유사정의, 앞유사, 계열수 = None, None, 0
    for a, b, 종류, 번호, paraPr, charPr in 대상:
        if 종류 == "원":
            hdr = hdr.replace("</hh:numberings>",
                              번호정의(다음번호id, charPr, 번호, "문^1) ") + "</hh:numberings>")
            hdr = 세기올리기(hdr, "numberings", 1)
            정의 = 다음번호id
            다음번호id += 1
        else:
            if 앞유사 is None or 번호 != 앞유사 + 1:
                계열수 += 1
                첫 = 시작 if (계열수 == 1 and 시작) else 번호
                hdr = hdr.replace("</hh:numberings>",
                                  번호정의(다음번호id, charPr, 첫, "^1. ") + "</hh:numberings>")
                hdr = 세기올리기(hdr, "numberings", 1)
                유사정의 = 다음번호id
                다음번호id += 1
            앞유사 = 번호
            정의 = 유사정의
        쓰는정의.append(정의)
        열쇠 = (paraPr, 정의)
        if 열쇠 not in 새파라:
            m = re.search(r'<hh:paraPr id="%s"[^>]*>.*?</hh:paraPr>' % paraPr, hdr, re.S)
            base = m.group(0)
            clone = base.replace('id="%s"' % paraPr, 'id="%d"' % 다음파라id, 1)
            clone = re.sub(r"<hh:heading[^>]*/>",
                           '<hh:heading type="NUMBER" idRef="%d" level="0"/>' % 정의,
                           clone, count=1)
            hdr = hdr.replace("</hh:paraProperties>", clone + "</hh:paraProperties>")
            hdr = 세기올리기(hdr, "paraProperties", 1)
            새파라[열쇠] = str(다음파라id)
            다음파라id += 1
    hdr = hdr.replace("</hh:paraProperties>", 자국 + "</hh:paraProperties>")
    # 빈 줄(문단모양 0)에 개요 번호가 붙어 나오지 않게 — 후처리.개요번호끄기와 같은 일
    hdr = re.sub(r'(<hh:paraPr id="0"[^>]*>.*?)<hh:heading type="OUTLINE"[^>]*/>',
                 r'\1<hh:heading type="NONE" idRef="0" level="0"/>', hdr, count=1, flags=re.S)

    # ── 뒤에서부터 고친다(앞 문단의 자리가 안 밀리게)
    못한것 = []
    for i in range(len(대상) - 1, -1, -1):
        a, b, 종류, 번호, paraPr, _c = 대상[i]
        frag, ok = 번호떼기(sec[a:b])
        if not ok:
            못한것.append(번호)
            continue
        frag = frag.replace('paraPrIDRef="%s"' % paraPr,
                            'paraPrIDRef="%s"' % 새파라[(paraPr, 쓰는정의[i])], 1)
        frag = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", frag, flags=re.S)
        sec = sec[:a] + frag + sec[b:]

    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as z:
        items = [(it, z.read(it.filename)) for it in z.infolist()]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for it, data in items:
            if it.filename == "Contents/header.xml":
                data = hdr.encode("utf-8")
            elif it.filename == "Contents/section0.xml":
                data = sec.encode("utf-8")
            ct = zipfile.ZIP_STORED if it.filename == "mimetype" else zipfile.ZIP_DEFLATED
            z.writestr(it.filename, data, compress_type=ct)
    os.remove(path)
    shutil.move(tmp, path)
    원 = sum(1 for d in 대상 if d[2] == "원")
    print(f"  문단 번호로 바꿈: {len(대상) - 원}개"
          + (f" · 워크북 {원}개" if 원 else "")
          + (f" · 시작 {시작}" if 시작 else "")
          + (f" · [주의] 못 바꾼 것 {못한것}" if 못한것 else ""))
    return len(대상) - len(못한것)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("hwpx")
    ap.add_argument("--시작", type=int, default=None)
    a = ap.parse_args()
    문항번호로(a.hwpx, 시작=a.시작)
