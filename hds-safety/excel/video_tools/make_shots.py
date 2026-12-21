"""영상 장면에 쓸 엑셀 화면을 새 두 파일에서 뽑는다 → shots.json (그림 경로 + 표시 상자).

marks 의 view 는 화면에 보여 줄 범위의 두 모서리 칸이다(빨간 테두리를 그리지 않는다).
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

HERE = Path('/tmp/claude-0/s/903079325239/scratchpad/video2')
sys.path[:0] = [str(HERE), '/home/user/dcd/hds-safety/excel']
os.environ['HQ_E2E_DIR'] = '/tmp/claude-0/s/903079325239/scratchpad/site/e2e'
import build_f07 as F7  # noqa: E402
import build_hq as H  # noqa: E402
import build_site as B  # noqa: E402
import test_e2e as T  # noqa: E402
import vkit  # noqa: E402

SITE = B.OUT / B.FILE_NAME
B.build(HERE / 'tmp_site.xlsx')          # 칸 위치(DRAWN·F07_POS)를 얻으려고 한 번 그린다
P, SEND = B.POS, B.SEND
BAD = {'D04': (5, '△'), 'D09': (9, '×')}


def head(wb):
    m = wb[B.MENU]
    m['A6'], m['D6'], m['H6'], m['K6'] = 'S001', '강남 오피스타워', dt.date(2026, 11, 1), '김현장'


def days(wb, n=12):
    ws = wb['일일점검(주간)']
    for key, r in B.F07_POS.items():
        for d in range(1, n + 1):
            c = ws.cell(r, F7.C_D1 + d - 1)
            if key.startswith('D') and key[1:].isdigit():
                c.value = '○'
            elif key == 'attend':
                c.value = 12
    for code, (d, v) in BAD.items():
        ws.cell(B.F07_POS[code], F7.C_D1 + d - 1).value = v


def logs(wb):
    ws = wb[F7.LOG_SHEET]
    rows = [dict(date=dt.date(2026, 11, 5), shift='주간', kind='점검 이상', judge='주의', text='비상구 앞에 박스가 쌓여 있음', action='바로 치우고 고객사에 알림', owner='김현장', done=dt.date(2026, 11, 5)),
            dict(date=dt.date(2026, 11, 9), shift='주간', kind='점검 이상', judge='불량', text='소화기 1대 압력 부족', action='새 소화기로 교체', owner='김현장', done=dt.date(2026, 11, 10))]
    for i, row in enumerate(rows):
        for k, v in row.items():
            ws.cell(F7.LOG_TOP + i, F7.log_col(k)).value = v


def full(wb):
    head(wb)
    days(wb, 30)
    logs(wb)
    put = lambda code, fid, v: wb[B.TAB[code]].__getitem__(B.DRAWN[code].fields[fid][0].split('!')[1].replace('$', '')).__setattr__('value', v)
    put('F09', 'headcount', 12)
    put('F09', 'workHours', 2112)
    put('F09', 'newcomers', 1)
    put('F09', 'newcomersTrained', 1)
    put('F09', 'dailyExpected', 30)
    put('F02', 'kind', '아차사고')
    put('N3', 'content', '간판 전구 교체')
    put('N1', 'eduDate', dt.date(2026, 11, 12))
    put('N1', 'attendees', '김가, 이나, 박다, 최라')


def submitted(wb):
    full(wb)
    wb[B.MENU][f'A{SEND + 2}'] = '제출'


def cell_of(code, fid):
    return B.DRAWN[code].fields[fid][0].split('!')[1].replace('$', '')


def grid_marks():
    top, bot = B.F07_POS['D01'], B.F07_POS['D10']
    day = F7.L(F7.C_D1 + 4)
    b1, b2 = B.F07_POS['D04'], B.F07_POS['D09']
    return dict(day=f'{day}{top}:{day}{bot}', bad=f'{F7.L(F7.C_D1 + 8)}{b2}', view=f'A{top - 1},A{bot}:{F7.L(F7.C_D1 + 12)}{bot}')


a, z = cell_of('F09', 'incidents'), cell_of('F09', 'nearMiss')
r = int(a[1:])
JOBS = {
    'menu_blank': (SITE, B.MENU, dict(head='A6:L6', view='A1,A15:L15'), None),
    'menu_head': (SITE, B.MENU, dict(head='A6:L6', view='A1,A15:L15'), head),
    'menu_list': (SITE, B.MENU, dict(names=f'C{P["F07"]}:F{P["F06"]}', mark=f'K{P["F07"]}:L{P["F09"]}', view=f'A8,A{P["F05"]}:L{P["F05"]}'), head),
    'grid': (SITE, '일일점검(주간)', grid_marks(), lambda wb: (head(wb), days(wb))),
    'log': (SITE, F7.LOG_SHEET, dict(rows=f'A{F7.LOG_TOP}:L{F7.LOG_TOP + 1}', view=f'A1,A{F7.LOG_TOP + 5}:L{F7.LOG_TOP + 5}'), lambda wb: (head(wb), logs(wb))),
    'month': (SITE, B.TAB['F09'], dict(auto=f'A{r}:L{r + 2}', view=f'A{r - 4},A{r + 9}:L{r + 9}'), full),
    'menu_send': (SITE, B.MENU, dict(status=f'A{SEND + 2}:C{SEND + 2}', name=f'D{SEND + 2}:L{SEND + 2}', view=f'A{SEND - 5},A{SEND + 5}:L{SEND + 5}'), submitted),
    'menu_event': (SITE, B.MENU, dict(ev=f'A{P["F04"]}:L{P["F10"]}', view=f'A{P["F09"]},A{P["F08A"]}:L{P["F08A"]}'), full),
}


def hq_file():
    """시험용 자료에서 일부러 넣은 잘못된 파일을 뺀, 보기 좋은 본사 파일을 만든다."""
    T.B.build()
    T.H.build()
    inbox, calc = T.WORK / 'inbox', T.WORK / 'inbox_calc'
    raw, _ = T.query_raw(inbox, calc)
    raw = [g for g in raw if g[18] in ('S001_2026-11.xlsx', 'S001_2026-12.xlsx', 'S002_2026-11.xlsx', 'S002_2026-07.xlsx')]
    acts = T.query_actions(raw, T.TODAY)
    d, o = HERE / 'hq_in', HERE / 'hq_out'
    d.mkdir(exist_ok=True)
    T.fill_hq(T.OUT / H.FILE_NAME, d / H.FILE_NAME, raw, acts)
    return d / H.FILE_NAME


def one(job):
    tag, (src, sheet, marks, edit) = job
    pages, boxes = vkit.render(src, sheet, tag, marks=marks, edit=edit)
    return tag, dict(pages=pages, boxes=boxes)


if __name__ == '__main__':
    hq = hq_file()
    top = H.BOARD_TOP
    JOBS.update({
        'hq_set': (hq, '설정', dict(month='C6:E6', view='B4,B10:I10'), None),
        'hq_board': (hq, '제출현황', dict(miss=f'E{top + 2}:E{top + 2}', view=f'A1,A{top + 4}:K{top + 4}'), None),
        'hq_acts': (hq, '조치현황', dict(over='A6:O9', view='A1,A14:O14'), None),
        'hq_sum': (hq, '요약', dict(nov='L5:L16', view='A1,A16:N16'), None),
        'hq_guide': (hq, '사용법', dict(steps='B12:B21', view='A11,B22'), None),
    })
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
