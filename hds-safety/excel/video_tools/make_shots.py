"""영상 장면에 쓸 엑셀 화면을 사업장용 파일에서 뽑는다 → shots.json (그림 경로 + 표시 상자).

marks 의 view 는 화면에 보여 줄 범위의 두 모서리 칸이다(빨간 테두리를 그리지 않는다).
"""
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path('/tmp/claude-0/s/903079325239/scratchpad/video2')
sys.path[:0] = [str(HERE), '/home/user/dcd/hds-safety/excel']
import build_f07 as F7  # noqa: E402
import build_site as B  # noqa: E402
import vkit  # noqa: E402

SITE = B.OUT / B.FILE_NAME
B.build(HERE / 'tmp_site.xlsx')          # 칸 위치(DRAWN)를 얻으려고 한 번 그린다
P = B.POS
GRID, col = F7.MONTH['주간'], lambda d: F7.L(F7.D1 + d - 1)


def head(wb, site=True):
    m = wb[B.MENU]
    if site:
        m['A6'], m['F6'], m['J6'] = '강남 오피스타워', dt.date(2026, 11, 1), '김안전'


def days(n, bad=True, only=None):
    """n 일까지 적은 점검표. 그 뒤 날짜는 아직 오지 않은 것으로 한다."""
    def fn(wb):
        head(wb)
        ws = wb[GRID]
        for d in range(n + 1, 32):
            ws.cell(4, F7.D1 + d - 1).value = None
        for d in range(1, n + 1):
            put = lambda r, v: ws.cell(r, F7.D1 + d - 1, v)
            if d == n and only == 0:
                continue
            put(F7.R_ATT, 12)
            put(F7.R_TBM, 12)
            if bad and d in (5, 9):
                put(F7.R_ITEM + (10 if d == 5 else 9), '△' if d == 5 else '×')
            else:
                put(F7.R_ALL, '○')
    return fn


def logs(wb, n=2):
    ws = wb[F7.LOG_SHEET]
    rows = [dict(date=dt.date(2026, 11, 5), text='비상구 앞 박스 적치', action='적치물 즉시 이동', done=dt.date(2026, 11, 5)),
            dict(date=dt.date(2026, 11, 9), text='소화기 1대 압력 부족', action='새 소화기로 교체', done=dt.date(2026, 11, 10))]
    for i, row in enumerate(rows[:n]):
        for k, v in row.items():
            ws.cell(F7.LOG_TOP + i, F7.log_col(k)).value = v


def fields(wb, code, **kw):
    for k, v in kw.items():
        wb[B.TAB[code]][cell_of(code, k)].value = v


def full(wb):
    days(30)(wb)
    logs(wb)
    fields(wb, 'F09', headcount=12)


def accident(wb):
    head(wb)
    fields(wb, 'F04', kind='재해', occurredAt=dt.datetime(2026, 11, 20, 7, 40), place='지하 1층 주차장', injured='부상 있음')


def cell_of(code, fid):
    return B.DRAWN[code].fields[fid][0].split('!')[1].replace('$', '')


r = int(''.join(c for c in cell_of('F09', 'incidents') if c.isdigit()))
k = int(''.join(c for c in cell_of('F04', 'accType') if c.isdigit()))
L1 = F7.LOG_TOP
GT = f'A1,A{F7.R_ITEM + 6}:{col(9)}{F7.R_ITEM + 6}'         # 윗부분만
GB = f'A{F7.R_ITEM + 7},A{F7.R_WHO + 1}:{col(9)}{F7.R_WHO + 1}'
MV = f'A1,A{P["F04"]}:L{P["F04"]}'
ML = f'A8,A{P["F10"]}:L{P["F10"]}'
JOBS = {
    'menu_blank': (SITE, B.MENU, dict(head='A6:L6', view=MV), None),
    'menu_head': (SITE, B.MENU, dict(head='A6:L6', view=MV), head),
    'menu_list': (SITE, B.MENU, dict(f07=f'A{P["F07"]}:F{P["F07"]}', view=ML), head),
    'grid0': (SITE, GRID, dict(day=f'{col(1)}{F7.R_ATT}:{col(1)}{F7.R_ALL}', view=GT), days(1, only=0)),
    'grid2': (SITE, GRID, dict(ok=f'{col(1)}{F7.R_ATT}:{col(1)}{F7.R_ALL}', view=GT), days(1)),
    'grid3': (SITE, GRID, dict(bad=f'{col(5)}{F7.R_ITEM + 10}', view=GB), days(5)),
    'grid5': (SITE, GRID, dict(go='C2:O2', view=GT), days(5)),
    'log': (SITE, F7.LOG_SHEET, dict(rows=f'B{L1}:C{L1}', view=f'A1,A{L1 + 5}:L{L1 + 5}'), lambda wb: (days(5)(wb), logs(wb, 1), [setattr(wb[F7.LOG_SHEET].cell(L1, F7.log_col(c)), 'value', None) for c in ('action', 'done')])),
    'log_done': (SITE, F7.LOG_SHEET, dict(rows=f'D{L1}:E{L1}', view=f'A1,A{L1 + 5}:L{L1 + 5}'), lambda wb: (days(5)(wb), logs(wb, 1))),
    'menu_event': (SITE, B.MENU, dict(ev=f'A{P["F04"]}:F{P["PHOTO"]}', view=f'A{P["F07"] - 1},A{P["PHOTO"]}:L{P["PHOTO"]}'), days(9)),
    'form': (SITE, B.TAB['F04'], dict(msg='C4:L4', view=f'A1,A{k + 1}:L{k + 1}'), accident),
    'month': (SITE, B.TAB['F09'], dict(auto=f'A{r}:L{r}', view=f'A{r - 9},A{r + 4}:L{r + 4}'), full),
    'menu_mark': (SITE, B.MENU, dict(mark=f'K{P["F07"]}:L{P["F09"]}', view=ML), lambda wb: (days(30)(wb), logs(wb))),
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
