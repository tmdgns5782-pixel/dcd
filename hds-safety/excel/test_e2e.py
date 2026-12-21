"""
두 파일 끝까지 시험 — 사업장용 파일을 채우고 → 모아서(파워 쿼리 흉내) → 본사용 파일 숫자를 확인한다.

  HQ_E2E_DIR=<작업 폴더> python3 excel/test_e2e.py [--no-pdf]

1. 사업장용_안전장부.xlsx 사본에 견본 값을 채워 <작업 폴더>/inbox 에 저장한다(탭 복사, 이름만 바꾼 중복 파일,
   코드가 틀린 파일, 달을 안 적은 파일, 깨진 파일, 임시 파일 포함).
2. LibreOffice(전용 프로필, 늘 재계산)로 계산 → 이름이 '취합'으로 시작하는 표를 hq_query.m 규칙 그대로 합친다.
3. 본사용_취합관리.xlsx 사본의 원본·조치현황에 써 넣고 계산 → 제출현황·조치현황·요약 값을 단언.
"""
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl
from openpyxl.worksheet.table import Table

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_f07 as F7  # noqa: E402
import build_hq as H  # noqa: E402
import build_site as B  # noqa: E402
import hdsxl as X  # noqa: E402

OUT = HERE / '배포'
WORK = Path(os.environ.get('HQ_E2E_DIR', '/tmp/hds_hq_e2e')).resolve()
TODAY = date(2026, 12, 20)          # 설정!오늘(=TODAY()) 을 이 날짜로 덮어 시간과 무관하게
REF_MONTH = date(2026, 11, 1)
COLS = X.COLLECT_COLS
BROKEN = 'S002_2026-10.xlsx'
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


def soffice(fmt, outdir, files, jobs=4):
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
SITES = {'S001': '강남 오피스타워', 'S002': '여의도 금융센터', 'S003': '판교 R&D센터', 'S009': '목록에 없는 사업장'}


