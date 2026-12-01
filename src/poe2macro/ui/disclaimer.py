"""최초 실행 시 계정 제재 위험 고지."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

TEXT = (
    "<p><b>이 프로그램은 자동 반복 클릭 매크로입니다.</b></p>"
    "<p>Path of Exile 2 이용약관은 키 입력 1회당 하나의 서버 행동만 허용합니다. "
    "자동 반복 클릭은 이 규칙에 위배될 수 있으며, "
    "<span style='color:#e0604a'><b>계정 정지 등 제재를 받을 수 있습니다.</b></span></p>"
    "<p>이 프로그램의 사용으로 인한 모든 결과(계정 제재, 화폐 손실 등)는 "
    "전적으로 사용자 본인의 책임입니다.</p>"
)


class DisclaimerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("사용 전 고지")
        self.setModal(True)
        self.setMinimumWidth(440)

        title = QLabel("⚠ 사용 전 반드시 읽어주세요")
        title.setObjectName("Title")
        body = QLabel(TEXT)
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)

        self.agree = QCheckBox("위 내용을 이해했으며, 모든 책임은 본인에게 있음에 동의합니다.")
        ok = QPushButton("동의하고 시작")
        ok.setObjectName("Primary")
        ok.setEnabled(False)
        quit_btn = QPushButton("종료")
        self.agree.toggled.connect(ok.setEnabled)
        ok.clicked.connect(self.accept)
        quit_btn.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addWidget(quit_btn)
        buttons.addStretch()
        buttons.addWidget(ok)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(body)
        layout.addSpacing(6)
        layout.addWidget(self.agree)
        layout.addSpacing(6)
        layout.addLayout(buttons)
