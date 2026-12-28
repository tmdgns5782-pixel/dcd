"""
사업장용 안전장부 — 16개 양식을 파일 하나에 (excel/배포/사업장용_안전장부.xlsx)

  python3 excel/build_site.py

사업장 1곳 × 1개월 = 파일 1개. 맨 앞 '메뉴'에 사업장명·달·작성자를 한 번만 적고, 양식 이름을 눌러 그 양식으로 간다.
아래쪽 시트 탭은 숨겨 두었다(showSheetTabs=0) — 오가는 길은 메뉴와 '← 메뉴로' 뿐이라 파일이 한 장처럼 보인다.
안 쓴 양식은 비워 둔 채 보내도 본사 취합에 잡히지 않는다. 같은 양식을 한 번 더 쓸 때는 빈 파일을 하나 더 쓴다.
파일 이름은 자유. 본사 쿼리가 안에 적힌 문서키(사업장명+양식+날짜)로 겹친 문서를 걸러 최신 것만 싣는다.

취합 표
- 열은 README 의 18열 그대로(사업장코드 = 띄어쓰기를 뺀 사업장명). 이름은 모두 '취합'으로 시작.
- 양식의 표는 그 시트 안(인쇄 범위 아래 숨긴 줄)에, 대장(F07·F08A·F08C)과 표지는 숨긴 '취합' 시트에 둔다.
- 맨 위 '공통 줄'에서 쓴 양식인지(TRUE/FALSE) 정한다. 안 쓴 양식은 `구분` 이 모두 빈칸 → 본사에서 버린다.
"""
import os
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, Protection
from openpyxl.utils import column_index_from_string, get_column_letter as L
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.table import Table, TableStyleInfo

import build_f07 as F7
import build_f08 as F8
import build_form as BF
import hdsxl as X
import site_text as ST
from hdsxl import CALC, INK, MUTED, NAVY, RED, TINT, addr, box, fill, font

OUT = Path(__file__).resolve().parent / '배포'
FILE_NAME = '사업장용_안전장부.xlsx'
MENU = '메뉴'
F8.NLINES = 40                      # 한 달치 대장 줄 수(지급·반납, 장비 점검)

# 메뉴 순서: (띠 제목, 색, [(코드, 탭 이름, 업무 이름, 작성 시기, 덧붙일 말, 이번 달 표시 규칙)])
# 규칙: must = 매달 꼭 / season = 4~9월만 / q = 분기 마지막 달 / h = 반기 마지막 달 / '' = 있을 때만
GROUPS = [
    ('매월 필수 작성', NAVY, [
        ('F07', F7.MONTH['주간'], '일일 안전점검', '매일', '이상 없을 시 ○ 1개 입력', 'must'),
        ('F09', '월간보고', '월간 안전보건현황 보고', '매월 말', '', 'must'),
    ]),
    ('발생 시 작성', RED, [
        ('F04', '재해사고', '재해·사고 보고', '재해·사고 발생 시', '유선 보고 우선', ''),
        ('F10', '작업중지', '작업중지권 행사 보고', '위험으로 작업을 중지한 경우', '', ''),
        ('F02', '소통센터', '아차사고·위험요인·개선제안 보고', '발견·접수 시', '', ''),
        ('F05', '수칙위반', '안전수칙 위반 보고', '위반 확인 시', '', ''),
        ('F07L', '이상·조치 기록', '점검 이상·조치 기록', '일일점검 결과 △·× 발생 시', '', ''),
        ('F07N', F7.MONTH['야간'], '일일 안전점검 (야간)', '야간 근무 운영 시', '', ''),
        ('N3', '작업허가', '위험작업 사전허가', '고소·전기·화기·중량물·밀폐 작업 전', '', ''),
        ('F08A', '보호구 지급대장', '보호구·장비 지급·반납 대장', '지급·반납 시', '', ''),
        ('F08C', '장비점검 기록', '장비 점검·이상 기록', '고장·수리·교체 시', '', ''),
        ('PHOTO', '사진', '증빙 사진 첨부', '사진 증빙 필요 시', '', ''),
    ]),
    ('정기 작성 (해당 월)', '1E6B3A', [
        ('F06', '폭염점검', '폭염 대비 점검', '4~9월, 월 1회', '', 'season'),
        ('F08B', '보호구실사', '보호구·장비 보유 실사', '3·6·9·12월', '', 'q'),
        ('N4', '분기점검', '분기 사업장 점검', '3·6·9·12월', '', 'q'),
        ('N1', '안전교육', '안전보건교육 실시 보고', '반기 1회 이상', '', 'h'),
        ('N2', '비상훈련', '비상대응훈련 실시 보고', '반기 1회 이상', '', 'h'),
        ('F10B', '중지권점검', '작업중지권 운영 점검', '6·12월', '', 'h'),
        ('F03', '평가요청', '위험성평가 실시 요청', '신규 사업장·신규 작업·사고 후', '', ''),
        ('F01', '위험성평가', '위험성평가서', '연 1회', '', ''),
        ('F01B', '참여회의', '위험성평가 참여회의록', '위험성평가 실시 시', '', ''),
    ]),
]
# 월간보고(F09) 저절로 세는 칸: 이 파일의 다른 탭을 세어 채운다. U = 그 탭을 썼는지, V = 그 탭의 칸 값
AUTO = {
    'incidents': lambda U, V: f'=COUNTIF({V("F04", "kind")},"재해")',
    'nearMiss': lambda U, V: f'=COUNTIF({V("F04", "kind")},"아차사고")+COUNTIF({V("F02", "kind")},"아차사고")',
    'violations': lambda U, V: f'=IF({U("F05")},1,0)',
    'stopWork': lambda U, V: f'=IF({U("F10")},1,0)',
    'voices': lambda U, V: f'=IF({U("F02")},1,0)',
    'ptw': lambda U, V: f'=IF({U("N3")},1,0)',
    'eduSessions': lambda U, V: f'=IF({V("N1", "eduDate")}="",0,1)',
    'eduAttendees': lambda U, V: f'=IF({V("N1", "eduDate")}="",0,N({V("N1", "attendCount")}))',
    'drills': lambda U, V: f'=IF({V("N2", "drillDate")}="",0,1)',
}
TAB = {code: tab for _, _, items in GROUPS for code, tab, *_ in items}
SHORT = dict(TAB, F07='일일점검')
NOT_FORM = {'F07', 'F07N', 'F07L', 'PHOTO'}      # 메뉴에는 있지만 따로 그리는 것
TAB_COLOR = {code: color for _, color, items in GROUPS for code, *_ in items}

