"""
사업장용 안전장부 — 16개 양식을 파일 하나에 (excel/배포/사업장용_안전장부.xlsx)

  python3 excel/build_site.py

사업장 1곳 × 1개월 = 파일 1개(S001_2026-11.xlsx). 맨 앞 '메뉴'에 사업장코드·이름·달·작성자를 한 번만 적고,
양식 이름을 눌러 그 탭으로 간다. 안 쓴 탭은 비워 둔 채 보내도 본사 취합에 잡히지 않는다.

취합 표
- 열은 README 의 18열 그대로. 이름은 모두 '취합'으로 시작 → 본사 쿼리가 한꺼번에 모은다.
- 한 달에 여러 번 쓸 수 있는 양식은 표를 **그 탭 안(인쇄 범위 아래 숨긴 줄)** 에 둔다. 탭을 복사하면 표도 같이
  복사되고(엑셀이 이름 뒤에 숫자를 붙인다), 수식에 자기 시트 이름이 없어 복사본은 자기 칸을 읽는다.
- 대장(F07·F08A·F08C)과 표지는 숨긴 '취합' 시트에 모아 둔다.
- 맨 위 '공통 줄'에서 쓴 양식인지(TRUE/FALSE) 정한다. 안 쓴 양식은 `구분` 이 모두 빈칸 → 본사에서 버린다.
"""
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.utils import get_column_letter as L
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

# 메뉴 순서: (묶음, [(코드, 탭 이름, 메뉴에 보일 이름, 언제, 한 줄 설명, 이번 달 표시 규칙)])
# 규칙: must = 매달 꼭 / season = 4~9월만 / q = 분기 마지막 달 / h = 반기 마지막 달 / '' = 있을 때만
GROUPS = [
    ('매일 · 매월', '1E6B3A', [
        ('F07', '일일점검(주간)', '일일 안전보건 점검', '매일', '하루에 한 칸씩. 야간조는 옆 탭 일일점검(야간)', 'must'),
        ('F07L', '이상·조치 기록', '이상·조치 기록', '있을 때', '일일점검에서 △·×가 나오면 여기에 한 줄', ''),
        ('F09', '월간보고', '월간 안전보건현황 보고', '매월', '한 달 숫자를 모아 월말에 작성', 'must'),
        ('F06', '폭염점검', '하절기 폭염 대응 점검', '4~9월 매월', '여름철에만 씁니다', 'season'),
    ]),
    ('일이 생겼을 때', RED, [
        ('F04', '재해사고', '재해·사고 보고서', '사고 즉시', '전화 먼저, 그다음 1단계 속보만 써서 바로 보내기', ''),
        ('F10', '작업중지', '작업중지권 행사 보고서', '행사 당일', '위험해서 작업을 멈췄을 때', ''),
        ('F05', '수칙위반', '안전수칙 위반 보고서', '적발 당일', '고객사 지적·자체 적발', ''),
        ('F02', '소통센터', '열린안전소통센터 보고서', '있을 때', '아차사고·위험 제보·개선 제안·의견', ''),
        ('N3', '작업허가', '사전작업 허가서', '작업 전', '고소·전기·화기·중량물·밀폐공간 작업', ''),
        ('F08A', '보호구 지급대장', '보호구·장비 지급·반납', '줄 때마다', '한 줄 = 한 사람에게 한 품목', ''),
        ('F08C', '장비점검 기록', '장비 점검·이상 기록', '있을 때', '이상 발견·수리·교체·폐기', ''),
        ('F03', '평가요청', '위험성평가 요청서', '필요할 때', '새 사업장·새 작업·사고 뒤 평가를 요청', ''),
    ]),
    ('분기 · 반기 · 1년', NAVY, [
        ('F08B', '보호구실사', '보호구·장비 분기 보유 실사', '3·6·9·12월', '실물을 세어 적기', 'q'),
        ('N4', '분기점검', '분기 사업장 점검표(HEC 대비)', '3·6·9·12월', '고객사 평가 항목 46개를 미리 점검', 'q'),
        ('N1', '안전교육', '안전보건교육 계획·실시', '반기 1번 이상', '교육 1회 = 탭 1장', 'h'),
        ('N2', '비상훈련', '비상대응훈련 계획·결과', '반기 1번 이상', '훈련 1회 = 탭 1장', 'h'),
        ('F10B', '중지권점검', '작업중지권 반기 이행점검', '6·12월', '근로자가 알고 있는지 점검', 'h'),
        ('F01', '위험성평가', '위험성평가서', '1년에 1번', '옆 탭 위험요인 평가까지 같이', ''),
        ('F01B', '참여회의', '위험성평가 참여 회의록', '평가할 때', '근로자가 참여한 회의 기록', ''),
    ]),
]
# 월간보고(F09) 노란 칸: 이 파일의 다른 탭을 세어 채운다. U = 그 탭을 썼는지, V = 그 탭의 칸 값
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
TAB_COLOR = {code: color for _, color, items in GROUPS for code, *_ in items}