class Site:
    """사업장용 파일 사본. 칸 위치는 build_site 가 방금 그린 정보를 쓴다. 잠긴 칸에 쓰면 실패로 본다."""

    def __init__(self, code, month, writer, status):
        self.wb = openpyxl.load_workbook(OUT / B.FILE_NAME)
        m = self.wb[B.MENU]
        self.put(m['A6'], code)
        self.put(m['D6'], SITES.get(code, ''))
        self.put(m['H6'], month)
        self.put(m['K6'], writer)
        self.put(m[f'A{B.SEND + 2}'], status)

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

    def day(self, tab, day, key, v):
        self.put(self.wb[tab].cell(B.F07_POS[key], F7.C_D1 + day - 1), v)

    def log(self, row, **vals):
        ws = self.wb[F7.LOG_SHEET]
        for k, v in vals.items():
            self.put(ws.cell(F7.LOG_TOP + row - 1, F7.log_col(k)), v)

    def ledger(self, code, row, **vals):
        ws = self.wb[B.TAB[code]]
        heads = {str(c.value).replace(' *', ''): c.column for c in ws[4] if c.value}
        for k, v in vals.items():
            self.put(ws.cell(4 + row, heads[k]), v)

    def copy_tab(self, tab):
        """엑셀의 '이동/복사 > 복사본 만들기' 흉내: 칸·수식 그대로, 표 이름 뒤에 숫자."""
        a = self.wb[tab]
        b = self.wb.copy_worksheet(a)
        b.title = f'{tab} (2)'
        for t in a.tables.values():
            nt = Table(displayName=t.displayName + '_1', ref=t.ref)
            nt.tableStyleInfo = copy(t.tableStyleInfo)
            b.add_table(nt)
        return b.title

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

    # S001 11월 제출 — 거의 모든 종류를 쓴 달
    @job('S001_2026-11.xlsx')
    def s1():
        f = Site('S001', datetime(2026, 11, 1), '김안전', '제출')
        for tab, days in (('일일점검(주간)', (1, 2, 3)), ('일일점검(야간)', (3, 4))):
            for d in days:
                f.day(tab, d, 'attend', 5)
                f.day(tab, d, 'D01', '△' if (tab, d) == ('일일점검(주간)', 2) else '○')
        f.log(1, date=datetime(2026, 11, 2), shift='주간', kind='점검 이상', judge='주의', text='출입문 경첩 헐거움', action='경첩 조임', done=datetime(2026, 11, 5))
        f.judge('F09', 'CK06', '주의', '소화기 압력 낮음')
        f.judge('F09', 'CK19', '불량', '난간 흔들림', '교체', datetime(2026, 11, 20))
        f.field('F09', 'dailyExpected', 10)
        f.field('F04', 'kind', '재해')
        f.field('F04', 'occurredAt', datetime(2026, 11, 3, 14, 20))
        f.field('F02', 'kind', '아차사고')                                      # 날짜를 빠뜨림 → 메뉴의 달로
        two = f.copy_tab('작업허가')
        f.field('N3', 'planStart', datetime(2026, 11, 7, 9, 0))
        f.field('N3', 'content', '간판 전구 교체')
        f.field('N3', 'planStart', datetime(2026, 11, 19, 9, 0), tab=two)
        f.field('N3', 'content', '옥상 배수구 청소', tab=two)
        f.field('N1', 'eduDate', datetime(2026, 11, 5))
        f.field('N1', 'attendees', '김가, 이나, 박다')
        f.ledger('F08A', 1, **{'지급·반납일': datetime(2026, 11, 6), '구분': '지급', '품목': '안전모'})
        f.ledger('F08C', 1, **{'점검일': datetime(2026, 11, 25), '품목·장비': '경광봉', '판정': '교체 필요', '이상 내용': '배터리 불량'})
        save(f, 'S001_2026-11.xlsx')

    # S001 12월 작성중 — 분기 양식(날짜는 실사일만 적고 분기점검은 빠뜨림), 위험성평가(옆 탭 표만)
    @job('S001_2026-12.xlsx')
    def s2():
        f = Site('S001', datetime(2026, 12, 1), '김안전', '제출')
        f.date('F08B', datetime(2026, 12, 10))
        f.table('F08B', 'sec_stock', 1, name='안전모', qty=12)
        f.judge('N4', 'A1-1', '불량', '게시 안 됨', '게시', datetime(2026, 12, 12))
        f.judge('N4', 'A1-2', '주의', '설명 부족')
        f.field('F01', 'evalDate', datetime(2026, 12, 8))
        f.table('F01', 'sec_hazards', 1, tab='위험요인 평가', hazard='사다리에서 떨어짐')
        save(f, 'S001_2026-12.xlsx')

    # S002 11월 작성중 — 월간보고만. 같은 파일을 이름만 바꿔 한 번 더 넣음
    @job('S002_2026-11.xlsx', 'S002_2026-11 (1).xlsx')
    def s3():
        f = Site('S002', datetime(2026, 11, 1), '이보건', '작성중')
        f.field('F09', 'headcount', 25)
        save(f, 'S002_2026-11.xlsx', 'S002_2026-11 (1).xlsx')

    # S002 7월 제출 — 폭염점검 주의 1
    @job('S002_2026-07.xlsx')
    def s4():
        f = Site('S002', datetime(2026, 7, 1), '이보건', '제출')
        f.date('F06', datetime(2026, 7, 15))
        f.judge('F06', 'H01', '주의', '그늘막 부족')
        save(f, 'S002_2026-07.xlsx')

    # 목록에 없는 코드 / 코드·달을 안 적고 보낸 파일
    @job('S009_2026-11.xlsx')
    def s5():
        f = Site('S009', datetime(2026, 11, 1), '작성자', '제출')
        f.field('F04', 'kind', '재해')
        f.field('F04', 'occurredAt', datetime(2026, 11, 10, 8, 0))
        save(f, 'S009_2026-11.xlsx')

    shutil.copy(OUT / B.FILE_NAME, inbox / B.FILE_NAME)
    made.append(B.FILE_NAME)
    # 잡음
    (inbox / '~$S001_2026-11.xlsx').write_bytes(b'\x00lock')
    (inbox / BROKEN).write_bytes(b'PK\x03\x04 broken file')
    shutil.copy(OUT / H.FILE_NAME, inbox / H.FILE_NAME)
    (inbox / '메모.txt').write_text('x', encoding='utf-8')
    for p, names in procs:
        p.join()
        check(p.exitcode == 0, f'{names[0]} 채우기(흰 칸에만 적음)')
    return made


# ---------------------------------------------------------------- 파워 쿼리 흉내
def blank(v):
    return v is None or (isinstance(v, str) and v.strip() == '')


def err_row(reason):
    return [('오류' if h == '구분' else reason if h == '항목명' else None) for h in COLS]


