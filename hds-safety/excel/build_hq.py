"""
본사 취합관리 파일(excel/배포/본사용_취합관리.xlsx)을 만든다.

  python3 excel/build_hq.py

시트
  사용법   처음 설정(폴더 → 파워 쿼리 붙이기)·매번 하는 일·쿼리 코드(hq_query.m 그대로)
  설정     (숨김) 기준 연월·오늘(이름 정의) + 기간 키 + 양식별 마감 규칙
  사업장   받은 파일 폴더, 이름·담당자·운영 + 양식별 필수 여부(이 시트의 줄을 제출현황·요약이 따라감)
  제출현황 사업장 × 정기 양식 현황판(제출/미제출/마감 전/—), 맨 위 '볼 달'
  조치현황 파워 쿼리 '조치'를 A5 에 싣는 자리 + 맨 위 건수 요약
  요약     기준 연도 월별·사업장별 숫자
  원본     파워 쿼리 '원본'을 A1 에 싣는 자리(README 18열 + 파일명·수정일시). 붙여 넣기도 여기에
  계산     (숨김) 제출현황용 개수 — TODAY() 에 매이지 않게 따로 둬 큰 자료에서도 가볍게

모든 집계는 원본 시트의 열 전체(원본!$A:$A …)를 COUNTIFS 로 센다 — 파워 쿼리 표든 붙여 넣은 자료든 같다.
기간 조건은 항상 '키&"*"' 로 쓴다: 엑셀이 "2026-11" 같은 글자를 날짜로 바꿔 비교하는 일을 막는다.
"""
import re
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, Protection, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break
from openpyxl.comments import Comment

import hdsxl as X
from hdsxl import B_ALL, CALC, CENTER, INK, MUTED, NAVY, RED, TINT, box, fill, font

HERE = Path(__file__).resolve().parent
OUT = HERE / '배포' / '엑셀로만_취합할_때'      # 보통은 본사용_모아보기.html 을 쓴다
M_FILE = HERE / 'hq_query.m'
FILE_NAME = '본사용_취합관리.xlsx'

RAW_COLS = X.COLLECT_COLS + ['파일명', '수정일시']
C = {h: L(i) for i, h in enumerate(RAW_COLS, 1)}          # 원본 열 글자: C['구분'] == 'I'


def R(col):
    """원본 시트 열 전체 참조."""
    return f'원본!${C[col]}:${C[col]}'


# 조치 쿼리 결과(조치현황 A5 부터) 열 — hq_query.m 의 Result 와 같은 순서
ACT_COLS = ['사업장명', '어느 양식', '발생일', '항목', '판정', '문제 내용', '조치 내용', '기한', '완료일', '상태', '기한 지난 날수', '파일명']
ACT_HDR = 5

N_SITES = 63                      # 예시 3 + 빈 줄 60
SITE_HDR, SITE_TOP = 4, 5         # 사업장 시트 머리·첫 줄
BOARD_TOP = 7                     # 제출현황·계산 첫 줄 (사업장 줄 + 2)
OFF = BOARD_TOP - SITE_TOP
BOARD_BOT = BOARD_TOP + N_SITES - 1

EXAMPLES = [
    ('강남 오피스타워', '김안전', '010-0000-0001', 'site1@example.com'),
    ('여의도 금융센터', '이보건', '010-0000-0002', 'site2@example.com'),
    ('판교 R&D센터', '박현장', '010-0000-0003', 'site3@example.com'),
]

# 정기 양식(제출현황 열). req = 사업장 시트의 필수 여부 열 이름
# key/end 는 설정 시트의 이름 정의를 쓰는 수식, grace = 기간(기준 날짜) 뒤 마감까지 며칠
# 사업장은 한 달에 파일 하나를 보낸다 → 마감은 모두 '기간이 끝난 다음 달 5일'
DUE = [
    dict(col='표지', label='이달 파일', form='표지', unit='월', key='기준월키', end='EOMONTH(기준월,0)', grace=5, req=None,
         note='사업장이 보낸 그 달 파일 자체. 여기가 미제출이면 파일이 안 온 것입니다.'),
    dict(col='F07', label='일일점검', form='F07', unit='월', key='기준월키', end='EOMONTH(기준월,0)', grace=5,
         note='옆 칸 입력 일수 = 주간(없으면 야간) 점검한 날 수.'),
    dict(col='F09', label='월간보고', form='F09', unit='월', key='기준월키', end='EOMONTH(기준월,0)', grace=5, note=''),
    dict(col='F06', label='폭염점검', form='F06', unit='월(4~9월)', key='IF(폭염시즌="예",기준월키,"시즌 아님")', end='EOMONTH(기준월,0)', grace=5,
         note='4월에 1번, 5~9월은 매달 1번. 10~3월은 해당없음(—).'),
    dict(col='F08B', label='보호구 실사', form='F08B', unit='분기', key='기준분기키', end='분기끝', grace=5, note='분기 마지막 달에 1번.'),
    dict(col='N4', label='분기점검', form='N4', unit='분기', key='기준분기키', end='분기끝', grace=5, note='분기 마지막 달에 1번.'),
    dict(col='F10B', label='중지권 점검', form='F10B', unit='반기', key='기준반기키', end='반기끝', grace=5, note='6월·12월에 1번.'),
    dict(col='N1', label='안전교육', form='N1', unit='반기', key='기준반기키', end='반기끝', grace=5, note='반기 안에 1번 이상.'),
    dict(col='N2', label='비상훈련', form='N2', unit='반기', key='기준반기키', end='반기끝', grace=5, note='반기 안에 1번 이상.'),
    dict(col='F01', label='위험성평가', form='F01', unit='연', key='기준연도키', end='DATE(기준연도,12,31)', grace=5,
         note='그 해 1번 이상(정기 평가는 지난 평가일 + 1년 안).'),
]
REQ = ['F07', 'F09', 'F06', 'F08B', 'N4', 'F10B', 'N1', 'N2', 'F01']     # 사업장 시트 필수 여부 열 순서
REQ_NAME = {d['col']: d['label'] for d in DUE}
REQ_COL = {k: L(7 + i) for i, k in enumerate(REQ)}                       # G..O
SITE_MEMO_COL = L(7 + len(REQ))

