# HDS 안전장부 엑셀판 (1차)

앱(`hds-safety/`, 브랜치 `claude/happy-cannon-csq6tp`)의 양식 정의 `src/forms.json`으로 엑셀 장부를 만든다.
사업장은 엑셀에 적어 매달 보내고, 본사는 매크로로 모아 제출 현황·조치 현황·월별 요약을 본다.
쓰는 법은 `guide/사용안내.html`(PDF: `dist/사용 안내.pdf`).

## 결과물 (`dist/`)

| 파일 | 내용 |
|---|---|
| `HDS_안전장부_사업장용.xlsx` | 사업장 장부. 양식 18종(시트 37개), 조치대장, 목록 |
| `HDS_안전장부_본사취합.xlsx` | 본사 취합본. 같은 이름의 취합 시트 + 제출 현황·조치 현황·월별 요약·본사 확인·취합 기록 |
| `본사취합_매크로.bas` | 취합 매크로 `CollectSiteFiles` (ASCII만, 한글은 `U("\uXXXX")`로 풀어 씀) |
| `layout.json` | 시트·칸 배치(예시 생성과 검사가 읽음) |
| `예시/` | 예시 사업장 3곳과 그걸 실제 매크로로 취합한 본사 파일 |
| `HDS_안전장부_엑셀판.zip` | 전달용 묶음(git에는 안 올림) |

## 다시 만들기

```bash
bash tools/make_all.sh
```

순서: `build.py` → `tools/make_demo.py`(예시 사업장 3곳) → LibreOffice로 예시 재계산 →
`tools/lo_run_macro.py`(LibreOffice에서 .bas를 VBA 호환 모드로 실행) → `tools/check_import.py`(사업장 칸과 본사 줄을 모두 대조, 끝에 `OK`) →
`tools/make_guide.js`(안내 PDF, Node Playwright) → `tools/make_zip.py`.

필요: Python 3 + openpyxl, LibreOffice(`soffice`, python3 `uno`), Node + Playwright(PDF만).

## 구조 메모

- 세로형 양식: 숨은 A열이 칸 이름표, 기록은 D열부터 한 열에 1건. 가로형: 숨은 6행이 칸 이름표, 7행부터 한 줄에 1건.
- 본사 취합 시트는 모두 가로형이고, 매크로는 6행 이름표끼리 맞춰 값을 옮긴다(시트 이름·이름표가 같아야 함).
  본사 전용 계산 열의 이름표는 `#calc`라 매크로가 건너뛴다.
- 이름 정의: 사업장 `SITE_CODE`·`SITE_NAME`·`SHIFTS`, 본사 `BASE_MONTH`·`HQ_FOLDER`·`HQ_LAST`·`HQ_COUNT`·`HQ_LOG`·`HQ_SITES`.
- 매크로는 폴더의 파일을 매번 처음부터 다시 읽고(몇 번 돌려도 같음), 사업장 코드마다 가장 최근 파일만 쓴다.
  숫자·날짜처럼 보이는 글자와 `= + - @`로 시작하는 글자는 앞에 `'`를 붙여 글자로 넣는다.
- 데이터 유효성 목록 수식은 `=` 없이 쓴다(`build.py`의 assert). 하이퍼링크는 시트 안 위치(location)로 건다.
- 1년 칸 수는 `build.py`의 `CAP`(예: F07 1,500줄, 조치대장 1,000줄). 본사 조치대장 계산 줄은 `HQ_ACT_ROWS`.
