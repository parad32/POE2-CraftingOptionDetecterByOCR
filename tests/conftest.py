"""테스트용 감지 영역 이미지.

게임 스크린샷(GGG 저작물)을 저장소에 넣지 않기 위해, 실제 아이템 칸의 측정값을 흉내 낸 이미지를 코드로 만든다.
  - 배경: 어두운 남색 슬롯
  - 테두리: 어두운 청동색 (채도는 있지만 밝기가 낮아 '발광'이 아님 — 실제 미점등 테두리와 같은 특성)
  - 점등 시: 테두리 안쪽 4~7px에 밝은 주황·금색 발광 띠 (실제 점등 샘플: 발광 픽셀 6~12%)
"""
import numpy as np
import pytest

W, H = 120, 227
NAVY = (40, 12, 8)  # BGR
BRONZE = (40, 58, 72)  # 채도 ~0.44, 밝기 ~0.28 → 발광 아님
GLOW = (40, 150, 235)  # 밝은 주황 (발광)
GRAY_ITEM = (95, 95, 95)
COLOR_ITEM = (150, 60, 170)


def make_frame(lit: bool, w: int = W, h: int = H) -> np.ndarray:
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = NAVY
    img[:3, :] = img[-3:, :] = BRONZE
    img[:, :3] = img[:, -3:] = BRONZE
    if lit:
        for d in range(4, 8):
            img[d, d:w - d] = img[h - 1 - d, d:w - d] = GLOW
            img[d:h - d, d] = img[d:h - d, w - 1 - d] = GLOW
    cy, cx = h // 2, w // 2
    img[cy - 25:cy + 25, cx - 18:cx + 18] = COLOR_ITEM if lit else GRAY_ITEM
    return img


@pytest.fixture
def lit_frame() -> np.ndarray:
    return make_frame(lit=True)


@pytest.fixture
def unlit_frame() -> np.ndarray:
    return make_frame(lit=False)