# 머리 날짜가 따라갈 본문 날짜 칸(두 번 적지 않게). 앞의 것이 비면 뒤의 것.
DATE_FROM = {
    'F01': ['evalDate'], 'F01B': ['meetDate'], 'F02': ['foundAt'], 'F04': ['occurredAt'], 'F05': ['occurredAt'],
    'F10': ['hazardAt'], 'N1': ['eduDate', 'planDate'], 'N2': ['drillDate', 'planDate'], 'N3': ['planStart'],
}
DROP_HEADER = {'F09': {'reportMonth'}}      # 메뉴의 달과 겹치는 칸


# ---------------------------------------------------------------- 메뉴 칸 주소
M = {k: f"'{MENU}'!${c}$6" for k, c in (('site', 'A'), ('siteName', 'D'), ('month', 'H'), ('writer', 'K'))}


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


def write_table(ws, r0, name, code, title, head, rows, used=None, hidden=True):
    """r0 = 공통 줄, r0+1 = 표 머리, 그 아래 자료. rows 는 Collector 줄. 반환: (쓴 양식 칸 주소, 끝 줄)."""
    own = f"'{ws.title}'!"
    if not str(head['date']).startswith(f"'{MENU}'!"):      # 날짜를 빠뜨렸으면 메뉴의 달 1일로 본다(본사 집계에서 빠지지 않게)
        ws.cell(r0, 10, strip_(own, f'=IF(ISNUMBER({head["date"]}),{head["date"]},IF({M["month"]}="","",{M["month"]}))'))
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
        3: ref_or_blank(head['site']), 4: ref_or_blank(head['siteName']), 5: f'={head["period"]}',
        6: f'=IF({head["date"]}="","",TEXT({head["date"]},"yyyy-mm-dd"))', 7: ref_or_blank(head['writer']),
        8: f'=IF({head["status"]}="","작성중",{head["status"]})', 9: f'={used}', 18: f'={head["key"]}',
    }
    strip = lambda v: strip_(own, v)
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
    back_link(ws)
    follow = DATE_FROM.get(code)
    lab = '날짜 (아래 칸을 따라감)' if follow else {
        'monthly': '보고 월', 'season': '점검일 *', 'quarterly': '점검일 *', 'half': '점검일 *'}.get(kind, '작성일 *')
    if code == 'F08B':
        lab = '실사일 *'
    for c1, c2, t in ((1, 6, '사업장'), (7, 9, lab), (10, ncol, '작성자')):
        box(ws, 5, c1, 5, c2, t, f=font(8.5, True, MUTED), bg=TINT)
    auto = dict(f=font(10.5, True, NAVY), bg=CALC)
    box(ws, 6, 1, 6, 6, f'=IF({M["site"]}="","메뉴에서 사업장코드를 적어 주세요",{M["site"]}&"   "&{M["siteName"]})', **auto)
    dc = box(ws, 6, 7, 6, 9, None, al=Alignment(horizontal='left', vertical='center'),
             **(auto if follow or kind == 'monthly' else dict(f=font(10.5, True))), lock=bool(follow or kind == 'monthly'))
    dc.number_format = 'yyyy-mm' if kind == 'monthly' else 'yyyy-mm-dd'
    if kind == 'monthly':
        dc.value = ref_or_blank(M['month'])
    elif not follow:
        X.date_validation(ws, 'G6')
        dc.comment = Comment('2026-11-02 처럼 적습니다. 이 날짜를 적어야 본사 현황에 올라갑니다.', 'HDS')
    wc = box(ws, 6, 10, 6, ncol, ref_or_blank(M['writer']), f=font(10.5, True), lock=False)
    wc.comment = Comment('메뉴의 작성자가 들어옵니다. 다른 사람이 썼으면 그 이름으로 고쳐 적습니다.', 'HDS')
    ws.row_dimensions[5].height, ws.row_dimensions[6].height = 16, 24
    r = 7
    due = (form.get('frequency') or {}).get('due')
    if due:
        box(ws, r, 1, r, ncol, '언제 내나  ' + due, f=font(8.5, color=MUTED), border=False)
        ws.row_dimensions[r].height = X.row_h(X.est_lines(due, sheet.width_units(1, ncol) - 8, 8.5), 8.5, 14)
        r += 1
    sheet.r = r + 1
    d, site = addr(ws, 6, 7), M['site']
    keyd = X.key_part_formula('daily' if kind == 'monthly' else 'event', d)
    def by_date(x):
        return dict(period=X.period_formula(kind, x), key=f'IF({site}="","사업장코드",{site})&"_{code}_"&' + keyd.replace(d, x))
    return dict(site=site, siteName=M['siteName'], date=d, writer=addr(ws, 6, 10), status=STATUS_REF, by_date=by_date, **by_date(d))


