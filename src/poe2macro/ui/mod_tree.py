"""접두어/접미어 옵션 트리 (계열 → 티어). 커스텀 델리게이트로 배지·수치 강조를 그림."""
from __future__ import annotations

import re

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget, QTreeWidgetItem

from poe2macro.mod_data import Family, Tier, tag_label

ROLE = Qt.UserRole + 1
ROW_H = 26

C_MOD = QColor("#8888FF")  # 게임 옵션 글자색
C_VALUE = QColor("#ffffff")
C_GOLD = QColor("#f2d58a")
C_MUTED = QColor("#8b8257")
C_NAME = QColor("#c8a050")  # 접사 이름(정규식)
C_PICK_BG = QColor("#5c3d08")
C_HOVER_BG = QColor(255, 230, 170, 18)  # 반투명이라 배경색 위에 겹쳐도 구분됨
C_TIER_BG = QColor("#1c1812")  # 펼친 티어 영역 배경 (계열 행 #0a0908 과 구분)
C_TIER_EDGE = QColor("#5a4526")  # 티어 영역 왼쪽 강조선
C_OPEN_BG = QColor("#241e16")  # 펼쳐진 계열 행 배경
BADGES = (  # (배경, 글자)
    (QColor("#2f5a2f"), QColor("#cfe8c6")),  # 티어 수
    (QColor("#5a2f2f"), QColor("#f0c8c0")),  # 최고 티어 레벨
    (QColor("#2a2622"), QColor("#8b8257")),  # 가중치
)
C_FRACTURED = QColor("#A29160")  # 게임의 분열 옵션 글자색
C_FRACTURED_TEXT = QColor("#1a1408")
C_PILL_OFF = QColor("#5a4526")
RANGE_SPLIT = re.compile(r"(\([^)]*—[^)]*\)|[+-]?\d+(?:\.\d+)?)")


