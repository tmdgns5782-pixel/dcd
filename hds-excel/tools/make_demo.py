#!/usr/bin/env python3
"""예시 사업장 파일 만들기.

dist/layout.json(칸 위치표)을 보고 빈 사업장 장부에 그럴듯한 기록을 채워
사업장 3곳(S001~S003)의 파일을 만든다. 수식 칸은 건드리지 않는다.

사용: python3 tools/make_demo.py [출력 폴더]   (기본: dist/예시 → 사업장 파일/ 3개 + 본사 예시 파일)
만든 파일은 아직 계산값이 없으므로, 엑셀(또는 LibreOffice)로 한 번 열어 저장해야 매크로가 읽는다.
tools/recalc.sh 가 LibreOffice로 그 일을 한다.
"""
import datetime as dt
import json
import os
import random
import sys
from collections import defaultdict

from openpyxl import load_workbook

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(HERE, 'dist')
LAYOUT = json.load(open(os.path.join(DIST, 'layout.json'), encoding='utf-8'))
FORMS = json.load(open(os.path.join(HERE, 'src', 'forms.json'), encoding='utf-8'))
PREFIX = {f['code']: f['idPrefix'] for f in FORMS['forms']}
MAIN = {s['code']: name for name, s in LAYOUT.items() if s['kind'] == 'main'}
DATE_SRC = {'F01': 'evalDate', 'F01B': 'meetDate', 'F02': 'foundAt', 'F04': 'occurredAt',
            'F05': 'occurredAt', 'F08A': 'txnDate', 'F09': 'reportMonth', 'F10': 'hazardAt',
            'N3': 'planStart', 'N1': ('eduDate', 'planDate'), 'N2': ('drillDate', 'planDate')}
COL_FIRST, ROW_FIRST = 4, 7
TODAY = dt.date(2026, 12, 20)   # 예시 기준일(이 날 기준으로 '지난' 기록만 만든다)

NAMES = ['김민수', '이서연', '박준호', '최지은', '정성훈', '강예린', '윤태호', '장미경', '임도현', '오세진',
         '서지원', '배수연', '홍재석', '문가영', '신동욱', '유하은']
PLACES = ['지하 2층 주차장 B구역', '1층 로비 안내데스크', '정문 차량 출입구', '옥상 기계실 앞',
          '3층 비상계단', '지하 1층 하역장', '외곽 순찰로(동측)', '방재실']
PERSON_HINTS = ('담당', '강사', '소장', '책임자', '확인자', '점검자', '진행자', '결정자', '관리감독자', '작성자',
                '인수자', '평가자', '교육자', '실시자', '전달자', '재해자', '진술인', '미참석자', '미참여자',
                '검토자', '서명', '행사자', '보관자', '제보자', '종결 확인자', '허가자', '감시자', '지급 담당자', '근로자')


def is_visible(f, vals):
    sh = f.get('show')
    if not sh:
        return True
    v = vals.get(sh['field'])
    if v in (None, ''):
        return False
    if 'in' in sh:
        if isinstance(v, str) and ',' in v:
            return any(x in v for x in sh['in'])
        return v in sh['in']
    if 'lte' in sh:
        try:
            return float(v) <= float(sh['lte'])
        except (TypeError, ValueError):
            return False
    return True


class Gen:
    """칸 종류에 맞는 기본값."""

    def __init__(self, rnd, base):
        self.r, self.base = rnd, base
        self.minute = 0

    def name(self):
        return self.r.choice(NAMES)

    def people(self, n=3):
        return ', '.join(self.r.sample(NAMES, n))

    def stamp(self):
        t = dt.datetime.combine(self.base, dt.time(9, 0)) + dt.timedelta(minutes=self.minute)
        self.minute += 15
        return t

    def value(self, f):
        k, kind, lab = f['key'], f['kind'], f['label']
        opts = f.get('options') or []
        if k == '_stage':
            return opts[-1]
        if k == '_author':
            return self.name()
        if kind in ('select', 'bool', 'photo', 'check'):
            return opts[0] if opts else None
        if kind == 'multi':
            return opts[0] if opts else None
        if kind == 'number':
            if f.get('nmin') is not None and f['nmin'] > 0:
                return f['nmin']
            return 4 if '인원' in lab else 0
        if kind == 'date':
            return self.base
        if kind == 'datetime':
            return self.stamp()
        if kind == 'time':
            return self.stamp().time()
        if kind == 'people':
            return self.people()
        if kind in ('text', 'textarea'):
            if '장소' in lab or '위치' in lab or k in ('place', 'location'):
                return self.r.choice(PLACES)
            if any(h in lab for h in PERSON_HINTS) or lab.endswith('자'):
                return self.name()
            if '기록' in lab or '연결' in lab or k.endswith('Ref'):
                return '-'
            return '이상 없음' if kind == 'text' else '확인함. 특이사항 없음.'
        return None


