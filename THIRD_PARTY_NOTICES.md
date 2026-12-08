# 출처 및 제3자 라이선스

POE2 Craft Macro는 아래 데이터와 오픈소스 소프트웨어를 사용합니다.
설치 폴더의 `_internal\licenses\` 에 각 라이브러리의 라이선스 원문이 들어 있습니다.

## 게임 관련 고지

- **Path of Exile 2**는 [Grinding Gear Games](https://www.grindinggear.com/)의 상표이자 저작물입니다.
- 이 프로그램은 Grinding Gear Games와 **관련이 없으며, 승인·후원을 받지 않은** 비공식 팬 제작 도구입니다.
- 저장소와 설치파일에는 게임 에셋(이미지·아이콘·사운드)을 포함하지 않습니다.
- 자동 반복 클릭은 게임 이용약관에 위배될 수 있으며, 사용에 따른 책임은 사용자에게 있습니다.

## 옵션 데이터

| 항목 | 내용 |
|---|---|
| 출처 | [PoE2DB](https://poe2db.tw/kr/Modifiers) (poe2db.tw) |
| 라이선스 | [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/) |
| 사용 범위 | `data/mods/` 의 장비 기본 접두어·접미어 (접사 이름, 문구, 수치, 요구 레벨, 가중치) |
| 변경 사항 | 원본을 장비 종류별 JSON으로 재구성 (`tools/build_mod_data.py`). 내용은 수정하지 않음 |
| 조건 | 비상업적 사용, 출처 표기, 재배포 시 같은 라이선스 유지 |

옵션 데이터의 가중치는 게임 파일에 없는 값으로 PoE2DB가 추정한 것입니다.

## 프로그램 자체 자산

| 파일 | 출처 |
|---|---|
| 감지 효과음 `assets/detect.wav`, 연속 제작 효과음 `assets/item_done.wav` | 프로젝트 제작자가 직접 제작 |
| 아이콘 `assets/*.ico` (오브·모루·무한 모루·룬 돋보기·책갈피·감시의 눈·물음표 책) | 프로젝트 제작자 제공 |

## 오픈소스 소프트웨어 (설치파일에 포함)

| 소프트웨어 | 버전 | 라이선스 | 소스 |
|---|---|---|---|
| Python | 3.13 | PSF License | https://www.python.org/ |
| PySide6 / Qt for Python (Qt 6) | 6.12 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| shiboken6 | 6.12 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| pynput | 1.8 | LGPL-3.0 | https://github.com/moses-palmer/pynput |
| six (pynput 의존성) | 1.17 | MIT | https://github.com/benjaminp/six |
| mss | 10.2 | MIT | https://github.com/BoboTiG/python-mss |
| NumPy | 2.5 | BSD-3-Clause 외 | https://github.com/numpy/numpy |
| PyInstaller 부트로더 | 6.22 | GPL-2.0-or-later + 부트로더 예외 조항 | https://github.com/pyinstaller/pyinstaller |

**LGPL 라이브러리(Qt/PySide6, pynput) 안내**
- 수정하지 않은 원본 라이브러리를 별도 파일(DLL·Python 모듈)로 포함하며, 정적으로 결합하지 않았습니다.
- 사용자는 설치 폴더 `_internal\` 안의 해당 라이브러리 파일을 호환되는 다른 버전으로 교체할 수 있습니다.
- 라이브러리 소스는 위 링크에서 받을 수 있습니다. LGPL-3.0 전문: https://www.gnu.org/licenses/lgpl-3.0.html

## 빌드 도구 (설치파일에 포함되지 않음)

| 도구 | 라이선스 |
|---|---|
| Inno Setup | Inno Setup License (https://jrsoftware.org/files/is/license.txt) |
| OpenCV (테스트 전용) | Apache-2.0 |
| pytest | MIT |
