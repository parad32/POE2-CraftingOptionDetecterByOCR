"""화면 영역 캡처 (mss). mss 인스턴스는 스레드마다 따로 만들어야 하므로 thread-local로 관리."""
from __future__ import annotations

import threading

import mss
import numpy as np

from poe2macro.config import Region

_MSS = getattr(mss, "MSS", None) or mss.mss  # mss 10+ 에서는 mss.MSS


class ScreenGrabber:
    def __init__(self, region: Region):
        self.region = region
        self._local = threading.local()

    def _sct(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = _MSS()
            self._local.sct = sct
        return sct

    def grab(self) -> np.ndarray:
        """BGR uint8 배열 반환."""
        shot = self._sct().grab(self.region.as_mss())
        return np.asarray(shot)[:, :, :3]

    def close(self) -> None:
        sct = getattr(self._local, "sct", None)
        if sct is not None:
            sct.close()
            self._local.sct = None