class SiteBook:
    def __init__(self, path, code, seed):
        self.wb = load_workbook(path, rich_text=True)
        self.code = code
        self.r = random.Random(seed)
        self.dates = defaultdict(list)    # 시트 → 기록별 기준일

    def setup(self, name, client, manager, phone, shifts, year):
        ws = self.wb['시작']
        ws['C5'], ws['C6'], ws['C7'], ws['C8'], ws['C9'] = self.code, name, client, manager, phone
        for i in range(4):
            ws[f'C{10 + i}'] = shifts[i] if i < len(shifts) else None
        ws['C14'] = year

    # ── 기록 쓰기 ──
    def _cell(self, sheet, key, i):
        s = LAYOUT[sheet]
        pos = {f['key']: f['pos'] for f in s['fields']}[key]
        ws = self.wb[sheet]
        if s['layout'] == 'col':
            return ws.cell(row=pos, column=COL_FIRST + i)
        return ws.cell(row=ROW_FIRST + i, column=pos)

    def add(self, sheet, base, values=None, checks=None, fill_optional=()):
        """기록 1건을 쓴다. values: 키→값(없는 필수 칸은 기본값). checks: 항목코드→판정. 기록번호를 돌려준다."""
        s = LAYOUT[sheet]
        i = len(self.dates[sheet])
        assert i < s['cap'], f'{sheet} 칸 부족'
        values = dict(values or {})
        checks = checks or {}
        g = Gen(self.r, base)
        vals = {}
        for f in s['fields']:
            k = f['key']
            if f['kind'] == 'calc' or k in ('_site', '_id', '_period'):
                continue
            if k == '_date' and f['kind'] != 'date':
                continue
            if not is_visible(f, vals):
                assert k not in values, f'{sheet}.{k} 은 지금 조건에서 숨는 칸'
                continue
            if k in values:
                v = values.pop(k)
            elif f['kind'] == 'check':
                code = k.split('.')[-1]
                v = checks.get(code, (f['options'] or [None])[0])
            elif f['required'] or k in fill_optional or (f['kind'] == 'date' and k == '_date'):
                v = g.value(f)
            elif any(rk in vals and (rv is None or vals[rk] == rv) for rk, rv in (f.get('req_if') or [])):
                v = g.value(f)
            else:
                v = None
            if v is None or v == '':
                continue
            vals[k] = v
            self._cell(sheet, k, i).value = v
        assert not values, f'{sheet}: 모르는 키 {list(values)}'
        # 기준일과 기록번호(엑셀 수식과 같은 규칙)
        code = s['code']
        if s['kind'] == 'act':
            d = vals['_date']
            self.dates[sheet].append(d)
            n = sum(1 for x in self.dates[sheet] if (x.year, x.month) == (d.year, d.month))
            return f'ACT-{self.code}-{d:%y%m}-{n:03d}'
        if s['kind'] == 'child':
            self.dates[sheet].append(None)
            return None
        src = DATE_SRC.get(code)
        if src is None:
            d = vals['_date']
        elif isinstance(src, tuple):
            d = vals.get(src[0]) or vals.get(src[1])
        else:
            d = vals[src]
        if isinstance(d, dt.datetime):
            d = d.date()
        self.dates[sheet].append(d)
        n = sum(1 for x in self.dates[sheet] if x == d)
        return f'{PREFIX[code]}-{self.code}-{d:%y%m%d}-{n:02d}'

    def child(self, sheet, parent_id, values):
        values = dict(values)
        values['_parent'] = parent_id
        return self.add(sheet, TODAY, values)

    def act(self, src_form, src_id, item, found, title, measure, level, owner, due, status,
            done=None, done_note=None, typ='자체', photo=None, decision=None, memo=None):
        v = {'srcForm': src_form, 'srcId': src_id, 'srcItem': item, '_date': found, 'title': title,
             'measure': measure, 'type': typ, 'level': level, 'owner': owner, 'due': due, 'status': status}
        if done:
            v.update(doneAt=done, doneNote=done_note or '조치 완료', photo=photo or '있음')
        if decision:
            v['decision'] = decision
        if memo:
            v['memo'] = memo
        v = {k: x for k, x in v.items() if x not in (None, '')}
        return self.add('조치대장', found, v)

    def save(self, path):
        self.wb.save(path)


# ───────────────────────── 사업장별 이야기 ─────────────────────────
F07_ITEMS = ['D01', 'D02', 'D03', 'D04', 'D19', 'D05', 'D06', 'D07', 'D08', 'D09', 'D10', 'D21', 'D20', 'D18',
             'D11', 'D12', 'D13', 'D14', 'D15', 'D16', 'D17']
F07_ISSUES = {  # 항목 → (내용, 조치, 위험수준)
    'D02': ('지하 2층 차로 바닥 물기(배수 불량)', '미끄럼 주의 표지 설치, 고객사 시설팀에 배수구 정비 요청', '보통'),
    'D03': ('비상계단 3층 조명 1개 소등', '고객사 시설팀에 교체 요청, 임시 랜턴 비치', '보통'),
    'D05': ('방재실 멀티탭 덮개 파손', '파손 멀티탭 사용 중지, 새 제품으로 교체', '높음'),
    'D09': ('B구역 소화기 압력 게이지 미달', '고객사에 소화기 교체 요청, 인근 소화기 위치 공지', '보통'),
    'D11': ('경광봉 2개 점등 불량', '배터리 교체, 예비 경광봉 지급', '낮음'),
    'D12': ('무전기 1대 송신 불량', '예비 무전기로 교체, 수리 의뢰', '보통'),
    'D18': ('휴게실 정수기 필터 교체 기한 지남', '고객사에 필터 교체 요청', '낮음'),
}


