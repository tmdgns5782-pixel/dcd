"""영상 장면에 쓸 엑셀 화면을 사업장용 두 파일에서 뽑는다 → shots.json (그림 경로 + 표시 상자).

marks 의 view 는 화면에 보여 줄 범위의 두 모서리 칸이다(빨간 테두리를 그리지 않는다).
"""
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path('/tmp/claude-0/s/903079325239/scratchpad/video2')
sys.path[:0] = [str(HERE), '/home/user/dcd/hds-safety/excel']
import build_daily as D  # noqa: E402
import build_f07 as F7  # noqa: E402
import build_site as B  # noqa: E402
import vkit  # noqa: E402

SITE, DAY = B.OUT / B.FILE_NAME, B.OUT / D.FILE_NAME
B.build(HERE / 'tmp_site.xlsx')          # 칸 위치(DRAWN·CELL)를 얻으려고 한 번 그린다
D.build(HERE / 'tmp_day.xlsx')
P = B.POS
GRID, col = F7.MONTH['주간'], lambda d: F7.L(F7.D1 + d - 1)


def head(wb):
    m = wb[B.MENU]
    m['A6'], m['F6'], m['J6'] = '강남 오피스타워', dt.date(2026, 11, 1), '김안전'


def days(n, bad=True, ok_last=True):
    def fn(wb):
        head(wb)
        ws = wb[GRID]
        for d in range(1, n + 1):
            put = lambda r, v: ws.cell(r, F7.D1 + d - 1, v)
            put(F7.R_ATT, 12)
            put(F7.R_TBM, 12)
            put(F7.R_WHO, '김안전')
            if bad and d in (5, 9):
                put(F7.R_ITEM + (10 if d == 5 else 9), '△' if d == 5 else '×')
            elif d < n or ok_last:
                put(F7.R_ALL, '○')
    return fn


def logs(wb, n=2):
    ws = wb[F7.LOG_SHEET]
    rows = [dict(date=dt.date(2026, 11, 5), shift='주간', kind='점검 이상', item='11. 비상구·피난통로', judge='주의', text='비상구 앞에 박스가 쌓여 있음', action='바로 치움', owner='김안전', done=dt.date(2026, 11, 5)),
            dict(date=dt.date(2026, 11, 9), shift='주간', kind='점검 이상', item='10. 소화기', judge='불량', text='소화기 1대 압력 부족', action='새 소화기로 교체', owner='김안전', done=dt.date(2026, 11, 10))]
    for i, row in enumerate(rows[:n]):
        for k, v in row.items():
            ws.cell(F7.LOG_TOP + i, F7.log_col(k)).value = v


def full(wb):
    days(30)(wb)
    logs(wb)
    put = lambda code, fid, v: wb[B.TAB[code]].__getitem__(B.DRAWN[code].fields[fid][0].split('!')[1].replace('$', '')).__setattr__('value', v)
    for k, v in dict(headcount=12, workHours=2112, newcomers=1, newcomersTrained=1, dailyExpected=30).items():
        put('F09', k, v)
    put('N1', 'eduDate', dt.date(2026, 11, 12))
    put('N1', 'attendees', '김가, 이나, 박다, 최라')


def month_only(wb):
    days(30)(wb)
    logs(wb)


def daily(date=5, **kw):
    def fn(wb):
        ws = wb[D.TAB]
        for k, v in dict(site='강남 오피스타워', date=dt.date(2026, 11, date), shift='낮', writer='김안전').items():
            ws[D.CELL[k]] = v
        if kw.get('nums'):
            for k, v in dict(attend=12, healthChecked=12, healthIssue=0, nightSolo=1, tbmTime=dt.time(8, 50), tbmAttend=12, weather='맑음', feelsLikeFcst=9).items():
                ws[D.CELL[k]] = v
        if kw.get('all'):
            ws[D.CELL['all']] = '○'
        if kw.get('bad'):
            ws[D.CELL[10]] = '×'
            r = ws[D.CELL[10]].row
            ws.cell(r, D.T_NOTE, '소화기 1대 압력 부족, 새것 요청')
            if kw.get('done'):
                ws.cell(r, D.T_DONE, dt.date(2026, 11, 6))
    return fn


def cell_of(code, fid):
    return B.DRAWN[code].fields[fid][0].split('!')[1].replace('$', '')


