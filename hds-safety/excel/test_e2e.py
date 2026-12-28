"""
두 파일 끝까지 시험 — 사업장용 파일을 채우고 → 모아서(파워 쿼리 흉내) → 본사용 파일 숫자를 확인한다.

  HQ_E2E_DIR=<작업 폴더> python3 excel/test_e2e.py [--no-pdf]

1. 사업장용_안전장부.xlsx 사본에 견본 값을 채워 <작업 폴더>/inbox 에 저장한다(같은 양식을 두 번 쓴 파일, 같은 달을 다시 보낸 파일,
   이름이 목록에 없는 파일, 달을 안 적은 파일, 깨진 파일, 임시 파일 포함).
2. LibreOffice(전용 프로필, 늘 재계산)로 계산 → 이름이 '취합'으로 시작하는 표를 hq_query.m 규칙 그대로 합친다.
3. 본사용_취합관리.xlsx 사본의 원본·조치현황에 써 넣고 계산 → 제출현황·조치현황·요약 값을 단언.
"""
import json
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_daily as D  # noqa: E402
import build_f07 as F7  # noqa: E402
import build_hq as H  # noqa: E402
import build_site as B  # noqa: E402
import build_viewer as V  # noqa: E402
import hdsxl as X  # noqa: E402

OUT = HERE / '배포'
WORK = Path(os.environ.get('HQ_E2E_DIR', '/tmp/hds_hq_e2e')).resolve()
TODAY = date(2026, 12, 20)          # 설정!오늘(=TODAY()) 을 이 날짜로 덮어 시간과 무관하게
REF_MONTH = date(2026, 11, 1)
COLS = X.COLLECT_COLS
BROKEN = '깨진 파일.xlsx'
FAILS = []


def check(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


# ---------------------------------------------------------------- LibreOffice
def lo_profile(prof):
    """전용 프로필: 동시 실행 충돌을 피하고, xlsx 를 불러올 때 늘 다시 계산하게."""
    xcu = prof / 'user' / 'registrymodifications.xcu'
    if not xcu.exists():
        xcu.parent.mkdir(parents=True, exist_ok=True)
        item = ''.join(f'<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="{n}" oor:op="fuse"><value>0</value></prop></item>'
                       for n in ('OOXMLRecalcMode', 'ODFRecalcMode'))
        xcu.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
                       'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                       f'{item}</oor:items>\n', encoding='utf-8')


def soffice(fmt, outdir, files, jobs=min(6, os.cpu_count() or 2)):
    """파일을 나눠 LibreOffice 여러 개로 동시에 변환한다(프로필은 저마다 따로)."""
    outdir.mkdir(parents=True, exist_ok=True)
    groups = [g for g in ([str(f) for f in files[i::jobs]] for i in range(jobs)) if g]
    procs = []
    for g in groups:
        prof = Path(tempfile.mkdtemp(prefix='lo_', dir=WORK))
        lo_profile(prof)
        cmd = ['soffice', f'-env:UserInstallation={prof.as_uri()}', '--headless', '--convert-to', fmt, '--outdir', str(outdir)] + g
        procs.append((subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), prof))
    for p, prof in procs:
        p.wait(timeout=600)
        shutil.rmtree(prof, ignore_errors=True)


# ---------------------------------------------------------------- 사업장 파일 채우기
GN, YD, PG = '강남 오피스타워', '여의도 금융센터', '판교 R&D센터'
KEY = lambda name: name.replace(' ', '')


class Site:
    """사업장용 파일 사본. 칸 위치는 build_site 가 방금 그린 정보를 쓴다. 잠긴 칸에 쓰면 실패로 본다."""

    def __init__(self, name, month, writer):
        self.wb = openpyxl.load_workbook(OUT / B.FILE_NAME)
        m = self.wb[B.MENU]
        self.put(m['A6'], name)
        self.put(m['F6'], month)
        self.put(m['J6'], writer)

    @staticmethod
    def put(cell, v):
        if cell.protection.locked is not False:
            raise PermissionError(f'{cell.parent.title}!{cell.coordinate} 이 잠겨 있음')
        cell.value = v

    def cell(self, ref, tab=None):
        t, a = ref.split('!')
        return self.wb[tab or t.strip("'")][a.replace('$', '')]

    def field(self, code, fid, v, tab=None):
        self.put(self.cell(B.DRAWN[code].fields[fid][0], tab), v)

    def date(self, code, v):
        self.put(self.wb[B.TAB[code]]['G6'], v)

    def judge(self, code, item, verdict, memo=None, action=None, done=None):
        ws = self.wb[B.TAB[code]]
        r = next(c.row for c in ws['A'] if c.value == item)
        self.put(ws.cell(r, 7), verdict)
        for col, v in ((8, memo), (10, action), (12, done)):
            if v:
                self.put(ws.cell(r, col), v)

    def table(self, code, sec, row, tab=None, **vals):
        top, _, cols = B.DRAWN[code].ranges[sec]
        ws = self.wb[tab or B.TAB[code]]
        for k, v in vals.items():
            self.put(ws.cell(top + row - 1, cols[k]), v)

    def day(self, d, shift='주간', **vals):
        ws = self.wb[F7.MONTH[shift]]
        for k, v in vals.items():                       # k = attend·tbm·all·who 또는 i번호
            self.put(ws.cell(F7.ROW_OF.get(k) or F7.R_ITEM + int(k[1:]) - 1, F7.D1 + d - 1), v)

    def log(self, row, **vals):
        ws = self.wb[F7.LOG_SHEET]
        for k, v in vals.items():
            self.put(ws.cell(F7.LOG_TOP + row - 1, F7.log_col(k)), v)

    def ledger(self, code, row, **vals):
        ws = self.wb[B.TAB[code]]
        heads = {str(c.value).replace(' *', ''): c.column for c in ws[4] if c.value}
        for k, v in vals.items():
            self.put(ws.cell(4 + row, heads[k]), v)

    def save(self, p):
        self.wb.save(p)