def fill_daily(sb: SiteBook, start, end, shifts, skips, issue_days, people):
    """F07 일일점검: 날마다 근무조마다 1건. skips: 빠뜨린 (날짜, 근무조 순번). issue_days: {(날짜, 근무조 순번): 항목코드}."""
    sheet = MAIN['F07']
    out = []
    d = start
    while d <= end:
        for si, sh in enumerate(shifts):
            if (d, si) in skips:
                continue
            checks = {}
            if d.weekday() >= 5:
                checks['D16'] = '해당없음'
            checks['D17'] = '해당없음'
            issue = issue_days.get((d, si))
            if issue:
                checks[issue] = '불량' if F07_ISSUES[issue][2] == '높음' else '주의'
            elif sb.r.random() < 0.04:
                checks[sb.r.choice(['D02', 'D11', 'D18'])] = '주의'
            att = people + sb.r.choice([0, 0, -1])
            night = si == 1
            vals = {
                '_date': d, '_shift': sh, '_author': sb.r.choice(NAMES[:6]),
                'checkTime': dt.time(21, 10) if night else dt.time(8, 40),
                'attend': att, 'healthChecked': att, 'healthIssue': 0, 'outdoorCount': 1 if night else 2,
                'weather': sb.r.choice(['맑음', '맑음', '구름 많음', '흐림']), 'tempAir': sb.r.choice([-3, -1, 1, 2, 4, 6]),
                'alert': '없음', 'heatStage': '31℃ 미만', 'tbmTarget': att, 'tbmAttend': att,
                'tbmTopic': sb.r.choice(['결빙 구간 미끄럼 주의', '야간 순찰 2인 1조', '전열기 사용 수칙', '차량 유도 위치 확인']),
                'nightSolo': 1 if night else 0, 'welfareChecks': 2 if night else 0, 'noReply': 0,
                'accidentCount': 0, 'nearMissCount': 0, 'specialWork': '없음', 'newHazard': '없음',
                'handoverTo': sb.r.choice(NAMES[6:12]), 'handoverAt': dt.time(8, 55) if night else dt.time(18, 55),
            }
            bad = [k for k, v in checks.items() if v in ('주의', '불량')]
            if bad:
                vals['sec_items._note'] = '; '.join(f'{k}: {F07_ISSUES[k][0]} — {F07_ISSUES[k][1]}' for k in bad)
            rid = sb.add(sheet, d, vals, checks)
            out.append((d, si, rid, bad))
        d += dt.timedelta(days=1)
    return out


def risk_assessment(sb, date, kind, jobs, people):
    sheet = MAIN['F01']
    rid = sb.add(sheet, date, {
        'evalType': kind, 'evalDate': date, 'method': '빈도·강도법(3×3)', 'targetJobs': ', '.join(jobs),
        'planDate': date - dt.timedelta(days=14), 'ruleOk': '예', 'staffEdu': '예',
        'part1Date': date - dt.timedelta(days=10), 'part1People': people,
        'part2Date': date - dt.timedelta(days=5), 'part2People': people,
        'part3Date': date, 'part3People': people, 'postDate': date + dt.timedelta(days=2),
        'postPlace': '방재실 게시판', 'shareTarget': 12, 'shareDone': 12,
    })
    tasks = [('보안', '작업실시', '출입 통제·검문'), ('보안', '작업실시', '도보 순찰'), ('주차', '작업실시', '주차 관제·차량 유도'),
             ('미화', '작업실시', '청소·분리수거')]
    for job, step, task in tasks:
        if job in jobs:
            sb.child('F01-1 평가대상작업', rid, {'tJob': job, 'tStep': step, 'tTask': task})
    hz = [('보안', '넘어짐(미끄러짐·걸림 포함)', '야간 순찰 중 결빙·물기 구간에서 미끄러짐', '미끄럼 주의 표지, 순찰로 조명 확보', '2', '2',
           '결빙 구간 제설제 비치, 미끄럼 방지 덧신 지급'),
          ('주차', '부딪힘', '차량 유도 중 후진·출차 차량에 부딪힘', '반사조끼·경광봉 착용', '2', '3', '유도 위치를 안전지대로 지정·바닥 표시'),
          ('보안', '폭력행위(고객·방문객 등)', '출입 제지 중 방문객 폭언·폭행', '2인 대응, 비상벨', '1', '2', 'CCTV 확인 절차, 고객응대 보호교육'),
          ('미화', '넘어짐(미끄러짐·걸림 포함)', '물청소 후 젖은 바닥에서 미끄러짐', '청소 중 표지 설치', '2', '2', '미끄럼 방지 장화 지급')]
    for job, acc, hazard, cur, fq, sv, measure in hz:
        if job in jobs:
            sb.child('F01-2 위험요인', rid, {'step': '작업실시', 'job': job, 'accType': acc, 'hazard': hazard,
                                           'current': cur, 'freq': fq, 'sev': sv, 'measure': measure,
                                           'freqAfter': '1', 'sevAfter': sv, 'owner': '소장'})
    return rid


def build_site(tpl, out_dir, code, name, client, manager, phone, shifts, seed, story):
    sb = SiteBook(tpl, code, seed)
    sb.setup(name, client, manager, phone, shifts, 2026)
    story(sb)
    fn = os.path.join(out_dir, f'{code}_{name.replace(" ", "")}.xlsx')
    sb.save(fn)
    return fn