def query_raw(inbox, calc_dir):
    """hq_query.m '원본' 과 같은 규칙. 반환: (원본 줄, 거른 줄 수 사전)."""
    rows, seen = [], dict(tables=0, read=0, kept=0)
    for p in sorted(inbox.rglob('*')):
        if not p.is_file() or p.suffix.lower() not in ('.xlsx', '.xlsm') or p.name.startswith('~$') or '취합관리' in p.name:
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
                rows.append(g + [p.name, mtime])
    seen['kept'] = len(rows)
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
        done = to_date(r['조치완료일'])
        state = '완료' if not blank(r['조치완료일']) else ('기한경과' if due and today > due else '진행중')
        out.append(dict(사업장코드=r['사업장코드'], 사업장명=r['사업장명'], 양식=r['양식'], 양식명=r['양식명'], 발생일=occ, 항목코드=r['항목코드'],
                        항목명=r['항목명'], 판정=r['판정'], 위험도='높음' if r['판정'] == '불량' else '보통', 기한=due,
                        비고=r['비고'], 조치내용=r['조치내용'], 조치완료일=r['조치완료일'], 상태=state,
                        경과일=((done or today) - occ).days if occ else None, 파일명=r['파일명']))
    order = {'기한경과': 1, '진행중': 2, '완료': 3}
    out.sort(key=lambda a: (order[a['상태']], a['기한'] or date.max, a['사업장코드'] or ''))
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
        names = set(H.RAW_COLS) | {'발생일', '기한', '완료일', '상태', '경과일', '위험도', '정렬'}
        for col in sorted(set(re.findall(r'\[#"([^"]+)"\]', src))):
            check(col in names, f'{nm}: 열 [#"{col}"] 이 있는 열')
        check(all(not ln.startswith('=') for ln in lines), f'{nm}: "=" 로 시작하는 줄 없음(엑셀 칸에서 수식이 안 됨)')
    res = re.search(r'Result = Table\.SelectColumns\(Sorted, \{([^}]*)\}', '\n'.join(q['조치'])).group(1)
    check([c.strip().strip('"') for c in res.split(',')] == H.ACT_COLS, '조치 결과 열 = 조치현황 머리')
    for nm in q:
        cols = re.search(r'Cols = \{([^}]*)\}', '\n'.join(q[nm]))
        if cols:
            check([c.strip().strip('"') for c in cols.group(1).split(',')] == COLS, f'{nm}: Cols = README 18열')
    check('not IsBlank([#"구분"])' in '\n'.join(q['원본']), '원본: 안 쓴 양식(구분 빈칸) 제외')


# ---------------------------------------------------------------- 본사 파일
def fill_hq(src, dst, raw, acts, ref_month=REF_MONTH):
    wb = openpyxl.load_workbook(src)
    s = wb['설정']
    s['C6'] = ref_month
    s['C7'] = TODAY
    sites = wb['사업장']
    r3 = H.SITE_TOP + 2
    check(sites[f'A{r3}'].value == 'S003', '사업장 예시 3번째 줄이 S003')
    sites[f'{H.REQ_COL["F07"]}{r3}'] = '아니오'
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


