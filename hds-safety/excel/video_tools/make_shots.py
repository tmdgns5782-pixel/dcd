"""영상 장면에 쓸 엑셀 화면을 뽑는다 → shots.json (그림 경로 + 표시 상자)."""
import datetime as dt
import json
import random
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, '/tmp/claude-0/s/903079325239/scratchpad/video')
sys.path.insert(0, '/home/user/dcd/hds-safety/excel')
import vkit  # noqa: E402

OUT = Path('/home/user/dcd/hds-safety/excel/out')
E2E = Path('/tmp/claude-0/s/903079325239/scratchpad/e2e')
shots = {}


def keep(tag, pages, boxes):
    shots[tag] = {'pages': pages, 'boxes': boxes}
    print(tag, len(pages), boxes)


# ---------------------------------------------------------------- F06 (사업장 양식)
F06 = OUT / '06_하절기 폭염 대응 점검.xlsx'


def f06_fill(status='작성중', full=True):
    def edit(wb):
        ws = wb['폭염점검']
        ws['A6'] = 'S001'
        ws['C6'] = '강남 오피스타워'
        ws['G6'] = dt.date(2026, 7, 15)
        ws['J6'] = '김현장'
        ws['A8'] = status
        if not full:
            return
        ws['A13'] = '월 정기 점검(5~9월)'
        ws['G13'] = '폭염주의보'
        ws['J13'] = '맑음'
        ws['A15'] = 33.5
        ws['D15'] = 34.2
        ws['G15'] = dt.time(14, 20)
        ws['A23'] = 12
        ws['D23'] = 6
        ws['G23'] = 3
        ws['J23'] = 2
        for r in range(30, 76):
            code = ws.cell(r, 1).value
            if isinstance(code, str) and len(code) == 3 and code.startswith('H'):
                ws.cell(r, 7).value = '양호'
        ws['G35'] = '주의'
        ws['H35'] = '정수기 1대 고장, 생수로 대체 중'
        ws['J35'] = '고객사에 수리 요청'
        ws['G37'] = '불량'
        ws['H37'] = '1번 초소 에어컨 작동 안 함'
        ws['J37'] = '이동식 냉풍기 설치, 고객사 수리 요청'
        ws['L37'] = dt.date(2026, 7, 16)
    return edit


pages, boxes = vkit.render(F06, '폭염점검', 'f06_blank', marks={'hdr': 'A6:L6'})
keep('f06_blank', pages, boxes)
pages, boxes = vkit.render(F06, '폭염점검', 'f06_head', marks={'hdr': 'A6:L6', 'fname': 'D8:L8', 'status': 'A8:C8'}, edit=f06_fill(full=False))
keep('f06_head', pages, boxes)
pages, boxes = vkit.render(F06, '폭염점검', 'f06_fill', marks={'basic': 'A12:L15', 'count': 'A22:L23'}, edit=f06_fill())
keep('f06_fill', pages, boxes)
pages, boxes = vkit.render(F06, '폭염점검', 'f06_check', marks={'judge': 'G30:G30', 'warn': 'G35:L35', 'bad': 'G37:L37'}, edit=f06_fill())
keep('f06_check', pages, boxes)
pages, boxes = vkit.render(F06, '폭염점검', 'f06_submit', marks={'status': 'A8:C8', 'fname': 'D8:L8'}, edit=f06_fill('제출'))
keep('f06_submit', pages, boxes)
pages, boxes = vkit.render(F06, '작성 안내', 'f06_guide')
keep('f06_guide', pages, boxes)

# ---------------------------------------------------------------- F07 (월간 대장)
import build_f07 as B  # noqa: E402

F07 = OUT / '07_일일 안전보건 점검(월간).xlsx'


