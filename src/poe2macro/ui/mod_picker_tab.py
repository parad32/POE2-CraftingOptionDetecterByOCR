"""옵션 DB 탭: 장비 종류 → 옵션 계열 → 최소 티어를 클릭해 검색 정규식을 만든다.

레이아웃·동작은 docs/UI_GUIDELINE_MOD_PICKER.md 기준.
"""
from __future__ import annotations

import logging
import re
from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from poe2macro.config import Config, RegexFavorite
from poe2macro.mod_data import ClassMods, DataInfo, Family, ItemClass, ModDataError, load_class, load_index, tag_label
from poe2macro.regex_builder import BuildResult, build, join_patterns, quote_for_search
from poe2macro.weights import PickChance, any_of, chances, expected_tries, format_chance, tries_for
from poe2macro.ui.collapsible import Section
from poe2macro.ui.flow_layout import FlowLayout
from poe2macro.ui.mod_tree import ModTree
from poe2macro.ui.regex_tab import COPY_TOOLTIP

log = logging.getLogger(__name__)

STAT_NAMES = {"str": "힘", "dex": "민첩", "int": "지능"}
MISSING_TEXT = ("옵션 데이터가 없습니다.\n\n"
                "tools/fetch_poe2db_mods.py 와 tools/build_mod_data.py 를 실행해\n"
                "data/mods 폴더를 만든 뒤 프로그램을 다시 시작하세요.")


def variant_label(item_class: ItemClass) -> str:
    """'갑옷(str_dex)' → '힘·민첩', 그 외는 이름 그대로."""
    m = re.search(r"\(([a-z_]+)\)$", item_class.name)
    if not m:
        return item_class.name
    return "·".join(STAT_NAMES.get(s, s) for s in m.group(1).split("_"))


def display_name(item_class: ItemClass) -> str:
    """'갑옷(str_dex)' → '갑옷(힘·민첩)', 그 외는 이름 그대로."""
    label = variant_label(item_class)
    return item_class.name if label == item_class.name else f"{item_class.group}({label})"


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


class BasketRow(QWidget):
    """선택 바구니 한 줄: [✕] 요약 ......... 정규식 ⚠"""

    removed = Signal(str)

    def __init__(self, family: Family, min_tier: int, result: BuildResult, chance: PickChance | None = None):
        super().__init__()
        self.setObjectName("BasketRow")
        remove = QPushButton("✕")
        remove.setObjectName("IconButton")
        remove.setFixedSize(24, 24)
        remove.setToolTip("선택 해제")
        remove.clicked.connect(lambda: self.removed.emit(family.key))

        tier = family.tier(min_tier)
        summary = QLabel(f"{family.template.replace('|', ' / ')}  ·  T{min_tier} 이상")
        summary.setObjectName("BasketSummary")
        summary.setToolTip(" / ".join(tier.text) if tier else "")
        regex = QLabel(result.pattern)
        regex.setObjectName("RegexText")
        regex.setTextInteractionFlags(Qt.TextSelectableByMouse)
        regex.setToolTip("\n".join(f"T{t.tier}  {t.name}" for t in family.tiers if t.tier <= min_tier))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 6, 2)
        layout.addWidget(remove)
        layout.addWidget(summary, 1)
        if chance is not None:
            prob = QLabel("분열됨 (이미 보유)" if chance.fractured else format_chance(chance.probability))
            prob.setObjectName("ChanceText")
            prob.setToolTip("이미 아이템에 고정된 옵션이라 확률 계산에서 제외했습니다" if chance.fractured else
                            f"가중치 {chance.weight:,} (T1~T{min_tier} 합) ÷ 전체 가중치\n"
                            "옵션 1개를 뽑을 때 이 옵션(이 티어 이상)이 나올 확률")
            layout.addWidget(prob)
        layout.addWidget(regex)

        warnings = list(result.notes)
        if result.conflicts:
            warnings.append("다른 옵션도 강조될 수 있음:\n  " + "\n  ".join(result.conflicts[:6]))
        if warnings:
            warn = QLabel("⚠")
            warn.setObjectName("WarnIcon")
            warn.setToolTip("\n".join(warnings))
            layout.addWidget(warn)