# 머리 날짜가 따라갈 본문 날짜 칸(두 번 적지 않게). 앞의 것이 비면 뒤의 것.
DATE_FROM = {
    'F01': ['evalDate'], 'F01B': ['meetDate'], 'F02': ['foundAt'], 'F04': ['occurredAt'], 'F05': ['occurredAt'],
    'F10': ['hazardAt'], 'N1': ['eduDate', 'planDate'], 'N2': ['drillDate', 'planDate'], 'N3': ['planStart'],
}
# 같은 날 두 건을 파일 두 개에 나눠 써도 서로 덮지 않게, 문서키에 덧붙이는 칸
KEY_ALSO = {'F02': ['foundAt'], 'F04': ['occurredAt'], 'F05': ['occurredAt'], 'F10': ['hazardAt'], 'N1': ['course'], 'N2': ['scenario'],
            'N3': ['planStart', 'location']}
JOBS = ('보안', '안내', '주차', '미화', '시설')          # 월간보고 점검에서 '없음'으로 뺄 수 있는 업무 묶음
DROP_HEADER = {'F09': {'reportMonth'}}      # 메뉴의 달과 겹치는 칸


# ---------------------------------------------------------------- 메뉴 칸 주소
M = {k: f"'{MENU}'!${c}$6" for k, c in (('siteName', 'A'), ('month', 'F'), ('writer', 'J'))}
M['site'] = M['siteName']
SITE_KEY = f'IF({M["siteName"]}="","이름없음",SUBSTITUTE(TRIM({M["siteName"]})," ",""))'      # 띄어쓰기가 달라도 같은 사업장


def ref_or_blank(ref):
    return f'=IF({ref}="","",{ref})'


def link(cell, tab, at='A1'):
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"'{tab}'!{at}")


def back_link(ws, r=4, c1=1, c2=2):
    cell = box(ws, r, c1, r, c2, '← 메뉴로', f=Font(name=X.FONT, size=9, bold=True, color=NAVY, underline='single'), border=False)
    link(cell, MENU)
    ws.row_dimensions[r].height = 16


# ---------------------------------------------------------------- 취합 표
PARTS = []           # 취합 표마다 (구분, 판정, 조치완료일) 범위 — 월간보고의 조치 건수를 센다


ONE = re.compile(r"('(?:[^'!])+'!)\$?([A-Z]{1,2})\$?(\d+)(?![\d:])")


def firm(v):
    """다른 칸을 가리키는 식을 INDEX(윗줄~그 줄, 2, 칸 번호)로. 바로 가리키면 사업장이 칸을 잘라내 옮길 때(Ctrl+X, 끌어 놓기) 식이 #REF! 로
    깨지거나 옮긴 칸을 따라간다. 두 줄을 묶는 것은 맨 왼쪽 칸(A)을 잘라내도 범위가 밀리지 않게 하려는 것."""
    if not (isinstance(v, str) and v.startswith('=')):
        return v
    return ONE.sub(lambda m: f'INDEX({m[1]}$A${int(m[3]) - 1}:$AZ${m[3]},2,{column_index_from_string(m[2])})', v)


def write_table(ws, r0, name, code, title, head, rows, used=None, hidden=True, menu_date=True):
    """r0 = 공통 줄, r0+1 = 표 머리, 그 아래 자료. rows 는 Collector 줄. 반환: (쓴 양식 칸 주소, 끝 줄)."""
    own = f"'{ws.title}'!"
    strip = lambda v: strip_(own, firm(v))
    if menu_date and not str(head['date']).startswith(f"'{MENU}'!"):      # 날짜를 빠뜨렸으면 메뉴의 달 1일로 본다(본사 집계에서 빠지지 않게)
        ws.cell(r0, 10, strip(f'=IF(ISNUMBER({head["date"]}),{head["date"]},IF({M["month"]}="","",{M["month"]}))'))
        head = dict(head, date=f'$J${r0}', **head['by_date'](f'$J${r0}'))
    main = [r for r in rows if r['kind'] != '요약']
    summ = [r for r in rows if r['kind'] == '요약']
    body = [dict(kind='META', seq=0, code='_META', name='문서', value=f'=$R${r0}')] + main + summ
    hr = r0 + 1
    first, last = hr + 1, hr + len(body)
    m0, m1 = first + 1, first + len(main)            # 입력을 따라 읽는 줄(요약 제외) — 여기에 값이 있으면 '쓴 양식'
    if used is None:
        used = f'COUNTIF($M${m0}:$M${m1},"?*")+COUNT($M${m0}:$M${m1})+COUNTIF($N${m0}:$N${m1},"?*")>0'
    common = {
        3: f'=SUBSTITUTE(TRIM({head["siteName"]})," ","")', 4: ref_or_blank(head['siteName']), 5: f'={head["period"]}',
        6: f'=IF({head["date"]}="","",TEXT({head["date"]},"yyyy-mm-dd"))', 7: ref_or_blank(head['writer']),
        8: '제출', 9: f'={used}', 18: f'={head["key"]}',
    }
    for c, v in common.items():
        ws.cell(r0, c, strip(v))
    for i, h in enumerate(X.COLLECT_COLS, 1):
        ws.cell(hr, i, h)
    flag = f'$I${r0}'
    for k, row in enumerate(body):
        r = first + k
        kind = row['kind']
        if kind.startswith('='):                      # 줄마다 스스로 정하는 구분(장비 이상 → 조치)
            kf = f'=IF({flag},{strip(kind)[1:]},"")'
        else:
            kf = f'=IF({flag},"{kind}","")'
        vals = [code, title] + [f'={L(c)}${r0}' for c in range(3, 9)] + [
            kf, row['seq'], row['code'], row['name'], row.get('value'), row.get('judge'), row.get('note'),
            row.get('action'), row.get('done'), f'=$R${r0}']
        for i, v in enumerate(vals, 1):
            if v is not None:
                ws.cell(r, i, strip(v))
    t = Table(displayName=name, ref=f'A{hr}:R{last}')
    t.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=False)
    ws.add_table(t)
    if hidden:
        for r in range(r0, last + 1):
            ws.row_dimensions[r].hidden = True
            ws.row_dimensions[r].height = 12
    PARTS.append((f"{own}$I${m0}:$I${m1}", f"{own}$N${m0}:$N${m1}", f"{own}$Q${m0}:$Q${m1}", {'조치' if r['kind'].startswith('=') else r['kind'] for r in main if r.get('judge')}))
    return f"{own}{flag}", last


def strip_(own, v):
    return v.replace(own, '') if isinstance(v, str) else v


def strip_own(ws):
    """수식에서 자기 시트 이름을 뺀다 → 탭을 복사하면 복사본이 자기 칸을 읽는다."""
    own = f"'{ws.title}'!"
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.startswith('=') and own in c.value:
                c.value = c.value.replace(own, '')


