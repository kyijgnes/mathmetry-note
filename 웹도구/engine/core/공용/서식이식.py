# -*- coding: utf-8 -*-
"""다른 한글 문서에서 떼어 온 XML 조각(표·문단)을 이 문서로 옮겨 붙인다."""
import re
LANG_ATTR = {"HANGUL": "hangul", "LATIN": "latin", "HANJA": "hanja",
             "JAPANESE": "japanese", "OTHER": "other", "SYMBOL": "symbol",
             "USER": "user"}


def _next_id(header, tag):
    ids = [int(x) for x in re.findall(rf'<hh:{tag} id="(\d+)"', header)]
    return max(ids) + 1 if ids else 0


def _bump(header, container, added):
    m = re.search(rf'<hh:{container} itemCnt="(\d+)"', header)
    if not m:
        return header
    return header.replace(m.group(0),
                          f'<hh:{container} itemCnt="{int(m.group(1)) + added}"', 1)


def _one(header, tag, id_):
    """정의 하나만 떼어 온다. 빈 태그(<hh:tabPr id="1" .../>)를 먼저 보는 게 중요하다 —
    여는 태그로 먼저 맞춰 버리면 `.*?</hh:tabPr>` 가 **뒤따르는 정의들까지 통째로**
    삼켜서, 붙여 넣을 때 번호가 겹치고 itemCnt 가 어긋난다. 그러면 한글은 표를
    순서대로 읽다가 어긋난 자리의 서식을 갖다 쓴다(파일은 멀쩡히 열려서 더 헷갈림)."""
    m = re.search(rf'<hh:{tag} id="{id_}"[^>]*/>', header)
    if m:
        return m.group(0)
    m = re.search(rf'<hh:{tag} id="{id_}"[^>]*?(?<!/)>.*?</hh:{tag}>', header, re.S)
    return m.group(0) if m else None


def _add(header, container, tag, frag):
    new_id = _next_id(header, tag)
    frag = re.sub(r'id="\d+"', f'id="{new_id}"', frag, count=1)
    header = header.replace(f"</hh:{container}>", frag + f"</hh:{container}>", 1)
    header = _bump(header, container, 1)
    have = len(re.findall(rf'<hh:{tag} id="\d+"', header))
    want = re.search(rf'<hh:{container} itemCnt="(\d+)"', header)
    if want and int(want.group(1)) != have:
        raise RuntimeError(f"{container} 개수가 안 맞음: itemCnt={want.group(1)} 실제={have}")
    return header, str(new_id)


# ------------------------------------------------------------------ 글꼴
def font_face(src_hdr, lang, fid):
    m = re.search(rf'<hh:fontface lang="{lang}"[^>]*>.*?</hh:fontface>', src_hdr, re.S)
    if not m:
        return None
    f = re.search(rf'<hh:font id="{fid}"[^>]*face="([^"]*)"', m.group(0))
    return f.group(1) if f else None


def font_id(dst_hdr, src_hdr, lang, face):
    """대상 문서에서 그 이름의 글꼴 번호를 찾고, 없으면 목록에 넣고 새 번호를 준다."""
    m = re.search(rf'<hh:fontface lang="{lang}" fontCnt="(\d+)"[^>]*>.*?</hh:fontface>',
                  dst_hdr, re.S)
    if not m:
        return dst_hdr, "0"
    have = re.search(rf'<hh:font id="(\d+)"[^>]*face="{re.escape(face)}"', m.group(0))
    if have:
        return dst_hdr, have.group(1)
    src = re.search(rf'<hh:fontface lang="{lang}"[^>]*>.*?</hh:fontface>', src_hdr, re.S)
    fdef = re.search(rf'<hh:font id="\d+"[^>]*face="{re.escape(face)}"'
                     r'[^>]*(?:/>|>.*?</hh:font>)', src.group(0), re.S) if src else None
    cnt = int(m.group(1))
    new = (re.sub(r'id="\d+"', f'id="{cnt}"', fdef.group(0), count=1) if fdef
           else f'<hh:font id="{cnt}" face="{face}" type="TTF" isEmbedded="0"/>')
    seg = m.group(0).replace("</hh:fontface>", new + "</hh:fontface>", 1)
    seg = seg.replace(f'fontCnt="{cnt}"', f'fontCnt="{cnt + 1}"', 1)
    return dst_hdr.replace(m.group(0), seg, 1), str(cnt)