def story_s001(sb):
    F = lambda c: MAIN[c]
    daily = fill_daily(sb, dt.date(2026, 11, 1), TODAY - dt.timedelta(days=1), ['주간', '야간'], set(),
                       {(dt.date(2026, 11, 12), 1): 'D05', (dt.date(2026, 12, 3), 0): 'D03',
                        (dt.date(2026, 12, 15), 1): 'D12'}, 6)
    for d, si, rid, bad in daily:
        for k in bad:
            if k not in F07_ISSUES:
                continue
            what, how, lv = F07_ISSUES[k]
            due = d + dt.timedelta(days={'높음': 1, '보통': 7, '낮음': 30}[lv])
            if d < dt.date(2026, 12, 10):
                sb.act('F07 일일점검', rid, k, d, what, how, lv, '김민수', due, '완료',
                       done=min(due, d + dt.timedelta(days=1)), done_note='교체·정비 완료 확인')
            else:
                sb.act('F07 일일점검', rid, k, d, what, how, lv, '김민수', due, '조치중')
    ra = risk_assessment(sb, dt.date(2026, 3, 16), '정기', ['보안', '주차'], '김민수, 이서연, 박준호, 최지은')
    sb.add(F('F01B'), dt.date(2026, 3, 9), {
        'meetName': '2026년 정기 위험성평가 근로자 참여 회의', 'meetPurpose': '① 기준수립', 'meetDate': dt.date(2026, 3, 9),
        'startTime': dt.time(14, 0), 'endTime': dt.time(15, 0), 'place': '방재실 회의실', 'host': '김민수',
        'attendees': '김민수, 이서연, 박준호, 최지은, 정성훈', 'raRef': ra})
    v1 = sb.add(F('F02'), dt.date(2026, 11, 20), {
        'kind': '아차사고', 'channel': '담당자 대리 입력(구두·전화·메신저)', 'anon': '실명', 'consent': '동의함',
        'reporter': '박준호', 'foundAt': dt.datetime(2026, 11, 20, 22, 30), 'place': '지하 2층 주차장 B구역',
        'content': '야간 순찰 중 주차장 경사로 결빙 구간에서 미끄러질 뻔함', 'potentialType': '넘어짐(미끄러짐·걸림 포함)',
        'agent': '바닥·통로·계단', 'immediate': '결빙 구간에 라바콘 설치, 제설제 살포', 'proposal': '경사로 열선 또는 미끄럼 방지 매트 설치',
        'mgr': '김민수', 'mgrAt': dt.date(2026, 11, 21), 'verify': '사실 확인', 'freq': '2', 'sev': '2',
        'mgrOpinion': '동절기 반복 위험. 고객사에 미끄럼 방지 매트 설치 요청', 'decision': '채택', 'decider': '김민수',
        'decidedAt': dt.date(2026, 11, 21), 'raLink': '기존 평가에 반영(보완)', 'replyAt': dt.date(2026, 11, 22),
        'replyHow': 'TBM·조회 공지', 'replyText': '고객사에 매트 설치를 요청했고, 설치 전까지 제설제를 수시로 뿌립니다.',
        'closeType': '고객사 이관 종결', 'closeDate': dt.date(2026, 11, 25), 'closer': '김민수'})
    sb.act('F02 소통센터', v1, '아차사고', dt.date(2026, 11, 21), '주차장 경사로 결빙(미끄럼 위험)',
           '고객사에 미끄럼 방지 매트 설치 요청, 설치 전 제설제 수시 살포', '보통', '김민수', dt.date(2026, 11, 28), '고객사 이관',
           typ='고객사 협조 요청', memo='고객사 시설팀 12월 중 설치 예정')
    v2 = sb.add(F('F02'), dt.date(2026, 12, 8), {
        'kind': '개선 제안', 'channel': '본인 직접 입력', 'anon': '익명', 'foundAt': dt.datetime(2026, 12, 8, 10, 0),
        'place': '1층 로비 안내데스크', 'content': '안내데스크 의자가 낡아 장시간 앉으면 허리가 아픔', 'proposal': '등받이 있는 의자로 교체',
        'effect': '근골격계 부담 감소', 'cost': '10만~50만 원', 'mgr': '김민수', 'mgrAt': dt.date(2026, 12, 9),
        'verify': '사실 확인', 'freq': '2', 'sev': '1', 'mgrOpinion': '본사 구매 요청', 'decision': '채택', 'decider': '김민수',
        'decidedAt': dt.date(2026, 12, 9), 'raLink': '해당없음', 'replyAt': dt.date(2026, 12, 10), 'replyHow': '게시판 공지',
        'replyText': '의자 2개 구매를 본사에 요청했습니다.', 'closeType': '개선 완료', 'closeDate': dt.date(2026, 12, 18),
        'closer': '김민수'})
    sb.act('F02 소통센터', v2, '개선 제안', dt.date(2026, 12, 9), '안내데스크 의자 노후(허리 통증)', '등받이 의자 2개 구매',
           '낮음', '김민수', dt.date(2027, 1, 8), '완료', done=dt.date(2026, 12, 18), done_note='의자 2개 교체', typ='구매',
           decision='채택')
    sw = sb.add(F('F10'), dt.date(2026, 11, 27), {
        'swType': '제52조 근로자 작업중지·대피', 'exerciser': '박준호', 'exerciserJob': '보안', 'reporterRole': '행사자 본인',
        'supervisor': '김민수', 'place': '옥상 기계실 앞', 'stoppedTask': '옥상 순찰',
        'hazardTypes': '폭염·한파·태풍 속 옥외근무', 'situation': '강풍 특보 중 옥상 순찰 지시. 난간 근처 자재가 날리는 상황',
        'evacState': '행사자 대피 완료', 'injured': '없음', 'actControl': '예', 'hazardAt': dt.datetime(2026, 11, 27, 15, 10),
        'stopAt': dt.datetime(2026, 11, 27, 15, 12), 'reportAt': dt.datetime(2026, 11, 27, 15, 15), 'reportHow': '무전',
        'reportTo': '관리감독자(조장·반장), 소장(현장책임자)', 'actionAt': dt.datetime(2026, 11, 27, 15, 40),
        'actionBy': '김민수', 'actionDetail': '옥상 출입 통제, 강풍 해제 때까지 옥상 순찰을 CCTV 확인으로 대체',
        'resumeType': '재개 — 일반위험(관리감독자 현장 확인)', 'resumeAt': dt.datetime(2026, 11, 28, 9, 0), 'approver': '김민수',
        'resumeBasis': '위험요인 제거 확인', 'explained': '예', 'consent': '동의'})
    sb.act('F10 작업중지', sw, '대책', dt.date(2026, 11, 27), '강풍 때 옥상 순찰 기준 없음',
           '기상특보(강풍) 때 옥상 순찰을 CCTV 확인으로 대체하는 기준을 근무수칙에 추가', '보통', '김민수', dt.date(2026, 12, 4),
           '완료', done=dt.date(2026, 12, 2), done_note='근무수칙 개정·TBM 전파')
    for d, title, course, hrs, n in [(dt.date(2026, 11, 14), '11월 정기 안전보건교육', '정기교육-근로자', 2, 12),
                                    (dt.date(2026, 12, 12), '동절기 안전·한랭질환 예방교육', '정기교육-근로자', 2, 12)]:
        sb.add(F('N1'), d, {
            'planType': '사전 계획', 'course': course, 'eduTitle': title, 'planDate': d, 'planHours': hrs,
            'targetScope': '전 근무자', 'targetCount': n, 'eduDate': d, 'startTime': dt.time(14, 0),
            'endTime': dt.time(14 + hrs, 0), 'place': '방재실 회의실', 'method': '집체 교육(대면)',
            'deskChair': '책상·의자 있음', 'instructor': '김민수', 'instructorQual': '관리감독자',
            'instructorRelated': '해당 작업을 맡거나 잘 앎', 'materialName': '본사 배포 동절기 안전교육 자료',
            'content': '결빙 구간 보행 요령, 한랭질환 증상과 응급조치, 전열기 화재 예방', 'countAs': '근로자 정기교육 시간',
            'attendees': ', '.join(NAMES[:n - 1]), 'absentees': NAMES[12]})
    sb.add(F('N4'), dt.date(2026, 12, 5), {
        '_date': dt.date(2026, 12, 5), 'quarter': '4분기', 'inspType': '분기 정기점검', 'inspectorType': '본사 점검',
        'siteChief': '김민수', 'siteAge': '1년 이상', 'headcount': 12, 'hecTarget': '대상',
        'lastHecDate': dt.date(2026, 6, 10), 'nextHecDate': dt.date(2027, 6, 10), 'interviewN': 4, 'awarePolicy': 4,
        'awareStop': 4, 'awareVoice': 3, 'eduMissing': 0, 'newHires': 1, 'newHireMissing': 0, 'healthMissing': 0,
        'ppeUnsigned': 0, 'voice1y': 9, 'overdueActs': 0, 'ptwCount': 2, 'ptwLate': 0, 'naFacility': '모두 없음',
        'd1Route': '로비, 지하 주차장, 방재실, 옥상', 'prevCount': 0, 'opinion': '근로자 인지도 양호. 동절기 결빙 대책 보완 필요',
        'focusNext': '결빙 구간 관리, 신규자 교육', 'shareAt': dt.datetime(2026, 12, 5, 16, 0), 'shareHow': '현장에서 대면 설명'})
    sb.add(F('F08B'), dt.date(2026, 12, 10), {'_date': dt.date(2026, 12, 10), 'machineHeld': '없음', 'certPpeHeld': '있음'})
    sb.add(F('F10B'), dt.date(2026, 12, 8), {
        '_date': dt.date(2026, 12, 8), 'half': '하반기', 'periodFrom': dt.date(2026, 7, 1), 'periodTo': dt.date(2026, 12, 31),
        'inspectorType': '현장 자체점검(관리감독자)', 'supervisor': '김민수', 'interviewN': 4, 'awareN': 4, 'swCount': 1,
        'swResumed': 1, 'opinion': '작업중지권 행사 1건, 불이익 없음 확인'})
    sb.add(F('F09'), dt.date(2026, 11, 1), {
        'reportMonth': dt.date(2026, 11, 1), 'reviewer': '김민수', 'headcount': 12, 'workHours': 2496, 'newcomers': 1,
        'newcomersTrained': 1, 'victims': 0, 'abuseCount': 0, 'noMissing': '예', 'ptwTargetWork': '있음 — 모두 사전작업 허가서(N3)를 발행함',
        'msdsTarget': 0, 'msdsHave': 0, 'healthTarget': 0, 'healthDone': 0, 'mcTarget': 0, 'mcInspDue': 0, 'mcInspDone': 0,
        'focusDate': dt.date(2026, 11, 25), 'focusInspectors': '김민수, 이서연', 'hqRequestYn': '없음',
        'nextPlan': '동절기 결빙 구간 관리, 12월 정기교육'})
    for d, wt, loc, what in [(dt.datetime(2026, 11, 18, 10, 0), '고소·사다리', '1층 로비 천장', '로비 천장 조명 교체(이동식 사다리)'),
                             (dt.datetime(2026, 12, 11, 13, 0), '전기', '지하 1층 전기실 앞', '방재실 분전반 차단기 교체')]:
        sb.add(F('N3'), d.date(), {
            'workTypes': wt, 'planStart': d, 'planEnd': d + dt.timedelta(hours=2), 'location': loc, 'content': what,
            'clientPermit': '고객사 허가 받음', 'workPlan': '대상 아님', 'workers': '박준호, 정성훈', 'supervisor': '김민수',
            'decision': '허가', 'actualStart': d + dt.timedelta(minutes=10), 'tbmAt': d,
            'raShared': '위험성평가 결과(위험요인·감소대책)를 전달함', 'tbmContent': '작업 순서, 2인 1조, 보호구 착용 확인',
            'actualEnd': d + dt.timedelta(hours=1, minutes=40), 'overrun': '예정 종료 전에 끝남', 'incident': '없음'})
    for d, kind, person, item, unit, why in [(dt.date(2026, 11, 3), '지급', '임도현', '안전화', '켤레', '신규 배치'),
                                             (dt.date(2026, 11, 3), '지급', '임도현', '반사조끼', '벌', '신규 배치'),
                                             (dt.date(2026, 12, 1), '교체', '박준호', '경광봉', '개', '파손·노후')]:
        sb.add(MAIN['F08A'], d, {
            'txnDate': d, 'issuer': '김민수', 'recipients': person, 'kind': kind, 'person': person, 'name': item,
            'qty': 1, 'unit': unit, 'reason': why, 'cert': 'KC 표시 확인', 'guide': '예'})