# ---------------------------------------------------------------- 잠금
def lock(ws, last_row, last_col):
    """흰 칸(값 없음·배경 없음·테두리 있음)과 이미 풀어 둔 칸만 고칠 수 있게. 암호는 없다."""
    free = Protection(locked=False)
    merged = {}
    for mr in ws.merged_cells.ranges:
        merged[(mr.min_row, mr.min_col)] = mr
    for row in ws.iter_rows(min_row=1, max_row=last_row, max_col=last_col):
        for c in row:
            if type(c).__name__ == 'MergedCell':
                continue
            white = c.fill is None or c.fill.fill_type is None
            is_input = (c.value is None and white and c.border is not None and c.border.left is not None
                        and c.border.left.style is not None)
            if not (is_input or c.protection.locked is False):
                continue
            mr = merged.get((c.row, c.column))
            if mr:
                for rr in range(mr.min_row, mr.max_row + 1):
                    for cc in range(mr.min_col, mr.max_col + 1):
                        ws.cell(rr, cc).protection = free
            else:
                c.protection = free
    p = ws.protection
    p.sheet = True
    p.objects = p.scenarios = False                   # 사진·도형은 자유롭게
    p.formatCells = p.formatRows = p.formatColumns = False
    p.autoFilter = p.sort = False


# ---------------------------------------------------------------- 일반 양식 탭
def form_header(sheet, form, ncol=12):
    """제목·결재란·메뉴 링크·머리 칸. 반환 head(날짜 칸은 나중에 채울 수 있음)."""
    ws, code = sheet.ws, form['code']
    kind = form['frequency']['type']
    apps = (form.get('approvals') or [])[:4]
    tcol = ncol - len(apps)
    box(ws, 1, 1, 2, tcol, form['title'], f=font(17, True, INK), border=False, al=Alignment(vertical='center', wrap_text=True))
    for i, a in enumerate(apps):
        box(ws, 1, tcol + 1 + i, 1, tcol + 1 + i, a, f=font(8, True), bg=TINT, al=X.CENTER)
        box(ws, 2, tcol + 1 + i, 2, tcol + 1 + i, None)
    ws.row_dimensions[1].height, ws.row_dimensions[2].height = 22, 30
    box(ws, 3, 1, 3, ncol, f"{form.get('docNo', '')}  ·  HDS(주) 안전경영지원실  ·  양식 {X.VERSION}", f=font(8.5, color=MUTED), border=False)
    ws.row_dimensions[3].height = 15
    back_link(ws)                                     # 오른쪽 3~12칸은 draw_form 이 '노란 칸 몇 개 남음'으로 채운다
    follow = DATE_FROM.get(code)
    lab = '날짜 (자동)' if follow else {
        'monthly': '보고 월', 'season': '점검일 *', 'quarterly': '점검일 *', 'half': '점검일 *'}.get(kind, '작성일 *')
    if code == 'F08B':
        lab = '실사일 *'
    for c1, c2, t in ((1, 6, '사업장'), (7, 9, lab), (10, ncol, '작성자')):
        box(ws, 5, c1, 5, c2, t, f=font(8.5, True, MUTED), bg=TINT)
    auto = dict(f=font(10.5, True, NAVY), bg=CALC)
    box(ws, 6, 1, 6, 6, f'=IF({M["siteName"]}="","메뉴에 사업장명을 먼저 적어 주세요",{M["siteName"]})', **auto)
    dc = box(ws, 6, 7, 6, 9, None, al=Alignment(horizontal='left', vertical='center'),
             **(auto if follow or kind == 'monthly' else dict(f=font(10.5, True))), lock=bool(follow or kind == 'monthly'))
    dc.number_format = 'yyyy-mm' if kind == 'monthly' else 'yyyy-mm-dd'
    if kind == 'monthly':
        dc.value = ref_or_blank(M['month'])
    elif not follow:
        X.date_validation(ws, 'G6')
        ws.conditional_formatting.add('G6:I6', FormulaRule(formula=['$G$6=""'], fill=fill(X.MUST)))
        sheet.need.append((1, 'IF($G$6="",1,0)'))
        dc.comment = Comment('입력 예: 2026-11-02. 미기재 시 본사 현황에 집계되지 않음.', 'HDS')
    wc = box(ws, 6, 10, 6, ncol, ref_or_blank(M['writer']), f=font(10.5, True), lock=False)
    wc.comment = Comment('메뉴의 작성자가 자동 입력됨. 실제 작성자가 다를 경우 수정.', 'HDS')
    ws.row_dimensions[5].height, ws.row_dimensions[6].height = 16, 24
    r = 7
    due = (form.get('frequency') or {}).get('due')
    if due:
        box(ws, r, 1, r, ncol, '작성 시기  ' + due, f=font(8.5, color=MUTED), border=False)
        ws.row_dimensions[r].height = X.row_h(X.est_lines(due, sheet.width_units(1, ncol) - 8, 8.5), 8.5, 14)
        r += 1
    sheet.r = r + 1
    d, site = addr(ws, 6, 7), M['siteName']
    keyd = X.key_part_formula('daily' if kind == 'monthly' else 'event', d)
    def by_date(x):
        return dict(period=X.period_formula(kind, x), key=f'{SITE_KEY}&"_{code}_"&' + keyd.replace(d, x))
    return dict(site=site, siteName=M['siteName'], date=d, writer=addr(ws, 6, 10), by_date=by_date, **by_date(d))