class ModTreeDelegate(QStyledItemDelegate):
    def __init__(self, tree: "ModTree"):
        super().__init__(tree)
        self.tree = tree

    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), ROW_H)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index) -> None:
        data = index.data(ROLE)
        if not data:
            return super().paint(p, option, index)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(2, 0, -6, 0)
        if option.state & QStyle.State_MouseOver:
            p.fillRect(option.rect, C_HOVER_BG)
        kind, family = data[0], data[1]
        picked = self.tree.picks.get(family.key)
        if kind == "family":
            self._paint_family(p, rect, family, picked)
        else:
            self._paint_tier(p, option.rect, rect, family, data[2], picked)
        p.restore()

    # ---- 계열 행: ✔ 문구 ........ [티어수][레벨][가중치]
    def _paint_family(self, p: QPainter, rect: QRect, family: Family, picked: int | None) -> None:
        fm = QFontMetrics(p.font())
        x = rect.x()
        if picked is not None:
            p.setPen(C_GOLD)
            p.drawText(QRect(x, rect.y(), 16, rect.height()), Qt.AlignVCenter, "✔")
        x += 16
        badges_w = self._paint_badges(p, rect, [str(len(family.tiers)), str(family.top_level), str(family.weight)])
        fractured = family.key == self.tree.fractured_key
        pill_w = self._paint_fracture_pill(p, rect, badges_w, family.key, fractured)
        text = family.template.replace("|", " / ")
        avail = rect.right() - badges_w - pill_w - 12 - x
        p.setPen(C_FRACTURED if fractured else (C_GOLD if picked is not None else C_MOD))
        p.drawText(QRect(x, rect.y(), avail, rect.height()), Qt.AlignVCenter,
                   fm.elidedText(text, Qt.ElideRight, avail))

    def _paint_fracture_pill(self, p: QPainter, rect: QRect, badges_w: int, key: str, on: bool) -> int:
        """배지 왼쪽의 [분열] 버튼. 클릭 영역은 트리가 기억해 두었다가 판정한다."""
        font = QFont(p.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        p.setFont(font)
        fm = QFontMetrics(font)
        w = fm.horizontalAdvance("분열") + 12
        h = fm.height() + 2
        pill = QRect(rect.right() - badges_w - 6 - w, rect.y() + (rect.height() - h) // 2, w, h)
        self.tree.fracture_rects[key] = pill
        if on:
            p.setPen(Qt.NoPen)
            p.setBrush(C_FRACTURED)
            p.drawRoundedRect(pill, 3, 3)
            p.setPen(C_FRACTURED_TEXT)
        else:
            p.setPen(QPen(C_PILL_OFF, 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(pill.adjusted(0, 0, -1, -1), 3, 3)
            p.setPen(C_MUTED)
        p.drawText(pill, Qt.AlignCenter, "분열")
        p.setFont(QFont(self.tree.font()))
        return w + 6

    def _paint_badges(self, p: QPainter, rect: QRect, texts: list[str], styles=BADGES) -> int:
        font = QFont(p.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        p.setFont(font)
        fm = QFontMetrics(font)
        x = rect.right()
        h = fm.height() + 2
        y = rect.y() + (rect.height() - h) // 2
        # 배지 너비를 자릿수 기준으로 고정 → [분열] 버튼과 배지가 행마다 같은 세로줄에 정렬됨
        mins = {0: fm.horizontalAdvance("00"), 1: fm.horizontalAdvance("00"), 2: fm.horizontalAdvance("0000")}
        for text, (bg, fg) in reversed(list(zip(texts, styles))):
            kind = BADGES.index((bg, fg)) if (bg, fg) in BADGES else 2
            w = max(fm.horizontalAdvance(text), mins[kind]) + 10
            x -= w
            badge = QRect(x, y, w, h)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(badge, 3, 3)
            p.setPen(fg)
            p.drawText(badge, Qt.AlignCenter, text)
            x -= 4
        p.setFont(QFont(self.tree.font()))
        return rect.right() - x

    # ---- 티어 행: T1  이름  문구 +(200—214)  .......  Lv80 [가중치]
    def _paint_tier(self, p: QPainter, full: QRect, rect: QRect, family: Family, tier: Tier, picked: int | None) -> None:
        in_pick = picked is not None and tier.tier <= picked
        fm = QFontMetrics(p.font())
        # 가중치 배지 (맨 오른쪽)
        weight_w = self._paint_badges(p, rect, [str(tier.weight)], styles=[BADGES[2]])
        rect = rect.adjusted(0, 0, -weight_w - 6, 0)
        x = rect.x()
        p.setPen(C_GOLD if in_pick else C_MUTED)
        p.drawText(QRect(x, rect.y(), 34, rect.height()), Qt.AlignVCenter, f"T{tier.tier}")
        x += 36
        # 접사 이름 = 검색 정규식
        name_w = min(fm.horizontalAdvance(tier.name) + 4, max(0, (rect.right() - x) // 2))
        p.setPen(C_GOLD if in_pick else C_NAME)
        p.drawText(QRect(x, rect.y(), name_w, rect.height()), Qt.AlignVCenter,
                   fm.elidedText(tier.name, Qt.ElideRight, name_w))
        x += name_w + 10
        lv = f"Lv{tier.level}"
        lv_w = fm.horizontalAdvance(lv) + 6
        p.setPen(C_GOLD if in_pick else C_MUTED)
        p.drawText(QRect(rect.right() - lv_w, rect.y(), lv_w, rect.height()), Qt.AlignVCenter | Qt.AlignRight, lv)
        limit = rect.right() - lv_w - 8
        text = " / ".join(tier.text)
        for part in RANGE_SPLIT.split(text):
            if not part:
                continue
            is_value = bool(RANGE_SPLIT.fullmatch(part))
            w = fm.horizontalAdvance(part)
            if x + w > limit:
                p.setPen(C_MUTED)
                p.drawText(QRect(x, rect.y(), max(0, limit - x), rect.height()), Qt.AlignVCenter,
                           fm.elidedText(part, Qt.ElideRight, max(0, limit - x)))
                break
            p.setPen(C_VALUE if is_value else (C_GOLD if in_pick else C_MOD))
            p.drawText(QRect(x, rect.y(), w + 2, rect.height()), Qt.AlignVCenter, part)
            x += w


class ModTree(QTreeWidget):
    tierClicked = Signal(str, int)  # family key, tier
    fractureClicked = Signal(str)  # family key

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ModTree")
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self.setMouseTracking(True)
        self.setExpandsOnDoubleClick(False)  # 한 번 클릭으로 펼침/접힘
        self.setSelectionMode(QTreeWidget.NoSelection)
        self.setFocusPolicy(Qt.NoFocus)
        self.setItemDelegate(ModTreeDelegate(self))
        self.picks: dict[str, int] = {}
        self.fractured_key: str | None = None
        self.fracture_rects: dict[str, QRect] = {}  # 계열 key → [분열] 버튼 위치 (뷰포트 좌표, 그릴 때 갱신)
        self._pill_key: str | None = None
        self.itemClicked.connect(self._on_clicked)

    def set_content(self, rows: list[tuple[Family, list[Tier]]], expanded: set[str]) -> None:
        self.clear()
        self.fracture_rects.clear()
        for family, tiers in rows:
            top = QTreeWidgetItem([family.template])
            top.setData(0, ROLE, ("family", family))
            tags = ", ".join(tag_label(t) for t in sorted(family.tags))
            top.setToolTip(0, f"{family.template.replace('|', ' / ')}\n태그: {tags}\n"
                              f"티어 {len(family.tiers)}개 · 최고 티어 Lv{family.top_level} · 가중치 {family.weight}"
                              f" (전체 티어 합 {sum(t.weight for t in family.tiers):,})\n"
                              "[분열]: 이 옵션이 분열되어 아이템에 고정된 경우 클릭 (장비당 1개, 확률 계산에서 제외)")
            for tier in tiers:
                child = QTreeWidgetItem([""])
                child.setData(0, ROLE, ("tier", family, tier))
                child.setToolTip(0, f"T{tier.tier}  정규식: {tier.name}\n{' / '.join(tier.text)}\n"
                                    f"Lv{tier.level} · 가중치 {tier.weight}\n"
                                    "클릭: 이 티어 이상 선택 / 다시 클릭: 해제")
                top.addChild(child)
            self.addTopLevelItem(top)
            top.setExpanded(family.key in expanded)

    def expanded_keys(self) -> set[str]:
        keys = set()
        for i in range(self.topLevelItemCount()):
            item = self.topLevelItem(i)
            if item.isExpanded():
                keys.add(item.data(0, ROLE)[1].key)
        return keys

    def mousePressEvent(self, event) -> None:
        self._pill_key = None
        item = self.itemAt(event.position().toPoint())
        data = item.data(0, ROLE) if item else None
        if data and data[0] == "family":
            pill = self.fracture_rects.get(data[1].key)
            if pill is not None and pill.contains(event.position().toPoint()):
                self._pill_key = data[1].key
        super().mousePressEvent(event)

    def _on_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        data = item.data(0, ROLE)
        if not data:
            return
        if data[0] == "family" and self._pill_key == data[1].key:
            self._pill_key = None
            self.fractureClicked.emit(data[1].key)  # [분열] 버튼: 펼치지 않음
            return
        if data[0] == "family":
            item.setExpanded(not item.isExpanded())
        else:
            self.tierClicked.emit(data[1].key, data[2].tier)

    def drawRow(self, painter: QPainter, option, index) -> None:
        """행 전체 너비(들여쓰기 포함)에 배경을 칠한 뒤 기본 그리기."""
        data = index.data(ROLE)
        if data:
            row = option.rect
            picked = self.picks.get(data[1].key)
            if data[0] == "tier":
                in_pick = picked is not None and data[2].tier <= picked
                if in_pick:
                    self._paint_picked_row(painter, row, first=data[2].tier == self._first_tier(index),
                                           last=data[2].tier == picked)
                else:
                    painter.fillRect(row, C_TIER_BG)
                    painter.fillRect(QRect(row.x() + 4, row.y(), 3, row.height()), C_TIER_EDGE)
            elif picked is not None:  # 선택한 티어가 있는 계열: 은은한 금빛
                g = QLinearGradient(row.topLeft(), row.topRight())
                g.setColorAt(0, QColor(138, 96, 32, 90))
                g.setColorAt(0.6, QColor(92, 61, 12, 30))
                g.setColorAt(1, QColor(0, 0, 0, 0))
                painter.fillRect(row, C_OPEN_BG if self.isExpanded(index) else QColor("#0a0908"))
                painter.fillRect(row, g)
                painter.fillRect(QRect(row.x(), row.y() + 3, 2, row.height() - 6), C_GOLD)
            elif self.isExpanded(index):
                painter.fillRect(row, C_OPEN_BG)
        super().drawRow(painter, option, index)

    def _first_tier(self, index) -> int:
        """같은 계열에서 화면에 보이는 첫 티어 번호 (선택 묶음의 윗선 위치)."""
        first = index.siblingAtRow(0).data(ROLE)
        return first[2].tier if first else 1

    @staticmethod
    def _paint_picked_row(p: QPainter, row: QRect, first: bool, last: bool) -> None:
        """선택된 티어: 아이템 크기 박스와 같은 금빛 그라데이션 + 테두리 + 하이라이트."""
        p.save()
        g = QLinearGradient(row.topLeft(), row.bottomLeft())
        g.setColorAt(0, QColor("#7a5418"))
        g.setColorAt(0.5, QColor("#5c3d0c"))
        g.setColorAt(1, QColor("#45300a"))
        p.fillRect(row, g)
        shine = QLinearGradient(row.topLeft(), row.topRight())  # 왼쪽에서 퍼지는 빛
        shine.setColorAt(0, QColor(255, 220, 140, 60))
        shine.setColorAt(0.35, QColor(255, 220, 140, 0))
        p.fillRect(row, shine)
        p.setPen(QPen(QColor(255, 236, 180, 45), 1))
        p.drawLine(row.left(), row.top(), row.right(), row.top())  # 위 하이라이트
        p.setPen(QPen(QColor(20, 12, 2, 120), 1))
        p.drawLine(row.left(), row.bottom(), row.right(), row.bottom())  # 아래 그림자
        p.setPen(QPen(QColor("#d8b060"), 1))
        if first:
            p.drawLine(row.left(), row.top(), row.right(), row.top())
        if last:
            p.drawLine(row.left(), row.bottom(), row.right(), row.bottom())
        p.fillRect(QRect(row.x() + 3, row.y(), 4, row.height()), QColor(242, 213, 138, 60))  # 발광
        p.fillRect(QRect(row.x() + 4, row.y(), 2, row.height()), QColor("#f2d58a"))
        p.restore()

    def refresh(self) -> None:
        self.viewport().update()
