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


def test_hsv_matches_opencv():
    """numpy HSV 변환이 OpenCV 결과와 일치하는지 (무작위 색 + 회색 + 원색 포함)."""
    rng = np.random.default_rng(3)
    img = rng.integers(0, 256, (128, 128, 3), dtype=np.uint8)
    img[0, :, :] = np.arange(128, dtype=np.uint8)[:, None] * 2  # 회색 계열
    img[1, :8] = [(0, 0, 255), (0, 255, 0), (255, 0, 0), (0, 255, 255), (255, 255, 0), (255, 0, 255), (0, 0, 0), (255, 255, 255)]
    ref = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
    h, s, v = bgr_to_hsv(img)
    assert np.abs(np.rint(v) - ref[..., 2]).max() <= 1
    assert np.abs(np.rint(s) - ref[..., 1]).max() <= 1
    dh = np.abs(np.rint(h) - ref[..., 0])
    dh = np.minimum(dh, 180 - dh)
    assert (dh <= 1).mean() > 0.999


def test_frame_changed(lit_frame, unlit_frame):
    assert frame_changed(lit_frame, unlit_frame)
    assert not frame_changed(lit_frame, lit_frame.copy())
    assert frame_changed(lit_frame, lit_frame[:-1])  # 크기가 다르면 변화로 봄


# ---- 2026-12: 테두리 선 방식 / 밝은 테두리 픽셀 ----
def test_line_mode_measures_whole_box():
    from poe2macro.detector import capture_region, detect_mask
    box = Region(100, 500, 40, 10)
    cap = capture_region(box, "line")
    assert cap == Region(100, 460, 40, 50)  # 위로 박스 너비만큼 더 캡처 (화면 변화 감지용)
    m = detect_mask(box, None, "line")
    assert m.shape == (50, 40)
    assert m[40:].all() and not m[:40].any()  # 판정은 박스 부분만
    # 화면 위쪽 끝이면 캡처를 잘라서 처리
    assert capture_region(Region(0, 5, 40, 10), "line") == Region(0, 0, 40, 15)
    assert capture_region(box, "ring") == box
    assert detect_mask(Region(0, 0, 40, 40), None, "ring").sum() < 40 * 40


def test_bright_beige_line_counts_as_glow():
    """채도가 낮은 밝은 베이지 발광 선(녹화 측정 V≈144)도 발광 픽셀로 센다."""
    img = np.full((10, 40, 3), (20, 22, 24), np.uint8)  # 어두운 배경
    img[4:6] = (150, 170, 190)  # BGR 밝은 베이지 선
    m = analyze(img, np.ones((10, 40), bool))
    assert m.glow_ratio == pytest.approx(0.2)


def test_dim_pulse_line_is_not_glow():
    """깜빡임의 밝은 순간(녹화 측정 V≈96)은 밝은 픽셀 조건에 걸리지 않는다."""
    img = np.full((10, 40, 3), (20, 22, 24), np.uint8)
    img[4:6] = (70, 85, 96)
    assert analyze(img, np.ones((10, 40), bool)).glow_ratio == 0.0


def test_v2_config_keeps_ring_mode_and_resets_calibration():
    old = {"detect_version": 2, "region": {"x": 1, "y": 2, "w": 30, "h": 40},
           "inner": {"x": 5, "y": 6, "w": 20, "h": 30},
           "calibration": {"unlit_ratio": 0.0, "lit_ratio": 0.1, "margin": 0.01}}
    cfg = Config.from_dict(old)
    assert cfg.detect_mode == "ring"
    assert cfg.inner == Region(5, 6, 20, 30)
    assert cfg.calibration == Calibration()


def test_new_config_defaults_to_line_mode():
    cfg = Config.from_dict(Config().to_dict())
    assert cfg.detect_mode == "line"
    assert cfg.confirm_ms == 200


def test_start_requires_unlit_calibration():
    from poe2macro.config import check_detection_ready
    cfg = Config(region=Region(0, 0, 40, 10))
    assert "미점등 기준" in check_detection_ready(cfg)
    cfg.calibration.unlit_ratio = 0.01
    assert check_detection_ready(cfg) is None


# ---- v1.2.2: 테두리 선 방식은 '밝은 픽셀 개수'가 아니라 '가장 밝은 선의 밝기'로 판정 ----
def _line_box(line_v: int) -> np.ndarray:
    """23px 높이 박스 가운데에 가로 테두리 선 한 줄 (실측: 깜빡임 최고 V≈127, 점등 V≈188)."""
    img = np.full((23, 120, 3), 27, np.uint8)
    img[14] = (int(line_v * 0.75), int(line_v * 0.85), line_v)  # 따뜻한 베이지 (BGR)
    return img


def test_line_strength_separates_pulse_from_glow():
    pulse = analyze(_line_box(127), None, "line").glow_ratio
    glow = analyze(_line_box(188), None, "line").glow_ratio
    # 둘 다 선 한 줄 전체가 밝아 '개수'로는 같지만 밝기는 다르다
    assert pulse == pytest.approx(127 / 255, abs=0.01)
    assert glow == pytest.approx(188 / 255, abs=0.01)
    calib = Calibration(unlit_ratio=pulse, lit_ratio=glow)
    assert not is_lit(analyze(_line_box(127), None, "line"), calib)
    assert is_lit(analyze(_line_box(188), None, "line"), calib)


def test_frame_stats_keys():
    from poe2macro.detector import frame_stats
    st = frame_stats(_line_box(188), np.ones((23, 120), bool))
    assert st["line"] == pytest.approx(188 / 255, abs=0.01)
    assert st["n120"] == 120 and st["max_v"] == 188


def test_line_strength_ignores_context_area():
    """박스 위쪽(아이템 그림)이 아무리 밝아도 판정은 박스 안의 선 밝기만 본다."""
    from poe2macro.detector import detect_mask
    box = Region(0, 120, 120, 23)
    frame = np.full((143, 120, 3), 27, np.uint8)
    frame[:120] = 255  # 박스 위쪽: 아주 밝은 아이템 그림
    frame[120 + 14] = (95, 108, 127)  # 박스 안 깜빡임 선
    m = analyze(frame, detect_mask(box, None, "line"), "line")
    assert m.glow_ratio == pytest.approx(127 / 255, abs=0.01)