STATUS_REF = None        # menu() 에서 정한다


def draw_form(wb, lists, code):
    """양식 하나를 한 탭에 그리고 취합 표를 그 아래 숨긴다. 반환: 쓴 양식 칸 주소."""
    form = ST.adapt(X.form_def(code))
    land = code == 'F08B'
    sheet = X.Sheet(wb, TAB[code], lists, landscape=land, ncols=12, colw=11 if land else X.COLW)
    ws = sheet.ws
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
    cur, wide = None, []
    for sec in form['sections']:
        st = stage_of.get(sec['id'])
        if st and st[0] != cur:
            cur = st[0]
            who = st[1].get('who')
            sheet.stage_band(f"{st[0]}단계 · {st[1]['label']}" + (f"   ({who})" if who else ''))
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
            sheet.checklist(sec, col)
        elif t == 'table':
            rows = BF.ROWS.get((code, sec['id'])) or min(int(sec.get('maxRows') or 10), 10)
            if code == 'F08B':
                rows = F8.STOCK_ROWS if sec['id'] == 'sec_stock' else F8.MACH_ROWS
            sheet.band(sec.get('title') or '', need=130)
            if len(sec['columns']) > 12:
                wide.append((sec, rows))
                name = sec['title'][:31]
                sheet.note(f"→ 칸이 많아 옆 탭 '{name}' 에 적습니다. 여기를 누르면 갑니다.")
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
    ws.print_area = f'A1:L{end}'
    lock(ws, end, 12)
    used, _ = write_table(ws, end + 3, '취합_' + code, code, SHORT[code], head, col.rows)
    strip_own(ws)
    ws.freeze_panes = 'A5'
    DRAWN[code] = sheet
    return used


DRAWN = {}


