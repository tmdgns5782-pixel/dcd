"""영상용 화면 렌더링: 엑셀 시트를 그림으로 뽑고, 표시할 칸의 위치(픽셀 상자)를 찾는다.

방법: 같은 파일을 두 벌 만든다. 한 벌은 그대로, 한 벌은 표시할 칸에만 특수 색을 칠한다.
둘 다 LibreOffice 로 PDF→PNG 로 뽑은 뒤, 색 칠한 그림에서 그 색의 범위를 찾으면
깨끗한 그림에서의 칸 위치가 된다(배경색만 바뀌므로 배치는 같다).
"""
import shutil
import subprocess
from pathlib import Path

import numpy as np
import openpyxl
from openpyxl.styles import PatternFill
from openpyxl.utils.cell import range_boundaries
from PIL import Image

WORK = Path('/tmp/claude-0/s/903079325239/scratchpad/video2/render')
COLORS = [(255, 0, 255), (0, 255, 0), (0, 0, 255), (255, 128, 0), (0, 255, 255), (128, 0, 255)]


def _hex(c):
    return '%02X%02X%02X' % c


def _prep(src, sheet, out, marks=None, edit=None):
    wb = openpyxl.load_workbook(src)
    if edit:
        edit(wb)
    for ws in wb.worksheets:
        ws.sheet_state = 'visible' if ws.title == sheet else 'hidden'
    wb.move_sheet(sheet, -wb.sheetnames.index(sheet))      # 가려진 탭도 PDF 로 나오므로, 뽑을 탭을 맨 앞에 둔다
    wb.active = 0
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = ws.title == sheet
    if marks:
        ws = wb[sheet]
        for i, (name, rng) in sorted(enumerate(marks.items()), key=lambda x: x[1][0] != 'view'):   # view 를 먼저 칠해 표시 칸을 덮지 않게
            col = _hex(COLORS[i])
            for part in rng.split(','):
                c1, r1, c2, r2 = range_boundaries(part.strip())
                for r in range(r1, r2 + 1):
                    for c in range(c1, c2 + 1):
                        ws.cell(r, c).fill = PatternFill('solid', start_color=col, end_color=col)
            # 조건부 서식이 색을 덮지 않게 지운다
        ws.conditional_formatting = type(ws.conditional_formatting)()
    wb.save(out)


def _pdf_png(xlsx, outdir, dpi):
    subprocess.run(['soffice', f'-env:UserInstallation={(outdir / ("lo_" + xlsx.stem)).as_uri()}', '--headless', '--convert-to', 'pdf', '--outdir', str(outdir), str(xlsx)],
                   check=True, capture_output=True, timeout=240)
    pdf = outdir / (xlsx.stem + '.pdf')
    prefix = outdir / xlsx.stem
    subprocess.run(['pdftoppm', '-r', str(dpi), '-l', '6', '-png', str(pdf), str(prefix)], check=True)
    return sorted(outdir.glob(xlsx.stem + '-*.png'))


def render(src, sheet, tag, dpi=200, marks=None, edit=None):
    """반환: (깨끗한 쪽 그림 경로 목록, {이름: (쪽 번호, x0, y0, x1, y1)})"""
    d = WORK / tag
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    clean = d / 'clean.xlsx'
    _prep(src, sheet, clean, edit=edit)
    pages = _pdf_png(clean, d, dpi)
    boxes = {}
    if marks:
        mk = d / 'mark.xlsx'
        _prep(src, sheet, mk, marks=marks, edit=edit)
        mpages = _pdf_png(mk, d, dpi)
        for i, name in enumerate(marks):
            col = np.array(COLORS[i])
            for pi, p in enumerate(mpages):
                a = np.asarray(Image.open(p).convert('RGB')).astype(int)
                m = (np.abs(a - col).sum(axis=2) <= 12)
                if m.sum() > 20:
                    ys, xs = np.where(m)
                    boxes[name] = (pi, int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
                    break
    return [str(p) for p in pages], boxes
