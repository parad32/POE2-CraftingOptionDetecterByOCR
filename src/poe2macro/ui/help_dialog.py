"""상단 책 아이콘 → 지금 보고 있는 탭의 사용법."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout, QWidget


def images_dir() -> Path:
    """설치본: _internal/docs/images, 개발 중: 저장소 docs/images."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
    return base / "docs" / "images"


CSS = """
<style>
body { color: #e6dcc0; font-size: 10pt; }
h2 { color: #e0cc86; margin: 0 0 6px 0; }
h3 { color: #c8a050; margin: 14px 0 4px 0; }
.key { color: #fff0c4; font-weight: bold; }
.dim { color: #8b8257; }
.warn { color: #e0a060; }
td { padding: 2px 8px 2px 0; vertical-align: top; }
li { margin-bottom: 3px; }
</style>
"""


IMAGE_WIDTHS: dict[str, int] = {}  # 그림 이름 → 표시 너비 (HTML 생성 시 기록)


def _img(name: str, width: int) -> str:
    if not (images_dir() / name).exists():
        return ""
    IMAGE_WIDTHS[name] = width
    return f'<p align="center"><img src="help:{name}"></p>'


def _macro(start: str, region: str, stop: str) -> str:
    return f"""
<h2>매크로 — 옵션이 나올 때까지 자동 클릭</h2>
<p>화폐를 든 채 <span class="key">Shift + 클릭</span>을 반복하다가, 원하는 옵션이 나와
아이템 테두리가 빛나면 <b>즉시 멈춥니다</b>.</p>

<h3>1. 검색어 넣기</h3>
<p>게임 보관함 아래 <b>아이템 강조하기</b> 검색창에 원하는 옵션의 정규식을 넣습니다.
옵션 DB·즐겨찾기 탭에서 만들 수 있습니다.</p>

<h3>2. 감지 영역 설정 (<span class="key">{region}</span>)</h3>
<p>제작대 아이템 칸의 <b>아래쪽 테두리 선</b>에 걸치도록 얇은 박스를 한 번 드래그합니다.
선 위·아래로 조금씩만 걸치고, 아이템 그림은 넣지 마세요.
옵션이 일치하면 이 선이 계속 밝게 빛나고, 프로그램은 그 밝기를 측정합니다.
조금 어긋나면 <b>감지 영역</b> 박스 오른쪽 <b>▲▼◀▶</b>로 1px씩 옮기세요.</p>
{_img("line_region.png", 620)}

<h3>3. 기준값 측정 (필수)</h3>
<ul>
<li><b>미점등 기준 측정</b>: 옵션이 없는 상태에서 누르고, 3초 안에 화폐를 든 채 마우스를 아이템 위에 올려두세요.
3초 동안 여러 번 측정해 가장 밝은 값을 기준으로 삼습니다 (화폐를 올려두면 테두리가 깜빡이기 때문).</li>
<li><b>점등 기준 측정</b> (권장): 옵션이 나온 상태에서 측정하면 판정이 더 정확해집니다.</li>
<li><b>감지 진단</b>: 3초 동안 값을 재서 최소·평균·최대를 보여줍니다. 문제가 있을 때 app.log와 함께 보내주세요.</li>
</ul>
<p>미점등 기준값이 없으면 시작하지 않습니다. 영역을 다시 설정하면 기준값도 다시 측정해야 합니다.
테두리가 잠깐 밝아지는 깜빡임은 <b>점등 유지 확인</b>(기본 0.2초) 동안 계속 빛나는지 보고 걸러냅니다.</p>

<h3>4. 실행</h3>
<p>화폐를 우클릭해 들고 마우스를 아이템 위에 둔 채 <span class="key">{start}</span>.
옵션이 나오면 효과음과 함께 멈춥니다.</p>
<table>
<tr><td class="key">{start}</td><td>시작 / 정지</td></tr>
<tr><td class="key">{stop}</td><td>긴급 정지</td></tr>
</table>
<p class="dim">최대 클릭 수 도달, 마우스를 크게 움직임, {stop} 입력 시에도 멈추며, 멈출 때는 항상 Shift를 뗍니다.</p>

<h3>검색창 위치 (선택)</h3>
<p><b>검색창 위치 지정</b>을 누르고 게임 검색창을 한 번 클릭해 두면,
옵션 DB·즐겨찾기의 <b>복사</b> 버튼이 게임 검색창에 바로 붙여넣습니다.</p>
"""