# 제출현황 열: A 번호, B 사업장명, C 담당자, D 연락처, E 이달 파일, F~ 양식, 그다음 빨간 칸 수
BOARD_COL = {}
for _i, d in enumerate(DUE):
    BOARD_COL[d['col']] = L(5 + _i)
STATUS_COLS = [BOARD_COL[d['col']] for d in DUE]
FIRST_ST, LAST_ST = STATUS_COLS[0], STATUS_COLS[-1]
MISS_COL = L(5 + len(DUE))
BOARD_LAST = MISS_COL
DAYS_COL = L(5 + len(DUE) + 3)            # 계산 시트: 일일점검 적은 날 수
MONTH_CELL = 'C2'                         # 제출현황의 '볼 달'
SHOW = {                                  # 머리에 보일 기간
    '월': 'MONTH(기준월)&"월"', '월(4~9월)': 'IF(폭염시즌="예",MONTH(기준월)&"월","여름만")', '분기': 'ROUNDUP(MONTH(기준월)/3,0)&"분기"',
    '반기': 'IF(MONTH(기준월)<=6,"상반기","하반기")', '연': '기준연도&"년"',
}

ST_COLORS = {   # 칸 값 → (배경, 글자)
    '제출': ('E3F1E7', '1E6B3A'),
    '미제출': ('FDE3E1', 'C8281D'),
    '마감 전': ('EEF0F5', '5B6078'),
}


# ---------------------------------------------------------------- 공통
def page(ws, landscape=True, title_rows=None):
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = 'landscape' if landscape else 'portrait'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = 0.5
    ws.page_margins.bottom = 0.55
    ws.oddFooter.center.text = '&P / &N'
    ws.oddFooter.center.size = 8
    ws.oddFooter.right.text = '&A'
    ws.oddFooter.right.size = 8
    if title_rows:
        ws.print_title_rows = title_rows