def fill_auto(used):
    """월간보고의 노란 칸(저절로 세는 칸)에 수식을 넣는다. 잠그지 않아 고쳐 적을 수 있다."""
    sheet = DRAWN['F09']
    V = lambda code, fid: DRAWN[code].fields[fid][0]
    f = {k: fn(used.get, V) for k, fn in AUTO.items()}
    f7 = [f"COUNTIFS('{t}'!${F7.DAY_L}${F07_POS['checkedCount']}:${F7.DAY_R}${F07_POS['checkedCount']},\">0\")" for t in ('일일점검(주간)', '일일점검(야간)')]
    f['dailySubmitted'] = '=' + '+'.join(f7)
    n = lambda extra: '+'.join(
        f'COUNTIFS({i},"{kind}",{j},"{v}"{extra(q)})' for i, j, q, kinds in PARTS for kind in sorted(kinds & {'점검', '조치'}) for v in ('주의', '불량'))
    f['actsOpened'] = '=' + n(lambda q: '')
    f['actsClosed'] = '=' + n(lambda q: f',{q},"?*"')
    f['actsOverdue'] = f'={sheet.fields["actsOpened"][0]}-{sheet.fields["actsClosed"][0]}'
    left = []
    for fid, (ref, _, fl) in sheet.fields.items():
        if fl.get('calc') != 'autoMonthly':
            continue
        cell = sheet.ws[ref.split('!')[1].replace('$', '')]
        lab = sheet.ws.cell(cell.row - 1, cell.column)
        lab.value = str(lab.value).replace(' ✎', '')
        hint = fl.get('hint') or ''
        if fid in f:
            cell.value = f[fid].replace(f"'{sheet.ws.title}'!", '')
            hint += '\n저절로 세는 칸입니다. 다르면 고쳐 적습니다.'
        else:
            cell.fill = PatternFill()
            left.append(fid)
        cell.comment = Comment(hint.strip(), 'HDS')
    assert left == ['dailyExpected'], left

# ---------------------------------------------------------------- F07 일일점검(주간·야간·기록)
F07_POS = {}