class ModPickerTab(QWidget):
    MIN_WIDTH = 700  # 좌우 2단 트리가 각각 320px 이상 보이도록

    addFavorites = Signal(list)  # 정규식 탭 즐겨찾기에 추가할 RegexFavorite 목록
    changed = Signal()  # 설정 저장 필요

    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        # 메인 창이 지정: 클립보드 내용을 게임 검색창에 붙여넣고 안내 문구를 돌려줌
        self.paste_handler: Callable[[], str] | None = None
        # 최소 너비(MIN_WIDTH)는 이 탭이 선택된 동안만 메인 창이 적용함
        self._mods: ClassMods | None = None
        self._classes: tuple[ItemClass, ...] = ()
        self._info: DataInfo | None = None
        self._tags: set[str] = set()
        self._results: dict[tuple, BuildResult] = {}

        self.stack = QStackedWidget()
        missing = QLabel(MISSING_TEXT)
        missing.setObjectName("Hint")
        missing.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(missing)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.stack)

        try:
            self._info, self._classes = load_index()
        except ModDataError as exc:
            log.warning("옵션 데이터 없음: %s", exc)
            return
        # 시즌 갱신으로 없어진 장비 종류(예: 예전 방패 str/str_dex/str_int)의 선택은 정리
        slugs = {c.slug for c in self._classes}
        config.db_picks[:] = [p for p in config.db_picks if p.get("slug") in slugs]
        self.stack.addWidget(self._build_main())
        self.stack.setCurrentIndex(1)
        self._select_class(config.db_slug if any(c.slug == config.db_slug for c in self._classes)
                           else self._classes[0].slug)

    # ================================================================ UI
    def _build_main(self) -> QWidget:
        # ① 장비 선택
        self.group_combo = QComboBox()
        groups: list[str] = []
        for c in self._classes:
            if c.group not in groups:
                groups.append(c.group)
        self.group_combo.addItems(groups)
        self.group_combo.setMinimumWidth(120)
        self.group_combo.currentTextChanged.connect(self._on_group_changed)
        self.variant_box = QWidget()
        self.variant_flow = FlowLayout(self.variant_box, spacing=4)
        self.variant_group = QButtonGroup(self)
        self.variant_group.setExclusive(True)
        self.variant_group.idClicked.connect(lambda i: self._select_class(self._variant_slugs[i]))
        self._variant_slugs: list[str] = []
        row1 = QHBoxLayout()
        row1.addWidget(self.group_combo, 0, Qt.AlignTop)
        row1.addWidget(self.variant_box, 1)

        # ② 필터 바
        self.search = QLineEdit()
        self.search.setPlaceholderText("옵션 문구 검색")
        self.search.setClearButtonEnabled(True)
        self._search_timer = QTimer(self, singleShot=True, interval=150)
        self._search_timer.timeout.connect(self._refresh_trees)
        self.search.textChanged.connect(lambda _t: self._search_timer.start())
        self.lv_min = QSpinBox()
        self.lv_max = QSpinBox()
        for spin, value in ((self.lv_min, 1), (self.lv_max, 100)):
            spin.setRange(1, 100)
            spin.setValue(value)
            spin.setFixedWidth(56)
            spin.valueChanged.connect(lambda _v: self._refresh_trees())
        self.lv_max.valueChanged.connect(lambda _v: self._refresh_basket())
        row2 = QHBoxLayout()
        row2.addWidget(self.search, 1)
        row2.addSpacing(8)
        row2.addWidget(QLabel("아이템 레벨"))
        row2.addWidget(self.lv_min)
        row2.addWidget(QLabel("~"))
        row2.addWidget(self.lv_max)

        # ③ 태그 칩
        self.tag_box = QWidget()
        self.tag_flow = FlowLayout(self.tag_box, spacing=4)
        reset = QPushButton("필터 초기화")
        reset.clicked.connect(self.reset_filters)
        row3 = QHBoxLayout()
        row3.addWidget(self.tag_box, 1)
        row3.addWidget(reset, 0, Qt.AlignTop)

        # ④ 옵션 트리 (좌: 접두어 / 우: 접미어)
        self.prefix_tree, self.suffix_tree = ModTree(), ModTree()
        self.prefix_box = Section("기본 접두어")
        self.suffix_box = Section("기본 접미어")
        for box, tree in ((self.prefix_box, self.prefix_tree), (self.suffix_box, self.suffix_tree)):
            QVBoxLayout(box.body).setContentsMargins(0, 0, 0, 0)
            box.body.layout().addWidget(tree)
            box.setMinimumWidth(320)
            tree.tierClicked.connect(self._on_tier_clicked)
            tree.fractureClicked.connect(self._on_fracture_clicked)
        trees = QHBoxLayout()
        trees.setSpacing(8)
        trees.addWidget(self.prefix_box, 1)
        trees.addWidget(self.suffix_box, 1)
        self.trees_widget = QWidget()
        self.trees_widget.setLayout(trees)
        trees.setContentsMargins(0, 0, 0, 0)

        self.empty = QWidget()
        empty_label = QLabel("조건에 맞는 옵션이 없습니다")
        empty_label.setObjectName("Hint")
        empty_reset = QPushButton("필터 초기화")
        empty_reset.clicked.connect(self.reset_filters)
        el = QVBoxLayout(self.empty)
        el.addStretch()
        el.addWidget(empty_label, 0, Qt.AlignHCenter)
        el.addWidget(empty_reset, 0, Qt.AlignHCenter)
        el.addStretch()
        self.tree_stack = QStackedWidget()
        self.tree_stack.addWidget(self.trees_widget)
        self.tree_stack.addWidget(self.empty)

        # ⑤ 선택 바구니
        self.basket = QListWidget()
        self.basket.setObjectName("Basket")
        self.basket.setSelectionMode(QListWidget.NoSelection)
        self.basket.setFocusPolicy(Qt.NoFocus)
        self.basket_hint = QLabel("티어를 클릭해서 옵션을 추가하세요")
        self.basket_hint.setObjectName("Hint")
        self.basket_section = Section("선택한 옵션")
        bl = QVBoxLayout(self.basket_section.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(self.basket_hint)
        bl.addWidget(self.basket)
        self.chance_label = QLabel()
        self.chance_label.setObjectName("ChanceSummary")
        self.chance_label.setWordWrap(True)
        self.chance_label.setToolTip(
            "장비의 모든 접두어·접미어 티어가 가중치만큼 들어 있는 주머니에서 옵션 1개를 뽑는다고 보고 계산합니다.\n"
            "아이템 레벨(필터의 최대값)보다 높은 티어와 분열된 옵션 계열은 주머니에서 뺍니다.\n"
            "예상 카오스 오브 = 카오스 오브 1개당 옵션 1개를 새로 뽑는다고 볼 때의 평균 개수(1 ÷ 확률)와\n"
            "90% 확률로 그 안에 나오는 개수입니다.\n"
            "가중치는 PoE2DB의 추정값이라 실제 게임 확률과 다를 수 있습니다.")
        bl.addWidget(self.chance_label)

        # ⑥ 결과
        self.preview = QLineEdit()
        self.preview.setObjectName("RegexPreview")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("미리보기")
        self.length = QLabel()
        self.length.setObjectName("Hint")
        self.status = QLabel("")
        self.status.setObjectName("Hint")
        send = QPushButton("즐겨찾기에 추가")
        send.setToolTip("선택한 옵션을 하나씩 즐겨찾기 탭에 추가합니다\n(같은 정규식이 이미 있으면 건너뜀)")
        send.clicked.connect(self._add_favorites)
        copy = QPushButton("복사")
        copy.setObjectName("Primary")
        copy.setToolTip(COPY_TOOLTIP)
        copy.clicked.connect(self._copy)
        clear = QPushButton("모두 해제")
        clear.clicked.connect(self._clear_picks)
        row6 = QHBoxLayout()
        row6.addWidget(self.length)
        row6.addWidget(self.status, 1)
        row6.addWidget(clear)
        row6.addWidget(send)
        row6.addWidget(copy)

        # ⑦ 출처
        self.source = QLabel()
        self.source.setObjectName("Hint")

        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.addLayout(row1)
        layout.addLayout(row2)
        layout.addLayout(row3)
        layout.addWidget(self.tree_stack, 1)
        layout.addWidget(self.basket_section)
        layout.addWidget(self.preview)
        layout.addLayout(row6)
        layout.addWidget(self.source)
        self._update_source()
        return w

    # ================================================================ 장비 선택
    def _on_group_changed(self, group: str) -> None:
        if self._mods is not None and self._mods.item_class.group == group:
            return
        first = next((c for c in self._classes if c.group == group), None)
        if first is not None:
            self._select_class(first.slug)

    def _rebuild_variants(self, group: str, slug: str) -> None:
        for btn in self.variant_group.buttons():
            self.variant_group.removeButton(btn)
        self.variant_flow.clear()
        self._variant_slugs = [c.slug for c in self._classes if c.group == group]
        variants = [c for c in self._classes if c.group == group]
        for i, c in enumerate(variants):
            btn = QPushButton(variant_label(c))
            btn.setObjectName("Chip")
            btn.setCheckable(True)
            btn.setChecked(c.slug == slug)
            btn.setToolTip(c.name)
            self.variant_group.addButton(btn, i)
            self.variant_flow.addWidget(btn)
        self.variant_box.setVisible(len(variants) > 1)

    def _select_class(self, slug: str) -> None:
        try:
            mods = load_class(slug)
        except ModDataError as exc:
            log.warning("장비 데이터 로드 실패: %s", exc)
            self.status.setText(f"⚠ {exc}")
            return
        self._mods = mods
        group = mods.item_class.group
        if self.group_combo.currentText() != group:
            self.group_combo.blockSignals(True)
            self.group_combo.setCurrentText(group)
            self.group_combo.blockSignals(False)
        self._rebuild_variants(group, slug)
        if self.config.db_slug != slug:
            self.config.db_slug = slug
            self.changed.emit()
        self._tags &= set(mods.tags())
        self._rebuild_tag_chips()
        self._refresh_trees()
        self._refresh_basket()

    # ================================================================ 필터
    def _rebuild_tag_chips(self) -> None:
        self.tag_flow.clear()
        for tag in self._mods.tags():
            chip = QPushButton(tag_label(tag))
            chip.setObjectName("Chip")
            chip.setCheckable(True)
            chip.setChecked(tag in self._tags)
            chip.setProperty("element", tag if tag in ("fire", "cold", "lightning", "chaos") else "")
            chip.toggled.connect(lambda on, t=tag: self._on_tag_toggled(t, on))
            self.tag_flow.addWidget(chip)

    def _on_tag_toggled(self, tag: str, on: bool) -> None:
        (self._tags.add if on else self._tags.discard)(tag)
        self._refresh_trees()

    def reset_filters(self) -> None:
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        for spin, value in ((self.lv_min, 1), (self.lv_max, 100)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self._tags.clear()
        if self._mods is not None:
            self._rebuild_tag_chips()
        self._refresh_trees()
        self._refresh_basket()  # 아이템 레벨이 바뀌었을 수 있음 → 확률 다시 계산

    def _filtered(self, families: list[Family]) -> list:
        query = _norm(self.search.text())
        lo, hi = self.lv_min.value(), self.lv_max.value()
        rows = []
        for f in families:
            if self._tags and not self._tags <= f.tags:
                continue
            if query and query not in _norm(f.template) and not any(
                    query in _norm(" ".join(t.text)) for t in f.tiers):
                continue
            tiers = [t for t in f.tiers if lo <= t.level <= hi]
            if tiers:
                rows.append((f, tiers))
        return rows

    def _refresh_trees(self) -> None:
        if self._mods is None:
            return
        picks = self._picks_map()
        total = 0
        for tree, box, fams, title in ((self.prefix_tree, self.prefix_box, self._mods.prefix, "기본 접두어"),
                                       (self.suffix_tree, self.suffix_box, self._mods.suffix, "기본 접미어")):
            rows = self._filtered(fams)
            total += len(rows)
            expanded = tree.expanded_keys()
            tree.picks = picks
            tree.fractured_key = self._fractured_key()
            tree.set_content(rows, expanded)
            box.title.setText(f"{title}  {len(rows)}")
        self.tree_stack.setCurrentIndex(0 if total else 1)

    # ================================================================ 분열
    def _fractured_key(self) -> str | None:
        if self._mods is None:
            return None
        key = self.config.db_fractured.get(self._mods.item_class.slug)
        return key if key and self._mods.family(key) is not None else None

    def _on_fracture_clicked(self, key: str) -> None:
        """장비당 분열은 최대 1개: 같은 계열을 다시 누르면 해제, 다른 계열을 누르면 그쪽으로 이동."""
        slug = self._mods.item_class.slug
        if self.config.db_fractured.get(slug) == key:
            del self.config.db_fractured[slug]
        else:
            self.config.db_fractured[slug] = key
        fractured = self._fractured_key()
        for tree in (self.prefix_tree, self.suffix_tree):
            tree.fractured_key = fractured
            tree.refresh()
        self._refresh_basket()
        self.changed.emit()

    # ================================================================ 선택 바구니
    def _current_picks(self) -> list[dict]:
        slug = self._mods.item_class.slug if self._mods else None
        return [p for p in self.config.db_picks if p.get("slug") == slug]

    def _picks_map(self) -> dict[str, int]:
        return {p["key"]: int(p["min_tier"]) for p in self._current_picks()}

    def _on_tier_clicked(self, key: str, tier: int) -> None:
        slug = self._mods.item_class.slug
        existing = next((p for p in self.config.db_picks if p.get("slug") == slug and p.get("key") == key), None)
        if existing is None:
            self.config.db_picks.append({"slug": slug, "key": key, "min_tier": tier})
        elif int(existing["min_tier"]) == tier:
            self.config.db_picks.remove(existing)  # 같은 티어 다시 클릭 = 해제
        else:
            existing["min_tier"] = tier  # 같은 계열은 최소 티어만 변경
        self._after_picks_changed()
        if self.config.auto_copy:
            text = self._copy_text()
            QGuiApplication.clipboard().setText(text)
            self._flash("자동 복사됨 ✔" if text else "")

    def _remove_pick(self, key: str) -> None:
        slug = self._mods.item_class.slug
        self.config.db_picks[:] = [p for p in self.config.db_picks
                                   if not (p.get("slug") == slug and p.get("key") == key)]
        self._after_picks_changed()

    def _clear_picks(self) -> None:
        slug = self._mods.item_class.slug if self._mods else None
        self.config.db_picks[:] = [p for p in self.config.db_picks if p.get("slug") != slug]
        self._after_picks_changed()

    def _after_picks_changed(self) -> None:
        picks = self._picks_map()
        for tree in (self.prefix_tree, self.suffix_tree):
            tree.picks = picks
            tree.refresh()
        self._refresh_basket()
        self.changed.emit()

    def _result(self, family: Family, min_tier: int) -> BuildResult:
        key = (self._mods.item_class.slug, family.key, min_tier)
        if key not in self._results:
            self._results[key] = build(family, min_tier, self._mods)
        return self._results[key]

    def _picked(self) -> list[tuple[Family, int, BuildResult]]:
        out = []
        for p in self._current_picks():
            family = self._mods.family(p["key"])
            if family is not None:
                tier = int(p["min_tier"])
                out.append((family, tier, self._result(family, tier)))
        return out

    def _patterns(self) -> list[str]:
        return [r.pattern for _f, _t, r in self._picked()]

    def _refresh_basket(self) -> None:
        if self._mods is None:
            return
        self.basket.clear()
        stale = []
        bag, picked = chances(self._mods, self._picks_map(), self.lv_max.value(), self._fractured_key())
        by_key = {c.family.key: c for c in picked}
        for p in self._current_picks():
            family = self._mods.family(p["key"])
            if family is None:  # 데이터가 바뀌어 사라진 계열
                stale.append(p)
                continue
            row = BasketRow(family, int(p["min_tier"]), self._result(family, int(p["min_tier"])),
                            by_key.get(family.key))
            row.removed.connect(self._remove_pick)
            item = QListWidgetItem()
            item.setSizeHint(row.sizeHint())
            self.basket.addItem(item)
            self.basket.setItemWidget(item, row)
        for p in stale:
            self.config.db_picks.remove(p)
        has = self.basket.count() > 0
        rows_h = sum(self.basket.sizeHintForRow(i) for i in range(self.basket.count()))
        self.basket.setFixedHeight(min(150, max(34, rows_h + 4)))  # 항목 수에 맞춰 높이 조절
        self.basket.setVisible(has)
        self.basket_hint.setVisible(not has)
        self.basket_section.title.setText(f"선택한 옵션  {self.basket.count()}")
        self._update_chances(bag, picked)
        self._update_preview()

    def _update_chances(self, bag, picked: list[PickChance]) -> None:
        live = [c for c in picked if not c.fractured]
        p = any_of(live)
        if not live or p <= 0:
            self.chance_label.setVisible(False)
            return
        label = "선택한 옵션 중 하나가 나올 확률" if len(live) > 1 else "선택한 옵션이 나올 확률"
        self.chance_label.setText(f"{label}  {format_chance(p)}\n"
                                  f"예상 카오스 오브  평균 약 {expected_tries(p):,.0f}개  ·  "
                                  f"90% 확률로 {tries_for(p, 0.9):,}개 이내")
        self.chance_label.setVisible(True)

    # ================================================================ 결과
    def _copy_text(self) -> str:
        text = join_patterns(self._patterns())
        return quote_for_search(text) if self.config.quote_on_copy else text

    def _update_preview(self) -> None:
        text = self._copy_text()
        self.preview.setText(text)
        limit = self.config.search_max_len
        over = len(text) > limit
        self.length.setText(f"{len(text)} / {limit} 자" + ("  ⚠ 제한 초과" if over else ""))
        self.length.setStyleSheet("color: #e0604a;" if over else "")

    def refresh_settings(self) -> None:
        """설정 탭에서 따옴표/글자 제한이 바뀌었을 때."""
        if self._mods is None:
            return
        self._update_preview()

    def show_message(self, text: str) -> None:
        self._flash(text)

    def _flash(self, text: str) -> None:
        self.status.setText(text)
        QTimer.singleShot(2500, lambda: self.status.text() == text and self.status.setText(""))

    def _add_favorites(self) -> None:
        picked = self._picked()
        if not picked:
            self._flash("추가할 옵션이 없습니다")
            return
        item = display_name(self._mods.item_class)
        favs =[RegexFavorite(name=f"{item} · {f.template.replace('|', ' / ')} · T{tier} 이상", pattern=r.pattern)
                for f, tier, r in picked if r.pattern]
        self.addFavorites.emit(favs)

    def _copy(self) -> None:
        text = self._copy_text()
        if not text:
            self._flash("복사할 내용이 없습니다")
            return
        QGuiApplication.clipboard().setText(text)
        self._flash(self.paste_handler() if self.paste_handler else "복사됨 ✔")

    def _update_source(self) -> None:
        if self._info is None:
            return
        stale = " · 갱신 권장" if self._info.is_stale() else ""
        self.source.setText(f"데이터: PoE2DB · CC BY-NC-SA 3.0 · {self._info.fetched_date} 기준{stale}")
