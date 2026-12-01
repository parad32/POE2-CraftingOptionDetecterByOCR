import cv2
import numpy as np
import pytest

from poe2macro.config import Calibration, Config, Region
from poe2macro.detector import analyze, bgr_to_hsv, frame_changed, is_lit, ring_mask

DEFAULT = Calibration()


def frame_mask(frame: np.ndarray, inset: int) -> np.ndarray:
    """샘플 이미지 기준: 가장자리에서 inset px 안쪽을 안쪽 사각형으로 지정한 액자 마스크."""
    h, w = frame.shape[:2]
    return ring_mask(Region(0, 0, w, h), Region(inset, inset, w - 2 * inset, h - 2 * inset))


@pytest.mark.parametrize("inset", [None, 8, 10, 12, 16])
def test_sample_lit(lit_frame, inset):
    mask = None if inset is None else frame_mask(lit_frame, inset)
    assert is_lit(analyze(lit_frame, mask), DEFAULT)


@pytest.mark.parametrize("inset", [None, 8, 10, 12, 16])
def test_sample_unlit(unlit_frame, inset):
    mask = None if inset is None else frame_mask(unlit_frame, inset)
    m = analyze(unlit_frame, mask)
    assert m.glow_ratio == 0.0
    assert not is_lit(m, DEFAULT)


def test_center_click_effect_ignored(unlit_frame):
    """아이템 중앙에 밝은 주황 이펙트가 번쩍여도 액자 띠 밖이면 미점등이어야 함."""
    fx = unlit_frame.copy()
    h, w = fx.shape[:2]
    fx[20:h - 20, 20:w - 20] = (40, 160, 255)  # BGR 밝은 주황
    assert not is_lit(analyze(fx, frame_mask(fx, 14)), DEFAULT)


def test_ring_mask_inner_and_clip():
    outer = Region(100, 100, 50, 40)
    m = ring_mask(outer, Region(110, 105, 30, 30))
    assert m.shape == (40, 50)
    assert m.sum() == 50 * 40 - 30 * 30
    # 안쪽 사각형이 바깥을 벗어나면 잘라서 처리
    clipped = ring_mask(outer, Region(90, 90, 200, 200))
    assert clipped.sum() == 0
    assert analyze(np.zeros((40, 50, 3), np.uint8), clipped).glow_ratio == 0.0


def test_ring_mask_auto():
    m = ring_mask(Region(0, 0, 100, 200), None)
    assert m[0].all() and m[:, 0].all()
    assert not m[100, 50]


def test_bgra_input(lit_frame):
    bgra = cv2.cvtColor(lit_frame, cv2.COLOR_BGR2BGRA)
    assert analyze(bgra) == analyze(lit_frame)


def test_calibration_threshold():
    assert Calibration(unlit_ratio=0.01, margin=0.005).threshold() == pytest.approx(0.015)
    assert Calibration(unlit_ratio=0.0, lit_ratio=0.08).threshold() == pytest.approx(0.04)
    # 점등값이 미점등값보다 작으면 무시
    assert Calibration(unlit_ratio=0.02, lit_ratio=0.01, margin=0.01).threshold() == pytest.approx(0.03)


def test_old_config_resets_calibration():
    old = {"region": {"x": 1, "y": 2, "w": 30, "h": 40},
           "calibration": {"unlit_ratio": 0.05, "lit_ratio": 0.2, "margin": 0.003}}
    cfg = Config.from_dict(old)
    assert cfg.region == Region(1, 2, 30, 40)
    assert cfg.calibration == Calibration()
    assert cfg.inner is None


def test_config_roundtrip():
    cfg = Config(region=Region(0, 0, 50, 50), inner=Region(5, 5, 40, 40))
    cfg.calibration.unlit_ratio = 0.001
    again = Config.from_dict(cfg.to_dict())
    assert again.inner == Region(5, 5, 40, 40)
    assert again.calibration.unlit_ratio == 0.001


def test_hsv_matches_opencv(stash_ui):
    """numpy HSV 변환이 OpenCV 결과와 일치하는지."""
    ref = cv2.cvtColor(stash_ui, cv2.COLOR_BGR2HSV).astype(np.int16)
    h, s, v = bgr_to_hsv(stash_ui)
    assert np.abs(np.rint(v) - ref[..., 2]).max() <= 1
    assert np.abs(np.rint(s) - ref[..., 1]).max() <= 1
    dh = np.abs(np.rint(h) - ref[..., 0])
    dh = np.minimum(dh, 180 - dh)
    assert (dh <= 1).mean() > 0.999


def test_frame_changed(lit_frame, unlit_frame):
    resized = cv2.resize(unlit_frame, (lit_frame.shape[1], lit_frame.shape[0]))
    assert frame_changed(lit_frame, resized)
    assert not frame_changed(lit_frame, lit_frame.copy())