def f07_tabs(wb, lists, cws, r0):
    form = X.form_def('F07')
    rows, excluded, items = F7.ledger_spec(form)
    mk = F7.Lookup(lists, start=120)
    lk = {'sym': mk.table(F7.SYM_MAP),
          'alias': mk.table([(f"{r['id']}|{a}", o) for r in rows if r.get('type') == 'select' for a, o in r['pairs']]),
          'kind': mk.table([(k, v) for k, v in F7.KINDS if v])}
    day, night = wb.create_sheet('일일점검(주간)'), wb.create_sheet('일일점검(야간)')
    info_d = F7.ledger_sheet(wb, day, '주간', form, rows, lists)
    info_n = F7.ledger_sheet(wb, night, '야간', form, rows, lists, src=info_d['head'])
    fname = f"'{MENU}'!{FILE_CELL}"
    note = ('날마다 그날 칸(세로 한 줄)을 위에서 아래로 채웁니다. 야간조는 근무를 시작한 날 칸.   점검 항목: ○ 양호 · △ 주의 · × 불량 · − 해당없음, '
            "확인 못 한 항목은 빈칸.   △·×가 나오면 '이상·조치 기록' 탭에 한 줄 적습니다.")
    src = dict(site=M['site'], siteName=M['siteName'], month=M['month'], writer=M['writer'], status=STATUS_REF)
    for ws in (day, night):
        ws.sheet_properties.tabColor = TAB_COLOR['F07']
        for key, lab, c1, c2 in F7.HEAD:
            c = ws.cell(F7.R_HVAL, c1)
            c.value = f'={fname}' if key == 'file' else ref_or_blank(src[key])
            c.comment = None
            c.font = font(10.5, True, NAVY)
            for cc in range(c1, c2 + 1):
                ws.cell(F7.R_HVAL, cc).fill = fill(CALC)
                ws.cell(F7.R_HVAL, cc).protection = Protection(locked=True)
            lab_c = ws.cell(F7.R_HLAB, c1)
            lab_c.value = '파일 이름' if key == 'file' else lab.replace(' *', '')
            lab_c.comment = None
        # 머리 칸은 이제 자동 → 거기 걸린 드롭다운·날짜 검증을 뺀다
        ws.data_validations.dataValidation = [
            dv for dv in ws.data_validations.dataValidation
            if not all(rg.min_row == F7.R_HVAL == rg.max_row for rg in dv.sqref.ranges)]
        ws.cell(F7.R_NOTE, 1).value = note
        back_link(ws)
        lock(ws, ws.max_row, F7.C_SUM)
    log = F7.log_sheet(wb, lists, info_d['head'], items, form)
    lws = log[0]
    lws.sheet_properties.tabColor = TAB_COLOR['F07']
    t = lws['A1']
    link(t, MENU)
    t.value = '← 메뉴로      ' + t.value
    lws['A2'].value = f'="사업장 "&{M["site"]}&"  "&{M["siteName"]}'
    lws['A3'].value = ("일일점검에 △·×가 나온 항목마다 한 줄(구분 '점검 이상', 관련 항목 고르기). 사고·아차사고·특이 작업·새로운 위험·고객 요청·인수인계도 한 줄씩. "
                       '판정을 고르면 기한이 자동으로 정해집니다(불량 = 다음 날, 주의 = 7일). 조치가 끝나면 완료일을 적습니다.')
    lock(lws, log[3], len(F7.LOG_COLS))
    col = X.Collector()
    F7.collect_rows(col, [('주간', day, info_d), ('야간', night, info_n)], rows, form, lk, log)
    keep = [r for r in col.rows if r['kind'] != '일별']      # 날짜별 줄은 본사가 싣지 않는다 → 파일을 가볍게
    grid = lambda ws, info: f"'{ws.title}'!${F7.DAY_L}${F7.R_TOP}:${F7.DAY_R}${max(info['pos'].values())}"
    cnt = lambda g: f'COUNTIF({g},"?*")+COUNT({g})'
    lg = f"'{F7.LOG_SHEET}'!$B${log[2]}:$G${log[3]}"
    used = f'{cnt(grid(day, info_d))}+{cnt(grid(night, info_n))}+{cnt(lg)}>0'
    head = dict(src, date=M['month'], period=X.period_formula('daily', M['month']),
                key=f'IF({M["site"]}="","사업장코드",{M["site"]})&"_F07_"&' + X.key_part_formula('daily', M['month']))
    F07_POS.update(info_d['pos'])
    u, last = write_table(cws, r0, '취합_F07', 'F07', SHORT['F07'], head, keep, used=used, hidden=False)
    log_used = f"{cnt(lg)}>0"
    return u, log_used, last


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
    cols_c.append(dict(id='doneDate', label='조치 완료일', type='date', w=12, code='sec_checks.doneDate', hint='수리·교체가 끝난 날. 비어 있으면 미조치로 셉니다.'))

    used = {}
    last = r0
    for code, form, cols, note in (
            ('F08A', fa, cols_a, '보호구·장비를 주거나 돌려받을 때마다 한 줄. 이번 달 것만 적습니다.'),
            ('F08C', fc, cols_c, "이상 발견·수리·교체·폐기 때마다 한 줄. '이상'·'교체 필요'는 본사 조치현황에 올라갑니다. 끝나면 조치 완료일을 적습니다.")):
        ws, top, bot, cmap = F8.ledger_sheet(wb, lists, TAB[code], form['title'], code, cols, H, form['approvals'], TAB_COLOR[code])
        n = len(cols) + 1
        ws['A1'].value = form['title']
        ws['A2'].value = f'={M["site"]}&"  "&{M["siteName"]}&"   ·   "&IF({M["month"]}="","",TEXT({M["month"]},"yyyy-mm"))&"   ·   작성 "&{M["writer"]}'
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
                    status=STATUS_REF, key=f'IF({M["site"]}="","사업장코드",{M["site"]})&"_{code}_"&' + X.key_part_formula('daily', M['month']))
        used[code], last = write_table(cws, last + (3 if last > r0 else 0), '취합_' + code, code, SHORT[code], head, col.rows, hidden=False)
    return used, last


# ---------------------------------------------------------------- 메뉴
def menu_layout():
    """메뉴 줄 번호를 미리 정한다(다른 탭이 상태·파일 이름 칸을 참조하므로)."""
    r = 10
    pos = {}
    for g, _, items in GROUPS:
        r += 1
        for it in items:
            pos[it[0]] = r
            r += 1
    return pos, r + 1        # 양식 줄, '보내기' 띠 줄


