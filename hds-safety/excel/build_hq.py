"""
본사 취합관리 파일(excel/out/본사_취합관리.xlsx)을 만든다.

  python3 excel/build_hq.py

시트
  사용법   처음 설정(폴더 → 파워 쿼리 붙이기)·매번 하는 일·붙여 넣기 대안·쿼리 코드(hq_query.m 그대로)
  설정     취합폴더·기준 연월·오늘(이름 정의) + 기간 키 + 양식별 마감 규칙
  사업장   코드·이름·담당자·운영 + 양식별 필수 여부(이 시트의 줄을 제출현황·요약이 따라감)
  제출현황 사업장 × 정기 양식 현황판(제출/작성중/미제출/마감 전/—), 회수율·제출률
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
OUT = HERE / 'out'
M_FILE = HERE / 'hq_query.m'
FILE_NAME = '본사_취합관리.xlsx'

RAW_COLS = X.COLLECT_COLS + ['파일명', '수정일시']
C = {h: L(i) for i, h in enumerate(RAW_COLS, 1)}          # 원본 열 글자: C['구분'] == 'I'


def R(col):
    """원본 시트 열 전체 참조."""
    return f'원본!${C[col]}:${C[col]}'


# 조치 쿼리 결과(조치현황 A5 부터) 열 — hq_query.m 의 Result 와 같은 순서
ACT_COLS = ['사업장코드', '사업장명', '양식', '발생일', '항목코드', '항목명', '판정', '위험도', '기한', '비고',
            '조치내용', '조치완료일', '상태', '경과일', '파일명']
ACT_HDR = 5

N_SITES = 63                      # 예시 3 + 빈 줄 60
SITE_HDR, SITE_TOP = 4, 5         # 사업장 시트 머리·첫 줄
BOARD_TOP = 7                     # 제출현황·계산 첫 줄 (사업장 줄 + 2)
OFF = BOARD_TOP - SITE_TOP
BOARD_BOT = BOARD_TOP + N_SITES - 1

EXAMPLES = [
    ('S001', '강남 오피스타워', '김안전', '010-0000-0001', 's001@example.com'),
    ('S002', '여의도 금융센터', '이보건', '010-0000-0002', 's002@example.com'),
    ('S003', '판교 R&D센터', '박현장', '010-0000-0003', 's003@example.com'),
]

# 정기 양식(제출현황 열). req = 사업장 시트의 필수 여부 열 이름
# key/end 는 설정 시트의 이름 정의를 쓰는 수식, grace = 기간(기준 날짜) 뒤 마감까지 며칠
DUE = [
    dict(col='F07', label='F07 일일점검', form='F07', unit='월', key='기준월키', end='EOMONTH(기준월,0)', grace=5,
         note='한 달 대장(근무조 시트). 그 달 것을 다음 달 5일까지. 옆 칸 입력 일수 = 주간(없으면 야간) 점검한 날 수.'),
    dict(col='F09', label='F09 월간보고', form='F09', unit='월', key='기준월키', end='EOMONTH(기준월,0)', grace=5,
         note='보고월 다음 달 5일까지.'),
    dict(col='F06', label='F06 폭염점검', form='F06', unit='월(4~9월)', key='IF(폭염시즌="예",기준월키,"시즌 아님")', end='EOMONTH(기준월,0)', grace=0,
         note='4월 시즌 전 1회, 5~9월 매월 1회 — 그 달 말일까지. 10~3월은 해당없음(—).'),
    dict(col='F08', label='F08 보호구 대장', form='F08A', unit='연', key='기준연도키', end='DATE(기준연도,3,31)', grace=10,
         note='연 1개 파일(S001_F08_2026)을 분기마다 덮어써 보냅니다. 1분기 실사 마감(4월 10일)부터 있어야 합니다.'),
    dict(col='F08B', label='F08B 보호구 실사', form='F08B', unit='분기', key='기준분기키', end='분기끝', grace=10, req='F08',
         note='분기 마지막 달 실사, 분기 끝나고 10일 안. 실사일이 적힌 분기만 제출, 품목만 적었으면 작성중.'),
    dict(col='N4', label='N4 분기점검', form='N4', unit='분기', key='기준분기키', end='분기끝', grace=10,
         note='분기 끝나고 10일 안(1·4·7·10월 10일).'),
    dict(col='F10B', label='F10B 중지권 점검', form='F10B', unit='반기', key='기준반기키', end='반기끝', grace=10,
         note='반기 끝나고 10일 안(7월 10일·1월 10일).'),
    dict(col='N1', label='N1 안전교육', form='N1', unit='반기', key='기준반기키', end='반기끝', grace=0,
         note='반기 안에 1건 이상(교육 1회 = 파일 1개).'),
    dict(col='N2', label='N2 비상훈련', form='N2', unit='반기', key='기준반기키', end='반기끝', grace=0,
         note='반기 안에 1회 이상.'),
    dict(col='F01', label='F01 위험성평가', form='F01', unit='연', key='기준연도키', end='DATE(기준연도,12,31)', grace=0,
         note='그 해 1건 이상(정기 평가는 직전 평가일 + 1년 안).'),
]
REQ = ['F07', 'F09', 'F06', 'F08', 'N4', 'F10B', 'N1', 'N2', 'F01']      # 사업장 시트 필수 여부 열 순서
REQ_COL = {k: L(7 + i) for i, k in enumerate(REQ)}                       # G..O
SITE_MEMO_COL = L(7 + len(REQ))

# 제출현황 열: A 코드, B 사업장명, C 담당자, D 연락처, E F07, F F07 입력 일수, G~ 나머지 양식, 그다음 제출률·미제출
BOARD_COL = {}
_c = 5
for d in DUE:
    BOARD_COL[d['col']] = L(_c)
    _c += 1
    if d['col'] == 'F07':
        BOARD_COL['F07일수'] = L(_c)
        _c += 1
STATUS_COLS = [BOARD_COL[d['col']] for d in DUE]
FIRST_ST, LAST_ST = 'E', L(_c - 1)
RATE_COL, MISS_COL = L(_c), L(_c + 1)
BOARD_LAST = MISS_COL

ST_COLORS = {   # 칸 값 → (배경, 글자)
    '제출': ('E3F1E7', '1E6B3A'),
    '작성중': ('FFF1D6', '8A5A00'),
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
    ws.sheet_properties.tabColor = NAVY
    page(ws, landscape=False)
    for col, w in zip('ABCDEFGHI', [2.5, 18, 14, 11, 12, 9, 12.5, 12, 50]):
        ws.column_dimensions[col].width = w
    title(ws, '설정', '흰 칸만 고칩니다. 회색 칸은 자동 계산입니다.', 'I')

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
    inp(5, '취합 폴더', 'C:\\HDS취합\\2026', '취합폴더',
        note='사업장에서 받은 파일을 모아 두는 폴더. 탐색기 주소창을 눌러 복사해 붙여 넣습니다. 하위 폴더까지 읽습니다.')
    c = inp(6, '기준 연월', date(2026, 11, 1), '기준연월', 'yyyy-mm',
            note='제출현황에서 볼 달. 보통 지난달을 적습니다(2026-11 처럼). 분기·반기·연도는 이 달을 따라갑니다.')
    dv = DataValidation(type='date', operator='between', formula1='36526', formula2='73051', allow_blank=False)
    dv.error = '날짜로 적어 주세요. 예: 2026-11'
    dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add('C6')
    inp(7, '오늘', '=TODAY()', '오늘', 'yyyy-mm-dd', calc=True,
        note='마감이 지났는지(미제출/마감 전)와 조치 기한을 이 날짜로 봅니다.')

    box(ws, 9, 2, 9, 9, '자동 계산 (고치지 마세요)', f=font(11, True, 'FFFFFF'), bg=NAVY, border=False, al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[9].height = 22
    derived = [
        ('기준월', '기준 달 1일', '=DATE(YEAR(기준연월),MONTH(기준연월),1)', 'yyyy-mm-dd', ''),
        ('기준월키', '월 키', '=YEAR(기준월)&"-"&RIGHT("0"&MONTH(기준월),2)', None, '월 양식(F07·F09·F06)의 기간'),
        ('기준분기키', '분기 키', '=YEAR(기준월)&"-Q"&ROUNDUP(MONTH(기준월)/3,0)', None, '분기 양식(N4·F08B)의 기간'),
        ('기준반기키', '반기 키', '=YEAR(기준월)&"-H"&IF(MONTH(기준월)<=6,1,2)', None, '반기 양식(F10B·N1·N2)의 기간'),
        ('기준연도', '연도', '=YEAR(기준월)', '0', '요약 시트의 연도'),
        ('기준연도키', '연 키', '=기준연도&""', None, '연 양식(F01·F08)의 기간'),
        ('폭염시즌', '폭염 시즌(4~9월)', '=IF(AND(MONTH(기준월)>=4,MONTH(기준월)<=9),"예","아니오")', None, '"예" 면 F06 을 셉니다'),
        ('분기끝', '분기 끝', '=EOMONTH(DATE(기준연도,ROUNDUP(MONTH(기준월)/3,0)*3,1),0)', 'yyyy-mm-dd', ''),
        ('반기끝', '반기 끝', '=IF(MONTH(기준월)<=6,DATE(기준연도,6,30),DATE(기준연도,12,31))', 'yyyy-mm-dd', ''),
        ('일일점검분모', 'F07 기대 일수', '=IF(오늘>EOMONTH(기준월,0),DAY(EOMONTH(기준월,0)),MAX(0,오늘-기준월))', '0"일"',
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
    widths = [8, 20, 10, 14, 22, 7] + [6.5] * len(REQ) + [24]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    last = SITE_MEMO_COL
    title(ws, '사업장 목록', '여기 줄을 제출현황·요약이 그대로 따라갑니다. 코드는 사업장에 알려 준 코드(S001 …)와 똑같이. '
                       '문 닫은 사업장은 지우지 말고 운영을 "아니오"로. 그 사업장이 안 내는 양식은 "아니오".', last)
    ws.row_dimensions[2].height = 30
    box(ws, 3, 7, 3, 6 + len(REQ), '필수 양식 (아니오 = 이 사업장은 안 냄 → 제출현황에 —)', f=font(8.5, True, MUTED), bg=TINT, al=CENTER)
    heads = ['코드', '사업장명', '담당자', '연락처', '이메일', '운영'] + REQ + ['메모']
    for i, h in enumerate(heads, 1):
        head_cell(ws, SITE_HDR, i, h, size=9)
    ws.row_dimensions[SITE_HDR].height = 22
    for k in range(N_SITES):
        r = SITE_TOP + k
        ex = EXAMPLES[k] if k < len(EXAMPLES) else (None,) * 5
        for i, v in enumerate(ex, 1):
            body_cell(ws, r, i, v, size=10, bold=i == 1, al=CENTER if i in (1, 3) else None)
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
    ws.conditional_formatting.add(f'A{SITE_TOP}:A{bot}',
                                  FormulaRule(formula=[f'AND($A{SITE_TOP}<>"",COUNTIF($A${SITE_TOP}:$A${bot},$A{SITE_TOP})>1)'],
                                              fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.freeze_panes = f'C{SITE_TOP}'
    return ws


# ---------------------------------------------------------------- 계산(숨김)
def sheet_calc(wb):
    """제출현황 칸마다 0(없음)·1(작성중)·2(제출) 과 F07 입력 일수. 제출현황과 같은 줄·열."""
    ws = wb.create_sheet('계산')
    ws.sheet_state = 'hidden'
    ws['A1'] = '제출현황용 개수(숨김). 0 = 없음, 1 = 작성중, 2 = 제출. 고치지 마세요.'
    ws['A1'].font = font(9, color=MUTED)
    ws['A2'], ws['B2'], ws['C2'], ws['D2'] = '점검', f'=COUNTIFS({R("구분")},"오류")', None, None
    ws['A3'], ws['B3'], ws['C3'], ws['D3'] = '', '못 읽은 파일', '목록에 없는 코드', '기준일 빈 문서'
    for d in DUE:
        ws[f'{BOARD_COL[d["col"]]}{BOARD_TOP - 1}'] = d['col']
    ws[f'{BOARD_COL["F07일수"]}{BOARD_TOP - 1}'] = 'F07일수'
    cnt_col = L(X_COL(BOARD_LAST) + 1)          # 사업장별 META 수(목록에 없는 코드 찾기)
    ws[f'{cnt_col}{BOARD_TOP - 1}'] = 'META'
    for k in range(N_SITES):
        r = BOARD_TOP + k
        s = SITE_TOP + k
        ws[f'A{r}'] = f'=IF(TRIM(사업장!$A{s})="","",TRIM(사업장!$A{s}))'
        a = f'$A{r}'
        for d in DUE:
            base = (f'{R("구분")},"META",{R("양식")},"{d["form"]}",{R("사업장코드")},{a},'
                    f'{R("기간")},{d["key"] if d["col"] != "F06" else "기준월키"}&"*"')
            if d['col'] == 'F08B':
                # 쓰지 않은 분기도 META 줄이 있다 → 실사일(기준일)이 적힌 것만 제출. 품목만 적었으면 작성중.
                draft = (f'{R("구분")},"표",{R("양식")},"F08B",{R("사업장코드")},{a},{R("기간")},기준분기키&"*",'
                         f'{R("항목코드")},"sec_stock.name",{R("값")},"?*"')
                f = f'=IF({a}="","",IF(COUNTIFS({base},{R("기준일")},"?*")>0,2,IF(COUNTIFS({draft})>0,1,0)))'
            else:
                f = f'=IF({a}="","",IF(COUNTIFS({base},{R("상태")},"제출")>0,2,IF(COUNTIFS({base})>0,1,0)))'
            ws[f'{BOARD_COL[d["col"]]}{r}'] = f
        # F07 입력 일수 = 요약 줄 checkedCount(근무조별 점검한 날 수). 주간 것, 없으면 야간 것(= 둘 중 큰 값)
        dbase = (f'{R("값")},{R("양식")},"F07",{R("사업장코드")},{a},{R("기간")},기준월키&"*",{R("구분")},"요약",'
                 f'{R("항목코드")},"checkedCount",{R("비고")}')
        ws[f'{BOARD_COL["F07일수"]}{r}'] = (
            f'=IF({a}="","",IF(SUMIFS({dbase},"주간")>0,SUMIFS({dbase},"주간"),SUMIFS({dbase},"야간")))')
        ws[f'{cnt_col}{r}'] = f'=IF({a}="",0,COUNTIFS({R("구분")},"META",{R("양식")},"?*",{R("사업장코드")},{a}))'
    ws['C2'] = (f'=MAX(0,COUNTIFS({R("구분")},"META",{R("양식")},"?*")-SUM({cnt_col}{BOARD_TOP}:{cnt_col}{BOARD_BOT}))')
    nodate = f'{R("구분")},"META",{R("양식")},"?*",{R("양식")},"<>F08B"'
    ws['D2'] = f'=COUNTIFS({nodate})-COUNTIFS({nodate},{R("기준일")},"?*")'
    protect(ws)
    return ws


# ---------------------------------------------------------------- 제출현황
def sheet_board(wb):
    ws = wb.create_sheet('제출현황')
    ws.sheet_properties.tabColor = '1E6B3A'
    page(ws, title_rows=f'4:{BOARD_TOP - 1}')
    widths = {'A': 7, 'B': 17, 'C': 8, 'D': 12.5}
    for col in STATUS_COLS:
        widths[col] = 9.2
    widths[BOARD_COL['F07일수']] = 8.5
    widths[RATE_COL] = 8
    widths[MISS_COL] = 7
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    last_i = X_COL(BOARD_LAST)
    box(ws, 1, 1, 1, 8, '="제출 현황 — "&YEAR(기준월)&"년 "&MONTH(기준월)&"월 기준"', f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    box(ws, 2, 1, 2, 8, '="분기 "&기준분기키&"  ·  반기 "&기준반기키&"  ·  오늘 "&YEAR(오늘)&"-"&RIGHT("0"&MONTH(오늘),2)&"-"&RIGHT("0"&DAY(오늘),2)&"  ·  기준 연월은 \'설정\' 시트에서 바꿉니다"',
        f=font(9, color=MUTED), border=False, al=Alignment(vertical='center'))
    # 자료 점검(오른쪽 위)
    chk = box(ws, 1, 9, 2, last_i,
              '=IF(계산!$B$2+계산!$C$2+계산!$D$2=0,"자료 점검: 이상 없음","자료 점검 — 못 읽은 파일 "&계산!$B$2&" · 목록에 없는 사업장코드 "&계산!$C$2&" · 기준일 빈 문서 "&계산!$D$2&"  → \'원본\' 시트에서 필터로 확인")',
              f=font(9, True, '1E6B3A'), al=Alignment(vertical='center', wrap_text=True, indent=1), bg='F3F8F4')
    ws.conditional_formatting.add('I1:I2', FormulaRule(formula=['LEFT($I$1,9)<>"자료 점검: "'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    # 범례
    c = 1
    legend = [('제출', '제출'), ('작성중', '작성중 — 상태를 "제출"로 안 바꾸고 보냄'), ('미제출', '미제출 — 마감 지남'),
              ('마감 전', '마감 전'), ('—', '— 해당없음·필수 아님')]
    spans = [(1, 2), (3, 6), (7, 9), (10, 11), (12, 14)]
    for (v, text), (c1, c2) in zip(legend, spans):
        bg, fg = ST_COLORS.get(v, ('FFFFFF', MUTED))
        box(ws, 3, c1, 3, c2, text, f=font(8.5, True, fg), bg=bg, al=CENTER)
    ws.row_dimensions[3].height = 18
    # 머리 3줄: 양식·기간 / 마감 / 회수율
    for i, h in enumerate(['코드', '사업장명', '담당자', '연락처'], 1):
        head_cell(ws, 4, i, h)
        ws.merge_cells(start_row=4, start_column=i, end_row=5, end_column=i)
    for d in DUE:
        col = BOARD_COL[d['col']]
        ci = X_COL(col)
        head_cell(ws, 4, ci, f'="{d["label"]}"&CHAR(10)&{d["keyref"]}', size=8.5)
        due = (f'IF(폭염시즌<>"예","시즌 아님",' if d['col'] == 'F06' else '') + \
              f'"마감 "&MONTH({d["due"]})&"/"&DAY({d["due"]})' + (')' if d['col'] == 'F06' else '')
        head_cell(ws, 5, ci, '=' + due, size=8, bg='DDE1EF', color=NAVY)
        if d['col'] == 'F07':
            dc = X_COL(BOARD_COL['F07일수'])
            head_cell(ws, 4, dc, '="F07 입력 일수"&CHAR(10)&"기대 "&일일점검분모&"일"', size=8.5)
            head_cell(ws, 5, dc, '점검한 날', size=8, bg='DDE1EF', color=NAVY)
    head_cell(ws, 4, X_COL(RATE_COL), '사업장\n제출률', size=8.5)
    head_cell(ws, 5, X_COL(RATE_COL), '대상 중', size=8, bg='DDE1EF', color=NAVY)
    head_cell(ws, 4, X_COL(MISS_COL), '미제출', size=8.5)
    head_cell(ws, 5, X_COL(MISS_COL), '건수', size=8, bg='DDE1EF', color=NAVY)
    ws.row_dimensions[4].height = 44
    ws.row_dimensions[5].height = 16
    hr = BOARD_TOP - 1
    box(ws, hr, 1, hr, 4, '양식별 회수율 (제출 / 대상)', f=font(9, True, NAVY), bg=TINT, al=Alignment(vertical='center', indent=1))
    top, bot = BOARD_TOP, BOARD_BOT
    for col in STATUS_COLS:
        rg = f'{col}{top}:{col}{bot}'
        sub = f'COUNTIF({rg},"제출")'
        den = f'(COUNTIF({rg},"제출")+COUNTIF({rg},"작성중")+COUNTIF({rg},"미제출")+COUNTIF({rg},"마감 전"))'
        body_cell(ws, hr, X_COL(col), f'=IF({den}=0,"—",ROUND({sub}/{den}*100,0)&"% ("&{sub}&"/"&{den}&")")',
                  size=8.5, bold=True, color=NAVY, al=CENTER, bg=TINT)
    body_cell(ws, hr, X_COL(BOARD_COL['F07일수']), None, bg=TINT)
    all_rg = f'{FIRST_ST}{top}:{LAST_ST}{bot}'
    body_cell(ws, hr, X_COL(RATE_COL),
              f'=IFERROR(COUNTIF({all_rg},"제출")/(COUNTIF({all_rg},"제출")+COUNTIF({all_rg},"작성중")+COUNTIF({all_rg},"미제출")),"")',
              size=9, bold=True, color=NAVY, al=CENTER, bg=TINT, fmt='0%')
    body_cell(ws, hr, X_COL(MISS_COL), f'=SUM({MISS_COL}{top}:{MISS_COL}{bot})', size=9, bold=True, color='C8281D', al=CENTER, bg=TINT)
    ws.row_dimensions[hr].height = 20
    # 사업장 줄
    for k in range(N_SITES):
        r = BOARD_TOP + k
        s = SITE_TOP + k
        a = f'$A{r}'
        body_cell(ws, r, 1, f'=IF(TRIM(사업장!$A{s})="","",TRIM(사업장!$A{s}))', bold=True, al=CENTER)
        for i, src in ((2, 'B'), (3, 'C'), (4, 'D')):
            body_cell(ws, r, i, f'=IF({a}="","",IF(사업장!${src}{s}="","",사업장!${src}{s}))', size=9 if i > 2 else 9.5,
                      color=INK if i == 2 else MUTED, al=None if i == 2 else CENTER)
        for d in DUE:
            col = BOARD_COL[d['col']]
            req = REQ_COL[d.get('req', d['col'])]
            cond = f'OR(사업장!$F{s}="아니오",사업장!${req}{s}="아니오"' + (',폭염시즌<>"예"' if d['col'] == 'F06' else '') + ')'
            f = (f'=IF({a}="","",IF({cond},"—",CHOOSE(계산!{col}{r}+1,IF(오늘<={d["due"]},"마감 전","미제출"),"작성중","제출")))')
            body_cell(ws, r, X_COL(col), f, size=9, al=CENTER)
        dcol = BOARD_COL['F07일수']
        f07 = BOARD_COL['F07']
        body_cell(ws, r, X_COL(dcol), f'=IF(OR({a}="",{f07}{r}="—"),"",계산!{dcol}{r}&"/"&일일점검분모&"일")', size=9, al=CENTER, color=MUTED)
        rg = f'{FIRST_ST}{r}:{LAST_ST}{r}'
        body_cell(ws, r, X_COL(RATE_COL),
                  f'=IF({a}="","",IFERROR(COUNTIF({rg},"제출")/(COUNTIF({rg},"제출")+COUNTIF({rg},"작성중")+COUNTIF({rg},"미제출")),""))',
                  size=9.5, bold=True, al=CENTER, fmt='0%')
        body_cell(ws, r, X_COL(MISS_COL), f'=IF({a}="","",COUNTIF({rg},"미제출"))', size=9.5, bold=True, al=CENTER)
        ws.row_dimensions[r].height = 19
    status_colors(ws, f'{FIRST_ST}{top}:{LAST_ST}{bot}')
    dcol = BOARD_COL['F07일수']
    ws.conditional_formatting.add(f'{dcol}{top}:{dcol}{bot}', FormulaRule(
        formula=[f'AND({dcol}{top}<>"",IFERROR(VALUE(LEFT({dcol}{top},FIND("/",{dcol}{top})-1)),0)<일일점검분모)'],
        font=Font(name=X.FONT, color='B45309', bold=True)))
    ws.conditional_formatting.add(f'{RATE_COL}{top}:{RATE_COL}{bot}', FormulaRule(
        formula=[f'AND({RATE_COL}{top}<>"",{RATE_COL}{top}<0.8)'], font=Font(name=X.FONT, color='C8281D', bold=True)))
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
    widths = [9, 15, 6.5, 10.5, 14, 30, 6, 6.5, 10.5, 22, 20, 10.5, 9, 7, 24]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    box(ws, 1, 1, 1, 9, '조치 현황 — 주의·불량 항목', f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    box(ws, 1, 10, 1, 15, '불량 = 높음(기한 1일) · 주의 = 보통(기한 7일). 완료일이 적히면 완료.', f=font(8.5, color=MUTED), border=False,
        al=Alignment(vertical='center', horizontal='right'))
    st = f'$M${ACT_HDR + 1}:$M$1048576'
    cards = [
        ('기한경과', f'=COUNTIF({st},"기한경과")', 'FDE3E1', 'C8281D'),
        ('진행중', f'=COUNTIF({st},"진행중")', 'FFF1D6', '8A5A00'),
        ('완료', f'=COUNTIF({st},"완료")', 'E3F1E7', '1E6B3A'),
        ('목록 합계', f'=COUNTIF({st},"기한경과")+COUNTIF({st},"진행중")+COUNTIF({st},"완료")', TINT, NAVY),
    ]
    c = 1
    for (label, f, bg, fg), w in zip(cards, [3, 3, 3, 3]):
        box(ws, 2, c, 2, c + w - 1, label, f=font(8.5, True, fg), bg=bg, al=CENTER)
        box(ws, 3, c, 3, c + w - 1, f, f=font(16, True, fg), bg=bg, al=CENTER, fmt='0"건"')
        c += w
    # 원본 기준(붙여 넣기 방식에서도 나오는 숫자)
    def tot(extra=''):
        return '+'.join(f'COUNTIFS({R("구분")},"{g}",{R("판정")},"{j}"{extra})' for g in ('점검', '조치') for j in ('주의', '불량'))
    done = tot(f',{R("조치완료일")},"?*"')
    box(ws, 2, 13, 2, 15, '원본 기준(쿼리 없이도)', f=font(8.5, True, MUTED), bg=TINT, al=CENTER)
    box(ws, 3, 13, 3, 15, f'="주의·불량 "&({tot()})&" · 완료일 없음 "&(({tot()})-({done}))',
        f=font(9.5, True, NAVY), bg=TINT, al=CENTER)
    ws.row_dimensions[2].height = 17
    ws.row_dimensions[3].height = 30
    box(ws, 4, 1, 4, 15, "아래 표는 파워 쿼리 '조치'가 채웁니다(데이터 > 모두 새로 고침). 처음 한 번 '사용법' 대로 이 시트 A5 에 붙입니다. "
                         "붙여 넣기 방식이면 '원본' 시트에서 필터(구분 = 점검·조치, 판정 = 주의·불량)로 봅니다.",
        f=font(8.5, color=MUTED), border=False, al=Alignment(vertical='center', wrap_text=True))
    ws.row_dimensions[4].height = 26
    for i, h in enumerate(ACT_COLS, 1):
        head_cell(ws, ACT_HDR, i, h)
    ws.row_dimensions[ACT_HDR].height = 20
    status_ref = f'M{ACT_HDR + 1}:M5000'
    ws.conditional_formatting.add(status_ref, CellIsRule(operator='equal', formula=['"기한경과"'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(status_ref, CellIsRule(operator='equal', formula=['"진행중"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(status_ref, CellIsRule(operator='equal', formula=['"완료"'], fill=fill('E3F1E7'), font=Font(name=X.FONT, color='1E6B3A')))
    ws.conditional_formatting.add(f'H{ACT_HDR + 1}:H5000', CellIsRule(operator='equal', formula=['"높음"'], font=Font(name=X.FONT, color='C8281D', bold=True)))
    X.judge_colors(ws, f'G{ACT_HDR + 1}:G5000')
    for col in 'DIL':
        for r in range(ACT_HDR + 1, ACT_HDR + 3):
            ws[f'{col}{r}'].number_format = 'yyyy-mm-dd'
    ws.freeze_panes = f'A{ACT_HDR + 1}'
    return ws


# ---------------------------------------------------------------- 요약
METRICS = [
    ('받은 문서', 'docs', '받은 파일의 문서 수(META 줄). 날짜 = 문서의 기준일'),
    ('재해·사고 (F04)', 'F04', ''),
    ('아차·제안 (F02)', 'F02', ''),
    ('수칙 위반 (F05)', 'F05', ''),
    ('작업중지 (F10)', 'F10', ''),
    ('작업허가 (N3)', 'N3', ''),
    ('교육 실시 (N1)', 'N1', '교육일 기준'),
    ('훈련 실시 (N2)', 'N2', '훈련일 기준'),
    ('주의·불량 항목', 'warn', '점검표·이상 기록의 주의·불량'),
    ('미완료 조치', 'open', '주의·불량 중 조치완료일 없음'),
]


def metric_formula(kind, dk, site=None, warn_ref=None):
    """dk = 날짜 키 수식(예: 기준연도&"-03" 또는 기준연도키). site = 사업장코드 칸.
    warn_ref = 같은 줄·열의 '주의·불량' 칸(미완료 = 주의·불량 − 완료일 있는 것, 다시 세지 않게)."""
    s = f',{R("사업장코드")},{site}' if site else ''
    when = f'{R("기준일")},{dk}&"*"'
    if kind == 'docs':
        return f'COUNTIFS({R("구분")},"META",{when}{s})'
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
S2_TOP = S2_HDR + 1


def sheet_summary(wb):
    ws = wb.create_sheet('요약')
    ws.sheet_properties.tabColor = NAVY
    page(ws)
    ws.column_dimensions['A'].width = 24
    for i in range(2, 15):
        ws.column_dimensions[L(i)].width = 8.2
    box(ws, 1, 1, 1, 14, '="요약 — "&기준연도&"년"', f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    box(ws, 2, 1, 2, 14, "모든 숫자는 '원본' 시트에서 셉니다. 달은 문서의 기준일(이상 기록은 발생일, 교육·훈련은 실시일) 기준. "
                         "연도는 '설정'의 기준 연월을 따릅니다.", f=font(9, color=MUTED), border=False, al=Alignment(vertical='center', wrap_text=True))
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
    for k in range(N_SITES):
        rr = S2_TOP + k
        s = SITE_TOP + k
        body_cell(ws, rr, 1, f'=IF(TRIM(사업장!$A{s})="","",TRIM(사업장!$A{s})&"  "&사업장!$B{s})', size=9.5, bold=True)
        # 사업장코드 = 사업장 시트 코드 칸(TRIM 은 COUNTIFS 조건 안에서)
        site = f'TRIM(사업장!$A{s})'
        for i, (label, kind, _) in enumerate(METRICS, 2):
            body_cell(ws, rr, i, f'=IF(TRIM(사업장!$A{s})="","",{metric_formula(kind, "기준연도키", site, f"{L(i - 1)}{rr}")})', size=9.5, al=CENTER,
                      fmt='#,##0;-#,##0;"·"')
        ws.row_dimensions[rr].height = 18
    bot = S2_TOP + N_SITES - 1
    tr = bot + 1
    body_cell(ws, tr, 1, '합계', bold=True, bg=TINT, color=NAVY)
    for i in range(2, 2 + len(METRICS)):
        body_cell(ws, tr, i, f'=SUM({L(i)}{S2_TOP}:{L(i)}{bot})', bold=True, bg=TINT, color=NAVY, al=CENTER, fmt='#,##0;-#,##0;"·"')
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
    ws['B2'] = (f'HDS(주) 안전경영지원실 · 양식 {X.VERSION} · 사업장 엑셀 양식(16종)의 맨 뒤 \'취합\' 표를 모아 봅니다.')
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
        opt = '(선택) ' if q not in ('원본', '조치') else ''
        load = ' · 로드는 "연결만 만들기"' if opt else ''
        c = ws.cell(r, 2, f'{opt}[{q} 코드] — {rng[q]} 를 선택해 복사(Ctrl+C) → 고급 편집기에 붙여 넣기. 쿼리 이름은 "{q}"{load}')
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
    ws.sheet_view.zoomScale = 100
    return ws


def guide_text(rng_src, rng_act):
    return [
        '# 이 파일이 하는 일',
        '사업장에서 받은 엑셀 파일을 폴더 하나에 모아 두고 [데이터 > 모두 새로 고침] 을 누르면, 모든 파일의 \'취합\' 표가 \'원본\' 시트에 모이고 '
        '제출현황·조치현황·요약이 저절로 바뀝니다. 흰 칸만 손으로 고치고, 나머지는 수식이니 그대로 둡니다.',
        '# 처음 한 번만 (10분)',
        '1. 받은 파일을 모을 폴더를 만듭니다. 예: C:\\HDS취합\\2026  (해마다 새 폴더를 쓰면 새로 고침이 빨라집니다)',
        '2. \'설정\' 시트의 [취합 폴더] 칸에 그 폴더 경로를 적습니다. 탐색기 주소창을 눌러 복사한 뒤 붙여 넣으면 정확합니다.',
        '3. \'사업장\' 시트에 사업장 코드·이름·담당자를 적습니다. 코드는 사업장에 알려 준 코드(S001 …)와 똑같아야 합니다. 그 사업장이 안 내는 양식은 "아니오".',
        '4. 개인 정보 수준: 데이터 > 데이터 가져오기 > 쿼리 옵션 > (왼쪽) 현재 통합 문서 > 개인 정보 > "개인 정보 수준 무시…" 를 고르고 확인. '
        '(안 하면 "방화벽(Formula.Firewall)" 오류나 개인 정보 수준을 묻는 노란 줄이 나올 수 있습니다. 노란 줄이 나오면 [계속] → 둘 다 "조직" → 저장.)',
        f'5. 쿼리 \'원본\' 만들기: 데이터 > 데이터 가져오기 > 기타 원본에서 > 빈 쿼리 → 편집기의 홈 > 고급 편집기 → 안의 글을 모두 지우고, '
        f'이 시트 아래 [원본 코드] 칸({rng_src})을 선택해 복사(Ctrl+C)한 뒤 붙여 넣기(Ctrl+V) → 완료.',
        '6. 오른쪽 \'쿼리 설정\'의 이름(쿼리1)을 원본 으로 바꿉니다. 이름이 정확히 \'원본\' 이어야 두 번째 쿼리가 찾습니다.',
        '7. 홈 > 닫기 및 로드 ▼ > 닫기 및 다음으로 로드 → "표", "기존 워크시트" 를 고르고 칸에 =원본!$A$1 → 확인. \'원본\' 시트에 자료가 들어옵니다.',
        f'8. 쿼리 \'조치\' 만들기: 5~7을 한 번 더. [조치 코드]({rng_act})를 붙여 넣고, 이름은 조치, 넣을 곳은 =조치현황!$A$5.',
        '9. 저장합니다(.xlsx 그대로). 다음부터는 아래 \'매번 하는 일\'만 하면 됩니다.',
        '# 매번 하는 일',
        '1. 사업장에서 받은 파일을 이름 그대로 취합 폴더에 저장합니다. 같은 이름이면 덮어쓰기 — 수정본이 예전 것을 대신합니다.',
        '2. 이 파일을 열고 데이터 > 모두 새로 고침. 파일이 많으면 몇 분 걸립니다. 받은 파일은 엑셀에서 닫아 둡니다(열려 있으면 못 읽을 수 있음).',
        '3. \'제출현황\': 초록 제출 · 노랑 작성중(상태를 "제출"로 안 바꾸고 보냄) · 빨강 미제출(마감 지남) · 회색 마감 전 · — 해당없음. '
        '오른쪽 위 \'자료 점검\'이 빨가면 \'원본\' 시트에서 필터로 찾습니다(구분 = 오류 → 못 읽은 파일, 구분 = META → 사업장코드 확인).',
        '4. \'조치현황\': 기한경과(빨강)부터 사업장에 연락합니다. 조치가 끝나면 사업장이 자기 파일의 조치 내용·완료일을 채워 같은 이름으로 다시 보냅니다.',
        '5. \'요약\': 월별·사업장별 숫자를 보고서에 씁니다.',
        '6. 달이 바뀌면 \'설정\'의 기준 연월을 바꿉니다(보통 지난달). 분기·반기·연도 칸은 저절로 따라갑니다.',
        '# 파워 쿼리를 못 쓸 때 (붙여 넣기)',
        '1. 사업장 파일을 열고 맨 뒤 회색 탭 \'취합\' 으로 갑니다. 보호구 관리대장(08)은 \'취합_F08A\' ~ \'취합_F08C\' 6개를 모두 합니다.',
        '2. 표 머리의 \'구분\' ▼ 필터에서 "일별"과 "(필드 값 없음)"을 끕니다(일일점검은 날짜별 줄이 수천 줄이라 빼고, 수는 요약 줄로 셉니다). '
        '그다음 표 안 아무 칸을 누르고 Ctrl+A(표 내용만 선택) → Ctrl+C. 필터로 숨긴 줄은 복사되지 않습니다.',
        '3. 이 파일 \'원본\' 시트 A열의 첫 빈 칸을 누르고 홈 > 붙여넣기 ▼ > 값(123). 반드시 "값"으로 — 그냥 붙여 넣으면 다른 파일을 가리키는 수식이 들어옵니다.',
        '4. 같은 문서를 다시 붙일 때는 예전 줄을 먼저 지웁니다(문서키 열 필터 → 줄 삭제). 파일명 열(S)은 비워도 됩니다.',
        '5. 제출현황·요약은 그대로 돌아갑니다. 조치현황 목록(기한경과 판정)은 파워 쿼리에서만 나오므로 \'원본\'에서 필터(구분 = 점검·조치, 판정 = 주의·불량)로 봅니다.',
        '6. 나중에 파워 쿼리를 붙이면 붙여 넣은 줄은 모두 지우고 시작합니다.',
        '# 알아 둘 것',
        '• 집계 수식은 \'원본\' 의 열 전체를 셉니다. 자료가 늘어도 수식을 고칠 일이 없습니다. \'원본\'의 열 순서·머리 이름은 바꾸지 마세요.',
        '• \'원본\' 에는 빈 줄과 일일점검(F07)의 날짜별 줄(구분 = 일별)을 싣지 않습니다. 일일점검은 파일마다 있는 요약 줄(점검한 날 수 등)과 이상·조치 기록 줄로 셉니다. '
        '날짜별 줄이 꼭 필요하면 맨 아래 (선택) [일일점검_일별 코드] 를 같은 방법으로 만들되, 닫기 및 다음으로 로드에서 "연결만 만들기"를 고릅니다.',
        '• 폴더의 하위 폴더까지 읽습니다. 버릴 파일은 폴더 밖으로 옮깁니다. 이름이 ~$ 로 시작하는 임시 파일과 \'본사_취합관리\' 파일은 읽지 않습니다.',
        '• 사업장 줄을 늘리려면 \'사업장\' 시트 빈 줄(60줄)에 적습니다. 문 닫은 사업장은 지우지 말고 운영을 "아니오"로.',
        '• 마감 날짜 규칙은 \'설정\' 시트 아래 표의 "여유(일)" 로 바꿉니다.',
        '• 쿼리 코드는 excel 폴더의 hq_query.m 에도 있습니다(메모장으로 열어 해당 부분만 복사해도 됩니다).',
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
