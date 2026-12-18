"""아이템 점등(옵션 일치) 감지 — 테두리 발광 방식.

감지 영역 두 가지 (config.detect_mode):
  - line: 아이템 칸 아래 테두리 선에 걸친 얇은 박스 하나. 박스 전체를 측정한다 (기본).
  - ring: 바깥/안쪽 사각형 사이의 액자 띠만 측정한다 (이전 방식).

2026-12 게임 업데이트: 제작대에 화폐를 올려두면 테두리 선이 약 1.4초 주기로 어두워졌다 밝아진다.
이 깜빡임의 가장 밝은 순간도 미점등으로 학습해야 하므로, 기준값은 여러 프레임에서 측정하고
(미점등 = 최댓값, 점등 = 최솟값) 엔진은 점등이 일정 시간 유지되는지 확인한 뒤 멈춘다.

옵션이 일치하면 아이템 칸 테두리 안쪽에 주황·금색 발광 띠가 생긴다.
사용자가 지정한 바깥/안쪽 사각형 사이의 '액자' 띠만 측정하므로
아이템 그림, 클릭 이펙트(아이템 중앙), 마우스 커서는 판정에 영향을 주지 않는다.

판정 지표 = 액자 띠 안에서 '밝은 금색(발광) 픽셀'이 차지하는 비율.
(단순 밝기만 쓰면 미점등 테두리의 청동 장식도 밝게 잡히므로 색상 조건을 함께 사용)

배포 용량을 줄이기 위해 OpenCV 대신 numpy만 사용한다 (HSV 범위는 OpenCV와 동일).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from poe2macro.config import Calibration, Region

# 발광 픽셀 조건 (OpenCV HSV 규약: H 0-179, S/V 0-255)
GLOW_HUE_MAX = 30  # 빨강~주황~금색
GLOW_SAT_MIN = 80
GLOW_VAL_MIN = 100

# 밝은 테두리 픽셀 조건: 실제 발광은 깜빡임보다 훨씬 밝다 (녹화 측정: 발광 V≈144, 깜빡임 최고 V≈96).
# 채도가 낮은 베이지·흰빛 발광도 잡도록 채도 상한/색상 조건을 넓게 둔다.
BRIGHT_VAL_MIN = 120
BRIGHT_HUE_MAX = 35
BRIGHT_SAT_MAX = 60  # 이보다 채도가 낮으면 색상과 관계없이 (흰빛) 인정

AUTO_RING_RATIO = 0.08  # 안쪽 사각형이 없을 때 자동 띠 두께 (짧은 변 대비)
AUTO_RING_MIN = 6

CHANGE_PIXEL_DIFF = 24  # 픽셀 변화로 인정할 회색조 차이
CHANGE_RATIO_MIN = 0.002  # 영역의 0.2% 이상 변하면 화면 갱신으로 판단


@dataclass(frozen=True)
class Metrics:
    glow_ratio: float  # 액자 띠 중 발광 픽셀 비율 (판정 지표)
    brightness: float  # 액자 띠 평균 밝기 0~1 (참고용)

    def __str__(self) -> str:
        return f"발광 {self.glow_ratio:.4f} / 밝기 {self.brightness:.3f}"


def bgr_to_hsv(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """uint8 BGR → (H 0-179, S 0-255, V 0-255) float32 배열."""
    f = bgr[..., :3].astype(np.float32)
    b, g, r = f[..., 0], f[..., 1], f[..., 2]
    v = f.max(axis=-1)
    mn = f.min(axis=-1)
    delta = v - mn
    s = np.where(v > 0, delta * 255.0 / np.maximum(v, 1e-6), 0.0)

    safe = np.maximum(delta, 1e-6)
    h = np.where(v == r, 60.0 * (g - b) / safe,
                 np.where(v == g, 120.0 + 60.0 * (b - r) / safe, 240.0 + 60.0 * (r - g) / safe))
    h = np.where(delta == 0, 0.0, h)
    h = np.where(h < 0, h + 360.0, h) / 2.0
    return h, s, v


def _gray(bgr: np.ndarray) -> np.ndarray:
    f = bgr[..., :3].astype(np.float32)
    return 0.114 * f[..., 0] + 0.587 * f[..., 1] + 0.299 * f[..., 2]


def ring_mask(outer: Region, inner: Region | None) -> np.ndarray:
    """바깥 사각형 크기의 bool 마스크. True = 측정할 액자 띠."""
    mask = np.ones((outer.h, outer.w), dtype=bool)
    if inner is not None:
        x1 = max(0, inner.x - outer.x)
        y1 = max(0, inner.y - outer.y)
        x2 = min(outer.w, inner.x + inner.w - outer.x)
        y2 = min(outer.h, inner.y + inner.h - outer.y)
    else:
        d = max(AUTO_RING_MIN, int(round(min(outer.w, outer.h) * AUTO_RING_RATIO)))
        x1, y1, x2, y2 = d, d, outer.w - d, outer.h - d
    if x2 > x1 and y2 > y1:
        mask[y1:y2, x1:x2] = False
    return mask


LINE_CONTEXT_RATIO = 1.0  # line 모드: 테두리 선 박스 위로 (박스 너비 × 이 값)만큼 더 캡처해 화면 변화 감지에 씀


def capture_region(outer: Region, mode: str = "ring") -> Region:
    """실제로 캡처할 영역.

    line 모드의 박스는 테두리 선만 덮어서, 클릭해도 박스 안은 거의 바뀌지 않는다.
    그러면 '클릭 후 화면 갱신 대기'가 매번 최대 대기시간까지 늘어져 느려지므로,
    박스 위쪽(아이템 그림 부분)까지 함께 캡처해 화면 변화 감지에만 쓴다. 판정은 박스 부분만.
    """
    if mode != "line":
        return outer
    up = min(outer.y, int(round(outer.w * LINE_CONTEXT_RATIO)))
    return Region(outer.x, outer.y - up, outer.w, outer.h + up)


def detect_mask(outer: Region, inner: Region | None, mode: str = "ring") -> np.ndarray:
    """감지 모드에 맞는 측정 마스크 (capture_region 크기). line = 박스 부분 전체, ring = 액자 띠."""
    if mode == "line":
        cap = capture_region(outer, mode)
        mask = np.zeros((cap.h, cap.w), dtype=bool)
        mask[outer.y - cap.y:, :] = True
        return mask
    return ring_mask(outer, inner)


def auto_mask(shape: tuple[int, ...]) -> np.ndarray:
    h, w = shape[:2]
    return ring_mask(Region(0, 0, w, h), None)


def line_strength(val: np.ndarray, mask: np.ndarray) -> float:
    """테두리 선 방식 지표: 박스 안에서 가장 밝은 픽셀 K개(K = 선 길이)의 평균 밝기 0~1.

    깜빡임 최고점과 실제 발광은 '선 한 줄이 밝다'는 점은 같아서 밝은 픽셀 개수로는 구분되지 않는다
    (2026-12 실측: 둘 다 2760픽셀 중 128픽셀). 대신 얼마나 밝은지는 다르므로 밝기 자체를 쓴다.
    """
    v = val[mask]
    if v.size == 0:
        return 0.0
    k = max(1, min(v.size, _line_length(mask)))
    top = np.partition(v, v.size - k)[v.size - k:]
    return float(top.mean()) / 255.0


def _line_length(mask: np.ndarray) -> int:
    """측정 영역(True)의 긴 변 길이 = 테두리 선 길이."""
    return max(int(np.any(mask, axis=1).sum()), int(np.any(mask, axis=0).sum()))


def analyze(frame_bgr: np.ndarray, mask: np.ndarray | None = None, mode: str = "ring") -> Metrics:
    """프레임의 측정 영역(mask=True)에서 발광 지표를 계산.

    ring: 액자 띠 중 발광 픽셀 비율. line: 가장 밝은 선의 밝기 (line_strength).
    """
    if mask is None or mask.shape != frame_bgr.shape[:2]:
        mask = np.ones(frame_bgr.shape[:2], bool) if mode == "line" else auto_mask(frame_bgr.shape)
    hue, sat, val = bgr_to_hsv(frame_bgr)
    n = int(mask.sum())
    if n == 0:
        return Metrics(0.0, 0.0)
    brightness = float(val[mask].mean()) / 255.0
    if mode == "line":
        return Metrics(glow_ratio=line_strength(val, mask), brightness=brightness)
    gold = (hue <= GLOW_HUE_MAX) & (sat >= GLOW_SAT_MIN) & (val >= GLOW_VAL_MIN)
    bright = (val >= BRIGHT_VAL_MIN) & ((hue <= BRIGHT_HUE_MAX) | (sat <= BRIGHT_SAT_MAX))
    glow = gold | bright
    return Metrics(glow_ratio=float(glow[mask].sum()) / n, brightness=brightness)


def frame_stats(frame_bgr: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    """진단용 상세 수치 (기준을 다듬을 때 쓰는 값들)."""
    hue, sat, val = bgr_to_hsv(frame_bgr)
    v, s, hh = val[mask], sat[mask], hue[mask]
    if v.size == 0:
        return {}
    k = max(1, min(v.size, _line_length(mask)))
    idx = np.argpartition(v, v.size - k)[v.size - k:]
    return {
        "line": line_strength(val, mask),
        "mean_v": float(v.mean()),
        "p90_v": float(np.percentile(v, 90)),
        "p99_v": float(np.percentile(v, 99)),
        "max_v": float(v.max()),
        "n120": int((v >= 120).sum()),
        "n160": int((v >= 160).sum()),
        "n200": int((v >= 200).sum()),
        "top_h": float(hh[idx].mean()),
        "top_s": float(s[idx].mean()),
    }


def is_lit(metrics: Metrics, calibration: Calibration) -> bool:
    return metrics.glow_ratio > calibration.threshold()


def frame_changed(prev_bgr: np.ndarray, cur_bgr: np.ndarray) -> bool:
    """클릭 직전 프레임 대비 화면이 갱신되었는지 판단 (바깥 사각형 전체 기준)."""
    if prev_bgr.shape != cur_bgr.shape:
        return True
    diff = np.abs(_gray(prev_bgr) - _gray(cur_bgr))
    return float((diff > CHANGE_PIXEL_DIFF).mean()) >= CHANGE_RATIO_MIN
