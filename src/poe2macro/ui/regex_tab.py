"""정규식 즐겨찾기 탭 (J-1)."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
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


class FavoriteRow(QWidget):
    """즐겨찾기 한 줄: ✔ 이름 — 정규식 ........ [✕]
    글자 부분은 마우스 클릭을 목록으로 넘겨서 기존 '클릭 = 조합창 추가/제거'가 그대로 동작한다."""

    deleteClicked = Signal()
    HEIGHT = 32

    def __init__(self):
        super().__init__()
        self.setFixedHeight(self.HEIGHT)
        self.label = QLabel()
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.delete_btn = QPushButton("✕")
        self.delete_btn.setObjectName("IconButton")
        self.delete_btn.setFixedSize(24, 24)
        self.delete_btn.setToolTip("이 즐겨찾기 삭제")
        self.delete_btn.setCursor(Qt.PointingHandCursor)
        self.delete_btn.clicked.connect(self.deleteClicked)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 6, 0)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.delete_btn)

    def set_content(self, fav: RegexFavorite, on: bool) -> None:
        self.label.setText(f"{'✔' if on else '  '}  {fav.name}    —    {fav.pattern}")
        self.label.setStyleSheet(f"color: {'#f2d58a' if on else '#cbbf9f'};")
        self.label.setToolTip(fav.pattern)

    def mousePressEvent(self, event):  # 행 빈 곳 클릭도 목록으로 전달
        event.ignore()


COPY_TOOLTIP = ("정규식을 복사합니다.\n"
                "매크로 탭에서 '검색창 위치'를 설정해 두면 복사 후 게임 검색창을 클릭해 바로 붙여넣습니다.")


class RegexTab(QWidget):
    changed = Signal()  # 설정 저장 필요

    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        # 메인 창이 지정: 클립보드 내용을 게임 검색창에 붙여넣고 안내 문구를 돌려줌
        self.paste_handler: Callable[[], str] | None = None

        hint = QLabel("항목을 클릭하면 조합창에 추가, 다시 클릭하면 빠집니다.\n"
                      "여러 개는 '|'(OR)로 연결됩니다.")
        hint.setObjectName("Hint")

        self.list = QListWidget()
        self.list.setObjectName("FavList")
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

        copy_btn = QPushButton("복사")
        copy_btn.setObjectName("Primary")
        copy_btn.setToolTip(COPY_TOOLTIP)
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
            row = FavoriteRow()
            row.deleteClicked.connect(lambda it=item: self._delete_row(self.list.row(it)))
            item.setSizeHint(QSize(0, FavoriteRow.HEIGHT))
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
        self._refresh_marks()
        if select_row is not None and 0 <= select_row < self.list.count():
            self.list.setCurrentRow(select_row)

    def _refresh_marks(self):
        text = self.compose.text() if hasattr(self, "compose") else self.config.composed_regex
        for i in range(self.list.count()):
            item = self.list.item(i)
            fav: RegexFavorite = item.data(Qt.UserRole)
            row = self.list.itemWidget(item)
            if isinstance(row, FavoriteRow):
                row.set_content(fav, regex_compose.contains(text, fav.pattern))

    def _on_item_clicked(self, item: QListWidgetItem):
        fav: RegexFavorite = item.data(Qt.UserRole)
        self.compose.setText(regex_compose.toggle(self.compose.text(), fav.pattern))
        if self.config.auto_copy:
            text = self.copy_text()
            QGuiApplication.clipboard().setText(text)
            self._flash("자동 복사됨 ✔" if text else "")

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
        self._delete_row(self.list.currentRow())

    def _delete_row(self, row: int):
        """삭제 버튼·행의 ✕ 공통. 설정 '삭제 전 확인'이 켜져 있으면 묻고 삭제."""
        if not 0 <= row < len(self.config.favorites):
            return
        fav = self.config.favorites[row]
        if self.config.confirm_delete and QMessageBox.question(
                self, "삭제", f"'{fav.name}' 을(를) 삭제할까요?") != QMessageBox.Yes:
            return
        del self.config.favorites[row]
        self._reload(min(row, len(self.config.favorites) - 1))
        self.changed.emit()
        self._flash(f"'{fav.name}' 삭제됨")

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
        text = self.copy_text()
        if not text:
            self._flash("복사할 내용이 없습니다")
            return
        QGuiApplication.clipboard().setText(text)
        self._flash(self.paste_handler() if self.paste_handler else "복사됨 ✔")

    def _flash(self, text: str):
        self.copied.setText(text)
        QTimer.singleShot(2500, lambda: self.copied.text() == text and self.copied.setText(""))