_BOOKS = {}


def calc_book(p):
    if p not in _BOOKS:
        _BOOKS[p] = openpyxl.load_workbook(p, data_only=True)
    return _BOOKS[p]


def make_inbox(inbox):
    if inbox.exists():
        shutil.rmtree(inbox)
    inbox.mkdir(parents=True)
    made, procs = [], []

    def job(*names):
        # 파일마다 따로 돌려 시간을 줄인다(잠긴 칸에 쓰는 등 문제가 나면 그 프로세스가 실패로 끝난다)
        def deco(fn):
            p = multiprocessing.get_context('fork').Process(target=fn)
            p.start()
            procs.append((p, names))
            made.extend(names)
        return deco

    def save(f, *names):
        for name in names:
            f.save(inbox / name)

    # 강남 11월 — 거의 모든 종류를 쓴 달. 파일 이름은 아무렇게나.
    @job('강남 11월.xlsx')
    def s1():
        f = Site(GN, datetime(2026, 11, 1), '김안전')
        f.day(1, attend=12, tbm=12, all='○', who='김안전')
        f.day(2, attend=12, tbm=11, i1='△')
        f.day(3, attend=12)
        f.day(3, '야간', attend=3, i10='x', i12='×')
        f.day(4, '야간', all='○')
        f.log(1, date=datetime(2026, 11, 2), shift='주간', kind='점검 이상', item='1. 초소·출입문·차단기', judge='주의', text='출입문 경첩 헐거움', action='경첩 조임', done=datetime(2026, 11, 5))
        f.judge('F09', 'CK06', '주의', '소화기 압력 낮음')
        f.judge('F09', 'CK19', '불량', '난간 흔들림', '교체', datetime(2026, 11, 20))
        f.field('F09', 'dailyExpected', 10)
        f.field('F04', 'kind', '재해')
        f.field('F04', 'occurredAt', datetime(2026, 11, 3, 14, 20))
        f.field('F02', 'kind', '아차사고')                                      # 날짜를 빠뜨림 → 메뉴의 달로
        f.field('N3', 'planStart', datetime(2026, 11, 7, 9, 0))
        f.field('N3', 'content', '간판 전구 교체')
        f.field('N1', 'eduDate', datetime(2026, 11, 5))
        f.field('N1', 'attendees', '김가, 이나, 박다')
        f.ledger('F08A', 1, **{'지급·반납일': datetime(2026, 11, 6), '구분': '지급', '품목': '안전모'})
        f.ledger('F08C', 1, **{'점검일': datetime(2026, 11, 25), '품목·장비': '경광봉', '판정': '교체 필요', '이상 내용': '배터리 불량'})
        save(f, '강남 11월.xlsx')

    # 같은 달 작업허가를 한 번 더 — 빈 파일을 하나 더 열어 그 양식만. 사업장명 띄어쓰기가 다르다. 하나는 같은 날 다른 시각.
    @job('작업허가 두번째.xlsx', '작업허가 세번째.xlsx')
    def s1b():
        for nm, when, what in (('작업허가 두번째.xlsx', datetime(2026, 11, 19, 9, 0), '옥상 배수구 청소'), ('작업허가 세번째.xlsx', datetime(2026, 11, 19, 14, 0), '유리창 교체')):
            f = Site('강남오피스타워 ', datetime(2026, 11, 1), '김안전')
            f.field('N3', 'planStart', when)
            f.field('N3', 'content', what)
            save(f, nm)

    # 강남 12월 — 분기 양식(날짜는 실사일만 적고 분기점검은 빠뜨림), 위험성평가(위험요인 표만)
    @job('강남 12월.xlsx')
    def s2():
        f = Site(GN, datetime(2026, 12, 1), '김안전')
        f.date('F08B', datetime(2026, 12, 10))
        f.table('F08B', 'sec_stock', 1, name='안전모', qty=12)
        f.judge('N4', 'A1-1', '불량', '게시 안 됨', '게시', datetime(2026, 12, 12))
        f.judge('N4', 'A1-2', '주의', '설명 부족')
        f.field('F01', 'evalDate', datetime(2026, 12, 8))
        f.table('F01', 'sec_hazards', 1, tab='위험요인 평가', hazard='사다리에서 떨어짐')
        save(f, '강남 12월.xlsx')

    # 여의도 11월 — 사고 난 날 먼저 보낸 것(인원 25, 속보만) → 월말에 다시 보낸 것(인원 27 + 사고 마무리)
    @job('여의도.xlsx', '여의도 (1).xlsx')
    def s3():
        f = Site(YD, datetime(2026, 11, 1), '이보건')
        f.field('F09', 'headcount', 25)
        f.field('F05', 'occurredAt', datetime(2026, 11, 12, 10, 0))
        save(f, '여의도.xlsx')
        f.field('F09', 'headcount', 27)
        for d in range(1, 31):
            f.day(d, all='○')
        save(f, '여의도 (1).xlsx')

    # 여의도 7월 — 폭염점검 주의 1
    @job('0715.xlsx')
    def s4():
        f = Site(YD, datetime(2026, 7, 1), '이보건')
        f.date('F06', datetime(2026, 7, 15))
        f.judge('F06', 'H01', '주의', '그늘막 부족')
        save(f, '0715.xlsx')

    # 목록에 없는 이름
    @job('새 사업장.xlsx')
    def s5():
        f = Site('목록에 없는 사업장', datetime(2026, 11, 1), '작성자')
        f.field('F04', 'kind', '재해')
        f.field('F04', 'occurredAt', datetime(2026, 11, 10, 8, 0))
        save(f, '새 사업장.xlsx')

    # 판교 — 일일점검을 매일 한 장씩(나머지 양식은 안 보냄). 3일 것은 고친 뒤 다시 보냄. 파일 이름은 받을 때 저절로 붙은 번호.
    @job('일일점검.xlsx', '일일점검 (1).xlsx', '일일점검 (2).xlsx')
    def s6():
        for nm, d, extra in (('일일점검.xlsx', 2, {'all': '○'}), ('일일점검 (1).xlsx', 3, {10: '△', 11: '×'}), ('일일점검 (2).xlsx', 3, {10: '△', 11: '×', 'fix': 1})):
            wb = openpyxl.load_workbook(D.OUT / D.FILE_NAME)
            ws = wb[D.TAB]
            fix = extra.pop('fix', None)
            for k, v in dict(site=PG, date=datetime(2026, 11, d), writer='박현장', attend=9, **{str(a): b for a, b in extra.items()}).items():
                Site.put(ws[D.CELL[int(k) if k.isdigit() else k]], v)
            if d == 3:
                r10, r11 = (ws[D.CELL[n]].row for n in (10, 11))
                Site.put(ws.cell(r10, D.T_NOTE), '소화기 압력 낮음')
                Site.put(ws.cell(r11, D.T_NOTE), '비상구 앞 박스')
                Site.put(ws.cell(r11, D.T_DONE), datetime(2026, 11, 3))
                if fix:
                    Site.put(ws.cell(r10, D.T_DONE), datetime(2026, 11, 6))
            wb.save(inbox / nm)

    # 이름·달을 안 적고 보낸 파일(빈 파일)
    shutil.copy(OUT / B.FILE_NAME, inbox / B.FILE_NAME)
    made.append(B.FILE_NAME)
    # 잡음
    (inbox / '~$강남 11월.xlsx').write_bytes(b'\x00lock')
    (inbox / BROKEN).write_bytes(b'PK\x03\x04 broken file')
    shutil.copy(H.OUT / H.FILE_NAME, inbox / H.FILE_NAME)
    (inbox / '메모.txt').write_text('x', encoding='utf-8')
    for p, names in procs:
        p.join()
        check(p.exitcode == 0, f'{names[0]} 채우기(흰 칸에만 적음)')
    t0 = datetime(2026, 12, 1).timestamp()          # 나중에 저장한 파일 = '여의도 (1)'
    for i, n in enumerate(['여의도 (1).xlsx', '여의도.xlsx', '일일점검 (2).xlsx', '일일점검 (1).xlsx']):
        os.utime(inbox / n, (t0 - i * 86400,) * 2)
    return made