def errors(wb):
    return [f'{ws.title}!{c.coordinate}={c.value}' for ws in wb.worksheets for row in ws.iter_rows()
            for c in row if isinstance(c.value, str) and ERR.match(c.value)]


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    B.build()
    H.build()
    lint_m()
    red = [r.formula[0] for rng in openpyxl.load_workbook(OUT / H.FILE_NAME)['제출현황'].conditional_formatting if 'I1' in str(rng.sqref) for r in rng.rules]
    m = re.search(r'LEFT\(\$I\$1,(\d+)\)<>"([^"]+)"', red[0])
    check('자료 점검: 이상 없음'[:int(m[1])] == m[2] != '자료 점검 — 못'[:int(m[1])], '자료 점검 칸은 문제가 있을 때만 빨강')

    print('사업장 파일 채우기')
    inbox, calc = WORK / 'inbox', WORK / 'inbox_calc'
    made = make_inbox(inbox)
    print('   ' + ', '.join(made))
    if calc.exists():
        shutil.rmtree(calc)
    soffice('xlsx', calc, [inbox / n for n in made] + [inbox / BROKEN])
    for n in made:
        wb = calc_book(calc / n)
        e = errors(wb)
        check(not e, f'{n}: 계산 오류 없음 {e[:3]}')

    print('사업장 파일: 메뉴와 월간보고 자동 칸')
    wb = calc_book(calc / 'S001_2026-11.xlsx')
    m = wb[B.MENU]
    check(m[f'D{B.SEND + 2}'].value == 'S001_2026-11.xlsx', f'저장할 이름 {m[f"D{B.SEND + 2}"].value}')
    mark = {c: m[f'K{r}'].value or '' for c, r in B.POS.items()}
    did = {c for c, v in mark.items() if v == '작성함'}
    check(did == {'F07', 'F07L', 'F09', 'F04', 'F02', 'N3', 'N1', 'F08A', 'F08C'}, f'메뉴 "작성함" {sorted(did)}')
    check(all(mark[c] == '' for c in mark if c not in did), '11월이라 나머지 칸은 빈칸')
    blank_wb = calc_book(calc / 'S001_2026-12.xlsx')[B.MENU]
    m12 = {c: blank_wb[f'K{r}'].value or '' for c, r in B.POS.items()}
    check((m12['F07'], m12['F09'], m12['F06'], m12['N1'], m12['N2'], m12['F10B'], m12['F08B'], m12['N4'], m12['F04']) ==
          ('쓸 차례', '쓸 차례', '', '아직이면 쓰기', '아직이면 쓰기', '아직이면 쓰기', '작성함', '작성함', ''), f'12월 메뉴 표시 {m12}')
    auto = {k: wb['월간보고'][B.DRAWN['F09'].fields[k][0].split('!')[1].replace('$', '')].value for k in
            ('incidents', 'nearMiss', 'violations', 'stopWork', 'voices', 'ptw', 'eduSessions', 'eduAttendees', 'drills',
             'dailySubmitted', 'dailyRate', 'actsOpened', 'actsClosed', 'actsOverdue')}
    check(auto == dict(incidents=1, nearMiss=1, violations=0, stopWork=0, voices=1, ptw=1, eduSessions=1, eduAttendees=3, drills=0,
                       dailySubmitted=5, dailyRate=50, actsOpened=4, actsClosed=2, actsOverdue=2), f'월간보고 자동 칸 {auto}')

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
    got = sorted(metas['S001_2026-11.xlsx'])
    want = sorted([('표지', '2026-11', '2026-11-01'), ('F07', '2026-11', '2026-11-01'), ('F09', '2026-11', '2026-11-01'),
                   ('F04', '2026-11', '2026-11-03'), ('F02', '2026-11', '2026-11-01'), ('N3', '2026-11', '2026-11-07'), ('N3', '2026-11', '2026-11-19'),
                   ('N1', '2026-H2', '2026-11-05'), ('F08A', '2026-11', '2026-11-01'), ('F08C', '2026-11', '2026-11-01')])
    check(got == want, f'S001 11월 문서 {len(got)}개 = 쓴 양식 + 표지, 복사한 작업허가 탭 포함 {[g for g in got if g not in want]}')
    got = sorted(metas['S001_2026-12.xlsx'])
    check(got == sorted([('표지', '2026-12', '2026-12-01'), ('F08B', '2026-Q4', '2026-12-10'), ('N4', '2026-Q4', '2026-12-01'), ('F01', '2026', '2026-12-08')]),
          f'S001 12월 문서(안 쓴 양식 없음, 날짜 빠진 분기점검은 그 달로) {got}')
    check([m[0] for m in metas[B.FILE_NAME]] == ['표지'], '빈 파일은 표지 한 줄만')
    txt = [r['값'] for r in recs if r['양식'] == 'N3' and r['항목코드'] == 'content']
    check(sorted(txt) == ['간판 전구 교체', '옥상 배수구 청소'], f'복사한 탭은 자기 칸을 읽음 {txt}')
    cc = {r['비고']: r['값'] for r in recs if r['양식'] == 'F07' and r['항목코드'] == 'checkedCount'}
    check(cc == {'주간': 3, '야간': 2}, f'일일점검 점검한 날 수 {cc}')
    st = {s: sum(a['상태'] == s for a in acts) for s in ('기한경과', '진행중', '완료')}
    print('   조치', len(acts), '건', st)
    # S001 11월: 경첩(완료)·CK06(미완료)·CK19(완료)·경광봉(미완료) / 12월: A1-1(완료)·A1-2(12-01+7 → 경과) / S002 7월 1
    check(st == {'기한경과': 4, '진행중': 0, '완료': 3}, '조치 상태 건수')
    a08 = [a for a in acts if a['양식'] == 'F08C']
    check(len(a08) == 1 and (a08[0]['판정'], a08[0]['발생일'], a08[0]['기한']) == ('불량', date(2026, 11, 25), date(2026, 11, 26)), '장비 이상 → 조치 1건')

    print('본사 파일 계산')

    def run(ref):
        d_in, d_out = WORK / f'hq_{ref:%m}', WORK / f'hq_{ref:%m}_calc'
        for d in (d_in, d_out):
            if d.exists():
                shutil.rmtree(d)
        d_in.mkdir(parents=True)
        fill_hq(OUT / H.FILE_NAME, d_in / H.FILE_NAME, raw, acts, ref)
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
        '표지': ('제출', '작성중', '미제출'), 'F07': ('제출', '미제출', '—'), 'F07일수': ('3/30일', '0/30일', ''), 'F09': ('제출', '작성중', '미제출'),
        'F06': ('—', '—', '—'), 'F08B': ('제출', '마감 전', '마감 전'), 'N4': ('제출', '마감 전', '마감 전'), 'F10B': ('마감 전',) * 3,
        'N1': ('제출', '마감 전', '마감 전'), 'N2': ('마감 전',) * 3, 'F01': ('제출', '마감 전', '—'),
    }
    print('   제출현황 (기준 2026-11, 오늘 2026-12-20)')
    for k, want in exp.items():
        check(board(b, k) == want, f'{k:5s} {board(b, k)}')
    rate = tuple(b.cell(H.BOARD_TOP + i, H.X_COL(H.RATE_COL)).value or 0 for i in range(3))
    check(rate == (1, 0, 0), f'사업장 제출률 {rate}')
    miss = tuple(b.cell(H.BOARD_TOP + i, H.X_COL(H.MISS_COL)).value for i in range(3))
    check(miss == (0, 1, 1), f'미제출 수(이달 파일 열은 빼고) {miss}')
    chk = b['I1'].value
    check(all(t in chk for t in ('못 읽은 파일 1개', '목록에 없는 사업장코드 2개', '달을 안 적은 파일 1개', '이달 파일이 2개인 사업장 1곳')), f'자료 점검: {chk}')

    print('   요약 (2026년)')
    sm = wb['요약']
    mrow = {m[0]: 7 + i for i, m in enumerate(H.METRICS)}
    cidx = {m[0]: 2 + i for i, m in enumerate(H.METRICS)}
    month = lambda label, m: sm.cell(mrow[label], 1 + m).value
    docs = tuple(month('받은 양식', m) for m in (7, 11, 12))
    check(docs == (1, 9 + 2 + 1, 3), f'받은 양식 7·11·12월 = {docs} (표지는 세지 않음, 중복 파일 때문에 S002 월간보고 2)')
    check(month('재해·사고', 11) == 2 and month('작업허가', 11) == 2 and month('교육 실시', 11) == 1, '11월 재해 2 · 작업허가 2(복사 탭) · 교육 1')
    warn = tuple(month('주의·불량 항목', m) for m in (7, 11, 12))
    opn = tuple(month('미완료 조치', m) for m in (7, 11, 12))
    check((warn, opn) == ((1, 4, 2), (1, 2, 1)), f'주의·불량 {warn} · 미완료 {opn}')
    site_row = {str(sm.cell(r, 1).value).split()[0]: r for r in range(H.S2_TOP, H.S2_TOP + 3)}
    v = [sm.cell(site_row['S001'], cidx[k]).value for k in ('받은 양식', '재해·사고', '주의·불량 항목', '미완료 조치')]
    check(v == [12, 1, 6, 3], f'S001 연간 {v}')

    a = wb['조치현황']
    cards = (a['A3'].value, a['D3'].value, a['G3'].value, a['J3'].value)
    check(cards == (4, 0, 3, 7), f'조치현황 기한경과·진행중·완료·합계 = {cards}')

    print('   다른 기준 연월')
    for ref, exp2 in ((date(2026, 7, 1), {'표지': ('미제출', '제출', '미제출'), 'F06': ('미제출', '제출', '미제출'), 'N4': ('미제출',) * 3}),
                      (date(2026, 12, 1), {'표지': ('제출', '마감 전', '마감 전'), 'F07': ('마감 전', '마감 전', '—'), 'F08B': ('제출', '마감 전', '마감 전'), 'F06': ('—',) * 3})):
        w2 = ran[ref][1]
        for k, want in exp2.items():
            check(board(w2['제출현황'], k) == want, f'{ref:%Y-%m} {k} {board(w2["제출현황"], k)}')

    if '--no-pdf' not in sys.argv:
        pdf = WORK / 'pdf'
        if pdf.exists():
            shutil.rmtree(pdf)
        soffice('pdf', pdf, [hq_file, calc / 'S001_2026-11.xlsx'])
        for p in pdf.glob('*.pdf'):
            subprocess.run(['pdftoppm', '-r', '60', '-png', str(p), str(pdf / p.stem)], check=False)
        print('   미리보기 →', pdf)

    print()
    print(f'실패 {len(FAILS)}개' if FAILS else '모두 통과')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
