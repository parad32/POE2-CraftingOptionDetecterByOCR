from pathlib import Path

import cv2
import numpy as np
import pytest

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def load_image(name: str) -> np.ndarray:
    return cv2.imdecode(np.fromfile(str(SAMPLES / name), np.uint8), cv2.IMREAD_COLOR)


@pytest.fixture
def lit_frame() -> np.ndarray:
    return load_image("DectectArea-OptionO.png")


@pytest.fixture
def unlit_frame() -> np.ndarray:
    return load_image("DectectArea-OptionX.png")


@pytest.fixture
def stash_ui() -> np.ndarray:
    return load_image("crafterUI.png")