# ---------------------------------------------------------------- 파워 쿼리 흉내
def blank(v):
    return v is None or (isinstance(v, str) and v.strip() == '')


def err_row(reason):
    return [('오류' if h == '구분' else reason if h == '항목명' else None) for h in COLS]


def query_raw(inbox, calc_dir):
    """hq_query.m '원본' 과 같은 규칙. 반환: (원본 줄, 거른 줄 수 사전)."""
    kept, seen = [], dict(tables=0, read=0, kept=0)
    paths = [p for p in inbox.rglob('*') if p.is_file()]
    for no, p in enumerate(sorted(paths, key=lambda p: (p.stat().st_mtime, p.name)), 1):
        if p.suffix.lower() not in ('.xlsx', '.xlsm') or p.name.startswith('~$') or '취합관리' in p.name:
            continue
        mtime = datetime.fromtimestamp(p.stat().st_mtime).replace(microsecond=0)
        got = []
        try:
            wb = openpyxl.load_workbook(calc_dir / p.name, data_only=True)
            for ws in wb.worksheets:
                for tn, ref in ws.tables.items():
                    if not tn.startswith('취합'):
                        continue
                    seen['tables'] += 1
                    a, b = ref.split(':')
                    r1, r2 = int(re.sub(r'\D', '', a)), int(re.sub(r'\D', '', b))
                    hdr = [ws.cell(r1, c).value for c in range(1, ws.max_column + 1)]
                    for r in range(r1 + 1, r2 + 1):
                        got.append([ws.cell(r, hdr.index(h) + 1).value if h in hdr else None for h in COLS])
            if not got:
                got = [err_row('취합 표가 없는 파일')]
        except Exception:
            got = [err_row('열 수 없는 파일(암호·손상·열려 있음)')]
        seen['read'] += len(got)
        for g in got:
            rec = dict(zip(COLS, g))
            k = rec['구분']
            if blank(k) or k == '일별':
                continue
            if k in ('META', '오류') or not (blank(rec['값']) and blank(rec['판정'])):
                key = f'파일 {no}' if blank(rec['사업장코드']) or blank(rec['문서키']) else str(rec['문서키'])
                kept.append((key, no, g + [p.name, mtime]))
    last = {}
    for key, no, _ in kept:
        last[key] = max(no, last.get(key, 0))
    rows = [g for key, no, g in kept if last[key] == no]
    seen['kept'], seen['dropped'] = len(rows), len(kept) - len(rows)
    return rows, seen


def to_date(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):
        return (datetime(1899, 12, 30) + timedelta(days=int(v))).date()
    t = str(v).strip()
    if len(t) < 10:
        return None
    try:
        return date(int(t[:4]), int(t[5:7]), int(t[8:10]))
    except ValueError:
        return None


def query_actions(raw, today):
    """hq_query.m '조치' 와 같은 규칙."""
    out = []
    for g in raw:
        r = dict(zip(H.RAW_COLS, g))
        if r['구분'] not in ('점검', '조치') or r['판정'] not in ('주의', '불량'):
            continue
        occ = to_date(r['값']) if r['구분'] == '조치' and to_date(r['값']) else to_date(r['기준일'])
        due = occ + timedelta(days=1 if r['판정'] == '불량' else 7) if occ else None
        state = '완료' if not blank(r['조치완료일']) else ('기한 지남' if due and today > due else '진행중')
        out.append({'사업장명': r['사업장명'], '어느 양식': r['양식명'], '발생일': occ, '항목': r['항목명'], '판정': r['판정'], '문제 내용': r['비고'],
                    '조치 내용': r['조치내용'], '기한': due, '완료일': r['조치완료일'], '상태': state,
                    '기한 지난 날수': (today - due).days if state == '기한 지남' else None, '파일명': r['파일명']})
    order = {'기한 지남': 1, '진행중': 2, '완료': 3}
    out.sort(key=lambda a: (order[a['상태']], a['기한'] or date.max, a['사업장명'] or ''))
    return out


