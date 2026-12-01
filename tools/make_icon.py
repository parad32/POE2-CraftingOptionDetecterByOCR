"""앱 아이콘(icon.ico) 생성: 어두운 배경 위 금색 마름모 + 빛나는 테두리."""
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "src" / "poe2macro" / "assets" / "icon.ico"


def render(size: int = 256) -> np.ndarray:
    img = np.zeros((size, size, 4), np.uint8)
    s = size / 256
    cv2.rectangle(img, (int(8 * s), int(8 * s)), (int(248 * s), int(248 * s)), (12, 11, 14, 255), -1)
    cv2.rectangle(img, (int(8 * s), int(8 * s)), (int(248 * s), int(248 * s)), (26, 138, 211, 255), max(1, int(10 * s)))
    c = size // 2
    pts = np.array([[c, int(40 * s)], [int(216 * s), c], [c, int(216 * s)], [int(40 * s), c]], np.int32)
    cv2.fillPoly(img, [pts], (80, 160, 200, 255))
    inner = np.array([[c, int(80 * s)], [int(176 * s), c], [c, int(176 * s)], [int(80 * s), c]], np.int32)
    cv2.fillPoly(img, [inner], (134, 204, 224, 255))
    cv2.polylines(img, [pts], True, (40, 90, 140, 255), max(1, int(6 * s)))
    return img


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    png = cv2.imencode(".png", render(256))[1].tobytes()
    # 256px PNG 한 장을 담은 ICO (Vista+ 지원)
    header = (0).to_bytes(2, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
    entry = bytes([0, 0, 0, 0]) + (1).to_bytes(2, "little") + (32).to_bytes(2, "little") \
        + len(png).to_bytes(4, "little") + (6 + 16).to_bytes(4, "little")
    OUT.write_bytes(header + entry + png)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