def draw_form(wb, lists, code):
    """양식 하나를 한 탭에 그리고 취합 표를 그 아래 숨긴다. 반환: 쓴 양식 칸 주소."""
    form = ST.adapt(X.form_def(code))
    land = code == 'F08B'
    sheet = X.Sheet(wb, TAB[code], lists, landscape=land, ncols=12, colw=11 if land else X.COLW)
    ws = sheet.ws
    sheet.easy, sheet.stage = True, 1
    sheet.past = KEY_ALSO[code] if code in ('F02', 'F04', 'F05', 'F10') else ()
    if land:
        for i, w in enumerate(F8.Q_W, 1):
            ws.column_dimensions[L(i)].width = w
    ws.sheet_properties.tabColor = TAB_COLOR[code]
    head = form_header(sheet, form)
    col = X.Collector()
    computed = []
    hdr = [h for h in form.get('header') or [] if h['id'] not in DROP_HEADER.get(code, ())]
    if hdr:
        sheet.band('기본 정보')
        computed += sheet.fields_block(hdr, col)
    stage_of = {sid: (i, st) for i, st in enumerate(form.get('stages') or [], 1) for sid in st.get('sections') or []}
    cur, wide, stages = None, [], {}
    for sec in form['sections']:
        st = stage_of.get(sec['id'])
        if st and st[0] != cur:
            cur = st[0]
            who = str(st[1].get('who') or '')
            sheet.stage, sheet.hq = cur, who.startswith('본사')
            stages[cur] = sheet.hq
            sheet.stage_band(f"{st[0]}단계 · {st[1]['label']}" + ('   (본사 작성란)' if sheet.hq else f'   ({who})' if who else ''))
        t = sec['type']
        if t == 'notice':
            sheet.note(sec.get('text', ''), sec.get('tone'))
        elif t == 'fields':
            sheet.band(sec.get('title') or '')
            if sec.get('hint'):
                sheet.note(sec['hint'])
            computed += sheet.fields_block(sec.get('fields') or [], col)
        elif t == 'checklist':
            sheet.band(sec.get('title') or '점검', need=110)
            if sec.get('hint'):
                sheet.note(sec['hint'])
            sheet.checklist(dict(sec, jobs=JOBS) if code == 'F09' else sec, col)
        elif t == 'table':
            rows = BF.ROWS.get((code, sec['id'])) or min(int(sec.get('maxRows') or 10), 10)
            if code == 'F08B':
                rows = F8.STOCK_ROWS if sec['id'] == 'sec_stock' else F8.MACH_ROWS
            sheet.band(sec.get('title') or '', need=130)
            if len(sec['columns']) > 12:
                wide.append((sec, rows))
                name = sec['title'][:31]
                sheet.note(f"→ '{name}' 표에 작성 (클릭 시 이동)")
                link(ws.cell(sheet.r - 1, 1), name)
            else:
                if sec.get('hint'):
                    sheet.note(sec['hint'])
                if land:
                    a, b = sheet._table_rows(sec, rows, [(i, i) for i in range(1, 13)], col)
                    for r in range(a, b + 1):
                        ws.row_dimensions[r].height = 26
                else:
                    sheet.table(sec, rows, col)
        elif t == 'signatures':
            sheet.band(sec.get('title') or '서명', need=140)
            sheet.signatures(sec, rows=10)
        elif t == 'photos':
            sheet.photos_note(sec, '사진')
        sheet.gap(6)
    pending = X.fill_computed(sheet, computed)
    for sec, rows in wide:
        sh = X.wide_table_sheet(wb, lists, sec, rows, head, form, col)
        sh.ws.sheet_properties.tabColor = TAB_COLOR[code]
        t1 = sh.ws['A1']
        t1.value = f"← {form['title']}로      {sec['title']}"
        link(t1, TAB[code])
        sheet.ranges.update(sh.ranges)
        lock(sh.ws, sh.r, sh.ncols)
    if pending:
        pending = X.fill_computed(sheet, [c for c in computed if c[0]['id'] in pending])
    assert not pending, (code, pending)
    if code in DATE_FROM:
        refs = [sheet.fields[f][0] for f in DATE_FROM[code]]
        f = '""'
        for ref in reversed(refs):
            f = f'IF(ISNUMBER({ref}),INT({ref}),{f})'
        ws['G6'] = '=' + f
    end = sheet.r
    box(ws, end, 1, end, 12, '작성 완료 후 메뉴로 이동', f=Font(name=X.FONT, size=11, bold=True, color=NAVY, underline='single'), bg=TINT, border=False, al=X.CENTER)
    link(ws.cell(end, 1), MENU)
    ws.row_dimensions[end].height = 28
    ws.print_area = f'A1:L{end}'
    how_many(ws, code, sheet, stages, end + 3)
    lock(ws, end, 12)
    also = ''
    for fid in KEY_ALSO.get(code, ()):
        ref, ty, _ = sheet.fields[fid]
        also += f'&IF({ref}="","","_"&{f"TEXT({ref},{chr(34)}hhmm{chr(34)})" if ty == "datetime" else ref})'
    if also:
        base = head['by_date']
        head['by_date'] = lambda x: dict(base(x), key=base(x)['key'] + also)
    used, _ = write_table(ws, end + 3, '취합_' + code, code, SHORT[code], head, col.rows)
    strip_own(ws)
    ws.freeze_panes = 'A5'
    DRAWN[code] = sheet
    return used


DRAWN = {}
LEFT = {}            # 양식 → 1단계에 남은 노란 칸 수가 있는 칸(메뉴가 읽는다)


def how_many(ws, code, sheet, stages, r0):
    """맨 위에 '노란 칸 N개 남음'. 단계가 있으면 앞 단계부터 센다."""
    need = sheet.need
    ks = sorted({k for k, _ in need if not stages.get(k)})
    at = {}
    for i, k in enumerate(ks):
        c = ws.cell(r0, 11 + i, '=' + '+'.join(f for kk, f in need if kk == k))
        assert len(c.value) < 8000, (code, k, len(c.value))
        at[k] = f'${c.column_letter}${r0}'
    assert ks and len(ks) <= 6, code
    for k, rng, f in sheet.yellow:                    # 앞 단계에 남은 것이 없어야 이 단계가 노래진다
        i = ks.index(k)
        gate = f'SUM(${L(11)}${r0}:${L(10 + i)}${r0})=0' if i else ''
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND({f},{gate})' if gate else f], fill=fill(X.MUST)))
    LEFT[code] = f"'{ws.title}'!{at[ks[0]]}"
    many = len(stages) > 1
    f = '"필수 입력 완료"'
    for i, k in reversed(list(enumerate(ks))):
        a = at[k]
        if not many:
            f = f'IF({a}>0,"필수 입력(노란색) 잔여 "&{a}&"칸   ·   회색 칸은 입력 불필요",{f})'
        elif i == 0:
            f = f'IF({a}>0,"{k}단계 필수 입력(노란색) 잔여 "&{a}&"칸   ·   회색 칸은 입력 불필요",{f})'
        else:
            f = f'IF({a}>0,"{ks[i - 1]}단계 작성 완료 (제출 가능)   ·   {k}단계 필수 입력 잔여 "&{a}&"칸",{f})'
    box(ws, 4, 3, 4, 12, '=' + f, f=font(10, True, '7A4F00'), bg=X.MUST, border=False, al=Alignment(horizontal='center', vertical='center', shrink_to_fit=True))
    ws.conditional_formatting.add('C4:L4', FormulaRule(formula=['$C$4="필수 입력 완료"'], fill=fill('E3F1E7'), font=Font(name=X.FONT, color='1E6B3A', bold=True)))
    ws.row_dimensions[4].height = 22


