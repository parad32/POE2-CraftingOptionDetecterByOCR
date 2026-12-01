"""정규식 즐겨찾기 탭 (J-1)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from poe2macro import regex_compose
from poe2macro.config import Config, RegexFavorite
from poe2macro.regex_builder import quote_for_search


class FavoriteDialog(QDialog):
    def __init__(self, parent=None, fav: RegexFavorite | None = None):
        super().__init__(parent)
        self.setWindowTitle("즐겨찾기 수정" if fav else "즐겨찾기 추가")
        self.setMinimumWidth(380)
        self.name = QLineEdit(fav.name if fav else "")
        self.name.setPlaceholderText("예) 최대 생명력")
        self.pattern = QLineEdit(fav.pattern if fav else "")
        self.pattern.setPlaceholderText("예) 최대 생명력")
        form = QFormLayout()
        form.addRow("이름", self.name)
        form.addRow("정규식", self.pattern)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("저장")
        buttons.button(QDialogButtonBox.Cancel).setText("취소")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _accept(self):
        if not self.pattern.text().strip():
            QMessageBox.warning(self, "입력 필요", "정규식을 입력하세요.")
            return
        self.accept()

    def value(self) -> RegexFavorite:
        pattern = self.pattern.text().strip()
        return RegexFavorite(name=self.name.text().strip() or pattern, pattern=pattern)


class RegexTab(QWidget):
    changed = Signal()  # 설정 저장 필요

    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config

        hint = QLabel("항목을 클릭하면 조합창에 추가, 다시 클릭하면 빠집니다.\n"
                      "여러 개는 '|'(OR)로 연결됩니다.")
        hint.setObjectName("Hint")

        self.list = QListWidget()
        self.list.itemClicked.connect(self._on_item_clicked)
        self.list.itemDoubleClicked.connect(lambda _i: self._edit())

        add_btn = QPushButton("추가")
        edit_btn = QPushButton("수정")
        del_btn = QPushButton("삭제")
        up_btn = QPushButton("▲")
        down_btn = QPushButton("▼")
        for b in (up_btn, down_btn):
            b.setFixedWidth(36)
        add_btn.clicked.connect(self._add)
        edit_btn.clicked.connect(self._edit)
        del_btn.clicked.connect(self._delete)
        up_btn.clicked.connect(lambda: self._move(-1))
        down_btn.clicked.connect(lambda: self._move(1))
        list_buttons = QHBoxLayout()
        for b in (add_btn, edit_btn, del_btn):
            list_buttons.addWidget(b)
        list_buttons.addStretch()
        list_buttons.addWidget(up_btn)
        list_buttons.addWidget(down_btn)

        compose_label = QLabel("검색창에 넣을 정규식")
        compose_label.setObjectName("Muted")
        self.compose = QLineEdit(config.composed_regex)
        self.compose.setPlaceholderText("즐겨찾기를 클릭하거나 직접 입력")
        self.compose.textChanged.connect(self._on_compose_changed)
        self.length = QLabel()
        self.length.setObjectName("Hint")

        copy_btn = QPushButton("📋  복사")
        copy_btn.setObjectName("Primary")
        copy_btn.clicked.connect(self._copy)
        clear_btn = QPushButton("지우기")
        clear_btn.clicked.connect(lambda: self.compose.setText(""))
        self.copied = QLabel("")
        self.copied.setObjectName("Hint")
        compose_buttons = QHBoxLayout()
        compose_buttons.addWidget(clear_btn)
        compose_buttons.addWidget(self.copied)
        compose_buttons.addStretch()
        compose_buttons.addWidget(copy_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.list, 1)
        layout.addLayout(list_buttons)
        layout.addSpacing(8)
        layout.addWidget(compose_label)
        layout.addWidget(self.compose)
        layout.addWidget(self.length)
        layout.addLayout(compose_buttons)

        self._reload()
        self._on_compose_changed(self.compose.text())

    # ---- 목록 ----
    def _reload(self, select_row: int | None = None):
        self.list.clear()
        for fav in self.config.favorites:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, fav)
            self.list.addItem(item)
        self._refresh_marks()
        if select_row is not None and 0 <= select_row < self.list.count():
            self.list.setCurrentRow(select_row)

    def _refresh_marks(self):
        text = self.compose.text() if hasattr(self, "compose") else self.config.composed_regex
        for i in range(self.list.count()):
            item = self.list.item(i)
            fav: RegexFavorite = item.data(Qt.UserRole)
            on = regex_compose.contains(text, fav.pattern)
            item.setText(f"{'✔' if on else '  '}  {fav.name}    —    {fav.pattern}")
            item.setForeground(QColor("#f2d58a") if on else QColor("#cbbf9f"))

    def _on_item_clicked(self, item: QListWidgetItem):
        fav: RegexFavorite = item.data(Qt.UserRole)
        self.compose.setText(regex_compose.toggle(self.compose.text(), fav.pattern))

    def _add(self):
        dlg = FavoriteDialog(self)
        if dlg.exec():
            self.config.favorites.append(dlg.value())
            self._reload(len(self.config.favorites) - 1)
            self.changed.emit()

    def _edit(self):
        row = self.list.currentRow()
        if row < 0:
            return
        dlg = FavoriteDialog(self, self.config.favorites[row])
        if dlg.exec():
            self.config.favorites[row] = dlg.value()
            self._reload(row)
            self.changed.emit()

    def _delete(self):
        row = self.list.currentRow()
        if row < 0:
            return
        fav = self.config.favorites[row]
        if QMessageBox.question(self, "삭제", f"'{fav.name}' 을(를) 삭제할까요?") == QMessageBox.Yes:
            del self.config.favorites[row]
            self._reload(min(row, len(self.config.favorites) - 1))
            self.changed.emit()

    def _move(self, delta: int):
        row = self.list.currentRow()
        new = row + delta
        favs = self.config.favorites
        if row < 0 or not 0 <= new < len(favs):
            return
        favs[row], favs[new] = favs[new], favs[row]
        self._reload(new)
        self.changed.emit()

    # ---- 조합창 ----
    def add_favorites(self, favs: list[RegexFavorite]) -> tuple[int, int]:
        """옵션 DB 탭에서 보낸 항목을 즐겨찾기 끝에 추가. 같은 정규식이 이미 있으면 건너뜀.
        반환: (추가 수, 건너뜀 수)"""
        existing = {f.pattern for f in self.config.favorites}
        added = 0
        for fav in favs:
            if fav.pattern in existing:
                continue
            self.config.favorites.append(fav)
            existing.add(fav.pattern)
            added += 1
        if added:
            self._reload(len(self.config.favorites) - 1)
            self.changed.emit()
        return added, len(favs) - added

    def copy_text(self) -> str:
        text = self.compose.text()
        return quote_for_search(text) if self.config.quote_on_copy else text.strip()

    def _on_compose_changed(self, text: str):
        self.config.composed_regex = text
        limit = self.config.search_max_len
        n = len(self.copy_text())
        over = n > limit
        self.length.setText(f"{n} / {limit} 자" + ("   ⚠ 게임 검색창 제한 초과" if over else ""))
        self.length.setStyleSheet("color: #e0604a;" if over else "")
        self._refresh_marks()
        self.changed.emit()

    def refresh_limit(self):
        self._on_compose_changed(self.compose.text())

    def _copy(self):
        QGuiApplication.clipboard().setText(self.copy_text())
        self.copied.setText("복사됨 ✔")
        QTimer.singleShot(1500, lambda: self.copied.setText(""))
