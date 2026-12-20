"""
양식 정의(FormsData)로 사업장용 엑셀 양식 한 벌을 만든다.

  python3 excel/build_form.py F06            → excel/out/06_폭염대응점검.xlsx
  python3 excel/build_form.py all            → 일반 양식 전부

F07(월간 일일점검 대장), F08(보호구 관리대장), 본사 취합관리 파일은 따로 빌더가 있다.
"""
import sys
from pathlib import Path

from openpyxl import Workbook

import hdsxl as X

OUT = Path(__file__).resolve().parent / 'out'

# 파일 번호·이름 (의뢰인 원본 번호를 따른다)
FILES = {
    'F01': ('01-1', '위험성평가서'),
    'F01B': ('01-2', '위험성평가 근로자 참여 회의록'),
    'F02': ('02', '열린안전소통센터 보고서'),
    'F03': ('03', '위험성평가 요청서'),
    'F04': ('04', '재해사고 보고서'),
    'F05': ('05', '안전수칙 위반 보고서'),
    'F06': ('06', '하절기 폭염 대응 점검'),
    'F09': ('09', '월간 안전보건현황 보고'),
    'F10': ('10-1', '작업중지권 행사 보고서'),
    'F10B': ('10-2', '작업중지권 반기 이행점검표'),
    'N1': ('N1', '안전보건교육 계획·실시 기록'),
    'N2': ('N2', '비상대응훈련 계획·결과 보고서'),
    'N3': ('N3', '사전작업 허가서'),
    'N4': ('N4', '분기 사업장 점검표(HEC 대비)'),
}

# 표 줄 수(기본은 min(maxRows, 10))
ROWS = {
    ('F01', 'sec_hazards'): 30, ('F01', 'sec_tasks'): 12, ('F01B', 'sec_opinions'): 10,
    ('F02', 'sec_measures'): 5,
    ('F04', 'sec_victims'): 5, ('F04', 'sec_witness'): 5, ('F04', 'sec_measures'): 6,
    ('F04', 'sec_timeline'): 8, ('F04', 'sec_return'): 5,
    ('F05', 'sec_corrective'): 5, ('F10', 'sec_measures'): 5,
    ('N1', 'sec_makeup'): 8, ('N2', 'sec_issues'): 8, ('N2', 'sec_relay'): 10,
    ('N3', 'sec_shortfall'): 5, ('N3', 'sec_checks'): 8,
    ('N4', 'sec_d1'): 20, ('N4', 'sec_prev'): 15,
}
# 기간은 반기지만 한 반기에 여러 건을 보낼 수 있는 양식: 파일 이름·문서키는 날짜로(덮어쓰기 방지)
KEY_BY_DATE = {'N1', 'N2'}
WIDE_COLS = 8      # 이보다 칸이 많으면 가로 시트로


def is_wide(sec):
    cols = sec['columns']
    return len(cols) > WIDE_COLS or sum(int(c.get('width') or 1) for c in cols) > 14


def all_fields(form):
    yield from form.get('header') or []
    for sec in form['sections']:
        yield from sec.get('fields') or []


def build(code, out_dir=OUT, extra=None):
    form = X.form_def(code)
    wb = Workbook()
    lists = X.Lists(wb)
    sheet = X.Sheet(wb, form.get('short') or form['title'], lists)
    head = sheet.header(form, key_date=code in KEY_BY_DATE)
    col = X.Collector()
    computed = []
    if form.get('header'):
        sheet.band('기본 정보')
        computed += sheet.fields_block(form['header'], col)
    stage_of = {}
    for i, st in enumerate(form.get('stages') or [], 1):
        for sid in st.get('sections') or []:
            stage_of[sid] = (i, st)
    cur_stage = None
    wide = []
    for sec in form['sections']:
        st = stage_of.get(sec['id'])
        if st and st[0] != cur_stage:
            cur_stage = st[0]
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
            rows = ROWS.get((code, sec['id'])) or min(int(sec.get('maxRows') or 10), 10)
            if is_wide(sec):
                wide.append((sec, rows))
                sheet.band(sec.get('title') or '')
                sheet.note(f"→ 칸이 많아 '{(sec.get('title') or sec['id'])[:31]}' 시트(가로)에 따로 적습니다." + (f"  {sec['hint']}" if sec.get('hint') else ''))
            else:
                sheet.band(sec.get('title') or '', need=130)
                if sec.get('hint'):
                    sheet.note(sec['hint'])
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
        sheet.ranges.update(sh.ranges)
    if pending:
        pending = X.fill_computed(sheet, [c for c in computed if c[0]['id'] in pending])
    if extra:
        extra(wb, lists, sheet, head, col, form)
    X.photo_sheet(wb)
    X.write_collect_sheet(wb, '취합_' + code, code, form['title'], head, col, '취합')
    guide = list(X.COMMON_GUIDE)
    if any(f.get('calc') == 'autoMonthly' for f in all_fields(form)):
        guide += ['# 노란 칸(✎)', '• 이름 끝에 ✎ 가 붙은 노란 칸은 앱에서는 자동으로 세어 주는 숫자입니다. 엑셀 양식에서는 한 달 기록을 보고 직접 세어 적습니다. 해당이 없으면 0 을 적습니다.']
    X.guide_sheet(wb, form, guide)
    num, name = FILES.get(code, (code, form['title']))
    path = X.finish(wb, Path(out_dir) / f'{num}_{name}.xlsx')
    return path, len(col.rows), pending


if __name__ == '__main__':
    codes = sys.argv[1:] or ['F06']
    if codes == ['all']:
        codes = list(FILES)
    for c in codes:
        p, n, pend = build(c)
        print(f'{c}: {p.name}  취합 {n}행' + (f'  계산 못 함: {pend}' if pend else ''))