POS, SEND = menu_layout()
STATUS_REF = f"'{MENU}'!$A${SEND + 2}"
FILE_CELL = f'$D${SEND + 2}'


def menu(ws, lists, used, log_used):
    n = 12
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = RED
    for c in range(1, n + 1):
        ws.column_dimensions[L(c)].width = 8.6
    big = dict(f=font(13, True), lock=False, al=X.CENTER)
    box(ws, 1, 1, 1, 9, 'HDS 안전장부', f=font(22, True, INK), border=False, al=Alignment(vertical='center'))
    box(ws, 1, 10, 1, n, f'사업장용 · 양식 {X.VERSION}', f=font(9, color=MUTED), border=False, al=Alignment(horizontal='right', vertical='center'))
    box(ws, 2, 1, 2, n, '한 달에 이 파일 하나만 쓰고, 이 파일 하나만 보냅니다. 안 쓴 양식은 비워 두면 됩니다.', f=font(11, color='363A58'), border=False)
    ws.row_dimensions[1].height, ws.row_dimensions[2].height, ws.row_dimensions[3].height = 36, 22, 6

    def band(r, no, text):
        box(ws, r, 1, r, n, f'{no}   {text}', f=font(12, True, 'FFFFFF'), bg=NAVY, border=False, al=Alignment(horizontal='left', vertical='center', indent=1))
        ws.row_dimensions[r].height = 25
    band(4, 1, '먼저 이 네 칸을 적습니다 (여기 한 번만 적으면 모든 양식에 들어갑니다)')
    for c1, c2, t in ((1, 3, '사업장코드 *'), (4, 7, '사업장명 *'), (8, 10, '이번 달 *'), (11, 12, '작성자 *')):
        box(ws, 5, c1, 5, c2, t, f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
        box(ws, 6, c1, 6, c2, None, **big)
    ws['H6'].number_format = 'yyyy"년" m"월"'
    X.date_validation(ws, 'H6')
    ws['A6'].comment = Comment('본사가 정해 준 코드입니다. 예: S001', 'HDS')
    ws['H6'].comment = Comment('2026-11 처럼 적습니다.', 'HDS')
    ws.row_dimensions[5].height, ws.row_dimensions[6].height, ws.row_dimensions[7].height = 17, 32, 8

    band(8, 2, '양식 이름을 누르면 그 탭으로 갑니다')
    for c1, c2, t in ((1, 2, '언제'), (3, 6, '양식'), (7, 10, '이럴 때 씁니다'), (11, 12, '이번 달')):
        box(ws, 9, c1, 9, c2, t, f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
    ws.row_dimensions[9].height = 17
    mon = f'MONTH({M["month"]})'.replace(f"'{MENU}'!", '')
    mcell = M['month'].replace(f"'{MENU}'!", '')
    rule = {'must': ('TRUE', '쓸 차례'), 'season': (f'AND({mon}>=4,{mon}<=9)', '쓸 차례'),
            'q': (f'MOD({mon},3)=0', '아직이면 쓰기'), 'h': (f'MOD({mon},6)=0', '아직이면 쓰기')}
    r = 10
    for g, color, items in GROUPS:
        box(ws, r, 1, r, n, g, f=font(10, True, color), border=False, al=Alignment(vertical='bottom'))
        ws.row_dimensions[r].height = 21
        r += 1
        for code, tab, label, when, desc, rl in items:
            assert POS[code] == r
            box(ws, r, 1, r, 2, when, f=font(9, color='363A58'), al=X.CENTER)
            c = box(ws, r, 3, r, 6, label, f=Font(name=X.FONT, size=10.5, bold=True, color=NAVY, underline='single'))
            link(c, tab)
            box(ws, r, 7, r, 10, desc, f=font(9, color=MUTED))
            u = log_used if code == 'F07L' else used[code]
            if rl:
                cond, word = rule[rl]
                rest = f'IF({mcell}="","",IF({cond},"{word}",""))'
            else:
                rest = '""'
            box(ws, r, 11, r, 12, f'=IF({u},"작성함",{rest})', f=font(9.5, True, MUTED), al=X.CENTER)
            ws.row_dimensions[r].height = X.row_h(X.est_lines(desc, 33, 9), 9, 19)
            r += 1
    rg = f'K11:L{r - 1}'
    for v, bg, fg in (('작성함', 'E3F1E7', '1E6B3A'), ('쓸 차례', 'FDE3E1', 'C8281D'), ('아직이면 쓰기', 'FFF1D6', '8A5A00')):
        ws.conditional_formatting.add(rg, CellIsRule(operator='equal', formula=[f'"{v}"'], fill=fill(bg), font=Font(name=X.FONT, color=fg, bold=True)))
    ws.row_dimensions[r].height = 8
    r += 1
    assert r == SEND, (r, SEND)
    band(r, 3, '다 썼으면 저장해서 보냅니다 (다음 달 5일까지)')
    box(ws, r + 1, 1, r + 1, 3, "상태 ('제출'로 바꾸기)", f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, r + 1, 4, r + 1, n, "이 이름으로 저장 (파일 > 다른 이름으로 저장)", f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, r + 2, 1, r + 2, 3, '작성중', **big)
    st = f'A{r + 2}'
    lists.apply(ws, st, X.STATUS, "본사에 보낼 때 '제출'로 바꿉니다.")
    ws.conditional_formatting.add(st, CellIsRule(operator='equal', formula=['"제출"'], fill=fill('E3F1E7'), font=Font(name=X.FONT, color='1E6B3A', bold=True)))
    box(ws, r + 2, 4, r + 2, n, f'=IF(OR($A$6="",$H$6=""),"위 1번 칸을 먼저 적어 주세요",$A$6&"_"&TEXT($H$6,"yyyy-mm")&".xlsx")',
        f=font(15, True, NAVY), bg=CALC, al=X.CENTER)
    ws.row_dimensions[r + 1].height, ws.row_dimensions[r + 2].height, ws.row_dimensions[r + 3].height = 17, 34, 8
    r += 4
    tips = [
        '흰 칸만 적습니다. 회색 칸은 저절로 채워지고, 나머지는 잠겨 있어 망가질 일이 없습니다.',
        '사고·작업중지는 월말까지 기다리지 말고 그날 바로 저장해 보냅니다. 나중에 같은 이름으로 다시 보내면 본사에서 새 것으로 바뀝니다.',
        "같은 양식을 한 달에 두 번 써야 하면(예: 작업허가 2건) 아래쪽 탭 이름에서 오른쪽 클릭 > 이동/복사 > '복사본 만들기' 체크 > 확인. 빈 탭일 때 복사하면 편합니다.",
        '다음 달은 받은 빈 파일로 새로 시작합니다. 지난달 일이 나중에 끝나면 지난달 파일을 고쳐 같은 이름으로 다시 보냅니다.',
    ]
    for t in tips:
        box(ws, r, 1, r, n, '•  ' + t, f=font(9.5, color='363A58'), border=False, al=Alignment(wrap_text=True, vertical='center'))
        ws.row_dimensions[r].height = X.row_h(X.est_lines(t, 98, 9.5), 9.5, 18)
        r += 1
    ws.print_area = f'A1:L{r - 1}'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.5
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    lock(ws, r - 1, n)
    for a in ('A6', 'D6', 'H6', 'K6', st):            # 셀 안내가 있어도 확실히 풀어 둔다
        assert ws[a].protection.locked is False, a


# ---------------------------------------------------------------- 만들기
CODE = re.compile(r'(?<![A-Za-z0-9-])(F0[1-9][ABC]?|F10B?|N[1-4])(?![A-Za-z0-9-])')
PHRASE = [('F04 재해사고 보고', 'F04'), ('F10 작업중지권 행사 보고', 'F10'), ('N1 안전보건교육', 'N1'), ('재해사고 보고(F04)', 'F04')]


def plain(t):
    """'시트' → '탭', 양식 기호(F04 …) → 탭 이름. 이 파일의 탭에는 기호가 없다."""
    t = t.replace('시트', '탭')
    for a, b in PHRASE:
        t = t.replace(a, b)
    t = CODE.sub(lambda m: SHORT[m.group(1)] + ' 탭', t)
    return re.sub(r'탭(를|가|는|와)', lambda m: '탭' + {'를': '을', '가': '이', '는': '은', '와': '과'}[m.group(1)], t)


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
                    c.value = plain(c.value)
                    if ST.BANNED.search(c.value):
                        bad.append((ws.title, c.coordinate, c.value))
                if c.comment:
                    t = plain(c.comment.text)
                    if t != c.comment.text:
                        c.comment = Comment(t, 'HDS', width=c.comment.width, height=c.comment.height)
                    if ST.BANNED.search(t):
                        bad.append((ws.title, c.coordinate + ' 메모', t))
    assert not bad, '\n'.join(map(str, bad))


def build(out=OUT / FILE_NAME):
    PARTS.clear()
    DRAWN.clear()
    wb = Workbook()
    lists = X.Lists(wb)
    mws = wb.worksheets[0]
    mws.title = MENU
    cws = wb.create_sheet('취합')
    cws['A1'] = '본사 취합용 표입니다(숨김). 다른 탭을 자동으로 따라 읽습니다. 고치지 마세요.'
    used = {}
    # 표지: 파일을 받았다는 표시 한 줄
    head = dict(site=M['site'], siteName=M['siteName'], date=M['month'], period=X.period_formula('daily', M['month']), writer=M['writer'],
                status=STATUS_REF, key=f"'{MENU}'!{FILE_CELL}")
    col = X.Collector()
    col.add('기본', 'writer', '작성자', ref_or_blank(M['writer']))
    _, last = write_table(cws, 3, '취합_표지', '표지', '월 파일', head, col.rows, used='TRUE', hidden=False)
    used['F07'], log_used, last = f07_tabs(wb, lists, cws, last + 3)
    led, last = None, last
    order = [c for _, _, items in GROUPS for c, *_ in items]
    for code in order:
        if code in ('F07', 'F07L'):
            continue
        if code in ('F08A', 'F08C'):
            if led is None:
                led, last = f08_ledgers(wb, lists, cws, last + 3)
                used.update(led)
            continue
        used[code] = draw_form(wb, lists, code)
    fill_auto(used)
    X.photo_sheet(wb, boxes=12)
    p = wb['사진']
    link(p['A1'], MENU)
    p['A1'].value = '← 메뉴로      사진 붙이는 곳'
    p['A2'].value = '사진을 복사해 아래 칸 위에 붙여 넣고 크기를 줄입니다. 칸 위에 어느 양식의 무슨 사진인지 적습니다(예: 재해사고 – 현장).'
    menu(mws, lists, used, log_used)

    # 탭 순서: 메뉴 → 메뉴에 나온 순서(일일점검은 주간·야간·기록) → 사진 → 숨김
    want = [MENU]
    for code in order:
        want.append(TAB[code])
        if code == 'F07':
            want.append('일일점검(야간)')
        if code == 'F01':
            want.append('위험요인 평가')
    want += ['사진', '취합', '목록']
    assert sorted(want) == sorted(wb.sheetnames), set(want) ^ set(wb.sheetnames)
    wb._sheets = [wb[t] for t in want]
    cws.sheet_state = 'hidden'
    cws.protection.sheet = True
    tidy_words(wb)
    wb.active = 0
    for w in wb.worksheets:
        w.sheet_view.tabSelected = w is mws
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out, wb


if __name__ == '__main__':
    p, wb = build()
    tabs = [w.title for w in wb.worksheets if w.sheet_state == 'visible']
    n = sum(int(t.ref.split(':R')[1]) - int(t.ref.split(':')[0][1:]) for w in wb.worksheets for t in w.tables.values())
    print(f'{p}  {p.stat().st_size // 1024}KB  탭 {len(tabs)}개  취합 표 {sum(len(w.tables) for w in wb.worksheets)}개 {n}줄')
    print(' · '.join(tabs))