def f07_fill(wb):
    random.seed(7)
    rows, _, _ = B.ledger_spec(B.X.form_def('F07'))
    ws = wb['주간']
    ws['A6'] if False else None
    # 머리: 주간 시트 6행(사업장코드 등) 위치를 이름표로 찾는다
    for r in range(1, 12):
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if v == '사업장코드 *':
                ws.cell(r + 1, c).value = 'S001'
            elif v == '사업장명 *':
                ws.cell(r + 1, c).value = '강남 오피스타워'
            elif isinstance(v, str) and v.startswith('점검 월'):
                ws.cell(r + 1, c).value = dt.date(2026, 11, 1)
            elif v == '작성자':
                ws.cell(r + 1, c).value = '김현장'
    by_label = {r['label']: r for r in rows}
    pos = {}
    for r in range(B.R_TOP, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if isinstance(a, str) and len(a) == 3 and a.startswith('D'):
            pos[a] = ('chk', r)
    days = list(range(2, 13))
    for code, (kind, r) in pos.items():
        if kind != 'chk':
            continue
        for d in days:
            ws.cell(r, B.C_D1 + d - 1).value = '○'
    # 이상 몇 개
    some = [k for k, v in pos.items() if v[0] == 'chk']
    ws.cell(pos[some[3]][1], B.C_D1 + 5 - 1).value = '△'
    ws.cell(pos[some[8]][1], B.C_D1 + 9 - 1).value = '×'
    ws.cell(pos[some[15]][1], B.C_D1 + 11 - 1).value = '−'
    g = wb['이상·조치 기록']
    # 첫 입력 줄 찾기: '일자' 머리 아래
    hr = None
    for r in range(1, 30):
        for c in range(1, 6):
            if isinstance(g.cell(r, c).value, str) and g.cell(r, c).value.startswith('일자'):
                hr, dc = r, c
                break
        if hr:
            break
    r = hr + 1
    vals = [dt.date(2026, 11, 5), '주간', '점검 이상', None, '주의', '비상구 앞 적재물', '즉시 치움, 고객사에 알림', '김현장', None, dt.date(2026, 11, 5)]
    for i, v in enumerate(vals):
        if v is not None:
            g.cell(r, dc + i).value = v
    vals2 = [dt.date(2026, 11, 9), '주간', '점검 이상', None, '불량', '소화기 압력 미달 1대', '교체 요청', '김현장']
    for i, v in enumerate(vals2):
        if v is not None:
            g.cell(r + 1, dc + i).value = v
    shots['_f07'] = {'log_row': r, 'log_col': dc, 'pos': {k: v[1] for k, v in pos.items()}}


wb = openpyxl.load_workbook(F07)
f07_fill(wb)
info = shots.pop('_f07')
some = sorted([k for k in info['pos'] if k.startswith('D')], key=lambda k: info['pos'][k])
top = min(info['pos'][k] for k in some)
bot = max(info['pos'][k] for k in some)
from openpyxl.utils import get_column_letter as L  # noqa: E402
day_col = L(B.C_D1 + 5 - 1)
pages, boxes = vkit.render(F07, '주간', 'f07_grid', edit=f07_fill,
                           marks={'day': f'{day_col}{top}:{day_col}{bot}', 'warn': f'{day_col}{info["pos"][some[3]]}', 'bad': f'{L(B.C_D1 + 8)}{info["pos"][some[8]]}'})
keep('f07_grid', pages, boxes)
lr, lc = info['log_row'], info['log_col']
pages, boxes = vkit.render(F07, '이상·조치 기록', 'f07_log', edit=f07_fill,
                           marks={'rows': f'{L(lc)}{lr}:{L(lc + 11)}{lr + 1}'})
keep('f07_log', pages, boxes)

# ---------------------------------------------------------------- 본사
HQ = E2E / 'hq_calc' / '본사_취합관리.xlsx'
pages, boxes = vkit.render(HQ, '설정', 'hq_set', marks={'folder': 'C5:E5', 'month': 'C6:E6'})
keep('hq_set', pages, boxes)
pages, boxes = vkit.render(HQ, '사업장', 'hq_site', marks={'rows': 'A5:F7', 'req': 'G4:O7'})
keep('hq_site', pages, boxes)
pages, boxes = vkit.render(HQ, '사용법', 'hq_usage', marks={'first': 'B6:B15', 'every': 'B16:B22'})
keep('hq_usage', pages, boxes)
pages, boxes = vkit.render(HQ, '제출현황', 'hq_status', marks={'miss': 'E8:E8', 'days': 'F7:F8', 'check': 'I1:Q2', 'rate': 'P7:Q9'})
keep('hq_status', pages, boxes)


def acts_fill(wb):
    ws = wb['조치현황']
    rows = [
        ('S002', '여의도 금융센터', 'F07', dt.date(2026, 11, 9), 'D09', '소화기 위치·압력·연한', '불량', '높음', dt.date(2026, 11, 10), '[주간] 소화기 압력 미달 1대', '교체 요청 (담당 이보건)', '', '기한경과', 41, 'S002_F07_2026-11.xlsx'),
        ('S001', '강남 오피스타워', 'F06', dt.date(2026, 7, 15), 'H05', '초소 냉방·통풍장치', '불량', '높음', dt.date(2026, 7, 16), '1번 초소 에어컨 작동 안 함', '이동식 냉풍기 설치', '', '기한경과', 158, 'S001_F06_2026-07.xlsx'),
        ('S001', '강남 오피스타워', 'N4', dt.date(2026, 12, 10), 'B1-7', '비상구·피난통로 확보', '주의', '보통', dt.date(2026, 12, 17), '지하 2층 비상구 앞 적재', '고객사 협의 중', '', '진행중', 11, 'S001_N4_2026-Q4.xlsx'),
        ('S001', '강남 오피스타워', 'F07', dt.date(2026, 11, 5), 'D07', '비상구 앞 적재물', '주의', '보통', dt.date(2026, 11, 12), '[주간] 비상구 앞 적재물', '즉시 치움 (담당 김현장)', '2026-11-05', '완료', 0, 'S001_F07_2026-11.xlsx'),
        ('S002', '여의도 금융센터', 'F08C', dt.date(2026, 10, 2), 'sec_checks.result', '무전기', '불량', '높음', dt.date(2026, 10, 3), '배터리 불량', '예비 무전기로 교체', '2026-10-03', '완료', 1, 'S002_F08_2026.xlsx'),
    ]
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            c = ws.cell(6 + i, 1 + j)
            c.value = v
            if isinstance(v, dt.date):
                c.number_format = 'yyyy-mm-dd'


pages, boxes = vkit.render(HQ, '조치현황', 'hq_acts', edit=acts_fill, marks={'counts': 'A2:L3', 'overdue': 'A6:O7'})
keep('hq_acts', pages, boxes)
pages, boxes = vkit.render(HQ, '요약', 'hq_sum', marks={'month': 'L5:L16'})
keep('hq_sum', pages, boxes)

Path('/tmp/claude-0/s/903079325239/scratchpad/video/shots.json').write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding='utf-8')
print('done')