def _batch(start: str, stop: str) -> str:
    return f"""
<h2>연속 제작 — 같은 아이템 여러 개를 차례로</h2>
<p>보관함의 아이템을 하나씩 제작대로 옮겨 원하는 옵션이 나올 때까지 카오스 오브를 쓰고,
원래 칸에 되돌려놓은 뒤 다음 아이템으로 넘어갑니다.</p>
{_img("batch_flow.png", 650)}

<h3>준비</h3>
<ol>
<li><b>매크로 탭</b>: 제작대에 아이템을 하나 올려 두고 감지 영역·기준값을 맞춥니다. 검색창에 정규식을 넣어 둡니다.</li>
<li><b>보관함 정리</b>: 아이템을 12×12 보관함의 <b>왼쪽 위부터 세로 방향으로 빈틈없이</b> 채워 둡니다.</li>
<li><b>격자 영역 지정</b>: 보관함 12×12 칸 전체를 드래그 → <b>세부조정</b>(▲▼◀▶ 이동, 크기 +/−)으로 게임 화면의 격자선을 칸에 맞춥니다.</li>
<li><b>아이템 크기</b>: 가로 2 × 세로 4 칸에서 아이템이 차지하는 마지막 칸을 클릭합니다. 미리보기에 처리 순서가 번호로 나옵니다.</li>
<li><b>좌표 5개</b>: 각 행의 <b>지정</b>을 누르고 게임 화면에서 그 위치를 클릭합니다.</li>
</ol>
<table>
<tr><td class="key">① 화폐 탭 위치</td><td>제작대가 있는 화폐 탭으로 전환하는 탭 버튼</td></tr>
<tr><td class="key">② 화폐탭 제작대</td><td>화폐 탭 제작대의 아이템 칸 (감지 영역이 있는 칸)</td></tr>
<tr><td class="key">③ 카오스 오브</td><td>카오스 오브가 있는 칸</td></tr>
<tr><td class="key">④ 인벤토리 첫 칸</td><td>완성품을 잠시 둘 <b>비어 있는</b> 인벤토리 첫 칸</td></tr>
<tr><td class="key">⑤ 보관함 탭</td><td>12×12 아이템 보관함으로 돌아오는 버튼</td></tr>
</table>

<h3>실행</h3>
<ol>
<li>아이템 개수(▲▼ 1개씩), 카오스 사용 한도(▲▼ 100개씩), 단계 대기를 정합니다.</li>
<li><b>아이템 보관함</b>을 연 상태에서 <span class="key">{start}</span> → 확인 창이 뜨면 <span class="key">{start}</span> 키를 한 번 더 누릅니다.</li>
</ol>
<p class="warn">⚠ 반드시 화폐 보관함이 아닌, 제작할 아이템이 있는 보관함에서 시작하세요.</p>
<ul>
<li>이미 옵션이 있는 아이템은 카오스를 쓰지 않고 바로 되돌려놓습니다.</li>
<li>아이템 하나가 완성될 때마다 효과음, 모두 끝나면 성공음이 납니다.</li>
<li>카오스 한도에 닿으면 진행 중이던 아이템을 <b>제작대에 둔 채</b> 멈춥니다.</li>
<li><span class="key">{stop}</span>, 마우스를 크게 움직이면 즉시 멈춥니다.</li>
</ul>
<p class="dim">처음에는 아이템 2~3개, 카오스 한도를 작게 잡고 확인하세요. 아이템을 놓치면 단계 대기를 늘리세요.</p>
"""


DB = """
<h2>옵션 DB — 클릭으로 검색어 만들기</h2>
<p>정규식을 직접 쓰지 않고 <b>장비 → 옵션 → 티어</b>를 클릭해 검색어를 만듭니다.</p>
<ol>
<li><b>장비 선택</b>: 왼쪽 위에서 장비 그룹을 고르고, 옆 버튼으로 종류를 고릅니다.</li>
<li><b>필터</b>: 옵션 문구 검색, 아이템 레벨 범위, 태그 버튼(여러 개면 모두 가진 옵션만)으로 좁힙니다.</li>
<li><b>옵션 클릭</b>: 티어 목록이 펼쳐집니다 (접사 이름 · 수치 · 요구 레벨 · 가중치).</li>
<li><b>티어 클릭 = 그 티어 이상 선택</b>: T2를 누르면 T1~T2가 금색으로 선택됩니다. 다시 누르면 해제.</li>
<li><b>선택한 옵션</b>에 만들어진 검색어와 <b>나올 확률</b>이 표시됩니다. ✕로 개별 해제, <b>모두 해제</b>로 전체 해제.</li>
<li><b>분열</b>: 아이템에 분열(고정)된 옵션이 있으면 그 옵션 줄의 <b>분열</b> 버튼을 누르세요. 장비마다 1개, 다시 누르면 해제.</li>
</ol>
<table>
<tr><td class="key">복사</td><td>검색어 복사 (검색창 위치가 있으면 게임 검색창에 바로 붙여넣기)</td></tr>
<tr><td class="key">즐겨찾기에 추가</td><td>선택한 옵션을 하나씩 즐겨찾기에 저장</td></tr>
</table>
<h3>알아두기</h3>
<ul>
<li>검색어는 각 티어의 <b>접사 이름</b>입니다. 예) 목걸이 정신력 T2 이상 = <span class="key">여백작의|여후작의</span></li>
<li>옵션 줄 오른쪽 배지: <span style="color:#cfe8c6">티어 수</span> · <span style="color:#f0c8c0">최고 티어 요구 레벨</span> · <span class="dim">T1 가중치</span></li>
<li>확률 = 선택한 티어들의 가중치 합 ÷ 장비 전체 가중치 합 (옵션 1개 뽑기 기준). 예상 카오스 오브는 평균(1 ÷ 확률)과 90% 확률로 그 안에 나오는 개수입니다. 분열된 옵션은 모든 티어를, 아이템 레벨 최대값보다 높은 티어는 전체에서 뺍니다. 가중치는 PoE2DB 추정값입니다.</li>
<li>⚠ 표시는 접사 이름이 다른 옵션에도 들어 있어 함께 강조될 수 있다는 뜻입니다.</li>
</ul>
"""

