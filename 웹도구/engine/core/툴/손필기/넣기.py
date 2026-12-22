# -*- coding: utf-8 -*-
r"""손필기 변환기 「넣기」: 손풀이 노트를 쪽 그림 조각으로 바꿔 판독 단계에 넘긴다."""
import os

from PIL import Image, ImageOps

배율 = 2.0
최대폭 = 1400
조각_화소 = 1_100_000
겹침 = 40
사진_긴변 = 6000          # 사진이 이보다 크면 줄여서 쓴다

글자층_최소글자 = 30      # 쪽 평균 글자(공백 뺀) 가 이 이상이면 타자 PDF
글자층_살필쪽 = 5         # 앞에서 이만큼만 본다

그림확장자 = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")


def 조각내기(im, 폴더, 머리, 맵=None):
    """여백 걷고 폭 1400 이하로 줄여 세로로 자름. 돌려줌: 저장한 png 전체 경로 목록.
    맵(dict)을 주면 자르기 직전 그림을 `<머리>_전체.png` 로 두고 맵 칸을 채운다."""
    im = im.convert("RGB")
    밝기 = ImageOps.invert(ImageOps.grayscale(im)).point(lambda v: 255 if v > 40 else 0)
    x0, y0, x1, y1 = 밝기.getbbox() or (0, 0, *im.size)
    원폭 = im.size[0]
    잘라냄 = (max(0, x0 - 20), max(0, y0 - 20))
    im = im.crop((*잘라냄, min(im.size[0], x1 + 20), min(im.size[1], y1 + 20)))
    s = 1.0
    if im.size[0] > 최대폭:
        s = 최대폭 / im.size[0]
        im = im.resize((최대폭, max(1, int(im.size[1] * s))), Image.LANCZOS)
    w, h = im.size
    높이 = int(조각_화소 / w)
    n = max(1, -(-(h - 겹침) // (높이 - 겹침)))
    한칸 = -(-(h + 겹침 * (n - 1)) // n)
    os.makedirs(폴더, exist_ok=True)
    out, 위 = [], []
    for i in range(n):
        top = i * (한칸 - 겹침)
        p = os.path.abspath(os.path.join(폴더, f"{머리}_{i + 1}.png"))
        im.crop((0, top, w, min(h, top + 한칸))).save(p)
        out.append(p)
        위.append(top)
    if 맵 is not None:
        전체 = f"{머리}_전체.png"
        im.save(os.path.join(폴더, 전체))
        맵.update({"잘라냄": list(잘라냄), "배율": s, "조각위": 위, "전체": 전체, "쪽폭": round(원폭 * s)})
    return out


def _사진_열기(경로):
    im = Image.open(경로)
    im = ImageOps.exif_transpose(im)           # 폰 사진 회전 바로잡기
    if im.mode in ("RGBA", "LA", "P"):         # 투명 바탕은 흰 종이로
        im = im.convert("RGBA")
        바탕 = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(바탕, im)
    im = im.convert("RGB")
    긴 = max(im.size)
    if 긴 > 사진_긴변:
        k = 사진_긴변 / 긴
        im = im.resize((max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k))), Image.LANCZOS)
    return im


def _쪽(번호, 종류, im, 작업폴더, 배율=1.0):
    """배율: 원본 파일 좌표 → im 좌표(PDF·굿노트는 2배로 그린다). 맵의 배율에 곱해 둔다."""
    맵 = {}
    조각 = 조각내기(im, 작업폴더, f"쪽{번호:02d}", 맵)
    맵["잘라냄"] = [v / 배율 for v in 맵["잘라냄"]]
    맵["배율"] *= 배율
    return {"번호": 번호, "종류": 종류, "조각": 조각, "맵": 맵}


def _굿노트(경로, 작업폴더):
    from . import goodnotes
    z, 쪽들 = goodnotes.열기(경로)
    try:
        return [_쪽(i, "획", goodnotes.그리기(z, 쪽, 배율), 작업폴더, 배율) for i, 쪽 in enumerate(쪽들, 1)]
    finally:
        z.close()


def _pdf(경로, 작업폴더):
    import pymupdf as fitz
    out = []
    with fitz.open(경로) as doc:
        for i, 쪽 in enumerate(doc, 1):
            pix = 쪽.get_pixmap(matrix=fitz.Matrix(배율, 배율), alpha=False)
            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            out.append(_쪽(i, "스캔", im, 작업폴더, 배율))
    return out


def _사진들(경로들, 작업폴더):
    return [_쪽(i, "스캔", _사진_열기(p), 작업폴더) for i, p in enumerate(경로들, 1)]


def 읽기(경로, 작업폴더, 진행=None):
    """노트 파일(또는 사진 폴더)을 쪽 목록으로. 모르는 형식이면 ValueError.
    진행(말): 오래 걸리는 넣기에서 지금 하는 일을 알린다(지금은 부르는 곳이 없음)."""
    경로 = os.path.abspath(경로)
    작업폴더 = os.path.abspath(작업폴더)
    os.makedirs(작업폴더, exist_ok=True)
    if os.path.isdir(경로):
        사진 = sorted(os.path.join(경로, f) for f in os.listdir(경로) if f.lower().endswith(그림확장자))
        if not 사진:
            raise ValueError("폴더에 사진이 없습니다: " + 경로)
        return _사진들(사진, 작업폴더)
    확장 = os.path.splitext(경로)[1].lower()
    if 확장 == ".goodnotes":
        return _굿노트(경로, 작업폴더)
    if 확장 == ".pdf":
        return _pdf(경로, 작업폴더)
    if 확장 in 그림확장자:
        return _사진들([경로], 작업폴더)
    raise ValueError("읽을 수 없는 형식입니다: " + 확장)


# ───────────────────────────────────────────── 해설지 입력 넓히기
def 글자층있음(경로) -> bool:
    """PDF 가 타자(디지털)인가: 앞 몇 쪽의 글자층 글자 수가 평균 `글자층_최소글자` 이상이면 참.
    스캔·사진 PDF 는 글자층이 없거나 몇 글자라 거짓. 열 수 없으면 거짓."""
    try:
        import pymupdf as fitz
        with fitz.open(os.fspath(경로)) as doc:
            쪽들 = [doc[i] for i in range(min(len(doc), 글자층_살필쪽))]
            if not 쪽들:
                return False
            글자 = sum(len("".join(쪽.get_text().split())) for 쪽 in 쪽들)
        return 글자 / len(쪽들) >= 글자층_최소글자
    except Exception:
        return False


def 입력종류(경로) -> str:
    """파일(또는 폴더) → 어떤 입력인가. 모르는 형식이면 ValueError."""
    경로 = os.fspath(경로)
    if os.path.isdir(경로):
        return "폴더"
    확장 = os.path.splitext(경로)[1].lower()
    if 확장 == ".hwpx":
        return "해설hwpx"
    if 확장 == ".hwp":
        return "해설hwp"
    if 확장 == ".goodnotes":
        return "획"
    if 확장 == ".pdf":
        return "타자pdf" if 글자층있음(경로) else "스캔pdf"
    if 확장 in 그림확장자:
        return "사진"
    raise ValueError("읽을 수 없는 형식입니다: " + 확장)


def hwp변환(경로, 출력폴더=None, 시한: float | None = None) -> str:
    raise ValueError("hwp 는 못 읽음 · 한글에서 hwpx 나 PDF 로 저장해서 넣기")
