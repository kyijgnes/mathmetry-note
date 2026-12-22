# -*- coding: utf-8 -*-
r"""손필기 원본 쪽에서 그림(도형·그래프·수직선)을 잘라 투명 PNG 로 둔다."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

from 작업 import 글읽기

여유 = 6               # 상자 둘레(px). 판독 상자가 선을 살짝 자르는 일이 잦다
겹침 = 40              # 넣기.겹침 과 같은 값
잉크문턱 = 160          # 이보다 어두우면 잉크(모눈 200~230·흰 바탕은 투명)
최소덩이 = 12           # 이보다 작은 잉크 덩어리는 스캔 얼룩
남김 = 4               # 잉크로 조인 뒤 둘레
색문턱 = 60            # 잉크 점의 RGB 최대−최소가 이보다 크면 색 있는 점
색비율 = 0.05          # 색 있는 점이 잉크의 이만큼 넘으면 색 원본(초록 접선 하나도 살린다)
테 = 3                 # 상자 밖으로 더 보는 띠(px). 이 띠에 잉크가 있는 덩어리 = 상자에 끊긴 덩어리
조각한 = 0.25           # 끊긴 덩어리의 상자 안 몫이 상자 짧은 변의 이만큼 이하면 글 조각
사진바탕 = 230          # 바탕 가운데값이 이보다 어두우면 사진(파이프라인 `사진바탕` 과 같은 값)
바탕창 = 9             # 바탕 재는 최대값 거르기 창(1/3 로 줄인 그림 px, 원본 27px: 선 굵기보다 넓게)
사진문턱 = 210          # 바탕을 편 사진은 이보다 어두우면 잉크(편 바탕 235~255, 흐린 연필 170~205)
사진진하게 = 1.8        # 색 있는 사진 그림의 색을 흰색에서 이만큼 멀게(연필 150 → 66, 빨강은 빨강 그대로)
이어한 = 0.6           # 조각 경계를 넘는 그림을 잉크 따라 늘리는 한도(이웃 조각 높이의 이만큼)
글자틈 = 8           # 글 조각 옆 작은 글자를 같은 줄로 묶는 가로 틈

_상자꼴 = re.compile(r"^\s*(\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s*$")


def 상자(글, 조각수: int | None = None) -> tuple[int, int, int, int, int] | None:
    """`그림상자` 글 → (조각 번호, x0, y0, x1, y1). 꼴이 틀리거나 조각 번호가 1~조각수 밖, 넓이 0 이면 None."""
    if not isinstance(글, str):
        return None
    m = _상자꼴.match(글)
    if not m:
        return None
    i, x0, y0, x1, y1 = map(int, m.groups())
    if i < 1 or (조각수 is not None and i > 조각수) or x1 <= x0 or y1 <= y0 or min(x0, y0) < 0:
        return None
    return i, x0, y0, x1, y1


def 파일이름(쪽k: int, 줄차례: int) -> str:
    return f"그림\\p{쪽k:03d}_{줄차례:02d}.png"


def _작업(w) -> tuple[Path, callable]:
    """손작업(w.폴더·w.쪽(k)) 또는 작업 폴더 경로 → (폴더, 쪽(k))."""
    if hasattr(w, "폴더") and hasattr(w, "쪽"):
        return Path(w.폴더), w.쪽
    폴더 = Path(w)

    def 쪽(k):
        return json.loads(글읽기(폴더 / "쪽들.json"))[k - 1]
    return 폴더, 쪽


def 전체상자(맵: dict, 그림상자, 높이: int | None = None) -> tuple[int, int, int, int] | None:
    """조각 상자 → 쪽 전체 그림 상자(여유·조각 끝 겹침 포함, 전체 그림 안으로 자름). 높이 = 전체 그림 높이."""
    위 = 맵.get("조각위") or []
    b = 그림상자 if isinstance(그림상자, tuple) else 상자(그림상자, len(위))
    if not b or b[0] > len(위):
        return None
    i, x0, y0, x1, y1 = b
    top = 위[i - 1]
    아래끝 = 위[i] + 겹침 if i < len(위) else None           # 다음 조각과 겹치는 데까지가 이 조각
    위로 = 겹침 if i > 1 and y0 <= 여유 else 0
    아래로 = 겹침 if 아래끝 is not None and top + y1 >= 아래끝 - 여유 else 0
    X0, Y0 = x0 - 여유, top + y0 - 여유 - 위로
    X1, Y1 = x1 + 여유, top + y1 + 여유 + 아래로
    X0, Y0 = max(0, X0), max(0, Y0)
    if 높이 is not None:
        Y1 = min(높이, Y1)
    return (X0, Y0, X1, Y1) if X1 > X0 and Y1 > Y0 else None


def _잉크(im: Image.Image) -> np.ndarray:
    """그림 → 잉크 bool(사진은 바탕을 편 뒤 `사진문턱`, 스캔은 `잉크문턱`)."""
    rgb, 사진 = 평탄(im)
    L = (rgb[..., 0] * 299 + rgb[..., 1] * 587 + rgb[..., 2] * 114) // 1000
    return L < (사진문턱 if 사진 else 잉크문턱)


def 이어늘리기(im: Image.Image, 맵: dict, 그림상자, b: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """판독 상자가 조각 아래(위) 끝에 닿아 그림이 이웃 조각으로 이어지면, 상자 안 잉크와 이어진 덩어리 끝까지
    상자를 늘린다. 가로 범위는 그대로,
    늘리는 길이는 이웃 조각 높이의 `이어한` 까지. 못 늘리면 b 그대로."""
    from 툴.손필기.글씨체만들기 import 뼈대
    위 = 맵.get("조각위") or []
    c = 그림상자 if isinstance(그림상자, tuple) else 상자(그림상자, len(위))
    if not c:
        return b
    i, _, y0, _, y1 = c
    H = im.size[1]
    끝 = [위[j] + 겹침 if j < len(위) else H for j in range(1, len(위) + 1)]     # 조각 j(1부터) 아래 끝
    top = 위[i - 1]
    아래 = i < len(위) and top + y1 >= 끝[i - 1] - 여유
    위쪽 = i > 1 and y0 <= 여유
    if not (아래 or 위쪽):
        return b
    X0, Y0, X1, Y1 = b
    더아래 = int(이어한 * (끝[i] - 위[i])) if 아래 else 0
    더위 = int(이어한 * (끝[i - 2] - 위[i - 2])) if 위쪽 else 0
    R0, R1 = max(0, Y0 - 더위), min(H, Y1 + 더아래)
    if R1 <= R0 or X1 <= X0:
        return b
    잉크 = 뼈대.작은덩이지우기(_잉크(im.crop((X0, R0, X1, R1))), 최소덩이)
    라벨, n = 뼈대.덩이(잉크)
    if not n:
        return b
    안 = np.zeros_like(잉크)
    안[Y0 - R0 + 겹침 if 위쪽 else 0:Y1 - R0 - (겹침 if 아래 else 0)] = True       # 원래 조각 안(겹침 띠 뺌)
    걸친 = set(np.unique(라벨[안 & 잉크]).tolist()) - {0}
    if not 걸친:
        return b
    ys = np.where(np.isin(라벨, list(걸친)).any(axis=1))[0]
    새0 = min(Y0, R0 + int(ys[0]) - 여유) if 위쪽 else Y0
    새1 = max(Y1, R0 + int(ys[-1]) + 1 + 여유) if 아래 else Y1
    return X0, max(0, 새0), X1, min(H, 새1)


def 가장자리지우기(잉크: np.ndarray, 둘레: int) -> np.ndarray:
    """잉크(bool, 상자 둘레 `둘레` px 띠 포함) → 상자에 끊긴 글 조각과 같은 줄 이웃 글자를 지운 잉크(띠는 그대로).
    끊긴 덩어리 = 띠에 잉크가 있는 덩어리. 그 가운데 상자 안 몫의 가로·세로가 모두 `조각한` × 상자 짧은 변 이하인
    것만 글 조각으로 본다. 이웃 글자는 크기가 같은 한도 안이고 지운 덩어리와 세로로 겹치며 가로 틈이 `글자틈` 이하."""
    from 툴.손필기.글씨체만들기 import 뼈대
    if 둘레 <= 0:
        return 잉크
    H, W = 잉크.shape
    h, w = H - 2 * 둘레, W - 2 * 둘레
    if h <= 0 or w <= 0:
        return 잉크
    라벨, n = 뼈대.덩이(잉크)
    if not n:
        return 잉크
    한 = 조각한 * min(h, w)
    안 = np.zeros_like(잉크)
    안[둘레:둘레 + h, 둘레:둘레 + w] = True
    띠라벨 = set(np.unique(라벨[~안 & 잉크]).tolist()) - {0}
    상자들 = {}                                             # 라벨 → 상자 안 몫 (x0, y0, x1, y1)
    for k in set(np.unique(라벨[안 & 잉크]).tolist()) - {0}:
        ys, xs = np.where((라벨 == k) & 안)
        상자들[k] = (xs.min(), ys.min(), xs.max(), ys.max())

    def 작다(k):
        x0, y0, x1, y1 = 상자들[k]
        return x1 - x0 + 1 <= 한 and y1 - y0 + 1 <= 한

    지울 = [k for k in 상자들 if k in 띠라벨 and 작다(k)]
    if not 지울:
        return 잉크
    지움 = set(지울)
    while 지울:                                            # 같은 줄 이웃 글자로 번진다(`4 − m` 의 `4`·`−`)
        a = 상자들[지울.pop()]
        for k in 상자들:
            if k in 지움 or not 작다(k):
                continue
            b = 상자들[k]
            세로겹침 = min(a[3], b[3]) >= max(a[1], b[1])
            틈 = max(b[0] - a[2], a[0] - b[2]) - 1
            if 세로겹침 and 틈 <= 글자틈:
                지움.add(k)
                지울.append(k)
    return 잉크 & ~np.isin(라벨, list(지움))


def 평탄(im: Image.Image) -> tuple[np.ndarray, bool]:
    """사진 바탕 고르기: 채널마다 바탕(최대값 거르기 뒤 흐리기)으로 나눠 바탕을 흰색으로 편다.
    돌려줌 (RGB int32, 사진인가). 바탕 가운데값이 `사진바탕` 이상(흰 종이 스캔)이면 그대로 둔다.
    폰 사진은 바탕이 100~200 회색·그림자라 고정 문턱으로는 통째 잉크가 됐다."""
    from PIL import ImageFilter
    im = im.convert("RGB")
    rgb = np.asarray(im).astype(np.int32)
    W, H = im.size
    f = 3 if min(W, H) >= 60 else 1
    작 = im.reduce(f) if f > 1 else im
    바탕 = 작.filter(ImageFilter.MaxFilter(바탕창)).filter(ImageFilter.BoxBlur(바탕창 // 2))
    바탕 = np.asarray(바탕.resize((W, H), Image.BILINEAR)).astype(np.int32)
    if np.median(바탕.mean(axis=2)) >= 사진바탕:
        return rgb, False
    return np.clip(rgb * 255 // np.maximum(바탕, 40), 0, 255), True


def 바탕걷기(im: Image.Image, 색: bool | None = None, 둘레: int = 0) -> Image.Image | None:
    """자른 그림 → 잉크만 남긴 RGBA(테두리 조임). 잉크가 없으면 None. 색=None 이면 잉크 점으로 가린다.
    둘레 > 0 이면 im 은 상자 밖 `둘레` px 띠까지 자른 것: 가장자리 글 조각을 지우고 띠는 버린다.
    사진은 `평탄` 으로 바탕을 편 뒤 `사진문턱` 으로 잉크를 가른다."""
    from 툴.손필기.글씨체만들기 import 뼈대
    rgb, 사진 = 평탄(im)
    L = (rgb[..., 0] * 299 + rgb[..., 1] * 587 + rgb[..., 2] * 114) // 1000
    문턱 = 사진문턱 if 사진 else 잉크문턱
    잉크 = 가장자리지우기(뼈대.작은덩이지우기(L < 문턱, 최소덩이), 둘레)
    if 둘레 > 0:
        안 = (slice(둘레, -둘레), slice(둘레, -둘레))
        rgb, L, 잉크 = rgb[안], L[안], 잉크[안]
    if not 잉크.any():
        return None
    ys, xs = np.where(잉크.any(axis=1))[0], np.where(잉크.any(axis=0))[0]
    y0, y1 = max(0, ys[0] - 남김), min(잉크.shape[0], ys[-1] + 1 + 남김)
    x0, x1 = max(0, xs[0] - 남김), min(잉크.shape[1], xs[-1] + 1 + 남김)
    잉크, rgb, L = 잉크[y0:y1, x0:x1], rgb[y0:y1, x0:x1], L[y0:y1, x0:x1]
    if 색 is None:
        채도 = rgb.max(axis=2) - rgb.min(axis=2)
        색 = bool((채도[잉크] > 색문턱).mean() > 색비율)
    세기 = np.clip((문턱 + 40 - L) * 255 // 80, 0, 255)                  # 문턱 근처 가장자리는 옅게, 40 아래부터 다 불투명
    out = np.zeros((*잉크.shape, 4), np.uint8)
    if 색:
        if 사진:                                           # 편 사진 연필은 회색 150 둘레라 흐리다: 흰색에서 멀게 늘린다
            rgb = np.clip(255 - (255 - rgb) * 사진진하게, 0, 255)
        out[..., :3] = rgb.astype(np.uint8)
    out[..., 3] = np.where(잉크, 세기, 0).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def 자르기(w, 쪽k: int, 줄차례: int, 그림상자) -> dict | None:
    """쪽 k(쪽들.json 차례) 의 그림 줄 하나를 `그림\\pNNN_줄차례.png` 로 자른다. 파일이 이미 있으면 다시 자르지 않는다.
    돌려줌: {"파일": 작업 폴더 상대 경로, "원본폭", "원본높이": 그림 px, "쪽폭": 쪽 전체 px} 또는 None."""
    try:
        폴더, 쪽 = _작업(w)
        s = 쪽(쪽k)
    except (OSError, ValueError, IndexError, KeyError):
        return None
    맵 = s.get("맵") if isinstance(s, dict) else None
    if not isinstance(맵, dict) or not 맵.get("전체") or not 맵.get("조각위"):
        return None
    전체 = Path(맵["전체"])
    if not 전체.is_absolute():
        전체 = 폴더 / "조각" / 전체
    if not 전체.is_file():
        return None
    상대 = 파일이름(쪽k, 줄차례)
    출력 = 폴더 / 상대
    if 출력.is_file():
        with Image.open(출력) as im:
            그림크기 = im.size
        with Image.open(전체) as im:
            쪽폭 = 맵.get("쪽폭") or im.size[0]
        return {"파일": 상대, "원본폭": 그림크기[0], "원본높이": 그림크기[1], "쪽폭": 쪽폭}
    with Image.open(전체) as im:
        im.load()
    b = 전체상자(맵, 그림상자, im.size[1])
    if not b or b[0] >= im.size[0]:
        return None
    b = 이어늘리기(im, 맵, 그림상자, (b[0], b[1], min(im.size[0], b[2]), b[3]))
    색 = True if s.get("종류") == "획" else None             # 굿노트 획 그림은 펜 색 그대로, 스캔·사진은 잉크 점으로 가림
    # 상자 밖 테 띠까지 잘라 끊긴 덩어리를 가린다. 쪽 밖 띠는 흰 바탕(crop 이 0 으로 채움 → 흰색으로)
    바탕 = Image.new("RGB", (b[2] - b[0] + 2 * 테, b[3] - b[1] + 2 * 테), "white")
    바탕.paste(im.convert("RGB").crop((max(0, b[0] - 테), max(0, b[1] - 테),
                                     min(im.size[0], b[2] + 테), min(im.size[1], b[3] + 테))),
             (테 - (b[0] - max(0, b[0] - 테)), 테 - (b[1] - max(0, b[1] - 테))))
    그림 = 바탕걷기(바탕, 색, 테)
    if 그림 is None:
        return None
    출력.parent.mkdir(parents=True, exist_ok=True)
    그림.save(출력)
    return {"파일": 상대, "원본폭": 그림.size[0], "원본높이": 그림.size[1], "쪽폭": 맵.get("쪽폭") or im.size[0]}
