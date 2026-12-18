"""설정 로드/저장. %APPDATA%\\POE2CraftMacro\\config.json 에 JSON으로 보관한다."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from poe2macro import APP_DIR_NAME

log = logging.getLogger(__name__)

SEARCH_MAX_LEN = 250  # 게임 검색창 최대 글자 수 (경고 표시용)


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return app_dir() / "config.json"


@dataclass
class Region:
    x: int
    y: int
    w: int
    h: int

    def as_mss(self) -> dict:
        return {"left": self.x, "top": self.y, "width": self.w, "height": self.h}

    def is_valid(self) -> bool:
        return self.w >= 8 and self.h >= 8


@dataclass
class RegexFavorite:
    name: str
    pattern: str


@dataclass
class Calibration:
    """감지 임계값 정보. 비율 = 테두리(액자) 영역에서 '금색 발광 픽셀'이 차지하는 비율."""

    unlit_ratio: float | None = None  # 미점등 상태 측정값
    lit_ratio: float | None = None  # 점등 상태 측정값 (선택)
    margin: float = 0.01  # 미점등 기준값에 더하는 여유분 (민감도, 작을수록 민감)

    def threshold(self) -> float:
        base = self.unlit_ratio if self.unlit_ratio is not None else 0.0
        if self.lit_ratio is not None and self.lit_ratio > base:
            # 두 값을 모두 알면 중간값 사용 (단, 미점등 + 최소 여유분 보장)
            return max((base + self.lit_ratio) / 2, base + 0.002)
        return base + self.margin


DETECT_VERSION = 4  # 감지 방식이 바뀌면 증가 → 이전 기준값(캘리브레이션) 초기화
# 3: 밝은 테두리 픽셀 조건 추가, 여러 프레임 기준 측정, 테두리 선(line) 감지 모드 (2026-12 테두리 깜빡임 대응)
# 4: line 모드 지표를 '밝은 픽셀 비율' → '가장 밝은 선의 밝기'로 변경


@dataclass
class Config:
    region: Region | None = None  # 바깥 사각형 (캡처 영역)
    inner: Region | None = None  # 안쪽 사각형 (측정 제외). 바깥과 안쪽 사이 '액자' 띠만 측정 (ring 모드)
    detect_mode: str = "line"  # line: 테두리 선에 걸친 박스 하나 전체 측정 / ring: 바깥·안쪽 사이 액자 띠
    confirm_ms: int = 200  # 점등이 이 시간 동안 유지돼야 감지로 인정 (테두리 깜빡임 무시). 0 = 바로 인정
    detect_version: int = DETECT_VERSION
    click_interval_ms: int = 150
    max_wait_ms: int = 1000
    max_clicks: int = 500
    max_clicks_unlimited: bool = False  # True면 최대 클릭 수 제한 없음
    stop_on_mouse_move: bool = True
    mouse_tolerance_px: int = 40
    sound_on_detect: bool = True
    show_overlay: bool = True
    always_on_top: bool = True
    region_section_expanded: bool = True  # 매크로 탭 '감지 영역' 펼침 상태
    detect_section_expanded: bool = True  # 매크로 탭 '감지 상태' 펼침 상태
    hotkey_toggle: str = "f1"
    hotkey_region: str = "f2"
    hotkey_stop: str = "esc"
    calibration: Calibration = field(default_factory=Calibration)
    favorites: list[RegexFavorite] = field(default_factory=list)
    composed_regex: str = ""
    search_max_len: int = SEARCH_MAX_LEN
    quote_on_copy: bool = True  # 복사 시 공백이 있으면 전체를 "…"로 감쌈
    auto_copy: bool = True  # 즐겨찾기·옵션 DB에서 정규식을 클릭하면 바로 복사
    confirm_delete: bool = True  # 즐겨찾기 삭제 전 확인 창 표시
    search_point: list[int] = field(default_factory=list)  # 게임 검색창 클릭 좌표 [x, y] (복사 버튼 → 클릭 후 붙여넣기)
    search_section_expanded: bool = True  # 매크로 탭 '검색창 위치' 펼침 상태
    # 옵션 DB 탭
    db_slug: str = "Body_Armours_str"
    db_picks: list[dict] = field(default_factory=list)  # [{slug, key, min_tier}]
    db_fractured: dict[str, str] = field(default_factory=dict)  # {장비 slug: 분열된 계열 key} (장비당 최대 1개)
    db_window_size: list[int] = field(default_factory=list)  # 옵션 DB 탭에서의 창 크기 [w, h]
    # 연속 제작 탭
    batch_grid: Region | None = None  # 12x12 보관함 영역 (정사각형)
    batch_item_w: int = 1  # 아이템 가로 칸 수 (1~2)
    batch_item_h: int = 1  # 아이템 세로 칸 수 (1~4)
    batch_count: int = 1  # 처리할 아이템 개수
    batch_chaos_limit: int = 500  # 카오스 오브 전체 사용 한도 (Shift+클릭 횟수)
    batch_step_delay_ms: int = 300  # 단계 사이 대기
    batch_points: dict[str, list[int]] = field(default_factory=dict)  # {키: [x, y]}
    batch_show_overlay: bool = True  # 격자·좌표 표시
    batch_points_expanded: bool = True  # 연속 제작 탭 '좌표' 펼침 상태
    disclaimer_accepted: bool = False
    update_check_on_start: bool = True  # 시작할 때 GitHub 릴리즈 확인
    skip_version: str = ""  # '이 버전 건너뛰기'로 고른 버전

    # ---- 직렬화 ----
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        cfg = cls()
        known = {f.name for f in fields(cls)}
        for key, value in data.items():
            if key == "search_box" and value and not data.get("search_point"):
                # 이전 버전: 검색창을 영역으로 저장 → 중심 좌표로 변환
                cfg.search_point = [value["x"] + value["w"] // 2, value["y"] + value["h"] // 2]
                continue
            if key not in known:
                continue
            if key in ("region", "inner", "batch_grid"):
                setattr(cfg, key, Region(**value) if value else None)
            elif key == "calibration":
                cfg.calibration = Calibration(**{k: v for k, v in (value or {}).items()
                                                 if k in Calibration.__dataclass_fields__})
            elif key == "favorites":
                cfg.favorites = [RegexFavorite(**f) for f in value or []]
            else:
                setattr(cfg, key, value)
        version = data.get("detect_version", 1)
        if version < DETECT_VERSION:
            # 이전 감지 방식의 기준값은 의미가 다르므로 초기화
            cfg.calibration = Calibration()
            if version < 2:
                cfg.inner = None
            if "detect_mode" not in data:
                # 이전 버전에서 설정한 영역은 액자(ring) 방식으로 그린 것 → 그대로 액자 방식으로 측정
                cfg.detect_mode = "ring"
            cfg.detect_version = DETECT_VERSION
        return cfg

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        path = path or config_path()
        if not path.exists():
            return cls()
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except Exception:  # 손상된 설정 파일은 백업 후 기본값 사용
            log.exception("설정 파일을 읽지 못해 기본값을 사용합니다: %s", path)
            path.replace(path.with_suffix(".broken.json"))
            return cls()

    def save(self, path: Path | None = None) -> None:
        path = path or config_path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def check_detection_ready(cfg: Config) -> str | None:
    """감지 영역·기준값이 준비됐는지. 문제가 있으면 안내 문구."""
    if cfg.region is None or not cfg.region.is_valid():
        return "감지 영역이 설정되지 않았습니다. 먼저 영역을 설정하세요."
    if cfg.calibration.unlit_ratio is None:
        # 기준값 없이 시작하면 테두리 깜빡임만으로도 바로 '감지'로 멈춘다
        return "미점등 기준값이 없습니다. 화폐를 든 채 아이템 위에 마우스를 올리고 '미점등 기준 측정'을 먼저 하세요."
    return None