FAVORITES = """
<h2>즐겨찾기 — 자주 쓰는 검색어</h2>
<ul>
<li><b>항목 클릭</b>: 아래 입력칸에 추가, 다시 누르면 빠집니다. 여러 개는 <span class="key">|</span>(또는)로 이어지고 자동 복사됩니다.</li>
<li><b>✕</b>: 항목 삭제 (설정에서 확인 없이 바로 삭제하도록 바꿀 수 있음)</li>
<li><b>추가 / 수정 / 삭제 / ▲▼</b>: 직접 관리. 더블클릭으로도 수정됩니다.</li>
<li><b>복사</b>: 입력칸의 검색어 복사 (검색창 위치가 있으면 게임에 바로 붙여넣기)</li>
<li>글자 수가 검색창 제한을 넘으면 빨간색으로 경고합니다.</li>
</ul>
<h3>따옴표가 붙는 이유</h3>
<p>게임 검색창은 공백으로 검색어를 나누고, 나뉜 조각이 <b>모두</b> 있어야 강조합니다.
그래서 공백이 있는 검색어는 복사할 때 전체를 <span class="key">"…"</span>로 감쌉니다.</p>
<p class="dim">예) 여백작의|여후작의 → 그대로,  여백작의|빛을 뿜는 → "여백작의|빛을 뿜는"</p>
"""

SETTINGS = """
<h2>설정</h2>
<table>
<tr><td class="key">단축키</td><td>시작/정지, 영역 설정, 긴급 정지 키 (게임 중에도 동작)</td></tr>
<tr><td class="key">감지 / 대기</td><td>클릭 후 화면 변화를 기다리는 최대 시간, 감지 민감도(여유분 — 작을수록 민감)</td></tr>
<tr><td class="key">안전 / 기타</td><td>마우스 이동 시 정지(허용 거리), 옵션 감지·연속 제작 효과음</td></tr>
<tr><td class="key">검색 정규식</td><td>클릭 시 자동 복사, 즐겨찾기 삭제 확인, 따옴표 감싸기, 검색창 글자 제한</td></tr>
<tr><td class="key">업데이트</td><td>현재 버전, 시작할 때 확인, 지금 확인</td></tr>
</table>
<p>설정은 바꾸는 즉시 저장됩니다.<br>
<span class="dim">위치: %APPDATA%\\POE2CraftMacro\\config.json (로그: app.log)</span></p>
<h3>게임에 입력이 안 될 때</h3>
<p>게임이나 런처가 관리자 권한으로 실행 중이면 이 프로그램도 <b>관리자 권한으로 실행</b>해야
클릭·단축키가 전달됩니다. 게임 화면은 <b>창 모드 전체화면</b>을 권장합니다.</p>
"""

TITLES = {"macro": "매크로", "batch": "연속 제작", "db": "옵션 DB", "favorites": "즐겨찾기", "settings": "설정"}


def help_html(topic: str, start: str = "F1", region: str = "F2", stop: str = "Esc") -> str:
    body = {
        "macro": lambda: _macro(start, region, stop),
        "batch": lambda: _batch(start, stop),
        "db": lambda: DB,
        "favorites": lambda: FAVORITES,
        "settings": lambda: SETTINGS,
    }[topic]()
    return CSS + body


class HelpDialog(QDialog):
    """사용법 창 (모달 아님). 탭을 바꾸면 내용도 바뀐다."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.resize(740, 780)
        self.view = QTextBrowser()
        self.view.setObjectName("HelpView")
        self.view.setOpenExternalLinks(True)
        close = QPushButton("닫기")
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.view)
        layout.addLayout(row)

    def show_topic(self, topic: str, **keys) -> None:
        self.setWindowTitle(f"사용법 — {TITLES[topic]}")
        html = help_html(topic, **keys)
        doc = self.view.document()
        for name, width in IMAGE_WIDTHS.items():  # 글자가 뭉개지지 않도록 부드럽게 미리 축소
            img = QImage(str(images_dir() / name))
            if not img.isNull():
                if img.width() > width:
                    img = img.scaledToWidth(width, Qt.SmoothTransformation)
                doc.addResource(QTextDocument.ImageResource, QUrl(f"help:{name}"), img)
        self.view.setHtml(html)
        self.view.verticalScrollBar().setValue(0)
