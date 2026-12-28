"""
hdsxl — HDS 안전장부 엑셀 양식 공통 생성기 (openpyxl)

설계 요약 (자세한 규칙은 excel/README.md)
- 입력 시트: 사람이 쓰는 양식. A4 세로, 12칸 격자(A~L). 칸이 많은 표는 A4 가로 시트로 따로 뺀다.
- 취합 시트: 모든 양식이 똑같은 열을 가진 표(Excel Table) '취합_<코드>' 를 갖는다.
  표의 각 행은 입력 칸 하나를 수식으로 따라 읽는다(세로형: 항목코드·값·판정…).
  본사는 파일들을 한 폴더에 모아 파워 쿼리로 '취합'으로 시작하는 표를 모두 합친다.
- 목록 시트(숨김): 드롭다운 목록.
"""
import json
import math
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.defined_name import DefinedName

ROOT = Path(__file__).resolve().parent.parent
FORMS = None
VERSION = '2026-12'

# ---------------------------------------------------------------- 양식 정의
def forms_data():
    global FORMS
    if FORMS is None:
        s = (ROOT / 'gas' / 'FormsData.html').read_text(encoding='utf-8')
        FORMS = json.loads(re.search(r'>(\{.*\})</script>', s, re.S).group(1))
    return FORMS


def form_def(code):
    for f in forms_data()['forms']:
        if f['code'] == code:
            return f
    raise KeyError(code)


# ---------------------------------------------------------------- 스타일
FONT = '맑은 고딕'
NAVY, INK, RED = '223189', '14183C', 'E03024'
TINT, LINE, MUTED = 'F3F4F8', 'C9CCD9', '5B6078'
CALC = 'EDEFF6'
MUST, SKIP = 'FFF2AE', 'E4E6EE'       # 꼭 적을 칸(적으면 흰색이 된다) / 지금은 안 적어도 되는 칸


def font(size=10, bold=False, color=INK, italic=False):
    return Font(name=FONT, size=size, bold=bold, color=color, italic=italic)


def fill(hex_):
    return PatternFill('solid', start_color=hex_, end_color=hex_)


THIN = Side(style='thin', color=LINE)
MED = Side(style='medium', color=INK)
B_ALL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical='center')
WRAP_TOP = Alignment(wrap_text=True, vertical='top')
CENTER = Alignment(horizontal='center', vertical='center', wrap_text=True)

GRID = 12            # 입력 시트 격자 칸 수
COLW = 7.6           # 격자 한 칸 너비
EFF = 20             # 점검표의 실제 판정을 모아 두는 숨긴 열(T)
CHAR_W = 1.9         # 한글 한 글자가 차지하는 대략 너비(열 너비 단위, 10pt)


def est_lines(text, width_units, size=10):
    """줄 수 어림: 한글은 글자당 0.19×크기, 그 밖은 0.1×크기 열 너비 단위."""
    if not text:
        return 1
    lines = 0
    for part in str(text).split('\n'):
        w = sum(0.19 * size if ord(ch) > 0x2E80 else 0.1 * size for ch in part)
        lines += max(1, math.ceil(w / max(1.0, width_units * 0.97)))
    return lines


def row_h(lines, size=10, min_h=18):
    return max(min_h, round(lines * (size * 1.45) + 5, 1))


def box(ws, r1, c1, r2, c2, value=None, *, f=None, bg=None, al=None, border=True, fmt=None, lock=None):
    """사각 영역을 병합하고 값·서식을 넣는다(병합 영역 모든 칸에 테두리·배경)."""
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(r, c)
            if border:
                cell.border = B_ALL
            if bg:
                cell.fill = fill(bg)
            if lock is not None:
                cell.protection = Protection(locked=lock)
    if r2 > r1 or c2 > c1:
        ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)
    cell = ws.cell(r1, c1)
    if value is not None:
        cell.value = value
    if f:
        cell.font = f
    cell.alignment = al or WRAP
    if fmt:
        cell.number_format = fmt
    return cell


def addr(ws, r, c, absolute=True, sheet=True):
    a = f'${L(c)}${r}' if absolute else f'{L(c)}{r}'
    if sheet:
        return f"'{ws.title}'!{a}"
    return a


# ---------------------------------------------------------------- 목록(드롭다운)
class Lists:
    """숨김 시트 '목록'에 드롭다운 목록을 모아 두고 데이터 유효성으로 연결한다."""

    def __init__(self, wb):
        self.wb = wb
        self.ws = wb.create_sheet('목록')
        self.ws.sheet_state = 'hidden'
        self.cols = {}

    def ref(self, options):
        key = tuple(options)
        if key not in self.cols:
            c = len(self.cols) + 1
            for i, o in enumerate(options, 1):
                self.ws.cell(i, c, o)
            self.cols[key] = f"목록!${L(c)}$1:${L(c)}${len(options)}"
        return self.cols[key]

    def apply(self, ws, cell_range, options, prompt=None):
        dv = DataValidation(type='list', formula1='=' + self.ref(options), allow_blank=True, showDropDown=False)
        dv.error = '목록에서 골라 주세요.'
        dv.errorTitle = '입력 확인'
        dv.showErrorMessage = True
        if prompt:
            dv.prompt = prompt[:250]
            dv.showInputMessage = True
        ws.add_data_validation(dv)
        dv.add(cell_range)
        return dv


def number_validation(ws, cell_range, lo=None, hi=None, integer=False):
    kind = 'whole' if integer else 'decimal'
    if lo is not None and hi is not None:
        dv = DataValidation(type=kind, operator='between', formula1=str(lo), formula2=str(hi), allow_blank=True)
    elif lo is not None:
        dv = DataValidation(type=kind, operator='greaterThanOrEqual', formula1=str(lo), allow_blank=True)
    else:
        dv = DataValidation(type=kind, operator='between', formula1='-1E+12', formula2='1E+12', allow_blank=True)
    dv.error = '숫자로 적어 주세요.' + (f' ({lo}~{hi})' if lo is not None and hi is not None else '')
    dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add(cell_range)


def date_validation(ws, cell_range, kind='date', past=False):
    """past: 이미 일어난 일의 날짜(내일부터는 못 적는다 — 새해에 연도를 틀리면 본사 화면에서 사라진다)."""
    dv = DataValidation(type='date', operator='between', formula1='36526', formula2='TODAY()+1' if past else '73051', allow_blank=True)
    dv.error = ('날짜와 시각을 함께 기재. 예: 2026-12-03 09:30' if kind == 'datetime' else '날짜로 기재. 예: 2026-11-02') + ('\n오늘 이후 일시는 입력 불가(연도 확인).' if past else '')
    dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add(cell_range)