def fill_auto(used, night):
    """월간보고의 회색 칸(저절로 세는 칸)에 수식을 넣는다. 잠그지 않아 고쳐 적을 수 있다."""
    sheet = DRAWN['F09']
    V = lambda code, fid: DRAWN[code].fields[fid][0]
    f = {k: fn(used.get, V) for k, fn in AUTO.items()}
    f['dailySubmitted'] = '=' + '+'.join(f"SUMIFS('취합'!$M${a}:$M${b},'취합'!$K${a}:$K${b},\"checkedCount\")" for a, b in F07_ROWS)
    n = lambda extra: '+'.join(
        f'COUNTIFS({i},"{kind}",{j},"{v}"{extra(q)})' for i, j, q, kinds in PARTS for kind in sorted(kinds & {'점검', '조치'}) for v in ('주의', '불량'))
    f['actsOpened'] = '=' + n(lambda q: '')
    f['actsClosed'] = '=' + n(lambda q: f',{q},"?*"')
    f['actsOverdue'] = f'={sheet.fields["actsOpened"][0]}-{sheet.fields["actsClosed"][0]}'
    f['dailyExpected'] = f'=IF({M["month"]}="","",DAY(EOMONTH({M["month"]},0))*IF({night}>0,2,1)-{F7.rest("주간")}-IF({night}>0,{F7.rest("야간")},0))'
    for fid, (ref, _, fl) in sheet.fields.items():
        if fl.get('calc') != 'autoMonthly':
            continue
        cell = sheet.ws[ref.split('!')[1].replace('$', '')]
        lab = sheet.ws.cell(cell.row - 1, cell.column)
        lab.value = str(lab.value).replace(' ✎', '')
        hint = fl.get('hint') or ''
        cell.value = f[fid].replace(f"'{sheet.ws.title}'!", '')
        for c in range(cell.column, next(m.max_col for m in sheet.ws.merged_cells.ranges if cell.coordinate in m) + 1):
            sheet.ws.cell(cell.row, c).fill = fill(CALC)
        cell.font = font(10, True, NAVY)
        cell.comment = Comment((hint + '\n자동 집계 항목. 실제와 다를 경우 수정.').strip(), 'HDS')


# ---------------------------------------------------------------- F07 일일점검(종이·월 기록·이상 조치)
def go_link(ws, r, c1, c2, text, tab):
    link(box(ws, r, c1, r, c2, text, f=Font(name=X.FONT, size=9, bold=True, color=NAVY, underline='single'), border=False), tab)


F07_ROWS = []            # 취합 시트에서 일일점검 표의 (첫 줄, 끝 줄)


def f07_tabs(wb, lists, cws, r0):
    form = X.form_def('F07')
    items = F7.items_of(form)
    mk = F7.Lookup(lists, start=120)
    lk = {'item': mk.table([(f'{no}. {short}', code) for no, code, _, _, short in items]), 'kind': mk.table([(k, v) for k, v in F7.KINDS if v])}
    head = dict(M)
    months = [F7.month_sheet(wb, lists, head, items, sh) for sh in F7.SHIFTS]
    for ws in months:
        go_link(ws, 2, 1, 2, '← 메뉴로', MENU)
        miss = f'${F7.SUM}${F7.R_MISS}'
        go_link(ws, 2, 3, 15, f'=IF({miss}>0,"▶ 이상 내용 기재 ("&{miss}&"건)","이상·조치 기록 조회 →")', F7.LOG_SHEET)
        ws.conditional_formatting.add('C2:O2', FormulaRule(formula=[f'{miss}>0'], fill=fill('E03024'), font=Font(name=X.FONT, color='FFFFFF', bold=True)))
        box(ws, 2, 17, 2, 33, '현장 점검 시 출력하여 사용 가능 (Ctrl+P)', f=font(9, color=MUTED), border=False)
        lock(ws, F7.R_WHO, F7.D1 + F7.DAYS)
    log = F7.log_sheet(wb, lists, head, items)
    lws = log[0]
    go_link(lws, 2, 3, 3, '← 메뉴로', MENU)
    go_link(lws, 2, 4, 4, '← 일일점검으로', F7.MONTH['주간'])
    lock(lws, log[3], len(F7.LOG_COLS))
    for ws in (*months, lws):
        ws.sheet_properties.tabColor = TAB_COLOR['F07']
    col = X.Collector()
    F7.collect_rows(col, lk, log)
    cnt = lambda g: f'COUNTIF({g},"?*")+COUNT({g})'
    grid = lambda sh: f"COUNTA('{F7.MONTH[sh]}'!${F7.DL}${F7.R_ATT}:${F7.DR}${F7.R_LAST})"
    lg = f"'{F7.LOG_SHEET}'!${L(F7.log_col('date'))}${log[2]}:${L(F7.log_col('text'))}${log[3]}"
    head = dict(M, date=M['month'], period=X.period_formula('daily', M['month']),
                key=f'{SITE_KEY}&"_F07_"&' + X.key_part_formula('daily', M['month']))
    u, last = write_table(cws, r0, '취합_F07', 'F07', SHORT['F07'], head, col.rows, used=f'{grid("주간")}+{grid("야간")}+{cnt(lg)}>0', hidden=False)
    F07_ROWS[:] = [(r0 + 2, last)]
    miss = '+'.join(f"'{F7.MONTH[sh]}'!${F7.SUM}${F7.R_MISS}" for sh in F7.SHIFTS)
    mark = {'F07L': (f'({miss})+{cnt(lg)}>0', f'IF({miss}>0,({miss})&"건 미기재","작성 완료")')}
    for code, sh in (('F07', '주간'), ('F07N', '야간')):
        days = f"VALUE(SUBSTITUTE('{F7.MONTH[sh]}'!${F7.SUM}${F7.R_ALL},\"일\",\"\"))"
        whole = f'(DAY(EOMONTH({M["month"]},0))-{F7.rest(sh)})'               # 휴무일(출근 인원 0)은 뺀다
        mark[code] = (f'AND({M["month"]}<>"",{days}>0)', f'IF({days}>={whole},"작성 완료",{whole}&"일 중 "&{days}&"일")', days)
    return u, mark, last


