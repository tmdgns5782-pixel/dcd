"""대시보드 화면을 바로 시험해 볼 견본 파일 3개를 만든다(이름과 내용은 모두 지어낸 것).

  python3 make_samples.py     # → 견본/
"""
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault('HQ_E2E_DIR', '/tmp/hds_samples')
import build_site as B  # noqa: E402
import test_e2e as T  # noqa: E402

OUT = Path(__file__).resolve().parent / '견본'
NOV = datetime(2026, 11, 1)


def day_all(f, who, n, skip=(), bad=()):
    for d in range(1, 31):
        if d in skip:
            continue
        f.day(d, attend=n, tbm=n, who=who, **({'i11': '△'} if d in bad else {'all': '○'}))


def put(f, code, **vals):
    for k, v in vals.items():
        f.field(code, k, v)


def main():
    B.build()
    src = T.WORK / 'src'
    src.mkdir(parents=True, exist_ok=True)
    a = T.Site('강남 오피스타워', NOV, '김안전')
    day_all(a, '김안전', 12, bad=(5,))
    a.log(1, date=datetime(2026, 11, 5), shift='주간', kind='점검 이상', item='11. 비상구·피난통로', judge='주의', text='비상구 앞 박스 적치', action='적치물 즉시 이동', done=datetime(2026, 11, 5))
    put(a, 'F09', headcount=12, workHours=2112)
    put(a, 'F02', kind='아차사고', foundAt=datetime(2026, 11, 8, 15, 0), place='3층 계단', content='계단 난간 흔들림으로 넘어짐 우려', immediate='난간 구간 출입 금지 조치')
    put(a, 'N3', workTypes='고소작업', planStart=datetime(2026, 11, 19, 9, 0), planEnd=datetime(2026, 11, 19, 12, 0), location='옥상', content='배수구 청소')
    a.save(src / '견본1 강남.xlsx')
    b = T.Site('여의도 금융센터', NOV, '이보건')
    day_all(b, '이보건', 27, bad=(17,))
    b.log(1, date=datetime(2026, 11, 17), shift='주간', kind='점검 이상', item='3. 순찰로·주차장 조명', judge='주의', text='지하 2층 조명 1개 꺼짐')
    put(b, 'F09', headcount=27, workHours=4752)
    put(b, 'F04', kind='재해', occurredAt=datetime(2026, 11, 20, 7, 40), reportedAt=datetime(2026, 11, 20, 8, 5), place='지하 1층 주차장 경사로', accType='넘어짐', injuredCount=1,
        firstAid='냉찜질 후 병원 이송, 경사로 물기 제거', overview='오전 순찰 중 경사로 물기에 미끄러져 손목 부상', causeNote='새벽 물청소 후 물기 제거 미실시')
    b.save(src / '견본2 여의도.xlsx')
    c = T.Site('잠실 물류센터', NOV, '최점검')
    day_all(c, '최점검', 9, skip=(7, 8, 14, 15, 21), bad=(3,))
    c.log(1, date=datetime(2026, 11, 3), shift='주간', kind='점검 이상', item='10. 소화기', judge='불량', text='1층 소화기 1대 압력 부족')
    c.save(src / '견본3 잠실.xlsx')
    T.soffice('xlsx', OUT, sorted(src.glob('견본*.xlsx')))
    print(*sorted(p.name for p in OUT.glob('*.xlsx')), sep='\n')


if __name__ == '__main__':
    main()