# ---------------------------------------------------------------- M 코드 정적 점검
def lint_m():
    """돌려 볼 수 없는 M 코드의 문법 짝·단계 연결을 기계적으로 확인한다."""
    print('M 코드 점검')
    q = H.read_queries()
    check(list(q)[:2] == ['원본', '조치'], f'hq_query.m 쿼리: {list(q)}')
    for nm, lines in q.items():
        src = '\n'.join(lines)
        code = re.sub(r'//[^\n]*', '', src)
        bare = re.sub(r'"(?:[^"]|"")*"', '""', code)          # 문자열 안을 비움
        bare = re.sub(r'#""', 'ID', bare)                      # #"…" 이름
        for a, b in ('()', '[]', '{}'):
            depth, ok = 0, True
            for ch in bare:
                depth += (ch == a) - (ch == b)
                ok &= depth >= 0
            check(ok and depth == 0, f'{nm}: {a}{b} 짝 맞음')
        parts = re.split(r'\nin\n', bare)
        check(len(parts) == 2, f'{nm}: 바깥 let … in 하나')
        steps = re.findall(r'^    (\w+) =', parts[0], re.M)
        check(parts[1].strip() == steps[-1], f'{nm}: in 다음이 마지막 단계 {steps[-1]}')
        body = parts[0].split('\n')
        for i, s in enumerate(steps):
            start = next(k for k, ln in enumerate(body) if ln.startswith(f'    {s} ='))
            nxt = next((k for k, ln in enumerate(body) if k > start and re.match(r'^    \w+ =', ln)), len(body))
            chunk = '\n'.join(body[start:nxt]).rstrip()
            last = s == steps[-1]
            check(chunk.endswith(',') != last, f'{nm}: 단계 {s} 끝 쉼표' + (' 없음(마지막)' if last else ''))
            if not last:
                used = re.search(rf'(?<![\w"]){s}(?![\w"])', '\n'.join(body[nxt:]) + parts[1])
                check(used is not None, f'{nm}: 단계 {s} 를 뒤에서 씀')
        names = set(H.RAW_COLS) | {'발생일', '기한', '진행', '정렬', '순서', '묶음', '끝'}
        for col in sorted(set(re.findall(r'\[#"([^"]+)"\]', src))):
            check(col in names, f'{nm}: 열 [#"{col}"] 이 있는 열')
        check(all(not ln.startswith('=') for ln in lines), f'{nm}: "=" 로 시작하는 줄 없음(엑셀 칸에서 수식이 안 됨)')
    act = '\n'.join(q['조치'])
    cols = [c.strip().strip('"') for c in re.search(r'Picked = Table\.SelectColumns\(Sorted, \{([^}]*)\}', act).group(1).split(',')]
    ren = dict(re.findall(r'\{"([^"]+)", "([^"]+)"\}', act[act.index('Result ='):]))
    check([ren.get(c, c) for c in cols] == H.ACT_COLS, '조치 결과 열 = 조치현황 머리')
    for nm in q:
        cols = re.search(r'Cols = \{([^}]*)\}', '\n'.join(q[nm]))
        if cols:
            check([c.strip().strip('"') for c in cols.group(1).split(',')] == COLS, f'{nm}: Cols = README 18열')
    check('not IsBlank([#"구분"])' in '\n'.join(q['원본']), '원본: 안 쓴 양식(구분 빈칸) 제외')


# ---------------------------------------------------------------- 본사 파일
def fill_hq(src, dst, raw, acts, ref_month=REF_MONTH):
    wb = openpyxl.load_workbook(src)
    s = wb['설정']
    s['C7'] = TODAY
    m = wb['제출현황'][H.MONTH_CELL]
    check(m.protection.locked is False, '볼 달 칸은 고칠 수 있음')
    m.value = ref_month
    sites = wb['사업장']
    r3 = H.SITE_TOP + 2
    check(sites[f'B{r3}'].value == PG, '사업장 예시 3번째 줄이 판교')
    sites[f'{H.REQ_COL["F01"]}{r3}'] = '아니오'
    ws = wb['원본']
    check([c.value for c in ws[1]][:len(H.RAW_COLS)] == H.RAW_COLS, '원본 1행 = README 18열 + 파일명·수정일시')
    for i, g in enumerate(raw, 2):
        for c, v in enumerate(g, 1):
            ws.cell(i, c, v)
    wa = wb['조치현황']
    check([wa.cell(H.ACT_HDR, c).value for c in range(1, len(H.ACT_COLS) + 1)] == H.ACT_COLS, '조치현황 머리 = 조치 쿼리 열')
    for i, a in enumerate(acts, H.ACT_HDR + 1):
        for c, h in enumerate(H.ACT_COLS, 1):
            cell = wa.cell(i, c, a[h])
            if isinstance(a[h], date):
                cell.number_format = 'yyyy-mm-dd'
    wb.save(dst)


ERR = re.compile(r'^(#REF!|#NAME\?|#VALUE!|#DIV/0!|#N/A|#NUM!|#NULL!|Err:\d+)')