# ---------------------------------------------------------------- F08A·F08C 대장
def f08_ledgers(wb, lists, cws, r0):
    fa, fc = ST.adapt(X.form_def('F08A')), ST.adapt(X.form_def('F08C'))
    sec = lambda f, sid: next(s for s in f['sections'] if s['id'] == sid)
    fld = lambda s, fid: next(x for x in s['fields'] if x['id'] == fid)
    items, basic_a = sec(fa, 'sec_items'), sec(fa, 'sec_basic')
    checks, basic_c = sec(fc, 'sec_checks'), sec(fc, 'sec_basic')
    H = dict(site=M['site'], siteName=M['siteName'], year=M['month'], writer=M['writer'])

    def cols_of(s, widths, prefix, req):
        out = []
        for c in s['columns']:
            out.append(dict(id=c['id'], label=c['label'], type=c['type'], w=widths[c['id']], code=f'{prefix}.{c["id"]}', options=c.get('options'),
                            min=c.get('min'), max=c.get('max'), hint=c.get('hint'), required=c['id'] in req))
        return out
    wa = dict(kind=8, person=11, name=22, spec=16, qty=7, unit=7, reason=13, assetNo=12, cert=14, guide=9, note=16)
    cols_a = [dict(id='txnDate', label='지급·반납일', type='date', w=12, required=True, code='txnDate', hint=fld(basic_a, 'txnDate').get('hint')),
              dict(id='issuer', label='지급 담당자', type='person', w=11, required=True, code='issuer')]
    cols_a += cols_of(items, wa, 'sec_items', {'kind', 'name'})
    cols_a.append(dict(id='sign', label='수령 서명 (또는 종이 서명지 사진)', type='text', w=18))
    wc = dict(name=22, assetNo=13, qty=7, check=20, result=10, issue=20, stopUse=8, action=16, level=8, owner=10, due=11)
    cols_c = [dict(id='checkDate', label='점검일', type='date', w=12, required=True, code='checkDate', hint='점검·이상 발견·보수·교체한 날'),
              dict(id='checkKind', label='점검 구분', type='select', w=14, required=True, code='checkKind', options=fld(basic_c, 'checkKind')['options']),
              dict(id='checkPlace', label='점검 장소', type='text', w=12, code='checkPlace')]
    cols_c += cols_of(checks, wc, 'sec_checks', {'name', 'result'})
    cols_c.append(dict(id='doneDate', label='조치 완료일', type='date', w=12, code='sec_checks.doneDate', hint='수리·교체 완료일. 미기재 시 미조치로 집계.'))

    used = {}
    last = r0
    for code, form, cols, note in (
            ('F08A', fa, cols_a, '지급·반납 건별 1행 작성. 당월 발생분만 기재.'),
            ('F08C', fc, cols_c, "이상 발견·수리·교체·폐기 건별 1행 작성. '이상'·'교체 필요'는 본사 조치 현황에 반영되며, 조치 완료 시 완료일 기재.")):
        ws, top, bot, cmap = F8.ledger_sheet(wb, lists, TAB[code], form['title'], code, cols, H, form['approvals'], TAB_COLOR[code])
        n = len(cols) + 1
        ws['A1'].value = form['title']
        ws['A2'].value = f'={M["siteName"]}&"   ·   "&IF({M["month"]}="","",TEXT({M["month"]},"yyyy-mm"))&"   ·   작성 "&{M["writer"]}'
        back_link(ws, 3, 1, 3)
        box(ws, 3, 4, 3, n, note, f=font(9, color=MUTED), border=False)
        cell = lambda r, cid: addr(ws, r, cmap[cid])
        col = X.Collector()
        for r in range(top, bot + 1):
            seq = r - top + 1
            for c in cols:
                if c['id'] != 'sign':
                    col.add('목록', c['code'], c['label'], X.ref_value(cell(r, c['id']), c['type']), seq=seq)
            if code == 'F08C':
                res, lvl = cell(r, 'result'), cell(r, 'level')
                abn = f'AND({res}<>"",{res}<>"양호")'
                txt = lambda cid: f'=IF({abn},IF({cell(r, cid)}="","",{cell(r, cid)}),"")'
                dat = lambda cid: f'=IF({abn},IF({cell(r, cid)}="","",TEXT({cell(r, cid)},"yyyy-mm-dd")),"")'
                col.rows.append(dict(kind=f'=IF({abn},"조치","")', seq=seq, code='장비', name=f'=IF({abn},{cell(r, "name")}&"","")',
                                     value=dat('checkDate'), judge=f'=IF({abn},IF(OR({lvl}="높음",{res}="교체 필요"),"불량","주의"),"")',
                                     note=txt('issue'), action=txt('action'), done=dat('doneDate')))
        if code == 'F08C':
            rg = f'{L(cmap["result"])}{top}:{L(cmap["result"])}{bot}'
            for v, bg, fg in (('교체 필요', 'FDE3E1', 'C8281D'), ('이상', 'FFF1D6', '8A5A00'), ('양호', 'EAF4EE', '1E6B3A')):
                ws.conditional_formatting.add(rg, CellIsRule(operator='equal', formula=[f'"{v}"'], fill=fill(bg), font=Font(name=X.FONT, color=fg, bold=v != '양호')))
        lock(ws, bot, n)
        head = dict(site=M['site'], siteName=M['siteName'], date=M['month'], period=X.period_formula('daily', M['month']), writer=M['writer'],
                    key=f'{SITE_KEY}&"_{code}_"&' + X.key_part_formula('daily', M['month']))
        used[code], last = write_table(cws, last + (3 if last > r0 else 0), '취합_' + code, code, SHORT[code], head, col.rows, hidden=False)
    return used, last


# ---------------------------------------------------------------- 메뉴
def menu_layout():
    """메뉴 줄 번호를 미리 정한다(다른 탭이 상태·파일 이름 칸을 참조하므로)."""
    r = 8
    pos = {}
    for g, _, items in GROUPS:
        r += 1
        for it in items:
            pos[it[0]] = r
            r += 1
        r += 1
    return pos, r        # 양식 줄, '보내기' 띠 줄


POS, SEND = menu_layout()
NAME_CELL = f'A{SEND + 2}'
TO_CELL = f'G{SEND + 2}'


