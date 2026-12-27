"""본사용_대시보드.html — 받은 파일 폴더를 한 번 연결해 두면, 열 때마다 누가 안 냈는지·안 고친 것·온 양식을 보여 주는 대시보드.

  python3 excel/build_viewer.py

설치·엑셀 연결이 필요 없다. 파일은 브라우저 안에서만 읽는다(외부 요청 0개). 규칙(최신 파일만, 마감, 조치 기한)은 hq_query.m·build_hq.py 와 같다.
"""
import json
from pathlib import Path

import build_hq as H

OUT = Path(__file__).resolve().parent / '배포'
FILE_NAME = '본사용_대시보드.html'


def build(out=OUT / FILE_NAME):
    src = (Path(__file__).resolve().parent / 'viewer' / 'viewer.html').read_text(encoding='utf-8')
    due = [{k: d[k] for k in ('col', 'label', 'form', 'unit', 'grace')} for d in H.DUE]
    for tag, v in (('/*DUE*/[]', due), ('/*METRICS*/[]', [[m[0], m[1]] for m in H.METRICS])):
        assert src.count(tag) == 1, tag
        src = src.replace(tag, json.dumps(v, ensure_ascii=False))
    out = Path(out)
    out.write_text(src, encoding='utf-8')
    return out


if __name__ == '__main__':
    p = build()
    print(p, f'{p.stat().st_size // 1024}KB')
