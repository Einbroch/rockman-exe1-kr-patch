# 작업 소스 (도구 · 번역)

록맨 에그제 1 한글 패치를 만드는 데 쓴 빌드·검증 도구와 한국어 번역 파일입니다.
**ROM 은 들어 있지 않습니다.** 빌드하려면 본인이 가진 원본 일본판 ROM 이 필요합니다.

## 구성

| 폴더 | 내용 |
|---|---|
| `tools/` | 빌드·검증 스크립트(Python). 진입점은 `tools/build.py` |
| `translations/` | `strings.json` 원문 목록(문자열 5,783개, id `s00001`~), `text/b*.json` 한국어 번역 |
| `art/` | 타이틀 한글 로고(`title_logo_ko.png`), 작은 글자용 8×16 한글 글리프(`blitter_hangul_a.bin` 일반 / `_b.bin` 굵은 글씨, KS X 1001 순서 2,350자 × 64바이트) |

## 빌드 순서 (`tools/build.py`)

1. 원본 ROM 에 버그 수정 IPS 3개 적용
2. TextPet 으로 텍스트 아카이브 추출
3. 번역 적용 — 대사 자동 줄바꿈·페이지 나누기, 메뉴 칸 폭 검사, 메일 목록 열 맞춤
4. 쓰인 음절에 2바이트 코드 배정(선두 바이트 D0~E4), 글꼴 뱅크 생성
5. 대사 출력·블리터 훅 삽입(`tools/hooks.py`)
6. 그림 글자 단계: `pet_menu.py`, `menu_gfx.py`, `armor_gfx.py`, `title_gfx.py`, `custom_gfx.py`,
   `battle_gfx.py`, `result_gfx.py`, `logo_gfx.py`
7. TextPet 으로 아카이브 다시 넣기(늘어난 것은 0xA00000 이후로 이동), 포인터 감사

```
python tools/build.py --out work/exe1_ko.gba
```

번역을 고칠 때는 `work/in.txt` 에 `sid 한국어` 를 한 줄씩 쓰고(줄바꿈은 `⏎`)
`python tools/add_tr.py translations/text/b001_names.json work/in.txt` 로 넣습니다.
id 는 원래 들어 있던 파일에서 고쳐집니다.

빌드가 실패하는 조건(배포본은 0건이어야 함): 미번역 문자열, 칸을 넘는 메뉴 문자열,
자동으로 넘어가는 대사 페이지(키 입력 대기로 끝나지 않는 페이지)가 3줄을 넘는 경우,
메일 목록처럼 공백으로 열을 맞춘 줄의 열이 어긋나는 경우.

## 빌드에 필요한 것 (포함되지 않음)

경로는 `source/` 폴더를 프로젝트 루트로 봅니다.

- 원본 일본판 ROM `Battle Network Rockman EXE (Japan).gba` (해시는 저장소 첫 화면 README 의 표 참고)
- 버그 수정 IPS 3개(같은 폴더):
  `01. 넘버맨, 아이스맨 이스케이프 가능 버그 수정.ips`,
  `02. 최종보스전 스킵 버그 수정(2023-08-08 갱신).ips`,
  `03. 엔딩 직행 버그 수정.ips`
- `external/` 아래: [TextPet](https://github.com/Prof9/TextPet) 1.0.0, TextPet 플러그인·`exe1.tpi` 인덱스, `xdelta3.exe`
- 글꼴: 네오둥근모 Pro, 갈무리(Galmuri7 / 9 BDF), 에스코어 드림 7 — 경로는 `tools/fontgen.py`·`tools/bdf.py`·`tools/title_gfx.py` 에 작업 PC 기준으로 적혀 있습니다
- Python 3, Pillow, keystone-engine(훅 어셈블), capstone(역어셈블 도구)
- 화면 확인용 Mesen 2 (`tools/mesen_run.py`, 헤드리스·음소거)
