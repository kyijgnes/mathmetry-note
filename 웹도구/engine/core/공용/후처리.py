# -*- coding: utf-8 -*-
import os
import re
import shutil
import zipfile


# ────────────────────────────────────── hwpx 읽고 쓰기
def 읽기(path):
    with zipfile.ZipFile(path) as z:
        return (z.read("Contents/section0.xml").decode("utf-8"),
                z.read("Contents/header.xml").decode("utf-8"))


def 쓰기(path, sec=None, hdr=None):
    with zipfile.ZipFile(path) as z:
        것들 = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for 이름, 자료 in 것들:
            if 이름 == "Contents/section0.xml" and sec is not None:
                자료 = sec.encode("utf-8")
            elif 이름 == "Contents/header.xml" and hdr is not None:
                자료 = hdr.encode("utf-8")
            ct = zipfile.ZIP_STORED if 이름 == "mimetype" else zipfile.ZIP_DEFLATED
            z.writestr(이름, 자료, compress_type=ct)
    os.remove(path)
    shutil.move(tmp, path)


def 문단들(sec):
    """최상위 `<hp:p>` 의 (시작, 끝). 표 안 문단은 깊이로 걸러낸다."""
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
            elif 깊이 == 0:
                out.append((m.start(), m.end()))
    return out


def 세기올리기(xml, tag, n=1):
    m = re.search(r'(<hh:%s\b[^>]*itemCnt=")(\d+)(")' % tag, xml)
    if not m:
        return xml
    return xml[:m.start(2)] + str(int(m.group(2)) + n) + xml[m.end(2):]


# ────────────────────────────────────── 쪽 설정 (양식이 시키는 것)
def 기본탭(sec, pt=20.0):
    """구역 기본 탭 = 20pt. 문단마다 탭 목록을 심지 않으려면 이 값이 격자다."""
    if "tabStopVal" in sec:
        sec = re.sub(r'tabStopVal="\d+"', 'tabStopVal="%d"' % round(pt * 100), sec, count=1)
        sec = re.sub(r'tabStop="\d+"', 'tabStop="%d"' % round(pt * 200), sec, count=1)
    else:
        sec = sec.replace("<hp:secPr ",
                          '<hp:secPr tabStop="%d" tabStopVal="%d" tabStopUnit="HWPUNIT" '
                          % (round(pt * 200), round(pt * 100)), 1)
    return sec


def 쪽설정(hwpx_path, g, 용지=None, 여백=None):
    """판형·여백·단 수를 지면에 맞춘다. 구역 기본 탭도 여기서 박는다.

    용지 = (폭pt, 높이pt) · 여백 = dict(left, right, top, bottom, header, footer) pt.
    안 주면 지면이 들고 있는 값을 쓴다.
    """
    sec, hdr = 읽기(hwpx_path)
    용지 = 용지 or g.용지
    if 용지:
        sec = re.sub(r'(<hp:pagePr[^>]*\bwidth=")\d+(")',
                     lambda m: m.group(1) + str(round(용지[0] * 100)) + m.group(2), sec)
        sec = re.sub(r'(<hp:pagePr[^>]*\bheight=")\d+(")',
                     lambda m: m.group(1) + str(round(용지[1] * 100)) + m.group(2), sec)
    if 여백:
        def _고침(m):
            t = m.group(0)
            for 이름, 값 in 여백.items():
                t = re.sub(rf'({이름}=")\d+(")',
                           lambda mm: mm.group(1) + str(round(값 * 100)) + mm.group(2), t)
            return t
        sec = re.sub(r'<hp:margin\b[^>]*/>', _고침, sec, count=1)

    단 = ('<hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="%d" '
          'sameSz="1" sameGap="%d">'
          '<hp:colLine type="SOLID" width="0.12 mm" color="#000000"/>'
          '</hp:colPr>' % (g.단수, round(g.단사이 * 100)))
    if "<hp:colPr" in sec:
        sec = re.sub(r"<hp:colPr\b.*?(?:/>|</hp:colPr>)", 단, sec, count=1, flags=re.S)
    else:
        m = re.search(r"</hp:secPr>", sec)
        sec = sec[:m.end()] + "<hp:ctrl>" + 단 + "</hp:ctrl>" + sec[m.end():]
    sec = 기본탭(sec, g.기본탭)
    쓰기(hwpx_path, sec, _어절줄나눔(hdr))


def _어절줄나눔(hdr):
    # 한글은 **어절 단위**로 줄을 나눈다. hwpx 값 이름이 뒤집혀 있다 — `BREAK_WORD` 가
    # 어절, `KEEP_WORD` 가 글자 단위. 새 빈 문서 기본값은 KEEP_WORD.
    return hdr.replace('breakNonLatinWord="KEEP_WORD"',
                       'breakNonLatinWord="BREAK_WORD"')