a = cell_of('F09', 'incidents')
r = int(a[1:])
L1 = F7.LOG_TOP
GV = f'A1,A{F7.R_WHO + 1}:{col(9)}{F7.R_WHO + 1}'          # 일일점검 왼쪽 절반
GT = f'A1,A{F7.R_ITEM + 6}:{col(9)}{F7.R_ITEM + 6}'         # 윗부분만
GB = f'A{F7.R_ITEM + 7},A{F7.R_WHO + 1}:{col(9)}{F7.R_WHO + 1}'
MV = f'A1,A{P["F04"]}:L{P["F04"]}'
ML = f'A8,A{P["F10"]}:L{P["F10"]}'
r10 = int(''.join(c for c in D.CELL[10] if c.isdigit()))
DV, DB = 'A2,A14:X14', f'A{r10 - 4},A{r10 + 4}:X{r10 + 4}'
JOBS = {
    'menu_blank': (SITE, B.MENU, dict(head='A6:L6', view=MV), None),
    'menu_head': (SITE, B.MENU, dict(head='A6:L6', view=MV), head),
    'menu_list': (SITE, B.MENU, dict(f07=f'C{P["F07"]}:F{P["F07"]}', view=ML), head),
    'grid1': (SITE, GRID, dict(day=f'{col(1)}{F7.R_ATT}:{col(1)}{F7.R_TBM}', view=GT), days(1, ok_last=False)),
    'grid2': (SITE, GRID, dict(ok=f'{col(1)}{F7.R_ALL}', view=GT), days(1)),
    'grid3': (SITE, GRID, dict(bad=f'{col(5)}{F7.R_ITEM + 10}', view=GB), days(5)),
    'grid4': (SITE, GRID, dict(miss=f'{col(5)}{F7.R_MISS}', view=GB), days(5)),
    'grid5': (SITE, GRID, dict(go='C2:I2', view=GT), days(5)),
    'gridp': (SITE, GRID, dict(view=f'A1,A{F7.R_WHO + 1}:{F7.SUM}{F7.R_WHO + 1}'), head),
    'log': (SITE, F7.LOG_SHEET, dict(rows=f'A{L1}:L{L1}', view=f'A1,A{L1 + 5}:L{L1 + 5}'), lambda wb: (head(wb), logs(wb, 1))),
    'log_back': (SITE, F7.LOG_SHEET, dict(back='E2', view=f'A1,A{L1 + 5}:L{L1 + 5}'), lambda wb: (head(wb), logs(wb, 1))),
    'menu_event': (SITE, B.MENU, dict(ev=f'A{P["F04"]}:L{P["F04"] + 7}', view=f'A{P["F04"] + 9}:L{P["F04"] + 9},A{P["F09"]}'), days(9)),
    'month': (SITE, B.TAB['F09'], dict(auto=f'A{r}:L{r + 2}', view=f'A{r - 4},A{r + 9}:L{r + 9}'), full),
    'menu_mark': (SITE, B.MENU, dict(mark=f'K{P["F07"]}:L{P["F09"]}', view=ML), month_only),
    'day_head': (DAY, D.TAB, dict(head='A6:X6', view=DV), daily()),
    'day_nums': (DAY, D.TAB, dict(nums='A9:X9', view=DV), daily(nums=1)),
    'day_ok': (DAY, D.TAB, dict(ok=D.CELL['all'], view=DV), daily(nums=1, all=1)),
    'day_bad': (DAY, D.TAB, dict(bad=f'{D.CELL[10]}:U{r10}', view=DB), daily(nums=1, bad=1)),
    'day_done': (DAY, D.TAB, dict(done=f'V{r10}:X{r10}', view=DB), daily(nums=1, bad=1, done=1)),
    'day_next': (DAY, D.TAB, dict(date='K6:R6', view=DV), daily(6)),
    'day_page': (DAY, D.TAB, dict(view='A2,A35:X35'), daily()),
}


def one(job):
    tag, (src, sheet, marks, edit) = job
    pages, boxes = vkit.render(src, sheet, tag, marks=marks, edit=edit)
    return tag, dict(pages=pages, boxes=boxes)


if __name__ == '__main__':
    only = sys.argv[1:]
    old = json.loads((HERE / 'shots.json').read_text()) if (HERE / 'shots.json').exists() else {}
    import multiprocessing as mp
    globals()['_jobs'] = [(k, v) for k, v in JOBS.items() if not only or k in only]

    ctx = mp.get_context('fork')
    q, procs = ctx.Queue(), []
    chunks = [range(i, len(_jobs), 4) for i in range(4)]
    for ch in chunks:
        p = ctx.Process(target=lambda ch=ch: [q.put(one(_jobs[i])) for i in ch])
        p.start()
        procs.append(p)
    for _ in _jobs:
        tag, d = q.get(timeout=300)
        old[tag] = d
        print(tag, len(d['pages']), d['boxes'])
    for p in procs:
        p.join()
    (HERE / 'shots.json').write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding='utf-8')