def menu(ws, lists, used, mark):
    n = 12
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = RED
    for c in range(1, n + 1):
        ws.column_dimensions[L(c)].width = 8.6
    big = dict(f=font(13, True), lock=False, al=X.CENTER)
    box(ws, 1, 1, 1, 8, 'HDS 안전장부', f=font(22, True, INK), border=False, al=Alignment(vertical='center'))
    box(ws, 1, 9, 1, n, f'사업장용 · 양식 {X.VERSION}', f=font(9, color=MUTED), border=False, al=Alignment(horizontal='right', vertical='center'))
    box(ws, 2, 1, 2, n, '노란색 칸: 필수 입력     흰색 칸: 해당 시 입력     회색 칸: 자동 입력', f=font(11.5, True, '7A4F00'), bg=X.MUST, border=False, al=X.CENTER)
    ws.row_dimensions[1].height, ws.row_dimensions[2].height, ws.row_dimensions[3].height = 36, 26, 6

    def band(r, no, text, color=NAVY):
        box(ws, r, 1, r, n, f'{no}   {text}', f=font(12, True, 'FFFFFF'), bg=color, border=False, al=Alignment(horizontal='left', vertical='center', indent=1))
        ws.row_dimensions[r].height = 25
    band(4, 1, '기본정보 입력')
    for c1, c2, t in ((1, 5, '사업장명'), (6, 9, '작성 월 (목록에서 선택)'), (10, 12, '작성자')):
        box(ws, 5, c1, 5, c2, t, f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
        c = box(ws, 6, c1, 6, c2, None, **big)
        ws.conditional_formatting.add(f'{L(c1)}6:{L(c2)}6', FormulaRule(formula=[f'${L(c1)}$6=""'], fill=fill(X.MUST)))
    ws['F6'].number_format = 'yyyy"년" m"월"'
    # 지난달 파일을 이어 쓰면서 달을 안 바꾸는 일이 잦다: 이번 달이 아니면 알린다
    ws['F5'] = '=IF($F$6="","작성 월 (목록에서 선택)",IF(TEXT($F$6,"yyyymm")=TEXT(TODAY(),"yyyymm"),"작성 월 (목록에서 선택)","작성 월 (오늘은 "&MONTH(TODAY())&"월)"))'
    ws.conditional_formatting.add('F5:I5', FormulaRule(formula=['LEFT($F$5,8)="작성 월 (오늘"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    # 고를 달: 지지난달 ~ 다음 달. 2026-11 처럼 쳐 넣어도 1일 날짜가 되어 받아들인다.
    dv = lists.apply(ws, 'F6', [f'=DATE(YEAR(TODAY()),MONTH(TODAY())+{k},1)' for k in (0, -1, -2, -3, 1)])
    dv.error = '우측 ▼ 목록에서 작성 월을 선택하십시오.'
    for row in lists.ws[dv.formula1[1:].split('!')[1].replace('$', '')]:
        row[0].number_format = 'yyyy"년" m"월"'
    ws['A6'].comment = Comment('예: 강남 오피스타워. 매월 동일한 명칭으로 기재.', 'HDS')
    ws.row_dimensions[5].height, ws.row_dimensions[6].height, ws.row_dimensions[7].height = 17, 32, 8

    mon = f'MONTH({M["month"]})'.replace(f"'{MENU}'!", '')
    mcell = M['month'].replace(f"'{MENU}'!", '')
    rule = {'must': ('TRUE', '작성 필요'), 'season': (f'AND({mon}>=4,{mon}<=9)', '작성 필요'),
            'q': (f'MOD({mon},3)=0', '작성 대상 월'), 'h': (f'MOD({mon},6)=0', '작성 대상 월')}
    r = 8
    for no, (g, color, items) in enumerate(GROUPS, 2):
        band(r, no, g, color)
        r += 1
        for code, tab, say, name, desc, rl in items:
            assert POS[code] == r
            main = rl == 'must'
            c = box(ws, r, 1, r, 6, '▶ ' + say, f=Font(name=X.FONT, size=13 if main else 10.5, bold=True, color=NAVY, underline='single'), al=Alignment(vertical='center', indent=1, shrink_to_fit=True))
            link(c, tab)
            box(ws, r, 7, r, 10, name + (f' · {desc}' if desc else ''), f=font(10 if main else 9, color=MUTED), al=Alignment(vertical='center', shrink_to_fit=True))
            u, word_ = (mark.get(code) or (used.get(code), f'IF({LEFT[code]}>0,"작성 중 (잔여 "&{LEFT[code]}&")","작성 완료")' if code in LEFT else '"작성 완료"'))[:2]
            if rl:
                cond, word = rule[rl]
                rest = f'IF({mcell}="","",IF({cond},"{word}","해당 없음"))'
            else:
                rest = '""'
            box(ws, r, 11, r, 12, f'=IF({u},{word_},{rest})' if u else None, f=font(9.5, True, 'A2A7B8'), al=X.CENTER)
            ws.row_dimensions[r].height = 32 if main else 21
            r += 1
        ws.row_dimensions[r].height = 7
        r += 1
    rg = f'K8:L{r - 1}'
    for f, bg, fg in (('OR(ISNUMBER(FIND("일 중",$K8)),ISNUMBER(FIND("작성 중",$K8)),$K8="작성 대상 월")', 'FFF1D6', '8A5A00'), ('$K8="작성 완료"', 'E3F1E7', '1E6B3A'), ('OR($K8="작성 필요",ISNUMBER(FIND("건 미기재",$K8)))', 'FDE3E1', 'C8281D')):
        ws.conditional_formatting.add(rg, FormulaRule(formula=[f], fill=fill(bg), font=Font(name=X.FONT, color=fg, bold=True)))
    assert r == SEND, (r, SEND)
    band(r, len(GROUPS) + 2, '본사 제출 (익월 5일까지)')
    box(ws, r + 1, 1, r + 1, 6, '권장 파일명 (변경 가능)', f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, r + 1, 7, r + 1, n, '제출처 (본사 기재)', f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, r + 2, 1, r + 2, 6, '=IF(OR($A$6="",$F$6=""),"",SUBSTITUTE($A$6,"/","-")&" "&TEXT($F$6,"yyyy-mm"))', f=font(11.5, True, NAVY), bg=CALC, al=X.CENTER)
    box(ws, r + 2, 7, r + 2, n, None, f=font(11, True), lock=False, al=X.CENTER)
    ws.row_dimensions[r + 1].height, ws.row_dimensions[r + 2].height, ws.row_dimensions[r + 3].height = 17, 30, 8
    r += 4
    tips = [
        '작성 후 저장하여 이 엑셀 파일을 그대로 메일에 첨부하여 제출 (출력 불필요, 미작성 양식은 공란 가능)',
        '재해·사고 및 작업중지 발생 시 작성 중인 이 엑셀 파일을 당일 즉시 제출하고, 월말에 이어서 작성한 파일을 최종 제출 (여러 번 제출해도 최종 파일 기준으로 1회만 집계)',
        '동일 양식을 월 2건 이상 작성할 경우 빈 파일을 추가로 사용하여 기본정보와 해당 양식만 작성 후 함께 제출합니다.',
        '작성 월이 바뀌면 배포받은 빈 파일을 복사하여 새로 작성합니다.',
        '기재 내용을 옮길 때는 잘라내기(Ctrl+X) 대신 복사(Ctrl+C)를 사용하고, 저장 시 파일 형식(.xlsx)은 변경하지 않습니다.',
    ]
    for i, t in enumerate(tips):
        box(ws, r, 1, r, n, '•  ' + t, f=font(9.5, i == 0, NAVY if i == 0 else '363A58'), border=False, al=Alignment(wrap_text=True, vertical='center'))
        ws.row_dimensions[r].height = X.row_h(X.est_lines(t, 98, 9.5), 9.5, 18)
        r += 1
    ws.print_area = f'A1:L{r - 1}'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.5
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    lock(ws, r - 1, n)
    for a in ('A6', 'F6', 'J6', TO_CELL):            # 셀 안내가 있어도 확실히 풀어 둔다
        assert ws[a].protection.locked is False, a


# ---------------------------------------------------------------- 만들기
CODE = re.compile(r'(?<![A-Za-z0-9-])(F0[1-9][ABC]?|F10B?|N[1-4])(?![A-Za-z0-9-])')
PHRASE = [('F04 재해사고 보고', 'F04'), ('F10 작업중지권 행사 보고', 'F10'), ('N1 안전보건교육', 'N1'), ('재해사고 보고(F04)', 'F04')]


def plain(t):
    """양식 기호(F04 …)와 '시트·탭' 을 양식 이름으로. 탭을 숨겨 두어 '탭' 이라는 말이 통하지 않는다."""
    for a, b in PHRASE:
        t = t.replace(a, b)
    t = CODE.sub(lambda m: SHORT[m.group(1)] + ' 양식', t)
    t = re.sub(r"'사진' ?(시트|탭)", "'증빙 사진 첨부'", t)
    t = re.sub(r"('위험요인 평가') ?(시트|탭)", r'\1 표', t)
    t = re.sub(r"('이상·조치 기록') ?(시트|탭)", r'\1', t)
    t = re.sub(r'(?<!멀티)탭|시트', '양식', t)
    for a, b in (('를', '을'), ('가', '이'), ('는', '은'), ('와', '과'), ('로', '으로')):
        t = re.sub(rf'양식{a}(?![가-힣])', '양식' + b, t)
    return '\n'.join(ST.formal(x) for x in t.split('\n'))


def tidy_words(wb):
    """말을 맞추고, 엑셀에 없는 기능을 가리키는 말이 남았으면 멈춘다."""
    bad = []
    for ws in wb.worksheets:
        if ws.sheet_state != 'visible':
            continue
        for row in ws.iter_rows():
            for c in row:
                if ws.row_dimensions[c.row].hidden:
                    continue
                if isinstance(c.value, str) and not c.value.startswith('='):
                    photo = c.value.startswith(("→ '사진'", "사진 — '사진'"))
                    c.value = plain(c.value)
                    if photo:
                        c.value = c.value.replace('붙여 넣기', '첨부 (클릭 시 이동)').replace('붙여 넣습니다.', '첨부 (클릭 시 이동).')
                        link(c, '사진')
                    if ST.BANNED.search(c.value):
                        bad.append((ws.title, c.coordinate, c.value))
                if c.comment:
                    t = plain(c.comment.text)
                    if t != c.comment.text:
                        c.comment = Comment(t, 'HDS', width=c.comment.width, height=c.comment.height)
                    if ST.BANNED.search(t):
                        bad.append((ws.title, c.coordinate + ' 메모', t))
        for dv in ws.data_validations.dataValidation:
            dv.prompt, dv.error = (x and plain(x)[:250] for x in (dv.prompt, dv.error))
    assert not bad, '\n'.join(map(str, bad))


def build(out=OUT / FILE_NAME):
    PARTS.clear()
    DRAWN.clear()
    LEFT.clear()
    wb = Workbook()
    lists = X.Lists(wb)
    mws = wb.worksheets[0]
    mws.title = MENU
    cws = wb.create_sheet('취합')
    cws['A1'] = '본사 취합용 표입니다(숨김). 다른 탭을 자동으로 따라 읽습니다. 고치지 마세요.'
    used = {}
    # 표지: 파일을 받았다는 표시 한 줄
    head = dict(site=M['site'], siteName=M['siteName'], date=M['month'], period=X.period_formula('daily', M['month']), writer=M['writer'],
                key=f'{SITE_KEY}&"_표지_"&' + X.key_part_formula('daily', M['month']))
    col = X.Collector()
    col.add('기본', 'writer', '작성자', ref_or_blank(M['writer']))
    _, last = write_table(cws, 3, '취합_표지', '표지', '월 파일', head, col.rows, used='TRUE', hidden=False)
    used['F07'], mark, last = f07_tabs(wb, lists, cws, last + 3)
    led, last = None, last
    order = [c for _, _, items in GROUPS for c, *_ in items]
    for code in order:
        if code in NOT_FORM:
            continue
        if code in ('F08A', 'F08C'):
            if led is None:
                led, last = f08_ledgers(wb, lists, cws, last + 3)
                used.update(led)
            continue
        used[code] = draw_form(wb, lists, code)
    fill_auto(used, mark['F07N'][2])
    X.photo_sheet(wb, boxes=12)
    p = wb['사진']
    link(p['A1'], MENU)
    p['A1'].value = '← 메뉴로      증빙 사진 첨부'
    p['A2'].value = '사진을 복사하여 아래 칸에 붙여 넣고 크기를 조정. 각 칸 상단에 양식명과 사진 내용 기재(예: 재해사고 – 현장).'
    menu(mws, lists, used, mark)

    # 탭 순서: 메뉴 → 메뉴에 나온 순서(일일점검은 주간·야간·기록) → 사진 → 숨김
    want = [MENU]
    for code in order:
        want.append(TAB[code])
        if code == 'F01':
            want.append('위험요인 평가')
    want += ['취합', '목록']
    assert sorted(want) == sorted(wb.sheetnames), set(want) ^ set(wb.sheetnames)
    wb._sheets = [wb[t] for t in want]
    cws.sheet_state = 'hidden'
    cws.protection.sheet = True
    tidy_words(wb)
    wb.active = 0
    for w in wb.worksheets:
        w.sheet_view.tabSelected = w is mws
        w.sheet_view.showRowColHeaders = False
    wb.views[0].showSheetTabs = False         # 메뉴로만 오간다
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f'~{os.getpid()}.xlsx')             # 다른 시험이 읽는 중이어도 반쪽 파일이 보이지 않게
    wb.save(tmp)
    os.replace(tmp, out)
    return out, wb


if __name__ == '__main__':
    p, wb = build()
    tabs = [w.title for w in wb.worksheets if w.sheet_state == 'visible']
    n = sum(int(t.ref.split(':R')[1]) - int(t.ref.split(':')[0][1:]) for w in wb.worksheets for t in w.tables.values())
    print(f'{p}  {p.stat().st_size // 1024}KB  탭 {len(tabs)}개  취합 표 {sum(len(w.tables) for w in wb.worksheets)}개 {n}줄')
    print(' · '.join(tabs))
