"""모든 양식의 모든 칸을 채운 파일 하나를 모아보기 화면에 넣어, 적은 내용이 빠짐없이 보이는지 확인한다(1분 안쪽).

  python3 test_all_forms.py
"""
import json
import os
import subprocess
import sys
from datetime import datetime, time
from pathlib import Path

os.environ.setdefault('HQ_E2E_DIR', '/tmp/hds_all_forms')
import build_daily as D  # noqa: E402
import build_f07 as F7  # noqa: E402
import build_site as B  # noqa: E402
import hdsxl as X  # noqa: E402
import test_e2e as T  # noqa: E402

WORK = Path(os.environ['HQ_E2E_DIR'])
HERE = Path(__file__).resolve().parent
VIEW = HERE / '배포' / '본사용_모아보기.html'
SITE, MON = '강남 오피스타워', datetime(2026, 11, 1)


def types(code):
    try:
        form = X.form_def(code)
    except Exception:
        return {}
    return {x['id']: x for s in form.get('sections', []) for x in (s.get('fields') or []) if x.get('id')}


def photos(code):
    """사진 칸의 id. 사진은 화면에서 읽지 않으므로 원본 파일을 열어 본다."""
    out = set()

    def walk(o):
        if isinstance(o, dict):
            if o.get('type') == 'photo':
                out.add(o.get('id'))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    try:
        walk(X.form_def(code))
    except Exception:
        pass
    return out


def fill():
    """반환: {양식: {칸 id: 적은 글}} — 글자 칸에는 저마다 다른 글을 넣어 나중에 찾는다."""
    f, put = T.Site(SITE, MON, '김안전'), {}
    for code, d in B.DRAWN.items():
        ty = types(code)
        for fid, (ref, *_) in d.fields.items():
            c = f.cell(ref)
            if c.protection.locked is not False:
                continue                                     # 저절로 채워지는 칸
            t = (ty.get(fid) or {}).get('type')
            if t in ('date', 'datetime'):
                v = datetime(2026, 11, 12, 10, 0) if t == 'datetime' else datetime(2026, 11, 12)
            elif t == 'time':
                v = time(10, 0)
            elif t in ('number', 'computed'):
                v = 3
            else:
                v = f'글{code}{fid}'
                put.setdefault(code, {})[fid] = v
            c.value = v
        for sec, rng in d.ranges.items():
            top, _, cols = (rng + (None,) * 3)[:3] if isinstance(rng, tuple) else (None, None, None)
            if isinstance(cols, dict):
                ws = f.wb[f.cell(next(iter(d.fields.values()))[0]).parent.title]
                for k, col in cols.items():
                    if ws.cell(top, col).protection.locked is False and ws.cell(top, col).number_format == 'General':
                        ws.cell(top, col).value = put.setdefault(code, {}).setdefault(f'{sec}.{k}', f'표{code}{sec}{k}')
    f.ledger('F08A', 1, **{'지급·반납일': datetime(2026, 11, 6), '구분': '지급', '품목': '글안전모지급'})
    f.ledger('F08C', 1, **{'점검일': datetime(2026, 11, 25), '품목·장비': '글경광봉', '판정': '교체 필요', '이상 내용': '글배터리불량'})
    put['F08A'], put['F08C'] = {'품목': '글안전모지급'}, {'이상 내용': '글배터리불량', '품목·장비': '글경광봉'}
    for code, item in (('F06', 'H01'), ('N4', 'A1-1')):
        f.judge(code, item, '불량', f'글{code}문제', f'글{code}조치', datetime(2026, 11, 13))
        put[code].update(문제=f'글{code}문제', 조치=f'글{code}조치')
    for code in put:                                         # 사진 칸은 빼고 잰다
        put[code] = {k: v for k, v in put[code].items() if k.split('.')[-1] not in photos(code)}
    f.day(5, attend=12, i11='△')
    f.log(1, date=datetime(2026, 11, 5), shift='주간', kind='점검 이상', item='11. 비상구·피난통로', judge='주의', text='글박스쌓임')
    return f, put


def main():
    B.build()
    D.build()
    f, put = fill()
    src, out = WORK / 'all', WORK / 'all_calc'
    src.mkdir(parents=True, exist_ok=True)
    f.save(src / '아무 이름.xlsx')
    T.soffice('xlsx', out, [src / '아무 이름.xlsx'])
    r = subprocess.run(['node', str(HERE / 'viewer' / 'all_forms.mjs'), str(VIEW), str(out / '아무 이름.xlsx'), str(WORK)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    got = json.loads(r.stdout)
    bad = 0
    names = {c: t for _, _, items in B.GROUPS for c, _, t, *_ in items}
    print(f"{'양식':<22}읽힘  화면에 이름  적은 글 / 화면에 보이는 글")
    for code in [c for c in names if c not in ('F07', 'F07N', 'F07L', 'PHOTO')]:
        want = list(put.get(code, {}).values())
        read = [w for w in want if w in got['raw']]
        seen = [w for w in want if w in got['text']]
        listed = code in got['listed']
        ok = bool(want) and len(seen) == len(want) and listed
        bad += not ok
        miss = [w for w in want if w not in got['text']][:4]
        print(f"{'ok  ' if ok else 'FAIL'} {code:<5}{names[code]:<22} 읽음 {len(read)}/{len(want)}  목록 {'있음' if listed else '없음'}  보임 {len(seen)}/{len(want)} {miss if miss else ''}")
    if got['errors']:
        bad += 1
        print('화면 오류', got['errors'][:3])
    print('모두 보임' if not bad else f'빠진 것 {bad}개')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
