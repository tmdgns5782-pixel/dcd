"""
08 보호구·장비 관리대장(연간) — 사업장 1곳 × 1년 = 파일 1개 (S001_F08_2026.xlsx)

  python3 excel/build_f08.py   → excel/out/08_보호구·장비 관리대장.xlsx

시트: 작성 안내 / 표지 / 지급·반납 대장(F08A) / 1~4분기 실사(F08B) / 장비 점검·이상 기록(F08C)
      / 사진 / 취합_F08A · 취합_F08B_1~4 · 취합_F08C / 목록(숨김)
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, Protection, Side
from openpyxl.utils import get_column_letter as L

import hdsxl as X
from hdsxl import box, font, fill, addr, NAVY, INK, MUTED, TINT, CALC, RED

OUT = Path(__file__).resolve().parent / 'out'
NLINES = 200          # 지급·반납 대장 / 장비 점검 대장 줄 수
STOCK_ROWS = 20       # 분기 보유 실사 표 줄 수
MACH_ROWS = 6        # 위험기계기구 표 줄 수
Q_W = [14, 14, 9, 9, 10, 11, 13, 12, 11, 11, 16, 9]     # 분기 시트 열 너비(12칸)
TITLE = '08 보호구·장비 관리대장(연간)'

GUIDE = [
    '# 이 파일은 사업장 1곳의 1년치 보호구·장비 장부입니다',
    '• 파일 하나를 1년 내내 이어서 씁니다. 분기마다 새 파일을 만들지 말고, 같은 파일에 계속 적은 뒤 같은 이름으로 다시 본사에 보냅니다(덮어쓰기 = 수정본).',
    '• 맨 처음 한 번 "표지"에 사업장코드·사업장명·연도·작성자를 적습니다. 다른 시트는 이 칸을 자동으로 따라갑니다.',
    '# 언제 무엇을 쓰나',
    '1. 지급·반납 대장 — 보호구·장비를 주거나(지급·교체) 돌려받을 때(반납·분실)마다 그날 한 줄씩 적습니다. 한 줄 = 1건 1품목, 늦어도 3일 안에. 받은 사람 서명은 오른쪽 "수령 서명" 칸에 하거나, 종이 서명지를 사진으로 "사진" 시트에 붙입니다. 지난 줄은 고치지 말고 새 줄로 이어 적습니다.',
    '2. 1~4분기 실사 — 분기 마지막 달에 실물을 세어 그 분기 시트 한 장에 적습니다(분기 끝난 뒤 10일 안 제출). 아직 오지 않은 분기 시트는 비워 둡니다. 맨 위 "실사일"을 꼭 적습니다.',
    '3. 장비 점검·이상 기록 — 이상을 발견했거나 사용 전 점검·보수 후 확인·교체·폐기를 할 때마다 그날 한 줄씩 적습니다(늦어도 다음 날). 판정이 "이상"·"교체 필요"인 줄은 본사 조치 대상으로 잡히니 이상 내용과 즉시 조치를 꼭 적고, 조치가 끝나면 "조치 완료일"을 적습니다.',
    '# 본사에 보내는 때',
    '• 분기가 끝날 때마다(1·4·7·10월 10일까지) 표지 "상태"를 "제출"로 바꾸고 표지에 나온 파일 이름(예: S001_F08_2026.xlsx) 그대로 저장해 보냅니다. 다음 분기에는 "작성중"으로 되돌려 이어 쓰다가 또 제출합니다.',
    '# 지키실 것',
    '• 흰 칸만 씁니다. 회색 칸은 자동 계산입니다. 선택 칸은 ▼ 목록에서 고릅니다. 날짜는 2026-11-02 처럼 적습니다.',
    '• 시트 이름, 줄·칸 순서를 바꾸거나 지우지 마세요. 줄이 모자라면 본사에 말해 주세요(표 아래에 끼워 넣은 줄은 취합에 빠집니다).',
    '• 맨 뒤 "취합_" 시트들은 본사 취합용입니다. 자동으로 채워지니 손대지 않습니다.',
    '• 방검 장비 등의 보관 위치는 고객사 보안정보입니다. 분기 실사의 "보관 위치" 칸에만 적고 다른 곳에 쓰지 않습니다.',
]


def thin_border():
    return X.B_ALL


# ------------------------------------------------------------------ 표지
def build_cover(wb, lists):
    sh = X.Sheet(wb, '표지', lists)
    ws = sh.ws
    ws.sheet_properties.tabColor = NAVY
    box(ws, 1, 1, 2, 9, TITLE, f=font(17, True, INK), border=False, al=Alignment(vertical='center', wrap_text=True))
    for i, a in enumerate(['작성', '검토', '승인']):
        c = 10 + i
        box(ws, 1, c, 1, c, a, f=font(8, True), bg=TINT, al=X.CENTER)
        box(ws, 2, c, 2, c, None)
    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 32
    box(ws, 3, 1, 3, 12, f'HDS-SHP-08  ·  HDS(주) 안전경영지원실  ·  양식 {X.VERSION}', f=font(8.5, color=MUTED), border=False)
    labs = [(1, 2, '사업장코드 *'), (3, 6, '사업장명 *'), (7, 9, '연도 * (그 해 아무 날짜)'), (10, 12, '작성자')]
    refs = {}
    for c1, c2, t in labs:
        box(ws, 5, c1, 5, c2, t, f=font(8.5, True, MUTED), bg=TINT)
        box(ws, 6, c1, 6, c2, None, f=font(10.5, True), lock=False)
        refs[t.split()[0]] = (6, c1)
    ws.row_dimensions[5].height = 16
    ws.row_dimensions[6].height = 24
    ycell = ws.cell(*refs['연도'])
    ycell.number_format = 'yyyy'
    ycell.alignment = Alignment(horizontal='left', vertical='center')
    X.date_validation(ws, addr(ws, *refs['연도'], sheet=False))
    ycell.comment = Comment('그 해 아무 날짜를 2026-01-01 처럼 적습니다(화면에는 연도만 보입니다).', 'HDS')
    ws.cell(*refs['사업장코드']).comment = Comment('본사가 정해 준 사업장 코드(예: S001). 모든 양식에 같은 코드를 씁니다.', 'HDS')
    site, sname = addr(ws, *refs['사업장코드']), addr(ws, *refs['사업장명'])
    year, writer = addr(ws, *refs['연도']), addr(ws, *refs['작성자'])
    box(ws, 7, 1, 7, 3, '상태', f=font(8.5, True, MUTED), bg=TINT)
    box(ws, 7, 4, 7, 12, '이 파일을 저장할 이름 (본사에 보낼 때 이 이름 그대로)', f=font(8.5, True, MUTED), bg=TINT)
    box(ws, 8, 1, 8, 3, '작성중', f=font(10.5, True), lock=False, al=X.CENTER)
    lists.apply(ws, 'A8', X.STATUS, '분기가 끝나 본사에 보낼 때 "제출"로 바꿉니다. 다음 분기에는 다시 "작성중".')
    ws.conditional_formatting.add('A8', CellIsRule(operator='equal', formula=['"제출"'], fill=fill('E6EAF7'), font=Font(name=X.FONT, color=NAVY, bold=True)))
    status = addr(ws, 8, 1)
    fname = f'IF({site}="","사업장코드",{site})&"_F08_"&IF({year}="","연도",YEAR({year}))&".xlsx"'
    box(ws, 8, 4, 8, 12, '=' + fname, f=font(10.5, True, NAVY), bg=CALC)
    ws.row_dimensions[7].height = 16
    ws.row_dimensions[8].height = 24
    box(ws, 9, 1, 9, 12, '언제 내나  지급·반납·이상은 있을 때마다 그날 기록. 분기 실사는 분기 종료 후 10일 이내(1·4·7·10월 10일). 파일 하나를 1년 내내 이어 쓰고, 제출할 때마다 같은 이름으로 다시 보냅니다.',
        f=font(8.5, color=MUTED), border=False)
    ws.row_dimensions[9].height = 28
    sh.r = 11
    head = dict(site=site, siteName=sname, year=year, writer=writer, status=status, fname=fname)
    return sh, head


def cover_summary(sh, A, C, qs):
    """표지 요약(수식). A/C: 대장 범위 dict, qs: 분기별 dict(date, stock, check)."""
    ws = sh.ws
    sh.band('올해 요약  (자동 계산)')
    sh.note('값은 아래 시트를 읽어 자동으로 계산됩니다. 직접 쓰지 않습니다.')
    # 지급·반납
    r = sh.r
    kinds = ['지급', '교체', '반납', '분실']
    box(ws, r, 1, r, 3, '지급·반납 대장', f=font(8.5, True, MUTED), bg=TINT, al=X.CENTER)
    for i, k in enumerate(kinds):
        box(ws, r, 4 + i * 2, r, 5 + i * 2, k, f=font(8.5, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, r, 12, r, 12, '합계', f=font(8.5, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, r + 1, 1, r + 1, 3, '건수(줄)', f=font(9), al=X.CENTER)
    for i, k in enumerate(kinds):
        box(ws, r + 1, 4 + i * 2, r + 1, 5 + i * 2, f'=COUNTIF({A["kind"]},"{k}")', f=font(10.5, True, NAVY), bg=CALC, al=X.CENTER)
    box(ws, r + 1, 12, r + 1, 12, f'=COUNTA({A["name"]})', f=font(10.5, True, NAVY), bg=CALC, al=X.CENTER)
    ws.row_dimensions[r].height = 18
    ws.row_dimensions[r + 1].height = 22
    sh.r = r + 3
    # 분기 실사
    r = sh.r
    heads = [(1, 2, '분기'), (3, 5, '실사일'), (6, 7, '보유 품목 줄'), (8, 9, '점검 항목 입력'), (10, 12, '실사 상태')]
    for c1, c2, t in heads:
        box(ws, r, c1, r, c2, t, f=font(8.5, True, 'FFFFFF'), bg='3B4A9E', al=X.CENTER)
    for i, q in enumerate(qs, 1):
        rr = r + i
        box(ws, rr, 1, rr, 2, f'{i}분기', f=font(9.5, True), al=X.CENTER)
        box(ws, rr, 3, rr, 5, f'=IF({q["date"]}="","",TEXT({q["date"]},"yyyy-mm-dd"))', f=font(10), bg=CALC, al=X.CENTER)
        box(ws, rr, 6, rr, 7, f'=COUNTA({q["stock"]})', f=font(10), bg=CALC, al=X.CENTER)
        box(ws, rr, 8, rr, 9, f'=COUNTA({q["check"]})&" / 8"', f=font(10), bg=CALC, al=X.CENTER)
        box(ws, rr, 10, rr, 12, f'=IF(AND({q["date"]}<>"",COUNTA({q["stock"]})>0),"실사 완료",IF(OR({q["date"]}<>"",COUNTA({q["stock"]})>0,COUNTA({q["check"]})>0),"작성 중","미실시"))',
            f=font(10, True, NAVY), bg=CALC, al=X.CENTER)
        ws.row_dimensions[rr].height = 20
    ws.conditional_formatting.add(f'J{r + 1}:L{r + 4}', CellIsRule(operator='equal', formula=['"실사 완료"'], fill=fill('EAF4EE'), font=Font(name=X.FONT, color='1E6B3A', bold=True)))
    ws.conditional_formatting.add(f'J{r + 1}:L{r + 4}', CellIsRule(operator='equal', formula=['"작성 중"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.row_dimensions[r].height = 18
    sh.r = r + 6
    # 장비 이상
    r = sh.r
    res = C['result']
    abn = f'SUMPRODUCT(({res}<>"")*({res}<>"양호"))'
    open_ = f'SUMPRODUCT(({res}<>"")*({res}<>"양호")*({C["doneDate"]}=""))'
    items = [(1, 3, '장비 점검 기록(줄)', f'=COUNTA({C["name"]})'), (4, 6, '이상·교체 필요', f'={abn}'),
             (7, 9, '조치 완료', f'={abn}-{open_}'), (10, 12, '미조치(조치 완료일 없음)', f'={open_}')]
    for c1, c2, t, fml in items:
        box(ws, r, c1, r, c2, t, f=font(8.5, True, MUTED), bg=TINT, al=X.CENTER)
        box(ws, r + 1, c1, r + 1, c2, fml, f=font(11, True, NAVY), bg=CALC, al=X.CENTER)
    ws.row_dimensions[r].height = 18
    ws.row_dimensions[r + 1].height = 24
    ws.conditional_formatting.add(f'J{r + 1}:L{r + 1}', CellIsRule(operator='greaterThan', formula=['0'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    sh.r = r + 3
    sh.note('시트 순서: 지급·반납 대장 → 1~4분기 실사 → 장비 점검·이상 기록 → 사진. 제출 전에 "상태"를 "제출"로 바꾸세요.')


# ------------------------------------------------------------------ 대장 시트
def ledger_sheet(wb, lists, title, doc_title, form_no, columns, head, approvals, tab):
    """한 줄 = 1건 대장. columns: dict(id,label,type,options,w,code,required,sign). 반환: (ws, top, bot, {id: 열번호})."""
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = tab
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.oddFooter.center.text = '&P / &N'
    ws.oddFooter.center.size = 8
    ws.oddFooter.right.text = '&A'
    ws.oddFooter.right.size = 8
    cols = [dict(id='_no', label='줄', type='no', w=5)] + columns
    n = len(cols)
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[L(i)].width = c['w']
    na = len(approvals)
    box(ws, 1, 1, 1, n - na, f'{doc_title} — {form_no}', f=font(15, True), border=False)
    ws.row_dimensions[1].height = 26
    for i, a in enumerate(approvals):
        c = n - na + 1 + i
        box(ws, 1, c, 1, c, a, f=font(8, True), bg=TINT, al=X.CENTER)
        box(ws, 2, c, 2, c, None)
    ws.row_dimensions[2].height = 26
    info = f'="사업장 "&IF({head["site"]}="","(표지에 사업장코드)",{head["site"]})&" "&IF({head["siteName"]}="","",{head["siteName"]})&"   ·   "&IF({head["year"]}="","(표지에 연도)",YEAR({head["year"]})&"년")&"   ·   작성 "&IF({head["writer"]}="","",{head["writer"]})'
    box(ws, 2, 1, 2, n - na, info, f=font(10, True, NAVY), border=False)
    hr = 4
    for i, c in enumerate(cols, 1):
        label = c['label'] + (' *' if c.get('required') else '')
        cell = box(ws, hr, i, hr, i, label, f=font(8.5, True, 'FFFFFF'), bg='3B4A9E', al=X.CENTER)
        if c.get('hint'):
            cell.comment = Comment(c['hint'], 'HDS')
    ws.row_dimensions[hr].height = 44
    top, bot = hr + 1, hr + NLINES
    cmap = {}
    for i, c in enumerate(cols, 1):
        cmap[c['id']] = i
        rng = f'{L(i)}{top}:{L(i)}{bot}'
        t = c['type']
        for r in range(top, bot + 1):
            cell = ws.cell(r, i)
            cell.border = X.B_ALL
            cell.alignment = X.WRAP if t not in ('no',) else X.CENTER
            cell.font = font(9.5)
            if t == 'no':
                cell.value = r - hr
                cell.font = font(8.5, color=MUTED)
                cell.fill = fill(TINT)
            else:
                cell.protection = Protection(locked=False)
            if t == 'date':
                cell.number_format = 'yyyy-mm-dd'
                cell.alignment = X.CENTER
            if t == 'number':
                cell.number_format = '#,##0.##'
                cell.alignment = Alignment(horizontal='right', vertical='center')
            if t in ('bool', 'select') and c['id'] not in ('name', 'reason', 'check', 'issue'):
                cell.alignment = X.CENTER if t == 'bool' else X.WRAP
        if t == 'select':
            lists.apply(ws, rng, [str(o) for o in c['options']], c.get('hint'))
        elif t == 'bool':
            lists.apply(ws, rng, X.YESNO)
        elif t == 'number':
            X.number_validation(ws, rng, c.get('min'), c.get('max'))
        elif t == 'date':
            X.date_validation(ws, rng)
    for r in range(top, bot + 1):
        ws.row_dimensions[r].height = 26
    ws.freeze_panes = ws.cell(top, 3)
    ws.print_title_rows = f'{hr}:{hr}'
    ws.print_area = f'A1:{L(n)}{bot}'
    return ws, top, bot, cmap


def rng_of(ws, cmap, top, bot):
    return {k: f"'{ws.title}'!${L(c)}${top}:${L(c)}${bot}" for k, c in cmap.items()}


def ledger_collect(col, ws, top, bot, cmap, cols, prefix, fields_first):
    """대장 줄 → 취합 '목록' 행(칸마다 1행). cols: 대장 칸 정의."""
    for r in range(top, bot + 1):
        seq = r - top + 1
        for c in cols:
            ref = addr(ws, r, cmap[c['id']])
            code = c['code']
            col.add('목록', code, c['label'], X.ref_value(ref, c['type']), seq=seq)


# ------------------------------------------------------------------ 분기 시트
def quarter_sheet(wb, lists, q, head, form):
    sh = X.Sheet(wb, f'{q}분기 실사', lists, landscape=True, ncols=12, colw=11)
    ws = sh.ws
    ws.sheet_properties.tabColor = '3B4A9E'
    for i, w in enumerate(Q_W, 1):
        ws.column_dimensions[L(i)].width = w
    box(ws, 1, 1, 2, 9, f'{form["title"]} — {q}분기', f=font(16, True, INK), border=False, al=Alignment(vertical='center', wrap_text=True))
    for i, a in enumerate(form['approvals']):
        c = 11 + i
        box(ws, 1, c, 1, c, a, f=font(8, True), bg=TINT, al=X.CENTER)
        box(ws, 2, c, 2, c, None)
    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 30
    box(ws, 3, 1, 3, 12, f'{form["docNo"]}  ·  HDS(주) 안전경영지원실  ·  양식 {X.VERSION}', f=font(8.5, color=MUTED), border=False)
    labs = [(1, 2, '사업장코드', f'=IF({head["site"]}="","",{head["site"]})'), (3, 5, '사업장명', f'=IF({head["siteName"]}="","",{head["siteName"]})'),
            (6, 7, '실사 분기', f'=IF({head["year"]}="","{q}분기",YEAR({head["year"]})&"년 {q}분기")'), (8, 9, '실사일 *', None),
            (10, 12, '작성자', f'=IF({head["writer"]}="","",{head["writer"]})')]
    for c1, c2, t, fml in labs:
        box(ws, 5, c1, 5, c2, t, f=font(8.5, True, MUTED), bg=TINT)
        box(ws, 6, c1, 6, c2, fml, f=font(10.5, True), bg=CALC if fml else None, lock=bool(fml))
    ws.row_dimensions[5].height = 16
    ws.row_dimensions[6].height = 24
    dcell = ws.cell(6, 8)
    dcell.protection = Protection(locked=False)
    dcell.number_format = 'yyyy-mm-dd'
    dcell.comment = Comment('실물을 센 날짜를 2026-03-28 처럼 적습니다.', 'HDS')
    X.date_validation(ws, 'H6')
    box(ws, 7, 1, 7, 12, f'="이 파일을 저장할 이름 (같은 이름으로 다시 보냅니다):  "&{head["fname"]}', f=font(9, True, NAVY), border=False)
    box(ws, 8, 1, 8, 12, '언제 내나  ' + form['frequency']['due'], f=font(8.5, color=MUTED), border=False)
    ws.row_dimensions[7].height = 16
    ws.row_dimensions[8].height = 16
    sh.r = 10
    d = addr(ws, 6, 8)
    col = X.Collector()
    for sec in form['sections']:
        t = sec['type']
        if t == 'notice':
            sh.note(sec['text'], sec.get('tone'))
            sh.gap(4)
        elif t == 'fields':
            sh.band(sec.get('title') or '')
            sh.fields_block(sec['fields'], col)
            sh.gap(6)
        elif t == 'checklist':
            sh.band(sec.get('title') or '점검')
            sh.checklist(sec, col)
            sh.gap(6)
        elif t == 'table':
            sh.band(sec.get('title') or '')
            rows = STOCK_ROWS if sec['id'] == 'sec_stock' else MACH_ROWS
            top, bot = sh._table_rows(sec, rows, [(i, i) for i in range(1, 13)], col)
            for r in range(top, bot + 1):
                ws.row_dimensions[r].height = 26
            sh.gap(6)
        elif t == 'photos':
            sh.photos_note(sec, '사진')
    sh.ws.print_area = f'A1:L{sh.r}'
    return sh, d, col


# ------------------------------------------------------------------ 본체
def build(out_dir=OUT):
    fa, fb, fc = X.form_def('F08A'), X.form_def('F08B'), X.form_def('F08C')
    wb = Workbook()
    lists = X.Lists(wb)
    cover, H = build_cover(wb, lists)
    year, site = H['year'], H['site']
    nopt = lambda sec, cid: next(c for c in sec['columns'] if c['id'] == cid)['options']
    items = next(s for s in fa['sections'] if s['id'] == 'sec_items')
    basic_a = next(s for s in fa['sections'] if s['id'] == 'sec_basic')['fields']
    checks = next(s for s in fc['sections'] if s['id'] == 'sec_checks')
    basic_c = next(s for s in fc['sections'] if s['id'] == 'sec_basic')['fields']
    fld = lambda fl, fid: next(x for x in fl if x['id'] == fid)
    col_ = lambda sec, cid: next(c for c in sec['columns'] if c['id'] == cid)

    # --- F08A 지급·반납 대장
    widths_a = dict(kind=8, person=11, name=22, spec=16, qty=7, unit=7, reason=13, assetNo=12, cert=14, guide=9, note=16)
    cols_a = [
        dict(id='txnDate', label='지급·반납일', type='date', w=12, required=True, code='txnDate', hint=fld(basic_a, 'txnDate')['hint']),
        dict(id='issuer', label='지급 담당자', type='person', w=11, required=True, code='issuer'),
    ]
    for c in items['columns']:
        d = dict(id=c['id'], label=c['label'], type=c['type'], w=widths_a[c['id']], code='sec_items.' + c['id'], options=c.get('options'),
                 min=c.get('min'), max=c.get('max'), hint=c.get('hint'))
        if c['id'] in ('kind', 'name'):
            d['required'] = True
        if c['id'] == 'guide':
            d['label'] = '착용·사용방법 안내'
        cols_a.append(d)
    cols_a.append(dict(id='sign', label='수령 서명 (또는 종이 서명지 사진)', type='text', w=18))
    wsA, topA, botA, mapA = ledger_sheet(wb, lists, '지급·반납 대장', fa['title'], 'F08A', cols_a, H, fa['approvals'], '2E7D4F')
    A = rng_of(wsA, mapA, topA, botA)

    # --- F08B 분기
    qinfo, qcols, qheads = [], [], []
    for q in range(1, 5):
        sh, d, col = quarter_sheet(wb, lists, q, H, fb)
        qinfo.append(dict(sh=sh, date=d, col=col,
                          stock=sh.ranges['sec_stock.name'], check=sh.ranges['sec_check']))
    # --- F08C 장비 점검·이상 기록
    widths_c = dict(name=22, assetNo=13, qty=7, check=20, result=10, issue=20, stopUse=8, action=16, level=8, owner=10, due=11)
    cols_c = [
        dict(id='checkDate', label='점검일', type='date', w=12, required=True, code='checkDate', hint='점검·이상 발견·보수·교체한 날'),
        dict(id='checkKind', label='점검 구분', type='select', w=14, required=True, code='checkKind', options=fld(basic_c, 'checkKind')['options']),
        dict(id='checkPlace', label='점검 장소', type='text', w=12, code='checkPlace'),
    ]
    for c in checks['columns']:
        d = dict(id=c['id'], label=c['label'], type=c['type'], w=widths_c[c['id']], code='sec_checks.' + c['id'], options=c.get('options'),
                 min=c.get('min'), max=c.get('max'), hint=c.get('hint'))
        if c['id'] in ('name', 'result'):
            d['required'] = True
        cols_c.append(d)
    cols_c.append(dict(id='doneDate', label='조치 완료일', type='date', w=12, code='sec_checks.doneDate', hint='수리·교체가 끝난 날. 비어 있으면 미조치로 셉니다.'))
    wsC, topC, botC, mapC = ledger_sheet(wb, lists, '장비 점검·이상 기록', fc['title'], 'F08C', cols_c, H, fc['approvals'], 'B26A00')
    C = rng_of(wsC, mapC, topC, botC)
    res_rng = f'{L(mapC["result"])}{topC}:{L(mapC["result"])}{botC}'
    wsC.conditional_formatting.add(res_rng, CellIsRule(operator='equal', formula=['"교체 필요"'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    wsC.conditional_formatting.add(res_rng, CellIsRule(operator='equal', formula=['"이상"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    wsC.conditional_formatting.add(res_rng, CellIsRule(operator='equal', formula=['"양호"'], fill=fill('EAF4EE'), font=Font(name=X.FONT, color='1E6B3A')))

    cover_summary(cover, A, C, qinfo)

    # --- 취합 수집 정의
    colA = X.Collector()
    ledger_collect(colA, wsA, topA, botA, mapA, cols_a[:-1], 'F08A', True)
    colC = X.Collector()
    for r in range(topC, botC + 1):
        seq = r - topC + 1
        cell = lambda cid: addr(wsC, r, mapC[cid])
        for c in cols_c:
            colC.add('목록', c['code'], c['label'], X.ref_value(cell(c['id']), c['type']), seq=seq)
        res, lvl = cell('result'), cell('level')
        abn = f'AND({res}<>"",{res}<>"양호")'
        colC.rows.append(dict(
            kind=f'=IF({abn},"조치","")', seq=seq, code=f'=IF({abn},"sec_checks.result","")', name=f'=IF({abn},{cell("name")}&"","")',
            value=f'=IF({abn},IF({cell("checkDate")}="","",TEXT({cell("checkDate")},"yyyy-mm-dd")),"")',
            judge=f'=IF({abn},IF(OR({lvl}="높음",{res}="교체 필요"),"불량","주의"),"")',
            note=f'=IF({abn},IF({cell("issue")}="","",{cell("issue")}),"")',
            action=f'=IF({abn},IF({cell("action")}="","",{cell("action")}),"")',
            done=f'=IF({abn},IF({cell("doneDate")}="","",TEXT({cell("doneDate")},"yyyy-mm-dd")),"")'))

    X.photo_sheet(wb)

    def mkhead(code, period, date, key_period):
        return dict(site=site, siteName=H['siteName'], date=date, period=period, writer=H['writer'], status=H['status'],
                    key=f'IF({site}="","사업장코드",{site})&"_{code}_"&{key_period}')

    py = f'IF({year}="","",YEAR({year})&"")'
    ky = f'IF({year}="","연도",YEAR({year}))'
    X.write_collect_sheet(wb, '취합_F08A', 'F08A', fa['title'], mkhead('F08A', py, year, ky), colA, '취합_F08A')
    for q, qi in enumerate(qinfo, 1):
        pq = f'IF({year}="","",YEAR({year})&"-Q{q}")'
        kq = f'{ky}&"-Q{q}"'
        X.write_collect_sheet(wb, f'취합_F08B_{q}', 'F08B', fb['title'], mkhead('F08B', pq, qi['date'], kq), qi['col'], f'취합_F08B_{q}')
    X.write_collect_sheet(wb, '취합_F08C', 'F08C', fc['title'], mkhead('F08C', py, year, ky), colC, '취합_F08C')

    X.guide_sheet(wb, {'title': TITLE}, GUIDE)
    path = X.finish(wb, Path(out_dir) / '08_보호구·장비 관리대장.xlsx')
    return path, len(colA.rows) + 1, [len(q['col'].rows) + 1 for q in qinfo], len(colC.rows) + 1


if __name__ == '__main__':
    p, a, b, c = build()
    print(f'{p.name}\n취합_F08A {a}행, 취합_F08B_1~4 {b}행, 취합_F08C {c}행')
