"""
사업장용_일일점검_매일한장.xlsx — 일일점검을 날마다 한 장씩 보내는 방식(가).

  python3 excel/build_daily.py

A4 세로 한 장. 화면에서 적어 그대로 보내거나, 뽑아서 볼펜으로 적는다(칸 배치가 같다).
다음 날은 같은 파일에서 날짜만 바꿔 다시 쓰면 된다. 받는 쪽은 파일 이름이 아니라 안에 적힌 사업장명·날짜·근무로 구분한다.
한 달 한 장 방식(나)은 안전장부(build_site.py) 안에 있다. 둘 가운데 하나만 쓴다.
"""
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment

import build_f07 as F7
import build_site as B
import hdsxl as X
from hdsxl import CALC, INK, MUTED, NAVY, TINT, box, fill, font

FILE_NAME = '사업장용_일일점검_매일한장.xlsx'
TAB = '일일점검'
N = 24
# 칸 주소(시험·영상이 쓴다). item(번호) 는 판정 칸, +3열은 내용, +2열은 고친 날
CELL = {}
T_RES, T_NOTE, T_DONE = 14, 16, 22          # 판정 / 문제와 한 조치 / 고친 날 첫 열


OUT = B.OUT.parent / '보관_안주는파일'      # 의뢰인이 매일 보내는 방식을 원할 때만 꺼내 쓴다