def story_s002(sb):
    F = lambda c: MAIN[c]
    daily = fill_daily(sb, dt.date(2026, 11, 1), TODAY - dt.timedelta(days=1), ['주간', '야간'],
                       {(dt.date(2026, 11, 8), 1), (dt.date(2026, 12, 10), 1)},
                       {(dt.date(2026, 11, 25), 0): 'D02', (dt.date(2026, 12, 16), 0): 'D09',
                        (dt.date(2026, 12, 18), 1): 'D11'}, 8)
    for d, si, rid, bad in daily:
        for k in bad:
            if k not in F07_ISSUES:
                continue
            what, how, lv = F07_ISSUES[k]
            due = d + dt.timedelta(days={'높음': 1, '보통': 7, '낮음': 30}[lv])
            if k == 'D02' and d == dt.date(2026, 11, 25):
                sb.act('F07 일일점검', rid, k, d, what, how, lv, '홍재석', due, '조치중', typ='고객사 협조 요청',
                       memo='고객사 회신 대기')
            elif d < dt.date(2026, 12, 10):
                sb.act('F07 일일점검', rid, k, d, what, how, lv, '홍재석', due, '완료',
                       done=min(due, d + dt.timedelta(days=2)), done_note='조치 완료 확인')
            else:
                sb.act('F07 일일점검', rid, k, d, what, how, lv, '홍재석', due, '등록')
    risk_assessment(sb, dt.date(2026, 1, 9), '정기', ['보안', '안내', '주차'], '홍재석, 문가영, 신동욱')
    acc = sb.add(F('F04'), dt.date(2026, 12, 4), {
        'kind': '아차사고', 'occurredAt': dt.datetime(2026, 12, 4, 19, 20), 'knownAt': dt.datetime(2026, 12, 4, 19, 25),
        'reportedAt': dt.datetime(2026, 12, 4, 20, 0), 'delayed': '기한 내 보고', 'place': '정문 차량 출입구',
        'area': '주차장·차로', 'job': '주차', 'task': '주차 관제·차량 유도', 'accType': '부딪힘', 'agent': '차량·차단기',
        'injured': '부상 없음', 'firstAid': '차량 정지 유도 후 출입구 통제', 'client': '통보함',
        'clientAt': dt.datetime(2026, 12, 4, 20, 10), 'clientWho': '시설팀장',
        'overview': '퇴근 시간 출차 차량이 차단기 개방 전에 진입해 유도자 옆을 스치듯 지나감',
        'detail': '유도자가 차단기 옆 차로 쪽에 서 있었고, 운전자는 차단기가 열리는 것으로 착각해 가속함',
        'causeAct': '기타', 'causeCond': '기타', 'causeMgmt': '기타', 'causeNote': '유도 위치가 차로와 너무 가까움',
        'raCovered': '있었음(대책 이행 중 발생)', 'raNeed': '대상 아님(휴업 없는 경미 사고·아차사고)', 'edu': 'TBM·조회로 전파함',
        'ksForm': '대상 아님', 'closeDate': dt.date(2026, 12, 11), 'closeNote': '유도 위치를 안전지대로 옮기고 바닥 표시함'})
    sb.act('F04 재해사고', acc, '재발방지대책', dt.date(2026, 12, 5), '출구 차량 유도 위치가 차로와 가까움',
           '유도자 위치를 안전지대로 옮기고 바닥에 표시, 고객사에 과속방지턱 설치 요청', '높음', '홍재석', dt.date(2026, 12, 6),
           '완료', done=dt.date(2026, 12, 6), done_note='바닥 표시 완료, 과속방지턱은 고객사 이관')
    sb.act('F04 재해사고', acc, '재발방지대책', dt.date(2026, 12, 5), '출구 과속방지턱 없음', '고객사에 과속방지턱 설치 요청',
           '보통', '홍재석', dt.date(2026, 12, 12), '조치중', typ='고객사 협조 요청')
    sb.add(F('F02'), dt.date(2026, 12, 2), {
        'kind': '위험요인 발굴', 'channel': '회의', 'anon': '익명', 'foundAt': dt.datetime(2026, 12, 2, 9, 30),
        'place': '외곽 순찰로(동측)', 'content': '동측 순찰로 가로등 2개가 꺼져 야간에 어두움', 'mgr': '홍재석',
        'mgrAt': dt.date(2026, 12, 3), 'verify': '사실 확인', 'freq': '2', 'sev': '2', 'mgrOpinion': '고객사 시설팀 요청',
        'decision': '채택', 'decider': '홍재석', 'decidedAt': dt.date(2026, 12, 3), 'raLink': '해당없음',
        'replyAt': dt.date(2026, 12, 4), 'replyHow': 'TBM·조회 공지', 'replyText': '고객사에 가로등 수리를 요청했습니다.',
        'closeType': '고객사 이관 종결', 'closeDate': dt.date(2026, 12, 4), 'closer': '홍재석'})
    sb.add(F('N2'), dt.date(2026, 11, 20), {
        'drillTitle': '하반기 화재 대피 훈련', 'scenario': '화재', 'drillType': '고객사 합동', 'drillMode': '실제 행동 훈련',
        'partner': '고객사 방재팀', 'planDate': dt.date(2026, 11, 20), 'planPlace': '본관 전층', 'leader': '홍재석',
        'targetScope': '전 근무자', 'goal': '화재 발견 후 5분 안에 전파·대피 완료', 'targetCount': 16,
        'repeatCheck': '직전 2회와 다른 시나리오', 'drillDate': dt.date(2026, 11, 20), 'place': '본관 전층',
        'participants': ', '.join(NAMES[:14]), 'goalMet': '목표 달성', 'debrief': '훈련 직후 강평함',
        'planRevise': '개정 불필요', 'goodPoints': '초기 전파가 2분 안에 이루어짐', 'weakPoints': '야간조 일부 집결지 혼동',
        'nextScenario': '정전·승강기 갇힘'})
    sb.add(F('N1'), dt.date(2026, 12, 3), {
        'planType': '사전 계획', 'course': '정기교육-근로자', 'eduTitle': '12월 정기 안전보건교육', 'planDate': dt.date(2026, 12, 3),
        'planHours': 2, 'targetScope': '전 근무자', 'targetCount': 16, 'eduDate': dt.date(2026, 12, 3),
        'startTime': dt.time(10, 0), 'endTime': dt.time(12, 0), 'place': '지하 1층 교육장', 'method': '집체 교육(대면)',
        'deskChair': '책상·의자 있음', 'instructor': '홍재석', 'instructorQual': '관리감독자',
        'instructorRelated': '해당 작업을 맡거나 잘 앎', 'materialName': '본사 배포 정기교육 자료',
        'content': '차량 유도 수칙, 아차사고 사례 공유', 'countAs': '근로자 정기교육 시간', 'attendees': ', '.join(NAMES[:15]),
        'absentees': NAMES[15]})
    sb.add(F('N4'), dt.date(2026, 12, 12), {
        '_date': dt.date(2026, 12, 12), 'quarter': '4분기', 'inspType': '분기 정기점검', 'inspectorType': '소장 자체점검',
        'siteChief': '홍재석', 'siteAge': '1년 이상', 'headcount': 16, 'hecTarget': '대상 아님(자체 점검으로 활용)',
        'interviewN': 4, 'awarePolicy': 3, 'awareStop': 4, 'awareVoice': 4, 'eduMissing': 1, 'newHires': 0,
        'newHireMissing': 0, 'healthMissing': 0, 'ppeUnsigned': 1, 'voice1y': 5, 'overdueActs': 1, 'ptwCount': 0,
        'ptwLate': 0, 'naFacility': '모두 없음', 'd1Route': '정문, 주차장, 외곽 순찰로', 'prevCount': 0,
        'opinion': '차량 유도 위치 개선 확인. 보호구 수령 서명 1건 누락', 'focusNext': '보호구 지급 서명 관리',
        'shareAt': dt.datetime(2026, 12, 12, 17, 0), 'shareHow': '현장에서 대면 설명'})
    sb.add(F('F09'), dt.date(2026, 11, 1), {
        'reportMonth': dt.date(2026, 11, 1), 'reviewer': '홍재석', 'headcount': 16, 'workHours': 3328, 'newcomers': 0,
        'newcomersTrained': 0, 'victims': 0, 'abuseCount': 1, 'noMissing': '예', 'ptwTargetWork': '없음',
        'msdsTarget': 2, 'msdsHave': 2, 'healthTarget': 3, 'healthDone': 3, 'mcTarget': 0, 'mcInspDue': 0,
        'mcInspDone': 0, 'focusDate': dt.date(2026, 11, 26), 'focusInspectors': '홍재석, 문가영', 'hqRequestYn': '없음',
        'nextPlan': '차량 유도 위치 개선, 동절기 교육'})
    for it, qty, res, issue in [('경광봉', 6, '양호', None), ('휴대용 조명(랜턴·헤드랜턴)', 4, '양호', None),
                                ('무전기', 8, '이상', '1대 송신 불량')]:
        v = {'_date': dt.date(2026, 12, 1), 'checkKind': '정기 정밀 점검', 'checkPlace': '방재실', 'name': it, 'qty': qty,
             'result': res}
        if issue:
            v.update(issue=issue, stopUse='예', action='예비 무전기로 교체, 수리 의뢰', level='보통', owner='홍재석',
                     due=dt.date(2026, 12, 8))
        sb.add(MAIN['F08C'], dt.date(2026, 12, 1), v)