def title(ws, text, sub=None, last='L'):
    box(ws, 1, 1, 1, X_COL(last), text, f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    if sub is not None:
        box(ws, 2, 1, 2, X_COL(last), sub, f=font(9, color=MUTED), border=False, al=Alignment(vertical='center', wrap_text=True))
        ws.row_dimensions[2].height = 18


def X_COL(letter):
    from openpyxl.utils import column_index_from_string
    return column_index_from_string(letter)


def head_cell(ws, r, c, text, size=9, bg=NAVY, color='FFFFFF'):
    cell = ws.cell(r, c, text)
    cell.font = font(size, True, color)
    cell.fill = fill(bg)
    cell.alignment = CENTER
    cell.border = B_ALL
    return cell


def body_cell(ws, r, c, value=None, size=9.5, bold=False, color=INK, al=None, bg=None, fmt=None):
    cell = ws.cell(r, c, value)
    cell.font = font(size, bold, color)
    cell.border = B_ALL
    cell.alignment = al or Alignment(vertical='center')
    if bg:
        cell.fill = fill(bg)
    if fmt:
        cell.number_format = fmt
    return cell


def name(wb, nm, ref):
    wb.defined_names[nm] = DefinedName(nm, attr_text=ref)


def protect(ws):
    ws.protection.sheet = True
    ws.protection.formatColumns = False
    ws.protection.formatRows = False
    ws.protection.autoFilter = False


def status_colors(ws, rng):
    for v, (bg, fg) in ST_COLORS.items():
        ws.conditional_formatting.add(rng, CellIsRule(operator='equal', formula=[f'"{v}"'], fill=fill(bg),
                                                      font=Font(name=X.FONT, color=fg, bold=v != '마감 전')))


def read_queries():
    """hq_query.m → {'원본': [줄…], '조치': [줄…]} (머리 표시 줄 제외, 앞뒤 빈 줄 제거)."""
    parts, cur = {}, None
    for line in M_FILE.read_text(encoding='utf-8').splitlines():
        m = re.match(r'//\s*=+\s*쿼리:\s*(\S+)\s*=+', line)
        if m:
            cur = m.group(1)
            parts[cur] = []
            continue
        if cur:
            parts[cur].append(line.rstrip())
    for k, v in parts.items():
        while v and not v[-1].strip():
            v.pop()
        while v and not v[0].strip():
            v.pop(0)
        for ln in v:
            assert not ln.startswith('='), f'수식으로 읽힐 줄: {ln}'
    return parts


# ---------------------------------------------------------------- 설정
SET = {}    # 이름 → 칸 주소


def sheet_settings(wb):
    ws = wb.create_sheet('설정')
    ws.sheet_state = 'hidden'
    page(ws, landscape=False)
    for col, w in zip('ABCDEFGHI', [2.5, 18, 14, 11, 12, 9, 12.5, 12, 50]):
        ws.column_dimensions[col].width = w
    title(ws, '계산에 쓰는 값(숨김)', '마감 날짜를 바꿀 때만 엽니다. 아래 표의 여유(일)만 고칩니다.', 'I')

    def inp(r, label, value, nm, fmt=None, note='', calc=False):
        box(ws, r, 2, r, 2, label, f=font(9.5, True, MUTED), bg=TINT)
        c = box(ws, r, 3, r, 5, value, f=font(11, True, NAVY if calc else INK), bg=CALC if calc else None,
                lock=calc, al=Alignment(vertical='center', horizontal='left', indent=1), fmt=fmt)
        box(ws, r, 6, r, 9, note, f=font(9, color=MUTED), border=False, al=Alignment(vertical='center', wrap_text=True, indent=1))
        ws.row_dimensions[r].height = 26
        ref = f"'설정'!$C${r}"
        name(wb, nm, ref)
        SET[nm] = ref
        return c

    box(ws, 4, 2, 4, 9, '기본', f=font(11, True, 'FFFFFF'), bg=NAVY, border=False, al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[4].height = 22
    inp(6, '볼 달', f"='제출현황'!{MONTH_CELL}", '기준연월', 'yyyy-mm', calc=True, note="'제출현황' 맨 위에서 고칩니다.")
    inp(7, '오늘', '=TODAY()', '오늘', 'yyyy-mm-dd', calc=True,
        note='마감이 지났는지(미제출/마감 전)와 조치 기한을 이 날짜로 봅니다.')

    box(ws, 9, 2, 9, 9, '자동 계산 (고치지 마세요)', f=font(11, True, 'FFFFFF'), bg=NAVY, border=False, al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[9].height = 22
    derived = [
        ('기준월', '기준 달 1일', '=DATE(YEAR(기준연월),MONTH(기준연월),1)', 'yyyy-mm-dd', ''),
        ('기준월키', '월 키', '=YEAR(기준월)&"-"&RIGHT("0"&MONTH(기준월),2)', None, '매달 쓰는 양식의 기간'),
        ('기준분기키', '분기 키', '=YEAR(기준월)&"-Q"&ROUNDUP(MONTH(기준월)/3,0)', None, '분기 양식의 기간'),
        ('기준반기키', '반기 키', '=YEAR(기준월)&"-H"&IF(MONTH(기준월)<=6,1,2)', None, '반기 양식의 기간'),
        ('기준연도', '연도', '=YEAR(기준월)', '0', '요약 시트의 연도'),
        ('기준연도키', '연 키', '=기준연도&""', None, '위험성평가의 기간'),
        ('폭염시즌', '폭염 시즌(4~9월)', '=IF(AND(MONTH(기준월)>=4,MONTH(기준월)<=9),"예","아니오")', None, '"예"면 폭염점검을 셉니다'),
        ('분기끝', '분기 끝', '=EOMONTH(DATE(기준연도,ROUNDUP(MONTH(기준월)/3,0)*3,1),0)', 'yyyy-mm-dd', ''),
        ('반기끝', '반기 끝', '=IF(MONTH(기준월)<=6,DATE(기준연도,6,30),DATE(기준연도,12,31))', 'yyyy-mm-dd', ''),
        ('일일점검분모', '일일점검 기대 일수', '=IF(오늘>EOMONTH(기준월,0),DAY(EOMONTH(기준월,0)),MAX(0,오늘-기준월))', '0"일"',
         '지난달이면 그 달 날수, 이번 달이면 어제까지 날수'),
    ]
    r = 10
    for nm, label, f, fmt, note in derived:
        inp(r, label, f, nm, fmt, note=note, calc=True)
        ws.row_dimensions[r].height = 20
        r += 1

    # 양식별 마감
    r += 1
    box(ws, r, 2, r, 9, '양식별 마감 — "여유(일)"만 고칩니다', f=font(11, True, 'FFFFFF'), bg=NAVY, border=False, al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[r].height = 22
    r += 1
    for i, h in enumerate(['양식', '기간', '보는 기간', '기준 날짜', '여유(일)', '마감일', '규칙', ''], 2):
        head_cell(ws, r, i, h)
    ws.merge_cells(start_row=r, start_column=8, end_row=r, end_column=9)
    ws.row_dimensions[r].height = 20
    r += 1
    for d in DUE:
        body_cell(ws, r, 2, d['label'], bold=True)
        body_cell(ws, r, 3, d['unit'], al=CENTER)
        body_cell(ws, r, 4, '=' + d['key'], al=CENTER, bg=CALC, color=NAVY, bold=True)
        body_cell(ws, r, 5, '=' + d['end'], al=CENTER, bg=CALC, fmt='yyyy-mm-dd')
        g = body_cell(ws, r, 6, d['grace'], al=CENTER, bold=True)
        g.protection = Protection(locked=False)
        body_cell(ws, r, 7, f'=E{r}+F{r}', al=CENTER, bg=CALC, color=NAVY, bold=True, fmt='yyyy-mm-dd')
        body_cell(ws, r, 8, d['note'], size=8.5, color=MUTED, al=Alignment(vertical='center', wrap_text=True))
        ws.merge_cells(start_row=r, start_column=8, end_row=r, end_column=9)
        ws.cell(r, 9).border = B_ALL
        ws.row_dimensions[r].height = 30
        d['due'] = f"'설정'!$G${r}"
        d['keyref'] = f"'설정'!$D${r}"
        r += 1
    dv = DataValidation(type='whole', operator='between', formula1='0', formula2='366', allow_blank=False)
    dv.error = '0~366 사이 숫자'
    dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add(f'F{r - len(DUE)}:F{r - 1}')
    protect(ws)
    return ws


# ---------------------------------------------------------------- 사업장
def sheet_sites(wb):
    ws = wb.create_sheet('사업장')
    ws.sheet_properties.tabColor = NAVY
    page(ws, title_rows=f'{SITE_HDR}:{SITE_HDR}')
    widths = [8, 20, 10, 14, 22, 7] + [8] * len(REQ) + [22]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    last = SITE_MEMO_COL
    title(ws, '사업장 목록', '사업장마다 한 줄씩 적습니다. 이름은 사업장이 파일에 적는 이름과 같게(띄어쓰기는 달라도 됩니다). '
                       '그 사업장이 안 내는 양식은 "아니오"로 바꿉니다. 문을 닫으면 지우지 말고 운영을 "아니오"로 바꿉니다(지우면 지난 기록이 빠집니다).', last)
    ws.row_dimensions[2].height = 30
    box(ws, 3, 1, 3, 2, '받은 파일을 모으는 폴더', f=font(9.5, True, NAVY), bg=TINT, al=CENTER)
    box(ws, 3, 3, 3, 6, 'C:\\HDS취합\\2026', f=font(11, True), al=Alignment(vertical='center', indent=1))
    ws['C3'].comment = Comment('탐색기에서 그 폴더를 열고 맨 위 주소창을 눌러 복사한 뒤 여기에 붙여 넣습니다.', 'HDS')
    name(wb, '취합폴더', "'사업장'!$C$3")
    ws.row_dimensions[3].height = 26
    box(ws, 3, 7, 3, 6 + len(REQ), '이 사업장이 내는 양식', f=font(8.5, True, MUTED), bg=TINT, al=CENTER)
    heads = ['번호', '사업장명', '담당자', '연락처', '이메일', '운영'] + [REQ_NAME[k] for k in REQ] + ['메모']
    for i, h in enumerate(heads, 1):
        head_cell(ws, SITE_HDR, i, h, size=8.5)
    ws.row_dimensions[SITE_HDR].height = 30
    for k in range(N_SITES):
        r = SITE_TOP + k
        ex = (k + 1,) + (EXAMPLES[k] if k < len(EXAMPLES) else (None,) * 4)
        for i, v in enumerate(ex, 1):
            body_cell(ws, r, i, v, size=10, bold=i == 2, color=MUTED if i == 1 else INK, al=CENTER if i in (1, 3) else None)
        for i in range(6, 7 + len(REQ)):
            body_cell(ws, r, i, '예', size=9.5, al=CENTER)
        body_cell(ws, r, 7 + len(REQ), None, size=9)
        ws.row_dimensions[r].height = 18
    bot = SITE_TOP + N_SITES - 1
    dv = DataValidation(type='list', formula1='"예,아니오"', allow_blank=True)
    dv.error = '예 또는 아니오'
    dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add(f'F{SITE_TOP}:{L(6 + len(REQ))}{bot}')
    ws.conditional_formatting.add(f'F{SITE_TOP}:{L(6 + len(REQ))}{bot}',
                                  CellIsRule(operator='equal', formula=['"아니오"'], fill=fill('EEF0F5'), font=Font(name=X.FONT, color=MUTED)))
    ws.conditional_formatting.add(f'B{SITE_TOP}:B{bot}',
                                  FormulaRule(formula=[f'AND($B{SITE_TOP}<>"",COUNTIF($B${SITE_TOP}:$B${bot},$B{SITE_TOP})>1)'],
                                              fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.freeze_panes = f'C{SITE_TOP}'
    return ws


# ---------------------------------------------------------------- 계산(숨김)
def sheet_calc(wb):
    """사업장 열쇠(띄어쓰기 뺀 이름)와, 제출현황 칸마다 받은 문서 수. 제출현황과 같은 줄·열."""
    ws = wb.create_sheet('계산')
    ws.sheet_state = 'hidden'
    ws['A1'] = '제출현황용 계산(숨김). 고치지 마세요.'
    ws['A1'].font = font(9, color=MUTED)
    for c, t in zip('BCD', ('못 연 파일', '목록에 없는 사업장명', '사업장명·날짜가 빈 문서')):
        ws[f'{c}3'] = t
    ws['A2'], ws['A4'] = '개수', '그중 하나의 이름'
    for d in DUE:
        ws[f'{BOARD_COL[d["col"]]}{BOARD_TOP - 1}'] = d['col']
    ws[f'{DAYS_COL}{BOARD_TOP - 1}'] = '일일점검 날수'
    cnt_col = L(X_COL(BOARD_LAST) + 1)          # 사업장별 문서 수 — 목록에 없는 이름 찾기
    ws[f'{cnt_col}{BOARD_TOP - 1}'] = '파일'
    for k in range(N_SITES):
        r = BOARD_TOP + k
        s = SITE_TOP + k
        ws[f'A{r}'] = f'=SUBSTITUTE(TRIM(사업장!$B{s})," ","")'
        a = f'$A{r}'
        for d in DUE:
            ws[f'{BOARD_COL[d["col"]]}{r}'] = (
                f'=IF({a}="","",COUNTIFS({R("구분")},"META",{R("양식")},"{d["form"]}",{R("사업장코드")},{a},'
                f'{R("기간")},{d["key"] if d["col"] != "F06" else "기준월키"}&"*"))')
        # 일일점검 날수 = 요약 줄 checkedCount(근무조별). 주간 것, 없으면 야간 것
        dbase = (f'{R("값")},{R("양식")},"F07",{R("사업장코드")},{a},{R("기간")},기준월키&"*",{R("구분")},"요약",'
                 f'{R("항목코드")},"checkedCount",{R("비고")}')
        ws[f'{DAYS_COL}{r}'] = f'=IF({a}="","",IF(SUMIFS({dbase},"주간")>0,SUMIFS({dbase},"주간"),SUMIFS({dbase},"야간")))'
        ws[f'{cnt_col}{r}'] = f'=IF({a}="",0,COUNTIFS({R("구분")},"META",{R("사업장코드")},{a},{R("기준일")},"?*"))'
    cover = f'{R("구분")},"META"'
    good = f'COUNTIFS({cover},{R("사업장코드")},"?*",{R("기준일")},"?*")'
    ws['B2'] = f'=COUNTIFS({R("구분")},"오류")'
    ws['C2'] = f'=MAX(0,{good}-SUM({cnt_col}{BOARD_TOP}:{cnt_col}{BOARD_BOT}))'
    ws['D2'] = f'=COUNTIFS({cover})-{good}'
    G = lambda col: f'원본!${C[col]}$2:${C[col]}$300000'
    is_cover = f'({G("구분")}="META")'
    pick = lambda cond, col: f'=IFERROR(LOOKUP(2,1/({cond}),{G(col)}),"")'
    ws['B4'] = pick(f'{G("구분")}="오류"', '파일명')
    ws['C4'] = pick(f'{is_cover}*({G("기준일")}<>"")*({G("사업장코드")}<>"")*ISNA(MATCH({G("사업장코드")},$A${BOARD_TOP}:$A${BOARD_BOT},0))', '사업장명')
    ws['D4'] = pick(f'{is_cover}*((({G("기준일")}="")+({G("사업장코드")}=""))>0)', '파일명')
    protect(ws)
    return ws


# ---------------------------------------------------------------- 제출현황
def sheet_board(wb):
    ws = wb.create_sheet('제출현황')
    ws.sheet_properties.tabColor = '1E6B3A'
    page(ws, title_rows=f'4:{BOARD_TOP - 1}')
    widths = {'A': 7, 'B': 17, 'C': 8, 'D': 14.5}
    for col in STATUS_COLS:
        widths[col] = 9.4
    widths[BOARD_COL['F07']] = 12.5
    widths[MISS_COL] = 7
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    last_i = X_COL(BOARD_LAST)
    box(ws, 1, 1, 1, 8, '="제출 현황 — "&YEAR(기준월)&"년 "&MONTH(기준월)&"월"', f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    box(ws, 2, 1, 2, 2, '볼 달', f=font(10, True, NAVY), bg=TINT, al=CENTER)
    box(ws, 2, 3, 2, 4, date(2026, 11, 1), f=font(12, True), lock=False, al=CENTER, fmt='yyyy"년" m"월"')
    dv = DataValidation(type='date', operator='between', formula1='36526', formula2='73051', allow_blank=False)
    dv.error = '2026-11 처럼 적어 주세요.'
    dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add(MONTH_CELL)
    box(ws, 2, 5, 2, 8, '← 2026-11 처럼 적으면 그 달로 바뀝니다', f=font(9, color=MUTED), border=False, al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[2].height = 24
    # 자료 점검(오른쪽 위)
    part = lambda c, text: f'IF(계산!${c}$2>0,"{text}: "&계산!${c}$4&"   ","")'
    box(ws, 1, 9, 2, last_i,
        '=IF(계산!$B$2+계산!$C$2+계산!$D$2=0,"받은 파일: 모두 잘 읽었습니다","확인할 파일 — "&'
        + part('B', '못 연 파일') + '&' + part('C', "'사업장'에 없는 이름") + '&' + part('D', '사업장명이나 날짜를 안 적은 파일') + ')',
        f=font(9, True, '1E6B3A'), al=Alignment(vertical='center', wrap_text=True, indent=1), bg='F3F8F4')
    ws.conditional_formatting.add('I1:I2', FormulaRule(formula=['LEFT($I$1,3)<>"받은 "'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    # 범례
    legend = [('제출', '받음'), ('일부', '며칠 빠짐(일일점검)'), ('미제출', '마감이 지났는데 안 옴'), ('마감 전', '아직 마감 전'), ('—', '— 안 내는 양식')]
    spans = [(1, 2), (3, 5), (6, 8), (9, 11), (12, last_i)]
    for (v, text), (c1, c2) in zip(legend, spans):
        bg, fg = ('FFF1D6', '8A5A00') if v == '일부' else ST_COLORS.get(v, ('FFFFFF', MUTED))
        box(ws, 3, c1, 3, c2, text if v in ('일부', '—') else f'{v} = {text}', f=font(8.5, True, fg), bg=bg, al=CENTER)
    ws.row_dimensions[3].height = 18
    # 머리 3줄: 양식·기간 / 마감 / 회수율
    for i, h in enumerate(['번호', '사업장명', '담당자', '연락처'], 1):
        head_cell(ws, 4, i, h)
        ws.merge_cells(start_row=4, start_column=i, end_row=5, end_column=i)
    for d in DUE:
        col = BOARD_COL[d['col']]
        ci = X_COL(col)
        head_cell(ws, 4, ci, f'="{d["label"]}"&CHAR(10)&{SHOW[d["unit"]]}', size=8.5)
        due = (f'IF(폭염시즌<>"예","—",' if d['col'] == 'F06' else '') + \
              f'MONTH({d["due"]})&"월 "&DAY({d["due"]})&"일까지"' + (')' if d['col'] == 'F06' else '')
        head_cell(ws, 5, ci, '=' + due, size=8, bg='DDE1EF', color=NAVY)
        if d['col'] == '표지':
            for rr, bg in ((4, '1E6B3A'), (5, 'D5EADB')):
                ws.cell(rr, ci).fill = fill(bg)
    head_cell(ws, 4, X_COL(MISS_COL), '빨간 칸', size=8.5)
    head_cell(ws, 5, X_COL(MISS_COL), '개수', size=8, bg='DDE1EF', color=NAVY)
    ws.row_dimensions[4].height = 44
    ws.row_dimensions[5].height = 16
    hr = BOARD_TOP - 1
    box(ws, hr, 1, hr, 4, '몇 곳에서 받았나', f=font(9, True, NAVY), bg=TINT, al=Alignment(vertical='center', indent=1))
    top, bot = BOARD_TOP, BOARD_BOT
    for col in STATUS_COLS:
        rg = f'{col}{top}:{col}{bot}'
        sub = f'(COUNTIF({rg},"제출")+COUNTIF({rg},"*일 중*"))'
        den = f'({sub}+COUNTIF({rg},"미제출")+COUNTIF({rg},"마감 전"))'
        body_cell(ws, hr, X_COL(col), f'=IF({den}=0,"—",{den}&"곳 중 "&{sub}&"곳")', size=8.5, bold=True, color=NAVY, al=CENTER, bg=TINT)
    body_cell(ws, hr, X_COL(MISS_COL), f'=SUM({MISS_COL}{top}:{MISS_COL}{bot})', size=9, bold=True, color='C8281D', al=CENTER, bg=TINT)
    ws.row_dimensions[hr].height = 20
    # 사업장 줄
    for k in range(N_SITES):
        r = BOARD_TOP + k
        s = SITE_TOP + k
        a = f'$A{r}'
        body_cell(ws, r, 1, f'=IF(TRIM(사업장!$B{s})="","",사업장!$A{s})', size=9, color=MUTED, al=CENTER)
        for i, src in ((2, 'B'), (3, 'C'), (4, 'D')):
            body_cell(ws, r, i, f'=IF({a}="","",IF(사업장!${src}{s}="","",사업장!${src}{s}))', size=9 if i > 2 else 9.5,
                      color=INK if i == 2 else MUTED, al=None if i == 2 else CENTER)
        for d in DUE:
            col = BOARD_COL[d['col']]
            req = REQ_COL.get(d['col'])
            cond = f'OR(사업장!$F{s}="아니오"' + (f',사업장!${req}{s}="아니오"' if req else '') + (',폭염시즌<>"예"' if d['col'] == 'F06' else '') + ')'
            none = f'IF(오늘<={d["due"]},"마감 전","미제출")'
            got = '"제출"'
            if d['col'] == 'F07':
                n = f'계산!{DAYS_COL}{r}'
                got = f'IF({n}>=일일점검분모,"제출",일일점검분모&"일 중 "&{n}&"일")'
            body_cell(ws, r, X_COL(col), f'=IF({a}="","",IF({cond},"—",IF(계산!{col}{r}=0,{none},{got})))', size=9, al=CENTER)
        rg = f'{FIRST_ST}{r}:{LAST_ST}{r}'
        body_cell(ws, r, X_COL(MISS_COL), f'=IF({a}="","",COUNTIF({rg},"미제출"))', size=9.5, bold=True, al=CENTER)
        ws.row_dimensions[r].height = 19
    status_colors(ws, f'E{top}:{LAST_ST}{bot}')
    f7 = BOARD_COL['F07']
    ws.conditional_formatting.add(f'{f7}{top}:{f7}{bot}', FormulaRule(formula=[f'ISNUMBER(FIND("일 중",{f7}{top}))'], fill=fill('FFF1D6'),
                                                                      font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(f'{MISS_COL}{top}:{MISS_COL}{bot}', CellIsRule(
        operator='greaterThan', formula=['0'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.freeze_panes = f'E{BOARD_TOP}'
    protect(ws)
    return ws


# ---------------------------------------------------------------- 조치현황
def sheet_actions(wb):
    ws = wb.create_sheet('조치현황')
    ws.sheet_properties.tabColor = RED
    page(ws, title_rows=f'{ACT_HDR}:{ACT_HDR}')
    widths = [17, 13, 10.5, 32, 6, 27, 25, 10.5, 10.5, 9.5, 9, 24]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    box(ws, 1, 1, 1, 6, '조치 현황 — 주의·불량으로 적은 것', f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    box(ws, 1, 7, 1, 12, '기한: 불량 = 하루, 주의 = 7일', f=font(8.5, color=MUTED), border=False,
        al=Alignment(vertical='center', horizontal='right'))
    st = f'$J${ACT_HDR + 1}:$J$1048576'
    cards = [
        ('기한 지남', f'=COUNTIF({st},"기한 지남")', 'FDE3E1', 'C8281D'),
        ('진행중', f'=COUNTIF({st},"진행중")', 'FFF1D6', '8A5A00'),
        ('완료', f'=COUNTIF({st},"완료")', 'E3F1E7', '1E6B3A'),
        ('모두', f'=COUNTIF({st},"기한 지남")+COUNTIF({st},"진행중")+COUNTIF({st},"완료")', TINT, NAVY),
    ]
    c = 1
    for (label, f, bg, fg), w in zip(cards, [3, 3, 3, 3]):
        box(ws, 2, c, 2, c + w - 1, label, f=font(8.5, True, fg), bg=bg, al=CENTER)
        box(ws, 3, c, 3, c + w - 1, f, f=font(16, True, fg), bg=bg, al=CENTER, fmt='0"건"')
        c += w
    ws.row_dimensions[2].height = 17
    ws.row_dimensions[3].height = 30
    box(ws, 4, 1, 4, 12, "기한 지난 것이 맨 위에 옵니다. 그 사업장부터 연락하면 됩니다. 사업장이 완료일을 적어 다시 보내면 완료로 바뀝니다.",
        f=font(8.5, color=MUTED), border=False, al=Alignment(vertical='center', wrap_text=True))
    ws.row_dimensions[4].height = 26
    for i, h in enumerate(ACT_COLS, 1):
        head_cell(ws, ACT_HDR, i, h)
    ws.row_dimensions[ACT_HDR].height = 28
    status_ref = f'J{ACT_HDR + 1}:J5000'
    ws.conditional_formatting.add(status_ref, CellIsRule(operator='equal', formula=['"기한 지남"'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(status_ref, CellIsRule(operator='equal', formula=['"진행중"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(status_ref, CellIsRule(operator='equal', formula=['"완료"'], fill=fill('E3F1E7'), font=Font(name=X.FONT, color='1E6B3A')))
    X.judge_colors(ws, f'E{ACT_HDR + 1}:E5000')
    for col in 'CHI':
        for r in range(ACT_HDR + 1, ACT_HDR + 3):
            ws[f'{col}{r}'].number_format = 'yyyy-mm-dd'
    ws.freeze_panes = f'A{ACT_HDR + 1}'
    return ws


# ---------------------------------------------------------------- 요약
METRICS = [
    ('받은 양식', 'docs', '사업장이 쓴 양식 수(매일 한 장 일일점검은 뺌)'),
    ('재해·사고', 'F04', ''),
    ('아차·제안', 'F02', ''),
    ('수칙 위반', 'F05', ''),
    ('작업중지', 'F10', ''),
    ('작업허가', 'N3', ''),
    ('교육 실시', 'N1', '교육일 기준'),
    ('훈련 실시', 'N2', '훈련일 기준'),
    ('주의·불량 항목', 'warn', '점검표와 이상 기록에 적은 주의·불량'),
    ('미완료 조치', 'open', '주의·불량 중 조치완료일 없음'),
]


def metric_formula(kind, dk, site=None, warn_ref=None):
    """dk = 날짜 키 수식(예: 기준연도&"-03" 또는 기준연도키). site = 사업장코드 칸.
    warn_ref = 같은 줄·열의 '주의·불량' 칸(미완료 = 주의·불량 − 완료일 있는 것, 다시 세지 않게)."""
    s = f',{R("사업장코드")},{site}' if site else ''
    when = f'{R("기준일")},{dk}&"*"'
    if kind == 'docs':
        return f'(COUNTIFS({R("구분")},"META",{R("양식")},"<>표지",{when}{s})-COUNTIFS({R("구분")},"META",{R("문서키")},"*_F07매일_*",{when}{s}))'
    if kind in ('F04', 'F02', 'F05', 'F10', 'N3'):
        return f'COUNTIFS({R("구분")},"META",{R("양식")},"{kind}",{when}{s})'
    if kind in ('N1', 'N2'):
        fid = 'eduDate' if kind == 'N1' else 'drillDate'
        return f'COUNTIFS({R("양식")},"{kind}",{R("구분")},"기본",{R("항목코드")},"{fid}",{R("값")},{dk}&"*"{s})'

    def warn(extra=''):
        # 점검 줄은 문서 기준일, 조치 줄(이상 기록)은 값 = 발생일·점검일
        parts = []
        for g, dcol in (('점검', '기준일'), ('조치', '값')):
            for j in ('주의', '불량'):
                parts.append(f'COUNTIFS({R("구분")},"{g}",{R("판정")},"{j}",{R(dcol)},{dk}&"*"{s}{extra})')
        return '+'.join(parts)
    if kind == 'warn':
        return warn()
    if kind == 'open':
        return f'{warn_ref or "(" + warn() + ")"}-({warn("," + R("조치완료일") + ",\"?*\"")})'
    raise KeyError(kind)


S2_HDR = 19            # 요약: 사업장별 머리 줄
S2_TOP = S2_HDR + 3     # 합계·목록에 없는 곳 두 줄 다음


def sheet_summary(wb):
    ws = wb.create_sheet('요약')
    ws.sheet_properties.tabColor = NAVY
    page(ws)
    ws.column_dimensions['A'].width = 24
    for i in range(2, 15):
        ws.column_dimensions[L(i)].width = 8.2
    box(ws, 1, 1, 1, 14, '="요약 — "&기준연도&"년"', f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    box(ws, 2, 1, 2, 14, "달은 양식에 적은 날짜로 셉니다. 연도는 '제출현황'의 볼 달을 따라갑니다.", f=font(9, color=MUTED), border=False, al=Alignment(vertical='center', wrap_text=True))
    box(ws, 4, 1, 4, 14, '월별', f=font(11, True, 'FFFFFF'), bg=NAVY, border=False, al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[4].height = 22
    hr = 5
    head_cell(ws, hr, 1, '구분')
    for m in range(1, 13):
        head_cell(ws, hr, 1 + m, f'{m}월')
        # 숨김 줄: 월 키
        ws.cell(hr + 1, 1 + m, f'=기준연도&"-"&RIGHT("0"&{m},2)').font = font(7, color=MUTED)
    head_cell(ws, hr, 14, '합계')
    ws.cell(hr + 1, 1, '월 키(숨김)').font = font(7, color=MUTED)
    ws.row_dimensions[hr + 1].hidden = True
    r = hr + 2
    for label, kind, note in METRICS:
        c = body_cell(ws, r, 1, label, size=9.5, bold=True, bg=TINT)
        if note:
            c.comment = Comment(note, 'HDS')
        for m in range(1, 13):
            col = L(1 + m)
            body_cell(ws, r, 1 + m, '=' + metric_formula(kind, f'{col}${hr + 1}', warn_ref=f'{col}{r - 1}'), size=10, al=CENTER, fmt='#,##0;-#,##0;"·"')
        body_cell(ws, r, 14, f'=SUM(B{r}:M{r})', size=10, bold=True, color=NAVY, al=CENTER, bg=TINT, fmt='#,##0;-#,##0;"·"')
        ws.row_dimensions[r].height = 19
        r += 1
    m_first, m_last = hr + 2, r - 1
    ws.conditional_formatting.add(f'B{m_first + 8}:N{m_last}', CellIsRule(operator='greaterThan', formula=['0'], font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(f'B{m_first + 1}:N{m_first + 1}', CellIsRule(operator='greaterThan', formula=['0'], font=Font(name=X.FONT, color='C8281D', bold=True)))

    # 사업장별
    assert r + 1 <= S2_HDR - 1, r
    box(ws, S2_HDR - 1, 1, S2_HDR - 1, 14, '="사업장별 — "&기준연도&"년 합계"', f=font(11, True, 'FFFFFF'), bg=NAVY, border=False,
        al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[S2_HDR - 1].height = 22
    head_cell(ws, S2_HDR, 1, '사업장')
    for i, (label, kind, _) in enumerate(METRICS, 2):
        head_cell(ws, S2_HDR, i, label.replace(' (', '\n('), size=8)
    ws.row_dimensions[S2_HDR].height = 34
    bot = S2_TOP + N_SITES - 1
    fmt = '#,##0;-#,##0;"·"'
    # 맨 위 두 줄: 전체 합계, 목록에 없는 사업장(= 합계 − 목록에 있는 곳)
    tr, xr = S2_HDR + 1, S2_HDR + 2
    body_cell(ws, tr, 1, '모두 더하면', bold=True, bg=TINT, color=NAVY)
    body_cell(ws, xr, 1, "'사업장'에 없는 이름", size=9, color=MUTED)
    for i, (label, kind, _) in enumerate(METRICS, 2):
        cl = L(i)
        body_cell(ws, tr, i, '=' + metric_formula(kind, '기준연도키', None, f'{L(i - 1)}{tr}'), bold=True, bg=TINT, color=NAVY, al=CENTER, fmt=fmt)
        body_cell(ws, xr, i, f'={cl}{tr}-SUM({cl}{S2_TOP}:{cl}{bot})', size=9.5, color=MUTED, al=CENTER, fmt=fmt)
    for k in range(N_SITES):
        rr = S2_TOP + k
        s = SITE_TOP + k
        site = f'계산!$A{BOARD_TOP + k}'
        body_cell(ws, rr, 1, f'=IF({site}="","",사업장!$B{s})', size=9.5, bold=True)
        for i, (label, kind, _) in enumerate(METRICS, 2):
            body_cell(ws, rr, i, f'=IF({site}="","",{metric_formula(kind, "기준연도키", site, f"{L(i - 1)}{rr}")})', size=9.5, al=CENTER, fmt=fmt)
        ws.row_dimensions[rr].height = 18
    ws.conditional_formatting.add(f'J{S2_TOP}:K{bot}', CellIsRule(operator='greaterThan', formula=['0'], font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.freeze_panes = 'B3'
    ws.row_breaks.append(Break(id=S2_HDR - 2))
    protect(ws)
    return ws


# ---------------------------------------------------------------- 원본
def sheet_raw(wb):
    ws = wb.create_sheet('원본')
    ws.sheet_properties.tabColor = '8A8FA3'
    widths = [6, 16, 9, 14, 9, 11, 8, 7, 6, 5, 14, 30, 18, 7, 18, 18, 11, 26, 26, 16]
    for i, (h, w) in enumerate(zip(RAW_COLS, widths), 1):
        head_cell(ws, 1, i, h)
        ws.column_dimensions[L(i)].width = w
    ws.row_dimensions[1].height = 20
    ws.freeze_panes = 'A2'
    page(ws, title_rows='1:1')
    return ws


# ---------------------------------------------------------------- 사용법
def sheet_guide(wb, queries):
    ws = wb.create_sheet('사용법', 0)
    ws.sheet_properties.tabColor = RED
    page(ws, landscape=False)
    ws.column_dimensions['A'].width = 3
    ws.column_dimensions['B'].width = 104
    ws['B1'] = '본사 취합관리 — 사용법'
    ws['B1'].font = font(17, True)
    ws.row_dimensions[1].height = 30
    ws['B2'] = (f'HDS(주) 안전경영지원실 · 양식 {X.VERSION} · 사업장이 보낸 파일을 모아 누가 안 냈는지, 무엇이 안 끝났는지 봅니다.')
    ws['B2'].font = font(9, color=MUTED)

    # 코드 위치를 먼저 정한다(본문에서 범위를 말하려고)
    text = guide_text('{원본}', '{조치}')
    code_top = 4 + len(text) + 1
    ranges = {}
    r = code_top
    for q in queries:
        r += 1              # 제목 줄
        ranges[q] = (r, r + len(queries[q]) - 1)
        r += len(queries[q]) + 1
    rng = {q: f'B{a}:B{b}' for q, (a, b) in ranges.items()}
    text = guide_text(rng['원본'], rng['조치'])

    r = 4
    for t in text:
        head = t.startswith('# ')
        body = t[2:] if head else t
        c = ws.cell(r, 2, body)
        if head:
            c.font = font(12, True, NAVY)
            c.border = Border(bottom=Side(style='medium', color=NAVY))
            ws.row_dimensions[r].height = 26
            c.alignment = Alignment(vertical='bottom')
        else:
            c.font = font(10, False, INK if not t.startswith('   ') else '363A58')
            c.alignment = Alignment(wrap_text=True, vertical='top', indent=0)
            ws.row_dimensions[r].height = X.row_h(X.est_lines(body, 100, 10), 10, 18)
        r += 1
    r = code_top
    for q in queries:
        a, b = ranges[q]
        c = ws.cell(r, 2, f'[{q} 코드] — {rng[q]} 를 선택해 복사(Ctrl+C) → 고급 편집기에 붙여 넣기. 이름은 {q}')
        c.font = font(11, True, 'FFFFFF')
        c.fill = fill(NAVY)
        c.alignment = Alignment(vertical='center', indent=1)
        ws.row_dimensions[r].height = 22
        for i, line in enumerate(queries[q]):
            cc = ws.cell(a + i, 2, line if line else None)
            cc.font = Font(name='Consolas', size=9, color='14183C')
            cc.fill = fill('F3F4F8')
            cc.alignment = Alignment(vertical='center', wrap_text=False)
            ws.row_dimensions[a + i].height = 14
        r = b + 2
    ws.print_area = f'A1:B{code_top - 1}'
    return ws


def guide_text(rng_src, rng_act):
    return [
        '# 처음 한 번만 하는 준비 (10분쯤, 윈도우용 엑셀 2016 이상)',
        '1. 사업장 파일을 모을 폴더를 하나 만듭니다. 예: C:\\HDS취합\\2026',
        '2. \'사업장\' 시트에 그 폴더 주소와 사업장명·담당자를 적습니다. 폴더 주소는 탐색기 맨 위 주소창을 누르면 복사할 수 있습니다.',
        '3. [데이터 > 데이터 가져오기 > 쿼리 옵션]을 열고 왼쪽 아래 \'현재 통합 문서\'의 [개인 정보]에서 "개인 정보 수준 무시"를 고른 뒤 확인. (이 파일이 내 컴퓨터의 폴더를 읽게 하는 설정입니다. 다른 파일에는 영향이 없습니다.)',
        f'4. [데이터 > 데이터 가져오기 > 기타 원본에서 > 빈 쿼리]를 누릅니다. 새 창에서 [홈 > 고급 편집기]를 열어 안의 글을 모두 지우고, 이 시트 아래 [원본 코드] 칸({rng_src})을 복사해 붙여 넣은 뒤 완료.',
        '5. 새 창 오른쪽의 이름 칸(쿼리1)을 원본 으로 바꿉니다.',
        '6. [홈 > 닫기 및 로드 ▼ > 닫기 및 다음으로 로드]를 누르고 "표"와 "기존 워크시트"를 고른 뒤, 칸에 =원본!$A$1 을 적고 확인.',
        f'7. 4~6번을 한 번 더 합니다. 이번에는 [조치 코드]({rng_act})를 붙여 넣고, 이름은 조치, 넣을 곳은 =조치현황!$A$5 입니다. 끝나면 저장합니다.',
        '# 매달 하는 일',
        '1. 받은 파일을 그 폴더에 넣습니다. 파일 이름은 아무래도 괜찮습니다. 안에 적힌 사업장명과 달을 보고 구분하고, 같은 것이 여러 번 오면 최신 것만 셉니다. (이름이 같은 파일이 이미 있다고 나오면 \'둘 다 유지\'를 고릅니다.)',
        '2. 이 파일을 열고 [데이터 > 모두 새로 고침]을 누릅니다. 사업장 파일은 닫아 둡니다(열려 있으면 못 읽습니다).',
        '3. \'제출현황\' 맨 위 \'볼 달\'을 바꾸고 빨간 칸에 연락합니다. \'조치현황\'은 기한 지난 것부터 보고, \'요약\'은 보고서에 옮겨 적을 숫자입니다.',
        '# 알아 둘 것',
        '• \'제출현황\' 오른쪽 위가 빨가면 읽지 못한 파일이 있거나, 사업장명이 \'사업장\' 시트와 다른 파일이 있는 것입니다. 거기에 파일 이름이 나옵니다.',
        '• 사고 날짜나 시각을 고쳐서 다시 보냈다면, 먼저 온 파일을 폴더에서 지웁니다. 날짜가 다르면 서로 다른 사고로 세기 때문입니다.',
        '• 해가 바뀌면 새 폴더(예: C:\\HDS취합\\2027)를 만들고 \'사업장\' 시트의 폴더 주소를 바꿉니다. 파일이 계속 쌓이면 새로 고침이 느려지기 때문입니다.',
        '• \'원본\' 시트는 새로 고침할 때마다 다시 만들어지니 볼 필요도, 고칠 필요도 없습니다.',
    ]


# ---------------------------------------------------------------- 만들기
def build(out=OUT / FILE_NAME):
    queries = read_queries()
    wb = Workbook()
    wb.remove(wb.active)
    sheet_settings(wb)
    sheet_sites(wb)
    sheet_board(wb)
    sheet_actions(wb)
    sheet_summary(wb)
    sheet_raw(wb)
    sheet_calc(wb)
    sheet_guide(wb, queries)
    wb._sheets = [wb[t] for t in ('사용법', '제출현황', '조치현황', '요약', '사업장', '원본', '설정', '계산')]
    wb.active = 0
    for w in wb.worksheets:
        w.sheet_view.tabSelected = w is wb.worksheets[0]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


if __name__ == '__main__':
    p = build()
    print(p)
