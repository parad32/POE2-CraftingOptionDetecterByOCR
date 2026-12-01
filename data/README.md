# 옵션 데이터

장비류의 기본(normal) 접두어·접미어 데이터입니다. 플라스크, 유물, 서판, 경로석은 포함하지 않습니다.

## 만드는 방법

```bash
# 1. poe2db에서 원본 받기 (60개 장비 종류, 약 1.5분)
python tools/fetch_poe2db_mods.py            # -> data/raw/poe2db_mods_kr_raw.json

# 2. 장비 종류별 파일로 나누기
python tools/build_mod_data.py data/raw/poe2db_mods_kr_raw.json   # -> data/mods/
```

## 파일 구성

| 경로 | 내용 |
|---|---|
| `raw/poe2db_mods_kr_raw.json` | 받은 원본 그대로 (고유 옵션 사전 + 장비 종류별 옵션 ID·가중치) |
| `mods/index.json` | 장비 종류 목록과 접두/접미 계열 수 |
| `mods/mods.json` | 고유 옵션 전체 사전 |
| `mods/by_class/<slug>.json` | 장비 종류별 접두어·접미어. 계열별로 묶고 T1(최고 티어)부터 정렬 |

## 주의

- 가중치(weight)는 게임 파일에 없어서 poe2db가 추정한 값입니다.
- 티어 번호는 장비 종류마다 다시 매깁니다. 같은 옵션도 장비에 따라 T1이 다를 수 있습니다.
- 리그가 바뀌면 다시 받으세요.

## 출처와 라이선스

데이터 출처는 [PoE2DB](https://poe2db.tw/kr/Modifiers)이며 [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/) 라이선스를 따릅니다.
이 폴더의 데이터는 비상업적으로만 사용할 수 있고, 재배포할 때는 같은 라이선스와 출처 표기를 유지해야 합니다.