def story_s003(sb):
    F = lambda c: MAIN[c]
    skips = {(dt.date(2026, 11, d), s) for d, s in ((7, 1), (8, 0), (8, 1), (22, 1))}
    skips |= {(dt.date(2026, 12, d), s) for d, s in ((5, 1), (6, 0), (6, 1), (12, 1), (13, 0), (13, 1), (19, 1))}
    fill_daily(sb, dt.date(2026, 11, 1), TODAY - dt.timedelta(days=1), ['주간', '야간'], skips, {}, 5)
    risk_assessment(sb, dt.date(2025, 12, 1), '정기', ['보안', '미화'], '배수연, 유하은, 서지원')
    acc = sb.add(F('F04'), dt.date(2026, 11, 18), {
        'kind': '재해', 'serious': '해당없음', 'occurredAt': dt.datetime(2026, 11, 18, 7, 40),
        'knownAt': dt.datetime(2026, 11, 18, 7, 50), 'reportedAt': dt.datetime(2026, 11, 18, 9, 30),
        'delayed': '기한 내 보고', 'place': '지하 1층 하역장', 'area': '계단·복도', 'job': '미화', 'task': '청소·분리수거',
        'accType': '넘어짐(미끄러짐·걸림 포함)', 'agent': '바닥·통로·계단', 'injured': '부상 있음', 'injuredCount': 1,
        'injurySeverity': '휴업 3일 이상 예상(산업재해조사표 대상)', 'hospital': '동료·자차 이송',
        'firstAid': '냉찜질 후 병원 이송', 'client': '통보함', 'clientAt': dt.datetime(2026, 11, 18, 10, 0),
        'clientWho': '관리소장', 'overview': '물청소 직후 젖은 바닥에서 미끄러져 손목 골절',
        'detail': '하역장 물청소를 마치고 분리수거함을 옮기다 젖은 경사면에서 넘어짐',
        'causeAct': '기타', 'causeCond': '기타', 'causeMgmt': '기타', 'causeNote': '물청소 후 건조 전 통행, 미끄럼 방지 신발 미지급',
        'raCovered': '없었음(평가 누락)', 'raNeed': '요청함', 'edu': 'TBM·조회로 전파함', 'lossPlan': '산재 요양',
        'ksForm': '대상(사망·휴업 3일 이상)', 'ksFormDate': dt.date(2026, 12, 1), 'closeDate': dt.date(2026, 12, 10),
        'closeNote': '미끄럼 방지 장화 지급, 물청소 시간 조정'})
    sb.child('F04-1 재해자', acc, {'vperson': '유하은', 'vjob': '미화', 'vrank': '사원', 'vlossDays': 28})
    sb.act('F04 재해사고', acc, '재발방지대책', dt.date(2026, 11, 19), '물청소 후 젖은 바닥 통행',
           '물청소를 이용자 적은 시간으로 옮기고, 청소 중 통행 차단 표지 설치', '높음', '배수연', dt.date(2026, 11, 20),
           '완료', done=dt.date(2026, 11, 20), done_note='청소 시간 22시 이후로 변경')
    sb.act('F04 재해사고', acc, '재발방지대책', dt.date(2026, 11, 19), '미화원 미끄럼 방지 장화 없음',
           '미끄럼 방지 장화 6켤레 구매·지급', '보통', '배수연', dt.date(2026, 11, 26), '조치중', typ='구매',
           memo='본사 구매 승인 대기')
    sb.act('F04 재해사고', acc, '수시 위험성평가', dt.date(2026, 11, 19), '미화 작업 위험성평가 누락',
           '미화 직무 수시 위험성평가 실시', '보통', '배수연', dt.date(2026, 12, 10), '등록')
    vio = sb.add(F('F05'), dt.date(2026, 12, 2), {
        'occurredAt': dt.datetime(2026, 12, 2, 11, 0), 'detector': '고객사 안전관리자·감시자', 'place': '정문 차량 출입구',
        'job': '보안', 'task': '주차 관제·차량 유도', 'supervisor': '배수연', 'violators': '서지원',
        'vtype': '보호구 미착용·부적정(안전모·안전화·반사조끼·장갑 등)', 'detail': '차량 유도 중 반사조끼 미착용',
        'clientAction': '구두 지적·현장지도', 'response': '즉시 반사조끼 착용', 'immediate': '즉시 시정함', 'injury': '없음',
        'cause': '알았으나 지키지 않음', 'stmtHow': '종이 확인서 서명·보관', 'eduDone': '실시함', 'eduHow': '개별 교육',
        'eduDate': dt.date(2026, 12, 2), 'eduBy': '배수연', 'clientReply': '회신함', 'clientReplyAt': dt.date(2026, 12, 3)})
    sb.act('F05 수칙위반', vio, '시정조치', dt.date(2026, 12, 2), '차량 유도 중 반사조끼 미착용',
           '근무 교대 때 보호구 착용 상호 확인 절차 추가', '보통', '배수연', dt.date(2026, 12, 9), '등록')
    sb.add(F('F03'), dt.date(2026, 11, 22), {
        '_date': dt.date(2026, 11, 22), 'kind': '수시', 'reason': '산업재해 발생(휴업 이상)', 'wishMethod': '본사 판단 요청',
        'triggerRef': acc, 'wishFrom': dt.date(2026, 12, 1), 'wishTo': dt.date(2026, 12, 10),
        'desc': '하역장 미끄러짐 재해(휴업 4주) 후 미화 직무 위험성평가가 없어 수시 평가를 요청합니다.',
        'jobs': '미화', 'nCln': 6})