JUDGE = ['양호', '주의', '불량', '해당없음']
STATUS = ['작성중', '제출']
YESNO = ['예', '아니오']


def judge_colors(ws, rng):
    ws.conditional_formatting.add(rng, CellIsRule(operator='equal', formula=['"불량"'], fill=fill('FDE3E1'), font=Font(name=FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(rng, CellIsRule(operator='equal', formula=['"주의"'], fill=fill('FFF1D6'), font=Font(name=FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(rng, CellIsRule(operator='equal', formula=['"양호"'], fill=fill('EAF4EE'), font=Font(name=FONT, color='1E6B3A')))


# ---------------------------------------------------------------- 기간·문서 키
PERIOD_LABEL = {
    'daily': '점검 월', 'monthly': '보고 월', 'quarterly': '점검일', 'half': '실시일',
    'annual': '평가일', 'season': '점검일', 'event': '발생·작성일',
}


def period_formula(kind, d):
    """기준일 칸 d 로 기간 키를 만든다."""
    if kind in ('daily', 'monthly', 'season', 'event'):
        return f'IF({d}="","",TEXT({d},"yyyy-mm"))'
    if kind == 'quarterly':
        return f'IF({d}="","",YEAR({d})&"-Q"&ROUNDUP(MONTH({d})/3,0))'
    if kind == 'half':
        return f'IF({d}="","",YEAR({d})&"-H"&IF(MONTH({d})<=6,1,2))'
    if kind == 'annual':
        return f'IF({d}="","",YEAR({d})&"")'
    return f'IF({d}="","",TEXT({d},"yyyy-mm-dd"))'


def key_part_formula(kind, d):
    """파일 이름·문서키의 기간 부분: 정기 양식은 기간, 수시·연간 양식은 날짜."""
    if kind in ('event', 'annual'):
        return f'IF({d}="","날짜",TEXT({d},"yyyy-mm-dd"))'
    return period_formula(kind, d).replace(f'IF({d}="","",', f'IF({d}="","기간",', 1)


# ---------------------------------------------------------------- 취합 수집기
COLLECT_COLS = ['양식', '양식명', '사업장코드', '사업장명', '기간', '기준일', '작성자', '상태',
                '구분', '순번', '항목코드', '항목명', '값', '판정', '비고', '조치내용', '조치완료일', '문서키']


class Collector:
    """취합 표의 행(입력 칸을 따라 읽는 수식)을 모은다."""

    def __init__(self):
        self.rows = []

    def add(self, kind, code, name, value=None, judge=None, note=None, action=None, done=None, seq=0):
        self.rows.append(dict(kind=kind, seq=seq, code=code, name=name, value=value, judge=judge,
                              note=note, action=action, done=done))


def ref_value(ref, ftype=None):
    """입력 칸 참조 → 취합 값 수식(빈칸은 빈 문자열, 날짜·시각은 글자로)."""
    if ref is None:
        return None
    if ftype == 'date':
        return f'=IF({ref}="","",IF(ISNUMBER({ref}),TEXT({ref},"yyyy-mm-dd"),{ref}))'
    if ftype == 'datetime':
        return f'=IF({ref}="","",IF(ISNUMBER({ref}),TEXT({ref},"yyyy-mm-dd hh:mm"),{ref}))'
    if ftype == 'time':
        return f'=IF({ref}="","",IF(ISNUMBER({ref}),TEXT({ref},"hh:mm"),{ref}))'
    return f'=IF({ref}="","",{ref})'


def write_collect_sheet(wb, table_name, form_code, form_title, head, collector, sheet_title=None):
    """취합 시트 작성. head = dict(site, siteName, date, period, writer, status, key) 수식/참조."""
    ws = wb.create_sheet(sheet_title or table_name[:31])
    ws.sheet_properties.tabColor = '8A8FA3'
    ws['A1'] = '본사 취합용 표입니다. 입력 시트 내용을 자동으로 따라 읽으니 고치지 마세요.'
    ws['A1'].font = font(9, color=MUTED)
    hr = 3
    for i, h in enumerate(COLLECT_COLS, 1):
        c = ws.cell(hr, i, h)
        c.font = font(9, True, 'FFFFFF')
        c.fill = fill(NAVY)
    common = {
        '양식': f'="{form_code}"', '양식명': f'="{form_title}"',
        '사업장코드': f'=IF({head["site"]}="","",{head["site"]})',
        '사업장명': f'=IF({head["siteName"]}="","",{head["siteName"]})',
        '기간': f'={head["period"]}', '기준일': f'=IF({head["date"]}="","",TEXT({head["date"]},"yyyy-mm-dd"))',
        '작성자': f'=IF({head["writer"]}="","",{head["writer"]})',
        '상태': f'=IF({head["status"]}="","작성중",{head["status"]})', '문서키': f'={head["key"]}',
    }
    rows = [dict(kind='META', seq=0, code='_META', name='문서', value=f'={head["key"]}')] + collector.rows
    for k, row in enumerate(rows):
        r = hr + 1 + k
        vals = dict(common)
        vals.update({'구분': row['kind'], '순번': row['seq'], '항목코드': row['code'], '항목명': row['name'],
                     '값': row.get('value'), '판정': row.get('judge'), '비고': row.get('note'),
                     '조치내용': row.get('action'), '조치완료일': row.get('done')})
        for i, h in enumerate(COLLECT_COLS, 1):
            v = vals.get(h)
            if v is None:
                v = ''
            ws.cell(r, i, v).font = font(9)
    last = hr + len(rows)
    t = Table(displayName=table_name, ref=f'A{hr}:{L(len(COLLECT_COLS))}{last}')
    t.tableStyleInfo = TableStyleInfo(name='TableStyleLight9', showRowStripes=True)
    ws.add_table(t)
    widths = [6, 14, 10, 14, 9, 11, 9, 7, 6, 5, 14, 34, 20, 8, 20, 20, 11, 30]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    ws.freeze_panes = ws.cell(hr + 1, 1)
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_area = 'A1:L1'   # 취합 표는 본사 취합용 — 인쇄에는 안내 한 줄만
    ws.protection.sheet = True
    ws.protection.autoFilter = False
    ws.protection.sort = False
    return ws


# ---------------------------------------------------------------- 입력 시트
class Sheet:
    """12칸 격자 입력 시트. 위에서 아래로 블록을 쌓는다."""

    def __init__(self, wb, title, lists, landscape=False, ncols=GRID, colw=COLW):
        self.wb = wb
        self.ws = wb.create_sheet(title[:31]) if wb.worksheets and wb.worksheets[0].title != 'Sheet' else self._first(wb, title)
        self.lists = lists
        self.r = 1
        self.ncols = ncols
        for c in range(1, ncols + 1):
            self.ws.column_dimensions[L(c)].width = colw
        ws = self.ws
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
        self.fields = {}       # id → (ref, type)
        self.ranges = {}       # 섹션/열 id → 범위 문자열
        self.easy = False      # 노란 칸(꼭 적을 칸)·회색 칸(안 적어도 되는 칸) 표시를 쓸지 — 사업장용 한 파일만
        self.stage, self.hq = 0, False      # 지금 그리는 단계 번호, 본사가 적는 단계인지
        self.past = ()        # 이미 일어난 일의 일시 칸 id
        self.need = []         # (단계, 아직 안 적었으면 1 이 되는 식)
        self.yellow = []       # (단계, 범위, 식) — 앞 단계를 다 적어야 다음 단계가 노래지도록 나중에 칠한다
        self.landscape = landscape
        self.last_break = 0    # 마지막으로 직접 넣은 쪽 나눔 행(그 다음 행부터 새 쪽)

    @staticmethod
    def _first(wb, title):
        ws = wb.worksheets[0]
        ws.title = title[:31]
        return ws

    def keep(self, need_pt):
        """지금 위치부터 need_pt(포인트) 높이 블록이 한 쪽에 들어가지 않으면 그 앞에서 쪽을 나눈다.
        (제목줄·표 머리만 쪽 끝에 남는 것을 막는다. 쪽 크기는 어림이라 약간 넉넉히 잡는다.)"""
        ws = self.ws
        wpt = sum(ws.column_dimensions[L(c)].width or COLW for c in range(1, self.ncols + 1)) * 5.25 + self.ncols * 3.75
        avail_w, avail_h = (784.0, 519.0) if self.landscape else (537.0, 766.0)
        scale = min(1.0, avail_w / wpt)
        page_h = avail_h / scale * 0.93
        off = 0.0
        for r in range(self.last_break + 1, self.r):
            h = ws.row_dimensions[r].height or 15
            if off + h > page_h:
                off = h
            else:
                off += h
        if off > 0 and off + need_pt > page_h and self.r - 1 > self.last_break:
            ws.row_breaks.append(Break(id=self.r - 1))
            self.last_break = self.r - 1

    def width_units(self, c1, c2):
        return sum((self.ws.column_dimensions[L(c)].width or COLW) for c in range(c1, c2 + 1))

    # --- 머리
    def header(self, form, kind_label=None, title=None, key_date=False):
        """제목·결재란·기본 정보(사업장·기준일·작성자·상태·파일 이름). 반환: head dict."""
        ws, n = self.ws, self.ncols
        apps = form.get('approvals') or []
        na = min(len(apps), 4)
        tcol = n - na if na else n
        box(ws, 1, 1, 2, tcol, title or form['title'], f=font(17, True, INK), border=False, al=Alignment(vertical='center', wrap_text=True))
        ws.row_dimensions[1].height = 22
        ws.row_dimensions[2].height = 22
        for i, a in enumerate(apps[:na]):
            c = tcol + 1 + i
            box(ws, 1, c, 1, c, a, f=font(8, True), bg=TINT, al=CENTER)
            box(ws, 2, c, 2, c, None)
        ws.row_dimensions[2].height = 30
        box(ws, 3, 1, 3, n, f"{form.get('docNo', '')}  ·  HDS(주) 안전경영지원실  ·  양식 {VERSION}", f=font(8.5, color=MUTED), border=False)
        ws.row_dimensions[3].height = 15
        # 기본 정보
        r = 5
        lab = kind_label or PERIOD_LABEL.get(form['frequency']['type'], '기준일')
        spans = [(1, 2, '사업장코드'), (3, 6, '사업장명'), (7, 9, lab), (10, n, '작성자')]
        if n != GRID:
            q = n // 4
            spans = [(1, q, '사업장코드'), (q + 1, 2 * q, '사업장명'), (2 * q + 1, 3 * q, lab), (3 * q + 1, n, '작성자')]
        refs = {}
        for c1, c2, t in spans:
            box(ws, r, c1, r, c2, t + (' *' if t != '작성자' else ''), f=font(8.5, True, MUTED), bg=TINT)
            cell = box(ws, r + 1, c1, r + 1, c2, None, f=font(10.5, True), lock=False)
            refs[t] = (r + 1, c1)
        ws.row_dimensions[r].height = 16
        ws.row_dimensions[r + 1].height = 24
        site = addr(ws, *refs['사업장코드'])
        d_rc = refs[lab]
        dcell = ws.cell(*d_rc)
        kind = form['frequency']['type']
        dcell.number_format = 'yyyy-mm' if kind in ('daily', 'monthly') else 'yyyy-mm-dd'
        date_validation(ws, addr(ws, *d_rc, sheet=False))
        ws.cell(*refs['사업장코드']).comment = Comment('본사가 정해 준 사업장 코드(예: S001)를 적습니다. 모든 양식에 같은 코드를 씁니다.', 'HDS')
        dcell.comment = Comment({'daily': '그 달의 아무 날짜(예: 2026-11-01)', 'monthly': '보고하는 달의 아무 날짜(예: 2026-10-01)'}.get(kind, '날짜를 2026-11-02 처럼 적습니다.'), 'HDS')
        r += 2
        box(ws, r, 1, r, 3, '상태', f=font(8.5, True, MUTED), bg=TINT)
        box(ws, r, 4, r, n, '이 파일을 저장할 이름 (본사에 보낼 때 이 이름 그대로)', f=font(8.5, True, MUTED), bg=TINT)
        st = box(ws, r + 1, 1, r + 1, 3, '작성중', f=font(10.5, True), lock=False, al=CENTER)
        self.lists.apply(ws, addr(ws, r + 1, 1, sheet=False), STATUS, '다 쓰고 본사에 보낼 때 "제출"로 바꿉니다.')
        ws.conditional_formatting.add(addr(ws, r + 1, 1, sheet=False), CellIsRule(operator='equal', formula=['"제출"'], fill=fill('E6EAF7'), font=Font(name=FONT, color=NAVY, bold=True)))
        d = addr(ws, *d_rc)
        code = form['code']
        keyf = (f'IF({site}="","사업장코드",{site})&"_{code}_"&' + key_part_formula('event' if key_date else kind, d))
        box(ws, r + 1, 4, r + 1, n, f'={keyf}&".xlsx"', f=font(10.5, True, NAVY), bg=CALC)
        ws.row_dimensions[r].height = 16
        ws.row_dimensions[r + 1].height = 24
        self.r = r + 2
        due = (form.get('frequency') or {}).get('due')
        if due:
            box(ws, self.r, 1, self.r, n, '언제 내나  ' + due, f=font(8.5, color=MUTED), border=False, al=WRAP)
            ws.row_dimensions[self.r].height = row_h(est_lines(due, self.width_units(1, n) - 8, 8.5), 8.5, 14)
            self.r += 1
        self.r += 1
        head = dict(site=site, siteName=addr(ws, *refs['사업장명']), date=d,
                    period=period_formula(kind, d), writer=addr(ws, *refs['작성자']),
                    status=addr(ws, r + 1, 1), key=keyf)
        ws.freeze_panes = None
        return head

    # --- 블록
    def band(self, text, sub=None, color=NAVY, need=90):
        ws, n = self.ws, self.ncols
        self.keep(need)
        box(ws, self.r, 1, self.r, n, text + (f'   {sub}' if sub else ''), f=font(11, True, 'FFFFFF'), bg=color, al=Alignment(vertical='center', indent=1, wrap_text=True), border=False)
        ws.row_dimensions[self.r].height = 22
        self.r += 1

    def stage_band(self, text, need=170):
        ws, n = self.ws, self.ncols
        self.keep(need)
        self.r += 1
        box(ws, self.r, 1, self.r, n, text, f=font(12, True, RED), al=Alignment(vertical='bottom', wrap_text=True), border=False)
        for c in range(1, n + 1):
            ws.cell(self.r, c).border = Border(bottom=Side(style='medium', color=RED))
        ws.row_dimensions[self.r].height = 24
        self.r += 1

    def note(self, text, tone=None):
        ws, n = self.ws, self.ncols
        bg = 'FDF0EF' if tone in ('warn', 'danger', 'neg') else TINT
        box(ws, self.r, 1, self.r, n, text, f=font(9, color='363A58'), bg=bg, border=False, al=Alignment(wrap_text=True, vertical='center', indent=1))
        ws.row_dimensions[self.r].height = row_h(est_lines(text, self.width_units(1, n) - 4, 9), 9, 18)
        self.r += 1

    def gap(self, h=8):
        self.ws.row_dimensions[self.r].height = h
        self.r += 1

    # --- 필드
    def fields_block(self, fields, collect=None, kind='기본', show_labels=None):
        """필드들을 4단위 줄에 채워 넣는다(위: 라벨, 아래: 입력)."""
        ws, n = self.ws, self.ncols
        unit = n // 4
        rowfields = []
        cur, used = [], 0
        for fl in fields:
            w = max(1, min(4, int(fl.get('width') or 1)))
            if fl.get('type') == 'textarea':
                w = max(w, 2)
            if used + w > 4:
                rowfields.append(cur)
                cur, used = [], 0
            cur.append((fl, w))
            used += w
        if cur:
            rowfields.append(cur)
        computed = []
        for rf in rowfields:
            c = 1
            lab_lines, val_h = 1, 24
            self.keep(78 if any(f_['type'] == 'textarea' for f_, _ in rf) else 50)
            for k, (fl, w) in enumerate(rf):
                c1 = c
                c2 = n if k == len(rf) - 1 else c + w * unit - 1
                label = fl['label'] + (' *' if fl.get('required') else '') + (f' ({fl["unit"]})' if fl.get('unit') else '')
                cond = fl.get('showIf')
                if cond and (cond.get('in') or cond.get('notIn')):
                    ref = cond.get('field')
                    src = self.fields_label(ref)
                    vals = cond.get('in') or cond.get('notIn') or []
                    one = ' 또는 '.join(f"'{v}'" for v in vals)
                    label += f"  ({src} {one}" + (' 외 해당 시)' if cond.get('notIn') else ' 해당 시)')
                lab_lines = max(lab_lines, est_lines(label, self.width_units(c1, c2) - 1, 8.5))
                box(ws, self.r, c1, self.r, c2, label, f=font(8.5, True, MUTED), bg=TINT)
                vc = box(ws, self.r + 1, c1, self.r + 1, c2, None, f=font(10), lock=False, al=WRAP_TOP if fl['type'] == 'textarea' else WRAP)
                ref = addr(ws, self.r + 1, c1)
                self.fields[fl['id']] = (ref, fl['type'], fl)
                tip = []
                if fl.get('hint'):
                    tip.append(fl['hint'])
                if fl.get('type') in ('select', 'multi') and fl.get('options'):
                    if fl['type'] == 'multi':
                        tip.append('여러 개면 쉼표로: ' + ', '.join(map(str, fl['options'])))
                if fl.get('type') in ('people',):
                    tip.append('이름을 쉼표로 구분해 적습니다.')
                if tip:
                    vc.comment = Comment('\n'.join(tip)[:900], 'HDS')
                self._input_rules(self.r + 1, c1, fl)
                if self.easy:
                    self._must(self.r + 1, c1, c2, fl)
                if fl['type'] == 'textarea':
                    val_h = max(val_h, 46 if w >= 3 else 58)
                if fl['type'] == 'computed':
                    computed.append((fl, self.r + 1, c1))
                if collect is not None and fl['type'] not in ('photo',):
                    collect.add('요약' if fl['type'] == 'computed' else kind, fl['id'], fl['label'], ref_value(ref, fl['type']))
                c = c2 + 1
            ws.row_dimensions[self.r].height = row_h(lab_lines, 8.5, 16)
            ws.row_dimensions[self.r + 1].height = val_h
            self.r += 2
        return computed

    def _met(self, cond):
        """조건 {field, in|notIn|lte|value} → 엑셀 식(시트 이름 없이). 못 만들면 None."""
        x = self.fields.get(cond.get('field'))
        if not x:
            return None
        a = x[0].split('!')[1]
        if 'lte' in cond:
            return f'AND(ISNUMBER({a}),{a}<={cond["lte"]})'
        v = cond.get('in') or cond.get('notIn') or cond.get('value')
        vals = [{True: '예', False: '아니오'}.get(i, i) if isinstance(i, bool) else i for i in (v if isinstance(v, list) else [v])]
        if x[1] == 'multi':
            one = [f'ISNUMBER(SEARCH("{re.sub(r"([~*?])", r"~\\1", str(i))}",{a}))' for i in vals]
        else:
            one = [f'{a}="{i}"' for i in vals]
        some = f'OR({",".join(one)})' if len(one) > 1 else one[0]
        return f'AND({a}<>"",NOT({some}))' if cond.get('notIn') else some

    def _must(self, r, c1, c2, fl):
        """꼭 적을 칸은 비어 있는 동안 노랗게, 지금은 해당 없는 칸은 회색으로."""
        if fl['type'] in ('computed', 'photo'):
            return
        a, rng = f'${L(c1)}${r}', f'{L(c1)}{r}:{L(c2)}{r}'
        show = self._met(fl['showIf']) if fl.get('showIf') else None
        when = ['TRUE'] if fl.get('required') else [m for m in (self._met(v) for v in fl.get('validate') or [] if isinstance(v, dict) and v.get('rule') == 'requiredIf') if m]
        add = lambda f, bg: self.ws.conditional_formatting.add(rng, FormulaRule(formula=[f], fill=fill(bg), stopIfTrue=True))
        if show:
            add(f'AND({a}="",NOT({show}))', SKIP)
        if when and not self.hq:
            f = f'AND({",".join([f"{a}=" + chr(34) * 2] + ([show] if show else []) + ([] if when == ["TRUE"] else [when[0] if len(when) == 1 else "OR(" + ",".join(when) + ")"]))})'
            self.yellow.append((self.stage, rng, f))
            self.need.append((self.stage, f'IF({f},1,0)'))

    def fields_label(self, fid):
        x = self.fields.get(fid)
        return x[2]['label'] if x else fid

    def _input_rules(self, r, c, fl):
        ws = self.ws
        a = addr(ws, r, c, sheet=False)
        t = fl['type']
        cell = ws.cell(r, c)
        if t == 'select' and fl.get('options'):
            self.lists.apply(ws, a, [str(o) for o in fl['options']], fl.get('hint'))
        elif t == 'bool':
            self.lists.apply(ws, a, YESNO)
        elif t == 'number':
            number_validation(ws, a, fl.get('min'), fl.get('max'))
            cell.number_format = '#,##0.##'
            cell.alignment = Alignment(horizontal='right', vertical='center')
        elif t == 'date':
            date_validation(ws, a, past=fl['id'] in self.past)
            cell.number_format = 'yyyy-mm-dd'
        elif t == 'datetime':
            date_validation(ws, a, t, past=fl['id'] in self.past)
            cell.number_format = 'yyyy-mm-dd hh:mm'
        elif t == 'time':
            cell.number_format = 'hh:mm'
        elif t == 'computed':
            for rr in [r]:
                ws.cell(rr, c).fill = fill(CALC)
            cell.protection = Protection(locked=True)
            cell.font = font(10, True, NAVY)
        elif t == 'photo':
            cell.value = "→ '사진' 시트에 붙여 넣기"
            cell.font = font(9, color=MUTED)
        elif t == 'ref':
            cell.comment = Comment('관련 문서의 파일 이름이나 번호를 적습니다.', 'HDS')

    # --- 점검표
    def checklist(self, sec, collect=None, scale=None):
        ws, n = self.ws, self.ncols
        scale = scale or sec.get('scale') or JUDGE
        cols = [('코드', 1), ('점검 항목', 5), ('판정', 1), ('비고 (문제 내용)', 2), ('조치 내용', 2), ('완료일', 1)]
        if n != GRID:
            raise ValueError('점검표는 12칸 시트에서만')
        c = 1
        spans = []
        for t, w in cols:
            spans.append((c, c + w - 1))
            box(ws, self.r, c, self.r, c + w - 1, t, f=font(8.5, True, 'FFFFFF'), bg='3B4A9E', al=CENTER)
            c += w
        ws.row_dimensions[self.r].height = 20
        self.r += 1
        allok = None
        if self.easy and sec.get('defaultAll'):           # 앱의 '모두 양호' 단추 자리
            box(ws, self.r, 1, self.r, 9, "전 항목 확인 결과 이상 없으면 우측에 ○ 입력. 주의·불량·해당없음 항목만 개별 선택.", f=font(9.5, True, '1E6B3A'), bg='E3F1E7', al=WRAP)
            box(ws, self.r, 10, self.r, n, None, f=font(13, True, '1E6B3A'), lock=False, al=CENTER)
            allok = f'$J${self.r}'
            self.lists.apply(ws, f'J{self.r}', ['○'], '다 확인했고 문제가 없을 때만').showErrorMessage = False
            ws.row_dimensions[self.r].height = 30
            self.r += 1
        top = self.r
        group, has, rows = None, None, []
        for it in sec['items']:
            g = it.get('group')
            if g and g != group and self.easy and g in (sec.get('jobs') or ()):     # 우리 사업장에 없는 업무는 묶음째 뺀다
                self.keep(85)
                box(ws, self.r, 1, self.r, 2, g, f=font(9, True, NAVY), bg=TINT, al=Alignment(vertical='center', indent=1))
                box(ws, self.r, 3, self.r, 10, f"{g} 업무 미운영 사업장은 우측에서 '없음' 선택 →", f=font(8.5, color=MUTED), bg=TINT, al=Alignment(horizontal='right', vertical='center'))
                box(ws, self.r, 11, self.r, n, None, f=font(9.5, True), lock=False, al=CENTER)
                has = f'$K${self.r}'
                self.lists.apply(ws, f'K{self.r}', ['없음'])
                ws.row_dimensions[self.r].height = 20
                self.r += 1
                group = g
            elif g and g != group:
                has = None
                self.keep(85)
                box(ws, self.r, 1, self.r, n, g, f=font(9, True, NAVY), bg=TINT, al=Alignment(vertical='center', indent=1))
                ws.row_dimensions[self.r].height = 17
                self.r += 1
                group = g
            text = it.get('text') or it.get('label') or ''
            box(ws, self.r, *spans[0][:1], self.r, spans[0][1], it.get('code'), f=font(8.5, color=MUTED), al=CENTER)
            tc = box(ws, self.r, spans[1][0], self.r, spans[1][1], text, f=font(9.5), al=WRAP)
            if it.get('basis'):
                tc.comment = Comment('근거: ' + it['basis'][:900], 'HDS')
            jc = box(ws, self.r, spans[2][0], self.r, spans[2][1], None, f=font(10, True), lock=False, al=CENTER)
            box(ws, self.r, spans[3][0], self.r, spans[3][1], None, f=font(9), lock=False)
            box(ws, self.r, spans[4][0], self.r, spans[4][1], None, f=font(9), lock=False)
            dc = box(ws, self.r, spans[5][0], self.r, spans[5][1], None, f=font(9), lock=False, al=CENTER, fmt='mm-dd')
            ws.row_dimensions[self.r].height = row_h(est_lines(text, self.width_units(*spans[1]) - 1, 9.5), 9.5, 20)
            jv, nv = ref_value(addr(ws, self.r, spans[2][0])), ref_value(addr(ws, self.r, spans[3][0]))
            if self.easy:                                   # 실제 판정 = 고른 것, 비었으면 '모두 ○'나 '없음'에서
                j = addr(ws, self.r, spans[2][0], sheet=False)
                rest = f'IF({allok}<>"","{scale[0]}","")' if allok else f'IF({has}="없음","해당없음","")' if has else '""'
                ws.cell(self.r, EFF, f'=IF({j}<>"",{j},{rest})')
                jv = ref_value(addr(ws, self.r, EFF))
                if has:
                    nr = addr(ws, self.r, spans[3][0])
                    nv = f"=IF({nr}<>\"\",{nr},IF('{ws.title}'!{has}=\"없음\",\"해당 업무 미운영\",\"\"))"
                rows.append((self.r, has))
            if collect is not None:
                collect.add('점검', it.get('code'), text[:120], judge=jv,
                            note=nv, action=ref_value(addr(ws, self.r, spans[4][0])),
                            done=ref_value(addr(ws, self.r, spans[5][0]), 'date'))
            self.r += 1
        bot = self.r - 1
        jr = f'{L(spans[2][0])}{top}:{L(spans[2][0])}{bot}'
        self.lists.apply(ws, jr, [str(x) for x in scale], '양호·주의·불량·해당없음 중 고릅니다.')
        date_validation(ws, f'{L(spans[5][0])}{top}:{L(spans[5][0])}{bot}')
        judge_colors(ws, jr)
        self.ranges[sec['id']] = f"'{ws.title}'!${L(spans[2][0])}${top}:${L(spans[2][0])}${bot}"
        if self.easy:
            self.ranges[sec['id']] = f"'{ws.title}'!${L(EFF)}${top}:${L(EFF)}${bot}"
            ws.column_dimensions[L(EFF)].hidden = True
            for r, h in rows:
                if h:
                    ws.conditional_formatting.add(f'{L(spans[2][0])}{r}:{L(n)}{r}', FormulaRule(formula=[f'AND({L(spans[2][0])}{r}="",{h}="없음")'], fill=fill(SKIP)))
                if not self.hq and not allok:
                    self.yellow.append((self.stage, f'{L(spans[2][0])}{r}', f'${L(EFF)}${r}=""'))
            if not self.hq:
                if allok:
                    self.yellow.append((self.stage, f'J{top - 1}:{L(n)}{top - 1}', f'AND({allok}="",COUNTIF(${L(EFF)}${top}:${L(EFF)}${bot},"?*")<{len(rows)})'))
                left = f'({len(rows)}-COUNTIF(${L(EFF)}${top}:${L(EFF)}${bot},"?*"))'
                self.need.append((self.stage, f'IF({left}={len(rows)},1,{left})' if allok else left))
        # 요약 줄
        rng = self.ranges[sec['id']]
        good, warn, bad, na = (scale + ['', '', '', ''])[:4]
        summary = [('판정', f'=COUNTIF({rng},"?*")&" / {len(sec["items"])}항목"'),
                   (good, f'=COUNTIF({rng},"{good}")'), (warn, f'=COUNTIF({rng},"{warn}")'), (bad, f'=COUNTIF({rng},"{bad}")'),
                   (f'양호율(%)', f'=IF(COUNTIF({rng},"?*")-COUNTIF({rng},"{na}")=0,"",ROUND(COUNTIF({rng},"{good}")/(COUNTIF({rng},"?*")-COUNTIF({rng},"{na}"))*100,1))')]
        c = 1
        for i, (t, fml) in enumerate(summary):
            w = 4 if i == 0 else 2
            box(ws, self.r, c, self.r, c + w - 1, t, f=font(8.5, True, MUTED), bg=TINT, al=CENTER)
            box(ws, self.r + 1, c, self.r + 1, c + w - 1, fml, f=font(10, True, NAVY), bg=CALC, al=CENTER)
            c += w
        self.r += 2
        if collect is not None:
            collect.add('요약', sec['id'] + '.주의불량', sec.get('title', '') + ' 주의·불량 수', f'=COUNTIF({rng},"{warn}")+COUNTIF({rng},"{bad}")')
            collect.add('요약', sec['id'] + '.양호율', sec.get('title', '') + ' 양호율(%)', summary[4][1])
        return rng

    # --- 표(이 시트 안)
    def table(self, sec, rows, collect=None, min_w=1):
        ws, n = self.ws, self.ncols
        cols = sec['columns']
        tot = sum(max(1, c.get('width') or 1) for c in cols)
        # 격자 칸 나누기
        alloc = [max(min_w, round(n * max(1, c.get('width') or 1) / tot)) for c in cols]
        while sum(alloc) > n:
            i = alloc.index(max(alloc))
            alloc[i] -= 1
        while sum(alloc) < n:
            i = alloc.index(max(alloc))
            alloc[i] += 1
        spans, c = [], 1
        for w in alloc:
            spans.append((c, c + w - 1))
            c += w
        return self._table_rows(sec, rows, spans, collect)

    def _table_rows(self, sec, rows, spans, collect):
        ws = self.ws
        cols = sec['columns']
        hl = 1
        for col, (c1, c2) in zip(cols, spans):
            label = col['label'] + (' *' if col.get('required') else '') + (f' ({col["unit"]})' if col.get('unit') else '')
            hc = box(ws, self.r, c1, self.r, c2, label, f=font(8.5, True, 'FFFFFF'), bg='3B4A9E', al=CENTER)
            tip = []
            if col.get('hint'):
                tip.append(col['hint'])
            if col.get('type') == 'multi' and col.get('options'):
                tip.append('여러 개면 쉼표로: ' + ', '.join(map(str, col['options'])))
            if tip:
                hc.comment = Comment('\n'.join(tip)[:900], 'HDS')
            hl = max(hl, est_lines(label, self.width_units(c1, c2) - 1, 8.5))
        ws.row_dimensions[self.r].height = row_h(hl, 8.5, 20)
        self.r += 1
        top = self.r
        tall = any(c['type'] == 'textarea' for c in cols)
        for i in range(rows):
            for col, (c1, c2) in zip(cols, spans):
                cell = box(ws, self.r, c1, self.r, c2, None, f=font(9.5), lock=col['type'] == 'computed', al=WRAP_TOP if col['type'] == 'textarea' else WRAP)
            ws.row_dimensions[self.r].height = 40 if tall else 20
            self.r += 1
        bot = self.r - 1
        for col, (c1, c2) in zip(cols, spans):
            rng = f'{L(c1)}{top}:{L(c1)}{bot}'
            self.ranges[sec['id'] + '.' + col['id']] = f"'{ws.title}'!${L(c1)}${top}:${L(c1)}${bot}"
            t = col['type']
            if t == 'select' and col.get('options'):
                self.lists.apply(ws, rng, [str(o) for o in col['options']], col.get('hint'))
                if set(map(str, col['options'])) >= {'양호', '불량'}:
                    judge_colors(ws, rng)
            elif t == 'bool':
                self.lists.apply(ws, rng, YESNO)
            elif t == 'number':
                number_validation(ws, rng, col.get('min'), col.get('max'))
                for r in range(top, bot + 1):
                    ws.cell(r, c1).number_format = '#,##0.##'
            elif t in ('date',):
                date_validation(ws, rng)
                for r in range(top, bot + 1):
                    ws.cell(r, c1).number_format = 'yyyy-mm-dd'
            elif t == 'datetime':
                date_validation(ws, rng, t)
                for r in range(top, bot + 1):
                    ws.cell(r, c1).number_format = 'yyyy-mm-dd hh:mm'
            elif t == 'time':
                for r in range(top, bot + 1):
                    ws.cell(r, c1).number_format = 'hh:mm'
            elif t == 'computed':
                for r in range(top, bot + 1):
                    ws.cell(r, c1).fill = fill(CALC)
                    ws.cell(r, c1).font = font(9.5, True, NAVY)
            elif t == 'photo':
                for r in range(top, bot + 1):
                    ws.cell(r, c1).value = None
        self.ranges[sec['id']] = (top, bot, {col['id']: c1 for col, (c1, c2) in zip(cols, spans)})
        # 행별 계산 칸
        for col, (c1, c2) in zip(cols, spans):
            if col['type'] == 'computed':
                for r in range(top, bot + 1):
                    sib = {cc['id']: f'{L(cx)}{r}' for cc, (cx, _) in zip(cols, spans)}
                    ws.cell(r, c1).value = calc_formula(col, lambda fid: sib.get(fid), self)
        if collect is not None:
            for i, r in enumerate(range(top, bot + 1), 1):
                for col, (c1, c2) in zip(cols, spans):
                    if col['type'] == 'photo':
                        continue
                    collect.add('표', f"{sec['id']}.{col['id']}", f"{sec.get('title', '')} · {col['label']}", ref_value(addr(ws, r, c1), col['type']), seq=i)
        return top, bot

    def signatures(self, sec, roles=None, rows=4):
        ws, n = self.ws, self.ncols
        roles = roles or sec.get('roles') or []
        heads = [('구분', 3), ('성명', 3), ('서명', 4), ('일자', 2)]
        c = 1
        for t, w in heads:
            box(ws, self.r, c, self.r, c + w - 1, t, f=font(8.5, True, MUTED), bg=TINT, al=CENTER)
            c += w
        ws.row_dimensions[self.r].height = 16
        self.r += 1
        count = max(len(roles), rows if not roles else 0) or rows
        for i in range(count):
            c = 1
            for k, (t, w) in enumerate(heads):
                v = roles[i] if (k == 0 and i < len(roles)) else None
                if isinstance(v, dict):
                    v = v.get('label') or v.get('role') or ''
                box(ws, self.r, c, self.r, c + w - 1, v, f=font(9.5), lock=k != 0 or not v, al=CENTER, fmt='yyyy-mm-dd' if k == 3 else None)
                c += w
            ws.row_dimensions[self.r].height = 26
            self.r += 1
        if sec.get('paperOption'):
            box(ws, self.r, 1, self.r, n, '종이 서명지로 받았다면 서명지를 사진으로 찍어 \'사진\' 시트에 붙입니다.', f=font(8.5, color=MUTED), border=False)
            self.r += 1

    def photos_note(self, sec, photo_sheet):
        ws, n = self.ws, self.ncols
        labels = sec.get('labels') or []
        txt = f"사진 — '{photo_sheet}' 시트에 붙여 넣습니다." + (f"  ({' · '.join(labels)})" if labels else '') + (f"  {sec['hint']}" if sec.get('hint') else '')
        box(ws, self.r, 1, self.r, n, txt, f=font(9, color='363A58'), bg=TINT, border=False, al=Alignment(wrap_text=True, vertical='center', indent=1))
        ws.row_dimensions[self.r].height = row_h(est_lines(txt, self.width_units(1, n) - 4, 9), 9, 18)
        self.r += 1


# ---------------------------------------------------------------- 계산식
def calc_formula(fl, ref_of, sheet=None):
    """FormsData computed 정의 → 엑셀 수식. ref_of(id) 는 칸 주소를 돌려준다."""
    c = fl.get('calc')
    a = fl.get('args') or {}

    def r(x):
        v = ref_of(x)
        return v if v else '""'

    def rng(key):
        if sheet is None:
            return None
        v = sheet.ranges.get(key)
        return v if isinstance(v, str) else None

    if c == 'sum':
        refs = [ref_of(x) for x in a.get('fields', [])]
        refs = [x for x in refs if x]
        return '=SUM(' + ','.join(refs) + ')' if refs else None
    if c == 'ratio':
        num, den = r(a.get('num')), r(a.get('den'))
        return f'=IF(N({den})=0,"",ROUND(N({num})/N({den})*100,1))'
    if c == 'riskScore':
        x, y = r(a.get('a')), r(a.get('b'))
        return f'=IF(OR({x}="",{y}=""),"",VALUE(LEFT({x},1))*VALUE(LEFT({y},1)))'
    if c == 'riskGrade':
        s = r(a.get('score'))
        return f'=IF({s}="","",IF({s}>=6,"높음",IF({s}>=3,"보통","낮음")))'
    if c in ('daysBetween', 'minutesBetween', 'hoursBetween'):
        f0, t0 = r(a.get('from')), r(a.get('to'))
        mul = {'daysBetween': 1, 'minutesBetween': 1440, 'hoursBetween': 24}[c]
        rnd = {'daysBetween': 0, 'minutesBetween': 0, 'hoursBetween': 1}[c]
        return f'=IF(OR({f0}="",{t0}=""),"",ROUND(({t0}-{f0})*{mul},{rnd}))'
    if c == 'countPeople':
        x = r(a.get('field'))
        return f'=IF(TRIM({x})="",0,LEN(TRIM({x}))-LEN(SUBSTITUTE(TRIM({x}),",",""))+1)'
    if c == 'countChecklist':
        g = rng(a.get('section'))
        if not g:
            return None
        return '=' + '+'.join(f'COUNTIF({g},"{v}")' for v in a.get('values', []))
    if c == 'checklistRate':
        g = rng(a.get('section'))
        if not g:
            return None
        good = '+'.join(f'COUNTIF({g},"{v}")' for v in a.get('good', ['양호']))
        ex = '+'.join(f'COUNTIF({g},"{v}")' for v in a.get('exclude', ['해당없음']))
        return f'=IF(COUNTIF({g},"?*")-({ex})=0,"",ROUND(({good})/(COUNTIF({g},"?*")-({ex}))*100,1))'
    if c == 'countRows':
        t = sheet.ranges.get(a.get('table')) if sheet else None
        if not isinstance(t, tuple):
            return None
        top, bot, colmap = t
        first = min(colmap.values())
        return f'=COUNTA({L(first)}{top}:{L(first)}{bot})'
    if c == 'countWhere':
        g = rng(f"{a.get('table')}.{a.get('column')}")
        if not g:
            return None
        return '=' + '+'.join(f'COUNTIF({g},"{v}")' for v in a.get('values', []))
    return None   # autoMonthly 등: 직접 입력


def fill_computed(sheet, computed):
    """필드 블록의 계산 칸에 수식을 넣는다(모든 블록을 그린 뒤 호출)."""
    pending = []
    for fl, r, c in computed:
        if fl.get('calc') == 'autoMonthly':
            cell = sheet.ws.cell(r, c)
            cell.fill = fill('FFF9E0')
            cell.font = font(10)
            lab = sheet.ws.cell(r - 1, c)
            if lab.value and '✎' not in str(lab.value):
                lab.value = f'{lab.value} ✎'
            cell.number_format = '#,##0.##'
            cell.protection = Protection(locked=False)
            cell.comment = Comment((fl.get('hint') or '') + '\n엑셀 양식에서는 직접 세어 적습니다.', 'HDS')
            number_validation(sheet.ws, addr(sheet.ws, r, c, sheet=False), 0)
            continue
        f = calc_formula(fl, lambda fid: sheet.fields.get(fid, (None,))[0], sheet)
        if f:
            # 같은 시트 참조는 시트 이름을 떼어 짧게
            sheet.ws.cell(r, c).value = f.replace(f"'{sheet.ws.title}'!", '')
        else:
            pending.append(fl['id'])
    return pending


# ---------------------------------------------------------------- 사진 시트
def photo_sheet(wb, title='사진', boxes=6):
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines = False
    for c in range(1, 13):
        ws.column_dimensions[L(c)].width = COLW
    box(ws, 1, 1, 1, 12, '사진 붙이는 곳', f=font(14, True), border=False)
    box(ws, 2, 1, 2, 12, '사진을 복사해 아래 칸 위에 붙여 넣고, 칸 크기에 맞게 줄입니다. 칸 위에 무슨 사진인지 적습니다.', f=font(9, color=MUTED), border=False)
    r = 4
    for i in range(boxes):
        c1 = 1 if i % 2 == 0 else 7
        box(ws, r, c1, r, c1 + 5, f'사진 {i + 1}: ', f=font(9, True, MUTED), bg=TINT, lock=False)
        box(ws, r + 1, c1, r + 12, c1 + 5, None, lock=False)
        if i % 2 == 1:
            for rr in range(r + 1, r + 13):
                ws.row_dimensions[rr].height = 16
            r += 14
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


# ---------------------------------------------------------------- 넓은 표 시트(가로)
def wide_table_sheet(wb, lists, sec, rows, head, form, collect, title=None):
    """칸이 많은 표를 A4 가로 시트에 한 열 = 한 칸으로 그린다."""
    cols = sec['columns']
    ncols = len(cols)
    sh = Sheet(wb, (title or sec.get('title') or sec['id'])[:31], lists, landscape=True, ncols=ncols, colw=10)
    ws = sh.ws
    for i, col in enumerate(cols, 1):
        w = {1: 9, 2: 15, 3: 22, 4: 30}.get(int(col.get('width') or 1), 10)
        if col['type'] == 'textarea':
            w = max(w, 24)
        ws.column_dimensions[L(i)].width = w
    box(ws, 1, 1, 1, ncols, f"{form['title']} — {sec.get('title', '')}", f=font(15, True), border=False)
    ws.row_dimensions[1].height = 24
    info = f'="사업장 "&{head["site"]}&" "&{head["siteName"]}&"  ·  "&{head["period"]}&"  ·  작성 "&{head["writer"]}'
    box(ws, 2, 1, 2, ncols, info, f=font(9.5, color=MUTED), border=False)
    sh.r = 3
    if sec.get('hint'):
        sh.note(sec['hint'])
    spans = [(i, i) for i in range(1, ncols + 1)]
    top, bot = sh._table_rows(sec, rows, spans, collect)
    ws.freeze_panes = ws.cell(top, 1)
    ws.print_title_rows = f'{top - 1}:{top - 1}'
    return sh


# ---------------------------------------------------------------- 안내 시트
def guide_sheet(wb, form, lines, first=True):
    ws = wb.create_sheet('작성 안내', 0) if first else wb.create_sheet('작성 안내')
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 3
    ws.column_dimensions['B'].width = 96
    ws['B2'] = f"{form['title']} — 작성 안내"
    ws['B2'].font = font(15, True)
    r = 4
    for t in lines:
        is_head = t.startswith('# ')
        txt = t[2:] if is_head else t
        c = ws.cell(r, 2, txt)
        c.font = font(11 if is_head else 10, is_head, NAVY if is_head else INK)
        c.alignment = Alignment(wrap_text=True, vertical='top')
        ws.row_dimensions[r].height = row_h(est_lines(txt, 92, 10), 10, 18) if not is_head else 22
        r += 1
    ws.sheet_properties.tabColor = RED
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


COMMON_GUIDE = [
    '# 쓰는 순서',
    '1. 다음 시트(입력 시트) 맨 위의 사업장코드·사업장명·날짜·작성자를 먼저 채웁니다. 사업장코드는 본사가 정해 준 코드(예: S001)를 씁니다.',
    '2. 회색 칸은 자동 계산 칸이라 비워 둡니다. 흰 칸만 채우면 됩니다.',
    '3. 판정·선택 칸은 칸을 누르면 오른쪽에 ▼ 목록이 나옵니다. 목록에서 고릅니다.',
    '4. 칸에 빨간 삼각형이 있으면 마우스를 올려 설명을 볼 수 있습니다.',
    '5. 다 쓰면 맨 위 "상태"를 "제출"로 바꾸고, 그 옆에 나온 파일 이름 그대로 저장해 본사에 보냅니다.',
    '# 지키실 것',
    '• 시트 이름, 표의 줄·칸 순서를 바꾸거나 지우지 마세요. 본사가 여러 사업장 파일을 자동으로 모을 때 위치를 보고 읽습니다.',
    '• 맨 뒤 "취합" 시트는 본사 취합용입니다. 자동으로 채워지니 손대지 않습니다.',
    '• 줄이 모자라면 본사에 말해 주세요. 표 아래에 직접 줄을 끼워 넣으면 그 줄은 본사 취합에 빠집니다.',
    '• 사진은 "사진" 시트에 붙입니다.',
]


def finish(wb, path):
    """목록 시트를 맨 뒤로, 첫 입력 시트를 활성으로 두고 저장."""
    names = [w.title for w in wb.worksheets]
    if '목록' in names:
        ws = wb['목록']
        wb._sheets.remove(ws)
        wb._sheets.append(ws)
    idx = 1 if wb.worksheets[0].title == '작성 안내' else 0
    wb.active = idx
    for w in wb.worksheets:
        w.sheet_view.tabSelected = (w is wb.worksheets[idx])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
