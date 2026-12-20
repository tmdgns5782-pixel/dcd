"""
본사 취합 끝까지 시험 — 파워 쿼리를 파이썬으로 흉내 낸다.

  HQ_E2E_DIR=<작업 폴더> python3 excel/test_e2e.py [--no-pdf]

1. excel/out 의 사업장 양식(F07·F08·F09·N4·F04·F06·N1)에 사업장 3곳(+목록에 없는 1곳) 견본 값을 채워
   제출 파일 이름으로 <작업 폴더>/inbox 에 저장. 잡음: 임시 파일(~$)·깨진 파일·본사 파일 사본·txt.
2. LibreOffice(전용 프로필 <작업 폴더>/lo, 불러올 때 늘 재계산)로 재계산 → 이름이 '취합' 으로 시작하는 표를
   hq_query.m 의 '원본' 규칙 그대로 합친다. '조치' 쿼리도 같은 규칙으로 흉내.
3. 본사_취합관리.xlsx 사본의 원본·조치현황에 써 넣고 재계산 → 제출현황·요약·조치현황 값을 단언.
4. 오류값(#REF! #NAME? #VALUE! Err:) 0개. PDF·PNG 미리보기를 <작업 폴더>/pdf 에 뽑는다.
"""
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_hq as H  # noqa: E402
import hdsxl as X  # noqa: E402

OUT = HERE / 'out'
WORK = Path(os.environ.get('HQ_E2E_DIR', '/tmp/hds_hq_e2e')).resolve()
LO = WORK / 'lo'
TODAY = date(2026, 12, 20)          # 설정!오늘(=TODAY()) 을 이 날짜로 덮어 시간과 무관하게
REF_MONTH = date(2026, 11, 1)
COLS = X.COLLECT_COLS
BROKEN = 'S002_N2_2026-11-09.xlsx'

FAILS = []


def check(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


# ---------------------------------------------------------------- LibreOffice
def lo_profile():
    """전용 프로필: 동시 실행 충돌을 피하고, xlsx 를 불러올 때 늘 다시 계산하게."""
    xcu = LO / 'user' / 'registrymodifications.xcu'
    if not xcu.exists():
        xcu.parent.mkdir(parents=True, exist_ok=True)
        xcu.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
            '<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>\n'
            '<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="ODFRecalcMode" oor:op="fuse"><value>0</value></prop></item>\n'
            '</oor:items>\n', encoding='utf-8')


def soffice(fmt, outdir, files):
    outdir.mkdir(parents=True, exist_ok=True)
    cmd = ['soffice', f'-env:UserInstallation={LO.as_uri()}', '--headless', '--convert-to', fmt,
           '--outdir', str(outdir)] + [str(f) for f in files]
    subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)


# ---------------------------------------------------------------- 양식 채우기
REF = re.compile(r"'([^']+)'!\$([A-Z]{1,3})\$(\d+)")


def refs(formula):
    out = []
    for m in REF.finditer(str(formula or '')):
        k = (m.group(1), f'{m.group(2)}{m.group(3)}')
        if k not in out:
            out.append(k)
    return out


class Form:
    """사업장 양식 하나. 취합 표의 수식이 가리키는 입력 칸을 찾아 값을 써 넣는다(칸 주소를 외우지 않는다)."""

    def __init__(self, path):
        self.wb = openpyxl.load_workbook(path)
        self.tables = {}
        for ws in self.wb.worksheets:
            for tn, ref in ws.tables.items():
                if tn.startswith('취합'):
                    a, b = ref.split(':')
                    r1, r2 = int(re.sub(r'\D', '', a)), int(re.sub(r'\D', '', b))
                    self.tables[tn] = [{h: ws.cell(r, i).value for i, h in enumerate(COLS, 1)} for r in range(r1 + 1, r2 + 1)]

    def put(self, formula, value, which=0):
        sh, cell = refs(formula)[which]
        self.wb[sh][cell].value = value

    def head(self, site, site_name, day, writer='담당자', status='제출', table=None):
        meta = self.row('META', table=table)
        self.put(meta['사업장코드'], site)
        self.put(meta['사업장명'], site_name)
        self.put(meta['기준일'], day)
        self.put(meta['작성자'], writer)
        self.put(meta['상태'], status)

    def row(self, kind, code=None, seq=None, table=None, sheet=None):
        for tn, rows in self.tables.items():
            if table and tn != table:
                continue
            for r in rows:
                k = r['구분']
                if not (k == kind or (isinstance(k, str) and k.startswith('=') and f'"{kind}"' in k)):
                    continue
                if code is not None and r['항목코드'] != code:
                    continue
                if seq is not None and r['순번'] != seq:
                    continue
                if sheet and f"'{sheet}'!" not in str(r['값'] or r['판정']):
                    continue
                return r
        raise KeyError((kind, code, seq, table, sheet))

    def save(self, path):
        self.wb.save(path)


