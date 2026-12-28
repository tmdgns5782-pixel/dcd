"""현장에서 실제로 할 만한 실수를 파일로 만들어, 대시보드가 조용히 틀리지 않는지 본다.

    HQ_E2E_DIR=작업폴더 python3 test_mistakes.py      # 배포/본사용_대시보드.html 은 build_viewer.py 로 먼저 만들어 둔다
"""
import json
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime as D
from pathlib import Path

import openpyxl

import build_site as B
import build_viewer as V
import test_e2e as T

W = T.WORK / 'mistakes'
SRC, OUT = W / 'src', W / 'out'
NOV, DEC, NAME = D(2026, 11, 1), D(2026, 12, 1), '여의도 금융센터'


def mk(name, mon, days, f04=None, f09=False, rest=(), night=(), log=(), site=NAME):
    s = T.Site(site, mon, '이보건')
    for d in days:
        s.day(d, attend=27, tbm=27, all='○')
    for d in rest:
        s.day(d, attend=0)
    for d in night:
        s.day(d, '야간', attend=3, all='○')
    for i, (d, text, done) in enumerate(log, 1):
        s.day(d, attend=27, tbm=27, all=None, i10='×')
        s.log(i, date=mon.replace(day=d), text=text, action='교체' if done else None, done=done)
    if f04:
        for k, v in dict(kind='재해', occurredAt=f04, place='지하 1층', accType='넘어짐').items():
            s.field('F04', k, v)
    if f09:
        for k, v in dict(headcount=27, workHours=4752).items():
            s.field('F09', k, v)
    s.save(SRC / (name + '.xlsx'))