HQ_SITES = [('S001', '강남 A빌딩', 'A자산운용', 2, '운영', '예', '예', dt.date(2027, 6, 10), '김민수', '010-0000-0001'),
            ('S002', '판교 B센터', 'B테크', 2, '운영', '예', '아니오', None, '홍재석', '010-0000-0002'),
            ('S003', '부산 C타워', 'C리츠', 2, '운영', '아니오', '아니오', None, '배수연', '010-0000-0003')]


def prepare_hq(path):
    """본사 파일 예시: 사업장 시트에 예시 사업장 3곳을 적고 기준 월을 2026-12로 둔다."""
    wb = load_workbook(os.path.join(DIST, 'HDS_안전장부_본사취합.xlsx'), rich_text=True)
    ws = wb['사업장']
    for i, row in enumerate(HQ_SITES):
        for j, v in enumerate(row):
            if v is not None:
                ws.cell(row=5 + i, column=1 + j, value=v)
    wb['시작']['C6'] = dt.date(2026, 12, 1)
    wb.save(path)


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DIST, '예시')
    site_dir = os.path.join(out_dir, '사업장 파일')
    os.makedirs(site_dir, exist_ok=True)
    tpl = os.path.join(DIST, 'HDS_안전장부_사업장용.xlsx')
    sites = [('S001', '강남 A빌딩', 'A자산운용', '김민수', '010-0000-0001', ['주간', '야간'], 1, story_s001),
             ('S002', '판교 B센터', 'B테크', '홍재석', '010-0000-0002', ['주간', '야간'], 2, story_s002),
             ('S003', '부산 C타워', 'C리츠', '배수연', '010-0000-0003', ['주간', '야간'], 3, story_s003)]
    for code, name, client, mgr, phone, shifts, seed, story in sites:
        print(build_site(tpl, site_dir, code, name, client, mgr, phone, shifts, seed, story))
    hq = os.path.join(out_dir, 'HDS_안전장부_본사취합_예시.xlsx')
    prepare_hq(hq)
    print(hq)


if __name__ == '__main__':
    main()