def stamp(p, saved, got=None):
    """엑셀이 파일 안에 적어 두는 저장 시각(saved)과, 내려받으면 바뀌는 파일 시각(got)을 정한다."""
    t = datetime.fromtimestamp(saved, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    with zipfile.ZipFile(p) as z:
        parts = [(i, z.read(i)) for i in z.infolist()]
    with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
        for i, b in parts:
            z.writestr(i.filename, re.sub(rb'(<dcterms:modified[^>]*>)[^<]*', rb'\g<1>' + t.encode(), b) if i.filename == 'docProps/core.xml' else b)
    os.utime(p, (got or saved,) * 2)


def easy_file():
    """처음 쓰는 사람처럼 노란 칸만 적은 파일. 나머지는 저절로 채워져야 한다."""
    f = Site('잠실 물류센터', datetime(2026, 11, 1), '최점검')
    f.day(3, attend=9, tbm=9, i10='×')
    f.day(4, attend=9, tbm=9, all='○')
    f.day(5, attend=9, i2='△', i11='x')
    f.day(6, '야간', attend=2, i12='△')
    f.log(1, date=datetime(2026, 11, 3), text='소화기 압력 부족')
    f.log(2, date=datetime(2026, 11, 5), text='계단 물기', item='2. 통로·계단 미끄럼·장애물', action='닦음', done=datetime(2026, 11, 5))
    f.log(3, date=datetime(2026, 11, 6), text='무전기 방전')
    f.log(4, date=datetime(2026, 11, 7), text='출입증 추가 요청', kind='고객 요청')
    ws = f.wb[B.TAB['F06']]                                  # 폭염점검: ○ 하나 + 문제 하나
    f.date('F06', datetime(2026, 11, 2))
    r = next(c.row for c in ws['A'] if str(c.value).startswith('전 항목 확인 결과'))
    f.put(ws.cell(r, 10), '○')
    f.judge('F06', 'H04', '주의', '물 부족')
    ws = f.wb[B.TAB['F09']]                                  # 월간보고: 주차·미화 업무 없음
    for r in range(1, ws.max_row):
        if ws.cell(r, 1).value in ('주차', '미화') and ws.cell(r, 11).protection.locked is False:
            f.put(ws.cell(r, 11), '없음')
    d = WORK / 'easy'
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    f.save(d / '쉬운.xlsx')
    soffice('xlsx', d / 'calc', [d / '쉬운.xlsx'])


def check_easy():
    wb = openpyxl.load_workbook(WORK / 'easy' / 'calc' / '쉬운.xlsx', data_only=True)
    e = errors(wb)
    check(not e, f'계산 오류 없음 {e[:3]}')
    lg = wb[F7.LOG_SHEET]
    row = lambda i: tuple(lg.cell(F7.LOG_TOP + i, F7.log_col(k)).value or '' for k in ('item', 'judge', 'shift', 'kind', 'owner', 'state'))
    check(row(0) == ('10. 소화기', '불량', '주간', '점검 이상', '최점검', '기한 경과'), f'날짜와 문제만 적으면 나머지가 채워짐 {row(0)}')
    check(row(1) == ('2. 통로·계단 미끄럼·장애물', '주의', '주간', '점검 이상', '최점검', '완료'), f'그날 문제가 둘이면 항목만 고름 {row(1)}')
    check(row(2) == ('12. AED·비상연락망', '주의', '야간', '점검 이상', '최점검', '기한 경과'), f'밤 근무에서 나온 것 {row(2)}')
    check(row(3) == ('', '', '', '고객 요청', '최점검', '') and row(4)[:4] == ('', '', '', ''), f'점검과 상관없는 기록 {row(3)}')
    check(str(lg['A3'].value).startswith('이상 내용 미기재 1건 (5일분부터)'), f'무엇부터 적을지 {lg["A3"].value[:40]}')
    g = wb[F7.MONTH['주간']]
    who = [g.cell(F7.R_WHO, F7.D1 + d).value or '' for d in range(5)]
    check(who == ['', '', '최점검', '최점검', '최점검'], f'점검한 사람은 저절로 {who}')
    rows = {t: [[c.value for c in r] for r in ws[ref][1:]] for ws in wb.worksheets for t, ref in ws.tables.items()}
    j6 = [r[13] for r in rows['취합_F06'] if r[8] == '점검']
    check(j6.count('양호') == len(j6) - 1 and j6.count('주의') == 1, f'○ 하나로 나머지 {len(j6) - 1}개가 양호')
    n9 = [(r[13], r[14]) for r in rows['취합_F09'] if r[8] == '점검' and r[13]]
    check(len(n9) >= 7 and set(n9) == {('해당없음', '해당 업무 미운영')}, f'없는 업무 {len(n9)}항목은 해당없음')
    top = wb[B.TAB['F09']]['C4'].value
    check(str(top).startswith('필수 입력(노란색) 잔여 '), f'양식 맨 위: {top}')


def errors(wb):
    return [f'{ws.title}!{c.coordinate}={c.value}' for ws in wb.worksheets for row in ws.iter_rows()
            for c in row if isinstance(c.value, str) and ERR.match(c.value)]


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    B.build()
    D.build()
    H.build()
    V.build()
    lint_m()
    red = [r.formula[0] for rng in openpyxl.load_workbook(H.OUT / H.FILE_NAME)['제출현황'].conditional_formatting if 'I1' in str(rng.sqref) for r in rng.rules]
    m = re.search(r'LEFT\(\$I\$1,(\d+)\)<>"([^"]+)"', red[0])
    check('받은 파일: 모두'[:int(m[1])] == m[2] != '확인할 파일 —'[:int(m[1])], '오른쪽 위 칸은 문제가 있을 때만 빨강')

    print('사업장 파일 채우기')
    inbox, calc = WORK / 'inbox', WORK / 'inbox_calc'
    made = make_inbox(inbox)
    print('   ' + ', '.join(made))
    if calc.exists():
        shutil.rmtree(calc)
    ez = multiprocessing.get_context('fork').Process(target=easy_file)
    ez.start()
    soffice('xlsx', calc, [inbox / n for n in made] + [inbox / BROKEN])
    ez.join()
    for n in made:
        wb = calc_book(calc / n)
        e = errors(wb)
        check(not e, f'{n}: 계산 오류 없음 {e[:3]}')

    print('사업장 파일: 메뉴와 월간보고 자동 칸')
    wb = calc_book(calc / '강남 11월.xlsx')
    check(wb.views[0].showSheetTabs is False, '시트 탭이 숨겨져 있음')
    m = wb[B.MENU]
    check(m[B.NAME_CELL].value == '강남 오피스타워 2026-11', f'추천 파일 이름 {m[B.NAME_CELL].value}')
    mark = {c: m[f'K{r}'].value or '' for c, r in B.POS.items()}
    did = {c for c, v in mark.items() if v == '작성 완료' or v.startswith('작성 중')}
    check(did == {'F09', 'F04', 'F02', 'N3', 'N1', 'F08A', 'F08C'} and mark['F08A'] == '작성 완료' and mark['F04'].startswith('작성 중'), f'메뉴 쓴 양식 {sorted(did)} · 사고 {mark["F04"]}')
    check(mark['F07L'] == '2건 미기재', f'메뉴 이상·조치 기록 {mark["F07L"]}')
    check((mark['F07'], mark['F07N']) == ('30일 중 2일', '30일 중 2일'), f'메뉴 일일점검 {mark["F07"]} / {mark["F07N"]}')
    check(all(mark[c] in ('', '해당 없음') for c in mark if c not in did | {'F07', 'F07N', 'F07L'}), '11월이라 나머지는 해당 없음')
    check(calc_book(calc / '여의도 (1).xlsx')[B.MENU][f'K{B.POS["F07"]}'].value == '작성 완료', '30일 전부 기재 시 작성 완료')
    left = {sh: [wb[F7.MONTH[sh]].cell(F7.R_MISS, F7.D1 + d).value for d in range(31)] for sh in F7.SHIFTS}
    check(sum(left['주간']) == 0 and left['야간'][2] == 2 and sum(left['야간']) == 2, f'아직 안 적은 이상 기록 낮 {sum(left["주간"])} · 밤 {sum(left["야간"])}')
    blank_wb = calc_book(calc / '강남 12월.xlsx')[B.MENU]
    m12 = {c: blank_wb[f'K{r}'].value or '' for c, r in B.POS.items()}
    check((m12['F07'], m12['F09'], m12['F06'], m12['N1'], m12['N2'], m12['F10B'], m12['F08B'], m12['N4'], m12['F04']) ==
          ('작성 필요', '작성 필요', '해당 없음', '작성 대상 월', '작성 대상 월', '작성 대상 월', m12['F08B'], m12['N4'], '') and all(m12[c].startswith('작성 중') for c in ('F08B', 'N4', 'F01')), f'12월 메뉴 표시 {m12}')
    auto = {k: wb['월간보고'][B.DRAWN['F09'].fields[k][0].split('!')[1].replace('$', '')].value for k in
            ('incidents', 'nearMiss', 'violations', 'stopWork', 'voices', 'ptw', 'eduSessions', 'eduAttendees', 'drills',
             'dailySubmitted', 'dailyRate', 'actsOpened', 'actsClosed', 'actsOverdue')}
    check(auto == dict(incidents=1, nearMiss=1, violations=0, stopWork=0, voices=1, ptw=1, eduSessions=1, eduAttendees=3, drills=0,
                       dailySubmitted=4, dailyRate=40, actsOpened=4, actsClosed=2, actsOverdue=2), f'월간보고 자동 칸 {auto}')

    print('노란 칸만 적은 파일')
    check_easy()

    print('원본 합치기(파워 쿼리 흉내)')
    raw, seen = query_raw(inbox, calc)
    acts = query_actions(raw, TODAY)
    files = sorted({g[18] for g in raw})
    check(BROKEN in files and H.FILE_NAME not in files and not any(f.startswith('~$') or f.endswith('.txt') for f in files),
          f'읽은 파일 {len(files)}개 — 깨진 파일은 오류 줄 1개, 임시·본사·txt 파일 제외')
    kinds = {}
    for g in raw:
        kinds[g[8]] = kinds.get(g[8], 0) + 1
    print(f'   취합 표 {seen["tables"]}개 · 읽은 줄 {seen["read"]:,} → 원본 {seen["kept"]:,}줄 {kinds}')
    check(kinds.get('오류') == 1, '오류 줄 1개(깨진 파일)')
    recs = [dict(zip(H.RAW_COLS, g)) for g in raw]
    metas = {}
    for r in recs:
        if r['구분'] == 'META':
            metas.setdefault(r['파일명'], []).append((r['양식'], r['기간'], r['기준일']))
    got = sorted(metas['강남 11월.xlsx'])
    want = sorted([('F07', '2026-11', '2026-11-01'), ('F09', '2026-11', '2026-11-01'), ('F04', '2026-11', '2026-11-03'), ('F02', '2026-11', '2026-11-01'),
                   ('N3', '2026-11', '2026-11-07'), ('N1', '2026-H2', '2026-11-05'), ('F08A', '2026-11', '2026-11-01'), ('F08C', '2026-11', '2026-11-01')])
    check([g for g in got if g[0] != '표지'] == want, f'강남 11월 문서 {len(got)}개 = 쓴 양식 {[g for g in got if g not in want]}')
    got = sorted(metas['강남 12월.xlsx'])
    check(got == sorted([('표지', '2026-12', '2026-12-01'), ('F08B', '2026-Q4', '2026-12-10'), ('N4', '2026-Q4', '2026-12-01'), ('F01', '2026', '2026-12-08')]),
          f'강남 12월 문서(안 쓴 양식 없음, 날짜 빠진 분기점검은 그 달로) {got}')
    check([m[0] for m in metas[B.FILE_NAME]] == ['표지'], '빈 파일은 표지 한 줄만')
    covers = sum(r['구분'] == 'META' and r['양식'] == '표지' and r['사업장코드'] == KEY(GN) and r['기간'] == '2026-11' for r in recs)
    check(covers == 1, f'파일 세 개로 나눠 보내도(띄어쓰기도 다름) 강남 11월은 한 곳으로 센다 {covers}')
    txt = sorted(r['값'] for r in recs if r['양식'] == 'N3' and r['항목코드'] == 'content')
    check(txt == ['간판 전구 교체', '옥상 배수구 청소', '유리창 교체'], f'작업허가 3건(같은 날 2건 포함) 모두 남음 {txt}')
    hc = [(r['값'], r['파일명']) for r in recs if r['항목코드'] == 'headcount' and r['사업장코드'] == KEY(YD)]
    check(hc == [(27, '여의도 (1).xlsx')], f'같은 달을 다시 보내면 나중에 저장한 것만 {hc}')
    check('여의도.xlsx' not in metas and seen['dropped'] > 0, f'먼저 보낸 파일은 통째로 빠짐(거른 줄 {seen["dropped"]})')
    cc = {r['비고']: r['값'] for r in recs if r['양식'] == 'F07' and r['항목코드'] == 'checkedCount' and r['사업장코드'] == KEY(GN)}
    check(cc == {'주간': 2, '야간': 2}, f'일일점검 점검한 날 수 {cc}')
    att = {r['비고']: r['값'] for r in recs if r['양식'] == 'F07' and r['항목코드'] == 'attend' and r['사업장코드'] == KEY(GN)}
    check(att == {'주간': 36, '야간': 3}, f'출근 인원 합계 {att}')
    pg = [r for r in recs if r['사업장코드'] == KEY(PG)]
    check(sum(r['구분'] == 'META' for r in pg) == 2 and sum(r['값'] for r in pg if r['항목코드'] == 'checkedCount') == 2, '매일 한 장: 세 번 보냈지만 이틀로 센다(다시 보낸 날은 나중 것만)')
    st = {s: sum(a['상태'] == s for a in acts) for s in ('기한 지남', '진행중', '완료')}
    print('   조치', len(acts), '건', st)
    # 강남 11월: 경첩(완료)·CK06(미완료)·CK19(완료)·경광봉(미완료) / 12월: A1-1(완료)·A1-2(12-01+7 → 지남) / 여의도 7월 1
    check(st == {'기한 지남': 4, '진행중': 0, '완료': 5}, '조치 상태 건수')
    a08 = [a for a in acts if '장비' in a['어느 양식']]
    check(len(a08) == 1 and (a08[0]['판정'], a08[0]['발생일'], a08[0]['기한'], a08[0]['기한 지난 날수']) == ('불량', date(2026, 11, 25), date(2026, 11, 26), 24), '장비 이상 → 조치 1건, 24일 지남')
    check(any(a['항목'] == '1. 초소·출입문·차단기' for a in acts), '일일점검 이상은 어느 항목인지 보임')

    print('본사 파일 계산')

    def run(ref):
        d_in, d_out = WORK / f'hq_{ref:%m}', WORK / f'hq_{ref:%m}_calc'
        for d in (d_in, d_out):
            if d.exists():
                shutil.rmtree(d)
        d_in.mkdir(parents=True)
        fill_hq(H.OUT / H.FILE_NAME, d_in / H.FILE_NAME, raw, acts, ref)
        soffice('xlsx', d_out, [d_in / H.FILE_NAME])
        return d_out / H.FILE_NAME, openpyxl.load_workbook(d_out / H.FILE_NAME, data_only=True)

    # 세 달치를 동시에 계산해 두고 차례로 확인한다
    refs = (REF_MONTH, date(2026, 7, 1), date(2026, 12, 1))
    with ThreadPoolExecutor(3) as ex:
        ran = dict(zip(refs, ex.map(run, refs)))
    hq_file, wb = ran[REF_MONTH]
    errs = errors(wb)
    check(not errs, f'본사 파일 오류값 0개 {errs[:5]}')
    b = wb['제출현황']

    def board(b, key):
        return tuple(b.cell(H.BOARD_TOP + i, H.X_COL(H.BOARD_COL[key])).value or '' for i in range(3))
    exp = {
        '표지': ('제출', '제출', '미제출'), 'F07': ('30일 중 2일', '제출', '30일 중 2일'), 'F09': ('제출', '제출', '미제출'),
        'F06': ('—', '—', '—'), 'F08B': ('제출', '마감 전', '마감 전'), 'N4': ('제출', '마감 전', '마감 전'), 'F10B': ('마감 전',) * 3,
        'N1': ('제출', '마감 전', '마감 전'), 'N2': ('마감 전',) * 3, 'F01': ('제출', '마감 전', '—'),
    }
    print('   제출현황 (볼 달 2026-11, 오늘 2026-12-20)')
    for k, want in exp.items():
        check(board(b, k) == want, f'{k:5s} {board(b, k)}')
    miss = tuple(b.cell(H.BOARD_TOP + i, H.X_COL(H.MISS_COL)).value for i in range(3))
    check(miss == (0, 0, 2), f'빨간 칸 개수 {miss}')
    chk = b['I1'].value
    check(all(t in chk for t in (f'못 연 파일: {BROKEN}', "'사업장'에 없는 이름: 목록에 없는 사업장", f'안 적은 파일: {B.FILE_NAME}')), f'확인할 파일: {chk}')

    print('   요약 (2026년)')
    sm = wb['요약']
    mrow = {m[0]: 7 + i for i, m in enumerate(H.METRICS)}
    cidx = {m[0]: 2 + i for i, m in enumerate(H.METRICS)}
    month = lambda label, m: sm.cell(mrow[label], 1 + m).value
    docs = tuple(month('받은 양식', m) for m in (7, 11, 12))
    check(docs == (1, 10 + 3 + 1, 3), f'받은 양식 7·11·12월 = {docs} (강남 10 · 여의도 3 · 목록에 없는 곳 1)')
    check(month('재해·사고', 11) == 2 and month('작업허가', 11) == 3 and month('교육 실시', 11) == 1, '11월 재해 2 · 작업허가 3 · 교육 1')
    warn = tuple(month('주의·불량 항목', m) for m in (7, 11, 12))
    opn = tuple(month('미완료 조치', m) for m in (7, 11, 12))
    check((warn, opn) == ((1, 6, 2), (1, 2, 1)), f'주의·불량 {warn} · 미완료 {opn}')
    names = [sm.cell(r, 1).value for r in range(H.S2_TOP, H.S2_TOP + 3)]
    check(names == [GN, YD, PG], f'요약 사업장 {names}')
    v = [sm.cell(H.S2_TOP, cidx[k]).value for k in ('받은 양식', '재해·사고', '주의·불량 항목', '미완료 조치')]
    check(v == [13, 1, 6, 3], f'강남 연간 {v}')
    tot = [sm.cell(H.S2_HDR + 1, cidx[k]).value for k in ('받은 양식', '재해·사고')]
    unk = [sm.cell(H.S2_HDR + 2, cidx[k]).value for k in ('받은 양식', '재해·사고')]
    check((tot, unk) == ([18, 2], [1, 1]), f'사업장별 합계 {tot} = 월별 합계, 목록에 없는 곳 {unk}')

    a = wb['조치현황']
    cards = (a['A3'].value, a['D3'].value, a['G3'].value, a['J3'].value)
    check(cards == (4, 0, 5, 9), f'조치현황 기한 지남·진행중·완료·합계 = {cards}')

    print('   다른 기준 연월')
    for ref, exp2 in ((date(2026, 7, 1), {'표지': ('미제출', '제출', '미제출'), 'F06': ('미제출', '제출', '미제출'), 'N4': ('미제출',) * 3}),
                      (date(2026, 12, 1), {'표지': ('제출', '마감 전', '마감 전'), 'F07': ('마감 전',) * 3, 'F08B': ('제출', '마감 전', '마감 전'), 'F06': ('—',) * 3})):
        w2 = ran[ref][1]
        for k, want in exp2.items():
            check(board(w2['제출현황'], k) == want, f'{ref:%Y-%m} {k} {board(w2["제출현황"], k)}')

    print('   대시보드 화면(같은 파일을 끌어다 놓았을 때)')
    for n in made:                                      # 계산한 사본에 원래 저장 시각을 준다
        stamp(calc / n, (inbox / n).stat().st_mtime)
    shutil.copy(inbox / BROKEN, calc / BROKEN)
    shutil.copy(inbox / '메모.txt', calc / '메모.txt')
    got = json.loads(subprocess.run(['node', str(HERE / 'viewer' / 'run.mjs'), str(OUT / V.FILE_NAME), str(calc), str(WORK), f'{TODAY}',
                                     json.dumps([GN, YD, PG], ensure_ascii=False), json.dumps({KEY(PG): ['F01']}, ensure_ascii=False)],
                                    capture_output=True, text=True, check=True).stdout)
    to_v = {}
    for ref in refs:
        bb = ran[ref][1]['제출현황']
        want = [[to_v.get(x, x) for x in (bb.cell(H.BOARD_TOP + i, H.X_COL(H.BOARD_COL[d['col']])).value for d in H.DUE)] for i in range(3)]
        if ref == REF_MONTH:                          # 낮 1·2일(3일은 출근 인원만) + 밤 3·4일: 엑셀은 낮만, 화면은 낮이든 밤이든 점검한 날을 센다
            check(want[0][1] == '30일 중 2일', '강남 일일점검(엑셀은 낮 기준)')
            want[0][1] = '30일 중 4일'
        check(got[f'{ref:%Y-%m}']['board'] == want, f'{ref:%Y-%m} 표 = 엑셀 제출현황 {[(a, b) for x, y in zip(got[f"{ref:%Y-%m}"]["board"], want) for a, b in zip(x, y) if a != b]}')
    key = lambda x: tuple(str(v or '') for v in x)
    mine = sorted(([a['사업장명'], a['항목'], a['판정'], f"{a['기한']}", a['상태'], a['기한 지난 날수']] for a in acts), key=key)
    check(sorted(got['acts'], key=key) == mine, f'고칠 것 {len(mine)}건 = 조치 쿼리')
    want = [[sm.cell(r, 1 + m).value for m in range(1, 13)] for r in mrow.values()]
    check([y[1:] for y in got['year']] == want, '월별 건수 = 엑셀 요약')
    check(got['cal'][KEY(PG)] == {'2': 1, '3': 100} and got['cal'][KEY(GN)] == {'1': 1, '2': 100, '3': 100, '4': 1}, f'날짜별 일일점검 {got["cal"][KEY(PG)]}')
    check(got['bad'] == [BROKEN] and got['strange'] == ['목록에 없는 사업장'] and got['empty'] == [B.FILE_NAME], f'확인할 파일 {got["bad"]} {got["strange"]} {got["empty"]}')
    check(len(set(got['seen'].values())) == 1 and len(got['seen']) == 3, f'폴더 끌어다 놓기 = 파일 끌어다 놓기 = 폴더 고르기 {list(got["seen"])}')
    check(not got['errors'], f'화면 오류 없음 {got["errors"][:2]}')
    x = openpyxl.load_workbook(WORK / 'viewer.xlsx')
    check(len(x.sheetnames) == 6 and x.worksheets[2].max_row == len(acts) + 1, f'엑셀로 저장: {x.sheetnames}')

    if '--no-pdf' not in sys.argv:
        pdf = WORK / 'pdf'
        if pdf.exists():
            shutil.rmtree(pdf)
        soffice('pdf', pdf, [hq_file, calc / '강남 11월.xlsx'])
        for p in pdf.glob('*.pdf'):
            subprocess.run(['pdftoppm', '-r', '60', '-png', str(p), str(pdf / p.stem)], check=False)
        print('   미리보기 →', pdf)

    print()
    print(f'실패 {len(FAILS)}개' if FAILS else '모두 통과')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