def main():
    shutil.rmtree(W, ignore_errors=True)
    SRC.mkdir(parents=True)
    form = B.build()[0]
    weekend = [d for d in range(1, 31) if D(2026, 11, d).weekday() >= 5]
    work = [d for d in range(1, 31) if d not in weekend]
    mk('앞반', NOV, range(1, 16), log=[(5, '소화기 압력 부족', None)])
    mk('뒷반', NOV, range(16, 31))
    mk('낮', NOV, range(1, 31))
    mk('밤', NOV, [], night=range(1, 31))
    mk('완성', NOV, range(1, 31), f09=True, log=[(5, '소화기 압력 부족', D(2026, 11, 6))])
    mk('월중', NOV, range(1, 16), log=[(5, '소화기 압력 부족', None)])
    mk('달안바꿈', NOV, range(1, 4))
    mk('달만바꿈', DEC, range(1, 31))
    mk('연도오타', DEC, range(1, 3), f04=D(2027, 12, 2, 9))
    mk('12월사고', DEC, range(1, 4), f04=D(2026, 12, 3, 9))
    mk('휴무', NOV, work, rest=weekend, f09=True)
    OUT.mkdir()
    T.soffice('xlsx', OUT, sorted(SRC.glob('*.xlsx')))
    at = lambda *a: D(*a).timestamp()
    saved = {'앞반': at(2026, 11, 15, 18), '뒷반': at(2026, 11, 30, 18), '낮': at(2026, 11, 30, 18), '밤': at(2026, 11, 30, 19), '완성': at(2026, 12, 1, 9), '월중': at(2026, 11, 15, 18),
             '달안바꿈': at(2026, 12, 3, 18), '달만바꿈': at(2026, 12, 3, 18), '연도오타': at(2026, 12, 3, 18), '12월사고': at(2026, 12, 3, 18), '휴무': at(2026, 12, 1, 9)}
    for n, t in saved.items():                           # 옛 메일(월중)을 월말 완성본보다 나중에 내려받는다
        T.stamp(OUT / (n + '.xlsx'), t, at(2026, 12, 4, 9) if n == '월중' else at(2026, 12, 3, 19))
    w = openpyxl.load_workbook(OUT / '완성.xlsx', data_only=True)       # 다른 프로그램으로 저장해 표 이름이 사라진 파일
    for ws in w:
        for n in list(ws.tables):
            del ws.tables[n]
    w.save(OUT / '표없음.xlsx')
    broken = OUT / '수식손상.xlsx'                          # 자료 칸 하나가 #REF!
    with zipfile.ZipFile(OUT / '완성.xlsx') as z, zipfile.ZipFile(broken, 'w', zipfile.ZIP_DEFLATED) as o:
        wb = openpyxl.load_workbook(OUT / '완성.xlsx')
        sheet, ref = next((ws, t.ref) for ws in wb for t in ws.tables.values() if t.displayName == '취합_F09')
        cell = f'M{int(ref.split(":")[0][1:]) + 2}'
        part = f'xl/worksheets/sheet{wb.sheetnames.index(sheet.title) + 1}.xml'
        for i in z.infolist():
            b = z.read(i)
            if i.filename == part:
                b, n = re.subn(rf'<c r="{cell}"([^>]*?)(?: t="\w+")?>.*?</c>'.encode(), rf'<c r="{cell}" t="e"><v>#REF!</v></c>'.encode(), b, count=1, flags=re.S)
                assert n == 1, cell
            o.writestr(i.filename, b)
    with zipfile.ZipFile(OUT / '메일 첨부.zip', 'w', zipfile.ZIP_DEFLATED) as z:         # 메일에서 '모두 내려받기'
        i = zipfile.ZipInfo('첨부/완성.xlsx')
        z.writestr(i, (OUT / '완성.xlsx').read_bytes())
    (OUT / '옛형식.xls').write_bytes(b'\xd0\xcf\x11\xe0' + b'\0' * 600)

    # 사업장이 칸을 잘라내 옮긴 뒤에도 자료 표의 식이 깨지거나 옮긴 칸을 따라가지 않는가(식이 입력 칸을 바로 가리키지 않는다)
    naked = []
    wb = openpyxl.load_workbook(form)
    for ws in wb:
        for t in ws.tables.values():
            top, end = (int(x) for x in re.findall(r'\d+', t.ref))
            for r in range(top - 1, end + 1):
                for c in ws[r][:18] if r >= top else ws[r][:10] + ws[r][17:18]:    # 공통 줄의 K~ 는 '잔여 n칸' 을 세는 자리
                    f = c.value
                    if isinstance(f, str) and f.startswith('='):
                        f = re.sub(r'"[^"]*"|' + r"INDEX\((?:'[^']+'!)?\$A\$\d+:\$AZ\$\d+,2,\d+\)", '', f)
                        naked += [f'{ws.title}!{c.coordinate} {m}' for m in re.findall(r"(?<![:$A-Z\d])\$?[A-Z]{1,2}\$?\d+(?![:\d(])", f) if int(re.search(r'\d+$', m)[0]) < top - 1]
    T.check(not naked, f'자료 표의 식이 입력 칸을 바로 가리키지 않음 {len(naked)} {naked[:4]}')

    html = T.HERE / '배포' / V.FILE_NAME
    r = subprocess.run(['node', str(T.HERE / 'viewer' / 'mistakes.mjs'), str(html), str(OUT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    g = json.loads(r.stdout)
    c = T.check
    x = g['두 사람이 반씩']
    c(x['days'] == 30 and not x['holes'] and '파일 2건 합산' in x['warn'] and '앞반.xlsx (1~15일)' in x['warn'] and '뒷반.xlsx (16~30일)' in x['warn'], f"두 사람이 반씩 적은 파일 → 합쳐서 {x['days']}일")
    c(x['acts'] == ['소화기 압력 부족/기한 지남'], f"먼저 낸 파일의 이상 기록도 남음 {x['acts']}")
    c(g['반씩, 확인 완료']['warn'] == '', '합산 안내는 확인 완료를 누르면 사라짐')
    c(g['낮과 밤을 따로']['days'] == 30 and '파일 2건 합산' in g['낮과 밤을 따로']['warn'], '주간과 야간을 따로 보냄 → 합침')
    x = g['옛 메일을 나중에 내려받음']
    c(x['days'] == 30 and x['acts'] == ['소화기 압력 부족/완료'] and not x['warn'], f"옛 메일을 나중에 내려받아도 월말 완성본 기준 {x['days']}일 {x['acts']} {x['warn']}")
    x = g['달을 안 바꿈']
    c(x['days'] == 30 and '달안바꿈.xlsx (1~3일)' in x['warn'], '달을 안 바꾼 파일이 앞 달을 지우지 않고 안내됨')
    x = g['달만 바꿈']
    c(x['days'] == 3 and '제출일 이후 날짜 기재 27일분' in x['todo'], f"지난달 파일에서 달만 바꿈 → 뒤 날짜는 세지 않음 {x['days']}일")
    x = g['연도 오타']
    c('재해·사고 보고 일자 확인 필요: 2027-12-02' in x['todo'] and '2027년 12월 2일 재해·사고 보고 접수' in x['todo'], '연도를 잘못 적은 사고도 보임')
    c('12월 3일 재해·사고 보고 접수' in g['다른 달을 보는 중 사고']['todo'], '다른 달 화면을 보고 있어도 새 사고가 보임')
    x = g['휴무일 0']
    c(x['days'] == len(work) and not x['holes'] and x['board'] == '제출' and x['rest'] == len(weekend), f"출근 인원 0 = 휴무 {x['days']}일 + 휴무 {x['rest']}일 {x['board']}")
    c(g['표 이름이 사라짐']['days'] == 30 and not g['표 이름이 사라짐']['warn'], '다른 프로그램으로 저장해 표 이름이 사라져도 읽음')
    c('수식 손상 파일: 수식손상.xlsx' in g['수식 손상']['warn'], '수식이 깨진 파일은 알림')
    c(g['압축 파일']['days'] == 30, '메일에서 모두 내려받은 압축 파일도 읽음')
    c('열람 불가 파일: 옛형식.xls' in g['옛 형식']['warn'], '옛 엑셀(.xls)은 조용히 버리지 않고 알림')
    c(not g['errors'], f"화면 오류 없음 {g['errors'][:2]}")

    # 사업장 파일: 휴무일을 뺀 작성 상태와 월간보고 '해야 하는 횟수'
    v = openpyxl.load_workbook(OUT / '휴무.xlsx', data_only=True)
    shown = [c_.value for r_ in v['메뉴'].iter_rows() for c_ in r_ if c_.value == '작성 완료']
    c(bool(shown), f'휴무일을 빼고 다 적으면 메뉴에 작성 완료 {len(shown)}곳')
    v = openpyxl.load_workbook(OUT / '달만바꿈.xlsx', data_only=True)['일일점검(주간)']['A3'].value
    c('오늘 이후' in v or D.now() >= D(2026, 12, 31), f'달만 바꾼 파일은 점검표 위에 알림: {v[:40]}')
    print(f'실패 {len(T.FAILS)}개' if T.FAILS else '모두 통과')
    return 1 if T.FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