# ------------------------------------------------------------------ 서식 이식
def import_formats(frag, src_hdr, dst_hdr):
    """frag 가 쓰는 테두리·글자모양·문단모양을 dst_hdr 로 옮기고 참조를 바꾼다.
    (새 frag, 새 dst_hdr) 반환."""
    maps = {"borderFill": {}, "charPr": {}, "paraPr": {}, "tabPr": {}}

    def need(kind, container, id_, fix=None):
        if id_ in maps[kind]:
            return maps[kind][id_]
        body = _one(src_hdr, kind, id_)
        if body is None:                      # 원본에 없으면 그대로 둔다
            maps[kind][id_] = id_
            return id_
        if fix:
            body = fix(body)
        nonlocal dst_hdr
        dst_hdr, new = _add(dst_hdr, container, kind, body)
        maps[kind][id_] = new
        return new

    def fix_charpr(body):
        fr = re.search(r"<hh:fontRef[^>]*/>", body)
        if fr:
            nonlocal dst_hdr
            new_fr = fr.group(0)
            for lang, attr in LANG_ATTR.items():
                m = re.search(rf'{attr}="(\d+)"', new_fr)
                if not m:
                    continue
                face = font_face(src_hdr, lang, m.group(1))
                if not face:
                    continue
                dst_hdr, fid = font_id(dst_hdr, src_hdr, lang, face)
                new_fr = re.sub(rf'{attr}="\d+"', f'{attr}="{fid}"', new_fr, count=1)
            body = body.replace(fr.group(0), new_fr, 1)
        bf = re.search(r'borderFillIDRef="(\d+)"', body)
        if bf:
            body = body.replace(bf.group(0),
                                f'borderFillIDRef="{need("borderFill", "borderFills", bf.group(1))}"', 1)
        return body

    def fix_parapr(body):
        tp = re.search(r'tabPrIDRef="(\d+)"', body)
        if tp:
            body = body.replace(tp.group(0),
                                f'tabPrIDRef="{need("tabPr", "tabProperties", tp.group(1))}"', 1)
        bf = re.search(r'<hh:border borderFillIDRef="(\d+)"', body)
        if bf:
            body = body.replace(bf.group(0),
                                f'<hh:border borderFillIDRef="'
                                f'{need("borderFill", "borderFills", bf.group(1))}"', 1)
        # 문단 번호(heading)는 이식 대상이 아니다 — 표 제목엔 쓰지 않는다
        return re.sub(r"<hh:heading[^>]*/>",
                      '<hh:heading type="NONE" idRef="0" level="0"/>', body, count=1)

    for id_ in sorted(set(re.findall(r'borderFillIDRef="(\d+)"', frag))):
        need("borderFill", "borderFills", id_)
    for id_ in sorted(set(re.findall(r'charPrIDRef="(\d+)"', frag))):
        need("charPr", "charProperties", id_, fix_charpr)
    for id_ in sorted(set(re.findall(r'paraPrIDRef="(\d+)"', frag))):
        need("paraPr", "paraProperties", id_, fix_parapr)

    # 번호 바꾸기는 두 단계로 — 순차 치환하면 새 번호가 다음 치환에 또 걸린다
    for attr, kind in (("borderFillIDRef", "borderFill"),
                       ("charPrIDRef", "charPr"), ("paraPrIDRef", "paraPr")):
        for old in maps[kind]:
            frag = frag.replace(f'{attr}="{old}"', f'{attr}="#{kind}{old}#"')
        for old, new in maps[kind].items():
            frag = frag.replace(f'{attr}="#{kind}{old}#"', f'{attr}="{new}"')
    return frag, dst_hdr