def tmpl(prefix):
    return next(OUT.glob(prefix + '*.xlsx'))


SITES = {'S001': '강남 오피스타워', 'S002': '여의도 금융센터', 'S003': '판교 R&D센터', 'S009': '목록에 없는 사업장'}


def make_inbox(inbox):
    if inbox.exists():
        shutil.rmtree(inbox)
    inbox.mkdir(parents=True)
    made = []

    def save(f, name):
        f.save(inbox / name)
        made.append(name)

    # F09 월간보고 — S001 제출(주의 1·불량 1, 불량은 완료), S002 작성중
    f = Form(tmpl('09_'))
    f.head('S001', SITES['S001'], datetime(2026, 11, 1), '김안전', '제출')
    r = f.row('점검', 'CK06'); f.put(r['판정'], '주의'); f.put(r['비고'], '소화기 압력 낮음')
    r = f.row('점검', 'CK19'); f.put(r['판정'], '불량'); f.put(r['조치내용'], '교체'); f.put(r['조치완료일'], datetime(2026, 11, 20))
    save(f, 'S001_F09_2026-11.xlsx')
    f = Form(tmpl('09_'))
    f.head('S002', SITES['S002'], datetime(2026, 11, 1), '이보건', '작성중')
    f.put(f.row('기본', 'headcount')['값'], 25)
    save(f, 'S002_F09_2026-11.xlsx')

    # N4 분기점검 — S001 제출(불량 1 완료, 주의 1 미완료)
    f = Form(tmpl('N4_'))
    f.head('S001', SITES['S001'], datetime(2026, 11, 20), '김안전', '제출')
    r = f.row('점검', 'A1-1'); f.put(r['판정'], '불량'); f.put(r['조치완료일'], datetime(2026, 11, 21))
    r = f.row('점검', 'A1-2'); f.put(r['판정'], '주의')
    save(f, 'S001_N4_2026-Q4.xlsx')

    # F04 재해사고 — S001 작성중, S009(목록에 없는 코드) 제출
    for site, day, st in (('S001', datetime(2026, 11, 3), '작성중'), ('S009', datetime(2026, 11, 10), '제출')):
        f = Form(tmpl('04_'))
        f.head(site, SITES[site], day, '작성자', st)
        f.put(f.row('기본', 'kind')['값'], '재해')
        save(f, f'{site}_F04_{day:%Y-%m-%d}.xlsx')

    # F06 폭염점검 — S002 7월 제출(주의 1)
    f = Form(tmpl('06_'))
    f.head('S002', SITES['S002'], datetime(2026, 7, 15), '이보건', '제출')
    f.put(f.row('점검', 'H01')['판정'], '주의')
    save(f, 'S002_F06_2026-07.xlsx')

    # N1 안전교육 — S002 11-05 실시, 제출
    f = Form(tmpl('N1_'))
    f.head('S002', SITES['S002'], datetime(2026, 11, 5), '이보건', '제출')
    f.put(f.row('기본', 'eduDate')['값'], datetime(2026, 11, 5))
    save(f, 'S002_N1_2026-11-05.xlsx')

    # F08 보호구 관리대장 — S001 연 파일 제출: 4분기 실사 완료, 3분기는 품목만, 장비 이상 2건(미완료)
    f = Form(tmpl('08_'))
    f.head('S001', SITES['S001'], datetime(2026, 1, 1), '김안전', '제출', table='취합_F08A')
    for q, day in ((4, datetime(2026, 12, 10)), (3, None)):
        t = f'취합_F08B_{q}'
        if day:
            f.put(f.row('META', table=t)['기준일'], day)
        f.put(f.row('표', 'sec_stock.name', 1, table=t)['값'], '안전모')
        f.put(f.row('표', 'sec_stock.qty', 1, table=t)['값'], 12)
    for seq, (day, res, lvl, item, issue) in enumerate([
            (datetime(2026, 12, 5), '교체 필요', '보통', '경광봉', '배터리 불량'),
            (datetime(2026, 12, 18), '이상', '보통', '무전기', '잡음')], 1):
        r = f.row('조치', seq=seq, table='취합_F08C')
        f.put(r['값'], day, -1)          # 점검일
        f.put(r['판정'], res, 0)         # 판정(이상·교체 필요)
        f.put(r['판정'], lvl, -1)        # 위험수준
        f.put(r['항목명'], item, -1)
        f.put(r['비고'], issue, -1)
    save(f, 'S001_F08_2026.xlsx')

    # F07 일일점검 — S001 11월 제출: 점검표 주간 1~3일·야간 3~4일 → 주간 점검한 날 3. 이상·조치 기록 1건(완료)
    p07 = list(OUT.glob('07_*.xlsx'))
    if p07:
        f = Form(p07[0])
        f.head('S001', SITES['S001'], datetime(2026, 11, 1), '김안전', '제출')
        for sheet, days in (('주간', (1, 2, 3)), ('야간', (3, 4))):
            for d in days:
                f.put(f.row('일별', 'attend', d, sheet=sheet)['값'], 5)
                f.put(f.row('일별', 'D01', d, sheet=sheet)['판정'], '주의' if (sheet, d) == ('주간', 2) else '양호')
        r = f.row('조치', seq=1)
        f.put(r['값'], datetime(2026, 11, 2))
        f.put(r['판정'], '주의')
        f.put(r['항목명'], '시설')
        f.put(r['비고'], '출입문 경첩 헐거움', 2)   # 비고 수식의 칸 순서: 일자·구분·내용·근무조
        f.put(r['조치내용'], '경첩 조임')
        f.put(r['조치완료일'], datetime(2026, 11, 5))
        save(f, 'S001_F07_2026-11.xlsx')

    # 잡음
    (inbox / '~$S001_F09_2026-11.xlsx').write_bytes(b'\x00lock')
    (inbox / BROKEN).write_bytes(b'PK\x03\x04 broken file')
    shutil.copy(OUT / H.FILE_NAME, inbox / H.FILE_NAME)
    (inbox / '메모.txt').write_text('x', encoding='utf-8')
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
        if not p.is_file() or p.suffix.lower() not in ('.xlsx', '.xlsm') or p.name.startswith('~$') or '본사_취합관리' in p.name:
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
        out.append(dict(사업장코드=r['사업장코드'], 사업장명=r['사업장명'], 양식=r['양식'], 발생일=occ, 항목코드=r['항목코드'],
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
    check('[#"구분"] <> "일별"' in '\n'.join(q['원본']), '원본: 일별 줄 제외')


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
    lo_profile()
    H.build()
    lint_m()

    print('사업장 파일 만들기')
    inbox, calc = WORK / 'inbox', WORK / 'inbox_calc'
    made = make_inbox(inbox)
    has07 = int(any(n.startswith('S001_F07') for n in made))
    print('   ' + ', '.join(made))
    if calc.exists():
        shutil.rmtree(calc)
    soffice('xlsx', calc, [inbox / n for n in made] + [inbox / BROKEN])
    for n in made:
        wb = openpyxl.load_workbook(calc / n, data_only=True)
        e = errors(wb)
        check(not e, f'{n}: 재계산 오류 없음 {e[:3]}')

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
    check(seen['kept'] < seen['read'] / 10, f'빈 줄·일별 줄을 걸러 원본이 {seen["kept"]}줄(읽은 줄의 {seen["kept"] / seen["read"]:.1%})')
    check('일별' not in kinds and all(not blank(g[8]) for g in raw), '원본에 일별·구분 빈 줄 없음')
    check(kinds.get('오류') == 1, '오류 줄 1개(깨진 파일)')
    metas = [dict(zip(H.RAW_COLS, g)) for g in raw if g[8] == 'META']
    check(len(metas) == 13 + has07, f'META {len(metas)}줄(F08 파일은 표 6개 = META 6줄)')
    keys = {m['문서키'] for m in metas}
    for need in ('S001_F09_2026-11', 'S001_N4_2026-Q4', 'S002_N1_2026-11-05', 'S001_F08B_2026-Q4', 'S001_F08A_2026'):
        check(need in keys, f'문서키 {need}')
    if has07:
        cc = {g[14]: g[12] for g in raw if g[0] == 'F07' and g[8] == '요약' and g[10] == 'checkedCount'}
        check(cc == {'주간': 3, '야간': 2}, f'F07 요약 checkedCount {cc}')
    st = {s: sum(a['상태'] == s for a in acts) for s in ('기한경과', '진행중', '완료')}
    print('   조치', len(acts), '건', st)
    check(st == {'기한경과': 4, '진행중': 1, '완료': 2 + has07}, '조치 상태 건수')
    f08c = sorted((a for a in acts if a['양식'] == 'F08C'), key=lambda a: a['발생일'])
    check([(a['판정'], a['발생일'], a['기한'], a['상태']) for a in f08c] ==
          [('불량', date(2026, 12, 5), date(2026, 12, 6), '기한경과'), ('주의', date(2026, 12, 18), date(2026, 12, 25), '진행중')],
          'F08C 조치: 발생일 = 값(점검일), 불량 1일·주의 7일')
    if has07:
        a07 = [a for a in acts if a['양식'] == 'F07']
        check(len(a07) == 1 and a07[0]['발생일'] == date(2026, 11, 2) and a07[0]['상태'] == '완료', 'F07 조치: 이상·조치 기록 1건만(일별 주의는 아님)')

    print('본사 파일 재계산')
    hq_in, hq_calc = WORK / 'hq', WORK / 'hq_calc'
    for d in (hq_in, hq_calc):
        if d.exists():
            shutil.rmtree(d)
    hq_in.mkdir(parents=True)
    fill_hq(OUT / H.FILE_NAME, hq_in / H.FILE_NAME, raw, acts)
    soffice('xlsx', hq_calc, [hq_in / H.FILE_NAME])
    wb = openpyxl.load_workbook(hq_calc / H.FILE_NAME, data_only=True)
    errs = errors(wb)
    check(not errs, f'본사 파일 오류값 0개 {errs[:5]}')

    b = wb['제출현황']

    def cell(code, colname):
        return b.cell(H.BOARD_TOP + ['S001', 'S002', 'S003'].index(code), H.X_COL(colname)).value

    exp = {
        'F07': ('제출' if has07 else '미제출', '미제출', '—'),
        'F09': ('제출', '작성중', '미제출'),
        'F06': ('—', '—', '—'),
        'F08': ('제출', '미제출', '미제출'),
        'F08B': ('제출', '마감 전', '마감 전'),
        'N4': ('제출', '마감 전', '마감 전'),
        'F10B': ('마감 전', '마감 전', '마감 전'),
        'N1': ('마감 전', '제출', '마감 전'),
        'N2': ('마감 전', '마감 전', '마감 전'),
        'F01': ('마감 전', '마감 전', '—'),
    }
    print('   제출현황 (기준 2026-11, 오늘 2026-12-20)')
    for k, want in exp.items():
        got = tuple(cell(s, H.BOARD_COL[k]) for s in ('S001', 'S002', 'S003'))
        check(got == want, f'{k:5s} {got}')
    got = tuple(cell(s, H.BOARD_COL['F07일수']) or '' for s in ('S001', 'S002', 'S003'))   # 빈 문자열은 빈칸으로 저장됨
    check(got == (('3/30일' if has07 else '0/30일'), '0/30일', ''), f'F07 입력 일수 {got}')
    rate = tuple(cell(s, H.RATE_COL) for s in ('S001', 'S002', 'S003'))
    want_rate = (1.0 if has07 else 4 / 5, 1 / 4, 0)
    check(all(abs((g or 0) - w) < 1e-9 for g, w in zip(rate, want_rate)), f'사업장 제출률 {rate}')
    miss = tuple(cell(s, H.MISS_COL) for s in ('S001', 'S002', 'S003'))
    check(miss == (1 - has07, 2, 2), f'미제출 수 {miss}')
    hr = H.BOARD_TOP - 1
    col_rate = {k: b.cell(hr, H.X_COL(H.BOARD_COL[k])).value for k in ('F07', 'F09', 'F06', 'N1')}
    check(col_rate == {'F07': '50% (1/2)' if has07 else '0% (0/2)', 'F09': '33% (1/3)', 'F06': '—', 'N1': '33% (1/3)'}, f'양식별 회수율 {col_rate}')
    tot = b.cell(hr, H.X_COL(H.RATE_COL)).value
    check(abs(tot - (5 + has07) / (5 + has07 + 1 + 5 - has07)) < 1e-9, f'전체 제출률 {tot:.3f}')
    chk = b['I1'].value
    check(chk == "자료 점검 — 못 읽은 파일 1 · 목록에 없는 사업장코드 1 · 기준일 빈 문서 0  → '원본' 시트에서 필터로 확인", f'자료 점검: {chk}')

    print('   요약 (2026년)')
    sm = wb['요약']
    mrow = {m[0]: 7 + i for i, m in enumerate(H.METRICS)}
    check(sm.cell(mrow['받은 문서'], 1).value == '받은 문서', '요약 월별 줄 위치')

    def month(label, m):
        return sm.cell(mrow[label], 1 + m).value

    docs = tuple(month('받은 문서', m) for m in (1, 7, 11, 12))
    check(docs == (2, 1, 6 + has07, 1), f'받은 문서 1·7·11·12월 = {docs} (F08 대장·장비기록은 표지 날짜 1월, 4분기 실사는 실사일 12월)')
    check(sm.cell(mrow['받은 문서'], 14).value == 10 + has07, '받은 문서 합계')
    check(month('재해·사고 (F04)', 11) == 2, 'F04 11월 2건(목록에 없는 사업장 포함)')
    check(month('교육 실시 (N1)', 11) == 1, 'N1 11월 1건(교육일 기준)')
    check(month('훈련 실시 (N2)', 11) == 0, 'N2 0건(깨진 파일은 안 셈)')
    warn = tuple(month('주의·불량 항목', m) for m in (7, 11, 12))
    check(warn == (1, 4 + has07, 2), f'주의·불량 7·11·12월 = {warn} (조치 줄은 발생일 달)')
    opn = tuple(month('미완료 조치', m) for m in (7, 11, 12))
    check(opn == (1, 2, 2), f'미완료 조치 7·11·12월 = {opn}')
    site_row = {str(sm.cell(r, 1).value).split()[0]: r for r in range(H.S2_TOP, H.S2_TOP + 3)}
    cidx = {m[0]: 2 + i for i, m in enumerate(H.METRICS)}

    def site(code, *labels):
        return [sm.cell(site_row[code], cidx[k]).value for k in labels]

    v = site('S001', '받은 문서', '재해·사고 (F04)', '주의·불량 항목', '미완료 조치')
    check(v == [6 + has07, 1, 6 + has07, 4], f'S001 연간 문서·F04·주의불량·미완료 = {v}')
    v = site('S002', '받은 문서', '교육 실시 (N1)', '주의·불량 항목', '미완료 조치')
    check(v == [3, 1, 1, 1], f'S002 연간 문서·N1·주의불량·미완료 = {v}')
    v = site('S003', '받은 문서', '주의·불량 항목')
    check(v == [0, 0], f'S003 = {v}')

    print('   조치현황')
    a = wb['조치현황']
    cards = (a['A3'].value, a['D3'].value, a['G3'].value, a['J3'].value)
    check(cards == (4, 1, 2 + has07, 7 + has07), f'기한경과·진행중·완료·합계 = {cards}')
    check(a['M3'].value == f'주의·불량 {7 + has07} · 완료일 없음 5', f'원본 기준: {a["M3"].value}')

    print('   다른 기준 연월')
    for ref, exp2 in (
            (date(2026, 7, 1), {'F06': ('미제출', '제출', '미제출'), 'F07': ('미제출', '미제출', '—'), 'F07일수': ('0/31일', '0/31일', ''),
                                'F09': ('미제출', '미제출', '미제출'), 'N4': ('미제출', '미제출', '미제출')}),
            (date(2026, 12, 1), {'F06': ('—', '—', '—'), 'F07': ('마감 전', '마감 전', '—'), 'F07일수': ('0/19일', '0/19일', ''),
                                 'F09': ('마감 전', '마감 전', '마감 전'), 'F08B': ('제출', '마감 전', '마감 전')})):
        d_in, d_out = WORK / f'hq_{ref:%m}', WORK / f'hq_{ref:%m}_calc'
        for d in (d_in, d_out):
            if d.exists():
                shutil.rmtree(d)
        d_in.mkdir(parents=True)
        fill_hq(OUT / H.FILE_NAME, d_in / H.FILE_NAME, raw, acts, ref)
        soffice('xlsx', d_out, [d_in / H.FILE_NAME])
        b2 = openpyxl.load_workbook(d_out / H.FILE_NAME, data_only=True)['제출현황']
        for k, want in exp2.items():
            got = tuple(b2.cell(H.BOARD_TOP + i, H.X_COL(H.BOARD_COL[k])).value or '' for i in range(3))
            check(got == want, f'{ref:%Y-%m} {k:7s} {got}')

    if '--no-pdf' not in sys.argv:
        pdf = WORK / 'pdf'
        if pdf.exists():
            shutil.rmtree(pdf)
        soffice('pdf', pdf, [hq_calc / H.FILE_NAME])
        pdfs = list(pdf.glob('*.pdf'))
        check(bool(pdfs), 'PDF 만들어짐')
        if pdfs:
            subprocess.run(['pdftoppm', '-r', '50', '-png', str(pdfs[0]), str(pdf / 'p')], check=False)
            print('   미리보기', len(list(pdf.glob('p*.png'))), '쪽 →', pdf)

    print()
    print(f'실패 {len(FAILS)}개' if FAILS else '모두 통과')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
