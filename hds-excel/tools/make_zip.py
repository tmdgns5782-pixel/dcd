"""dist/ 의 결과물을 전달용 zip 하나로 묶는다.

HDS_안전장부_엑셀판/
  사용 안내.pdf
  1. 사업장용/HDS_안전장부_사업장용.xlsx
  2. 본사용/HDS_안전장부_본사취합.xlsx, 본사취합_매크로.bas, 사업장 파일/(빈 폴더)
  3. 예시/HDS_안전장부_본사취합_예시.xlsx, 사업장 파일/S00x_….xlsx
"""
import pathlib
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / 'dist'
TOP = 'HDS_안전장부_엑셀판'


def main(out=DIST / f'{TOP}.zip'):
    files = [
        ('사용 안내.pdf', DIST / '사용 안내.pdf'),
        ('1. 사업장용/HDS_안전장부_사업장용.xlsx', DIST / 'HDS_안전장부_사업장용.xlsx'),
        ('2. 본사용/HDS_안전장부_본사취합.xlsx', DIST / 'HDS_안전장부_본사취합.xlsx'),
        ('2. 본사용/본사취합_매크로.bas', DIST / '본사취합_매크로.bas'),
        ('3. 예시/HDS_안전장부_본사취합_예시.xlsx', DIST / '예시' / 'HDS_안전장부_본사취합_예시.xlsx'),
    ]
    for f in sorted((DIST / '예시' / '사업장 파일').glob('*.xlsx')):
        files.append((f'3. 예시/사업장 파일/{f.name}', f))
    stamp = time.localtime()[:6]
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for arc, src in files:
            zi = zipfile.ZipInfo(f'{TOP}/{arc}', stamp)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.flag_bits |= 0x800  # 파일 이름 UTF-8
            z.writestr(zi, src.read_bytes())
        zi = zipfile.ZipInfo(f'{TOP}/2. 본사용/사업장 파일/', stamp)
        zi.flag_bits |= 0x800
        zi.external_attr = 0o40755 << 16 | 0x10
        z.writestr(zi, b'')
    print(out)


if __name__ == '__main__':
    main()