def build(out=OUT / FILE_NAME):
    CELL.clear()
    wb = Workbook()
    lists = X.Lists(wb)
    ws = wb.worksheets[0]
    ws.title = TAB
    F7.page_setup(ws, landscape=False, margins=(0.4, 0.4, 0.35))
    ws.page_setup.fitToHeight = 1
    ws.oddFooter.center.text = ws.oddFooter.right.text = None
    for c in range(1, N + 1):
        ws.column_dimensions[X.L(c)].width = 4.4
    small = lambda **k: dict(dict(f=font(8.5, True, MUTED), bg=TINT, al=X.CENTER), **k)
    inp = lambda **k: dict(dict(f=font(11, True), lock=False, al=X.CENTER), **k)

    def put(key, r, c1, c2, **k):
        box(ws, r, c1, r, c2, None, **inp(**k))
        CELL[key] = ws.cell(r, c1).coordinate

    form = X.form_def('F07')
    items = F7.items_of(form)
    lk = F7.Lookup(lists, start=120)
    judge = lk.table([(m, '양호') for m in F7.GOOD] + [(m, '주의') for m in F7.BAD[:2]] + [(m, '불량') for m in F7.BAD[2:]] + [(m, '해당없음') for m in ('−', '-', '–')])

    box(ws, 1, 1, 1, N, '흰 칸만 적고 저장해서 본사로 보냅니다. 내일은 이 파일에서 날짜와 내용만 바꿔 다시 보내면 됩니다. 파일 이름은 자유입니다.',
        f=font(9.5, color='363A58'), bg='FFF8E1', border=False, al=Alignment(wrap_text=True, vertical='center', indent=1))
    ws.row_dimensions[1].height = 22
    box(ws, 2, 1, 3, 13, '일일 안전점검표', f=font(20, True, INK), border=False, al=Alignment(vertical='center'))
    for c1, c2, t, key in ((14, 18, '점검한 사람', 'writer'), (19, 24, '현장책임자 확인', 'boss')):
        box(ws, 2, c1, 2, c2, t, **small())
        put(key, 3, c1, c2)
    ws.row_dimensions[2].height, ws.row_dimensions[3].height, ws.row_dimensions[4].height = 15, 28, 5
    for c1, c2, t in ((1, 10, '사업장명'), (11, 18, '날짜'), (19, 24, '근무')):
        box(ws, 5, c1, 5, c2, t, **small())
    put('site', 6, 1, 10, f=font(13, True))
    put('date', 6, 11, 18, f=font(13, True), fmt='yyyy"년" m"월" d"일"')
    dc = '$K$6'
    ws['K5'] = f'="날짜"&IF(ISNUMBER({dc}),"  ("&CHOOSE(WEEKDAY({dc}),"일","월","화","수","목","금","토")&"요일)","")'
    put('shift', 6, 19, 24, f=font(13, True))
    ws[CELL['date']].comment = Comment('11/5 처럼 적으면 됩니다.', 'HDS')
    ws.row_dimensions[5].height, ws.row_dimensions[6].height, ws.row_dimensions[7].height = 15, 28, 5
    X.date_validation(ws, CELL['date'])
    F7.marks_dv(lists, ws, CELL['shift'], ['낮', '밤'], '낮 근무인지 밤 근무인지 고릅니다. 비워 두면 낮으로 봅니다.')
    nums = [('attend', '출근 (명)'), ('healthChecked', '건강 확인 (명)'), ('healthIssue', '아픈 사람 (명)'), ('nightSolo', '혼자 근무 (명)'),
            ('tbmTime', 'TBM 시각'), ('tbmAttend', 'TBM 참석 (명)'), ('weather', '날씨'), ('feelsLikeFcst', '체감온도 (℃)')]
    for i, (key, t) in enumerate(nums):
        c1 = 1 + i * 3
        box(ws, 8, c1, 8, c1 + 2, t, **small(f=font(8, True, MUTED)))
        put(key, 9, c1, c1 + 2, fmt='hh:mm' if key == 'tbmTime' else None)
        if key not in ('tbmTime', 'weather'):
            X.number_validation(ws, CELL[key], -50, 9999)
    lists.apply(ws, CELL['weather'], ['맑음', '구름', '흐림', '비', '눈', '안개·황사']).showErrorMessage = False
    ws.row_dimensions[8].height, ws.row_dimensions[9].height, ws.row_dimensions[10].height = 14, 24, 5
    # 전부 양호
    box(ws, 11, 1, 11, T_RES - 1, '다 돌아봤고 문제가 하나도 없으면 오른쪽 칸에 ○ 하나만 적습니다', f=font(10.5, True, '1E6B3A'), bg='E3F1E7', al=Alignment(vertical='center', indent=1))
    put('all', 11, T_RES, T_RES + 1, f=font(13, True))
    box(ws, 11, T_NOTE, 11, N, '→ 그러면 아래 표는 비워도 됩니다', f=font(9.5, color='1E6B3A'), bg='E3F1E7', al=Alignment(vertical='center', indent=1))
    ws.row_dimensions[11].height = 26
    for c1, c2, t in ((1, T_RES - 1, '문제가 있으면 그 항목에 △ 나 × 를 적습니다'), (T_RES, T_RES + 1, '○ △ × −'), (T_NOTE, T_DONE - 1, '무슨 문제인지, 어떻게 했는지'), (T_DONE, N, '고친 날')):
        box(ws, 12, c1, 12, c2, t, f=font(9, True, 'FFFFFF'), bg=NAVY, al=X.CENTER)
    ws.row_dimensions[12].height = 20
    r = first = 13
    for no, code, _, text, _ in items:
        box(ws, r, 1, r, 1, no, f=font(9, color=MUTED), al=X.CENTER)
        box(ws, r, 2, r, T_RES - 1, text, f=font(9), al=Alignment(vertical='center', wrap_text=True))
        put(no, r, T_RES, T_RES + 1, f=font(12, True))
        box(ws, r, T_NOTE, r, T_DONE - 1, None, f=font(9), lock=False, al=Alignment(vertical='center', wrap_text=True))
        box(ws, r, T_DONE, r, N, None, f=font(9.5), lock=False, al=X.CENTER, fmt='m/d')
        ws.row_dimensions[r].height = 24.5
        r += 1
    last = r - 1
    res = f'$N${first}:$N${last}'
    F7.marks_dv(lists, ws, CELL['all'], ['○'], '문제가 하나도 없을 때만 ○')
    F7.marks_dv(lists, ws, f'N{first}:N{last}', F7.MARKS, '○ 양호 · △ 주의 · × 불량 · − 우리 사업장엔 없음')
    X.date_validation(ws, f'{X.L(T_DONE)}{first}:{X.L(T_DONE)}{last}')
    F7.mark_colors(ws, f'N{first}:O{last}', f'$N{first}')
    # △·× 를 적었는데 내용이 비면 노랗게
    ws.conditional_formatting.add(f'P{first}:U{last}', X.FormulaRule(formula=[f'AND(OR($N{first}="△",$N{first}="×",$N{first}="x"),$P{first}="")'], fill=fill('FFE7A8')))
    ws.row_dimensions[r].height = 5
    r += 1
    for key, t, h in (('weatherNote', '덥거나 춥거나 비·눈·강풍인 날 — 한 일 (물, 휴식, 핫팩, 제설, 출입 통제 등)', 24), ('memo', '그 밖에 남길 일 — 공사·위험 작업, 고객사 요청, 다음 근무자에게 넘길 일', 46)):
        box(ws, r, 1, r, N, t, **small(al=Alignment(vertical='center', indent=1)))
        ws.row_dimensions[r].height = 15
        put(key, r + 1, 1, N, f=font(10), al=Alignment(vertical='center', wrap_text=True, indent=1))
        ws.row_dimensions[r + 1].height = h
        r += 2
    box(ws, r, 1, r, N, '사고나 급한 위험은 이 종이를 기다리지 말고 바로 전화합니다. 아픈 사람은 인원만 적고 이름·병명은 적지 않습니다.', f=font(8.5, color=MUTED), border=False,
        al=Alignment(vertical='center'))
    ws.row_dimensions[r].height = 15
    end = r
    ws.print_area = f'A2:X{end}'

    # 취합 표
    cws = wb.create_sheet('취합')
    ref = lambda key: f"'{TAB}'!$" + re.sub(r'(\d+)', r'$\1', CELL[key])
    d, sh = ref('date'), f'IF({ref("shift")}="밤","야간","주간")'
    marks = f"'{TAB}'!{res}"
    bad = F7.count_of(marks, F7.BAD)
    used = f'OR({ref("all")}<>"",{ref("attend")}<>"",COUNTA({marks})>0)'
    head = dict(site=ref('site'), siteName=ref('site'), writer=ref('writer'), date=d, period=X.period_formula('daily', d),
                key=f'IF({ref("site")}="","이름없음",SUBSTITUTE(TRIM({ref("site")})," ",""))&"_F07매일_"&IF({d}="","날짜",TEXT({d},"yyyy-mm-dd"))&"_"&{sh}')
    col = X.Collector()
    on = lambda f: f'=IF({used},{f},"")'
    col.add('요약', 'checkedCount', '점검한 날 수', on('1'), note='=' + sh)
    col.add('요약', 'badCount', '주의·불량 개수', on(bad), note='=' + sh)
    for key, t in nums:
        col.add('기본', key, t, X.ref_value(ref(key), 'time' if key == 'tbmTime' else 'text'), note='=' + sh)
    for key, t in (('weatherNote', '날씨 대책'), ('memo', '남길 일'), ('boss', '현장책임자 확인')):
        col.add('기본', key, t, X.ref_value(ref(key)), note='=' + sh)
    col.add('일별', f'=IF({d}="","","d"&TEXT(DAY({d}),"00"))', '점검한 날', on(f'IF({bad}>0,100,1)'), note='=' + sh)
    for no, code, _, _, short in items:
        rr = first + no - 1
        c = f"'{TAB}'!$N${rr}"
        col.add('점검', code, f'{no}. {short}', judge=f'=IF({c}="","",IFERROR(VLOOKUP({c},{judge},2,FALSE),{c}))',
                note=X.ref_value(f"'{TAB}'!$P${rr}"), done=X.ref_value(f"'{TAB}'!$V${rr}", 'date'), seq=no)
    B.write_table(cws, 1, '취합_F07', 'F07', '일일점검', head, col.rows, used=used, hidden=False, menu_date=False)
    cws.sheet_state = 'hidden'
    cws.protection.sheet = True
    p = ws.protection
    p.sheet, p.objects, p.scenarios, p.formatCells, p.formatRows, p.formatColumns = True, False, False, False, False, False
    wb._sheets = [ws, cws, wb['목록']]
    wb.active = 0
    ws.sheet_view.showRowColHeaders = False
    wb.views[0].showSheetTabs = False
    out = Path(out)
    wb.save(out)
    return out, wb


if __name__ == '__main__':
    p, _ = build()
    print(p, f'{p.stat().st_size // 1024}KB')
