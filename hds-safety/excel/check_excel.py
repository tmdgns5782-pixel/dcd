"""배포 파일이 진짜 엑셀에서 '복구' 메시지 없이 열리는지 규칙으로 점검한다(엑셀 없이 확인할 수 있는 것만).

  python3 excel/check_excel.py
"""
import re
import sys
import zipfile
from pathlib import Path

import openpyxl
from openpyxl.utils import range_boundaries

OUT = Path(__file__).resolve().parent / '배포'


def check(p):
    bad = []
    wb = openpyxl.load_workbook(p)
    names = [w.title for w in wb]
    tabs = {}
    fx = 0
    for ws in wb:
        t = ws.title
        if len(t) > 31 or re.search(r'[\\/*?:\[\]]', t):
            bad.append(f'{t}: 탭 이름')
        # 병합 칸끼리·표와 병합 칸이 겹치면 엑셀이 파일을 고치려 든다
        seen = {}
        for m in ws.merged_cells.ranges:
            for r in range(m.min_row, m.max_row + 1):
                for c in range(m.min_col, m.max_col + 1):
                    if (r, c) in seen:
                        bad.append(f'{t}: 병합 겹침 {m} {seen[(r, c)]}')
                    seen[(r, c)] = str(m)
        for tb in ws.tables.values():
            if tb.displayName in tabs or not re.fullmatch(r'[^\W\d]\w*', tb.displayName):
                bad.append(f'{t}: 표 이름 {tb.displayName}')
            tabs[tb.displayName] = t
            c1, r1, c2, r2 = range_boundaries(tb.ref)
            head = [ws.cell(r1, c).value for c in range(c1, c2 + 1)]
            if any(not isinstance(h, str) for h in head) or len(set(head)) != len(head):
                bad.append(f'{t}: 표 머리 {tb.displayName}')
            if any(r1 <= r <= r2 and c1 <= c <= c2 for r, c in seen):
                bad.append(f'{t}: 표 안에 병합 칸 {tb.displayName}')
        for dv in ws.data_validations.dataValidation:
            for a, lim in (('prompt', 255), ('promptTitle', 32), ('error', 255), ('errorTitle', 32), ('formula1', 255), ('formula2', 255)):
                if len(getattr(dv, a) or '') > lim:
                    bad.append(f'{t}: 입력 규칙 {a} {len(getattr(dv, a))}자 {dv.sqref}')
        for rg in ws.conditional_formatting:                  # 조건부 서식이 다른 시트를 보면 엑셀 버전에 따라 파일을 고치려 든다
            for rule in rg.rules:
                bad += [f'{t}: 조건부 서식이 다른 시트를 봄 {rg.sqref}' for f in rule.formula or [] if '!' in str(f)]
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if isinstance(v, str):
                    if len(v) > (8192 if v.startswith('=') else 32767):
                        bad.append(f'{t}!{c.coordinate}: 너무 긴 값')
                    if v.startswith('='):
                        fx += 1
                        q = re.sub(r'"[^"]*"', '', v)
                        for s in set(re.findall(r"'([^']+)'!", q)):
                            if s not in names:
                                bad.append(f'{t}!{c.coordinate}: 없는 탭 {s}')
                        depth = peak = 0
                        for ch in q:
                            depth += (ch == '(') - (ch == ')')
                            peak = max(peak, depth)
                        if depth or peak > 64:
                            bad.append(f'{t}!{c.coordinate}: 괄호')
                if c.hyperlink and c.hyperlink.location:
                    s = c.hyperlink.location.split("'!")[0].strip("'")
                    if s not in names:
                        bad.append(f'{t}!{c.coordinate}: 링크 {s}')
                if c.comment and len(c.comment.text) > 1500:
                    bad.append(f'{t}!{c.coordinate}: 메모 {len(c.comment.text)}자')
    z = zipfile.ZipFile(p)
    if z.testzip():
        bad.append('압축 손상')
    print(f'{p.name}: {p.stat().st_size // 1024}KB · 탭 {len(names)} · 표 {len(tabs)} · 수식 {fx:,} · ' + ('문제 없음' if not bad else f'문제 {len(bad)}개'))
    for b in bad[:20]:
        print('   ', b)
    return bad


if __name__ == '__main__':
    sys.exit(1 if [b for p in [*sorted(OUT.glob('*.xlsx')), *sorted((OUT.parent / '보관_안주는파일').glob('*.xlsx'))] for b in check(p)] else 0)
