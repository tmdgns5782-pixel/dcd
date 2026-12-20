#!/usr/bin/env python3
"""HDS 안전장부 엑셀판 생성기.

src/forms.json(앱의 양식 정의 18종)을 읽어 두 파일을 만든다.
  dist/HDS_안전장부_사업장용.xlsx  사업장이 1년 동안 쓰는 장부(양식 = 시트, 기록 = 줄 또는 열)
  dist/HDS_안전장부_본사취합.xlsx  사업장 파일을 모아 읽어 들이는 본사 파일(제출 현황·조치 현황·월별 요약)
  dist/본사취합_매크로.bas          본사 파일에 한 번 넣는 취합 매크로(ASCII, 한글은 \\u 이스케이프)
그리고 dist/layout.json(시트·칸 위치표)을 남겨 예시 데이터 생성과 시험에 쓴다.

사용: python3 build.py
"""
import json
import os
import re
import datetime as dt
from dataclasses import dataclass, field
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.comments import Comment
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.workbook.properties import CalcProperties
from openpyxl.worksheet.hyperlink import Hyperlink

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'src', 'forms.json')
DIST = os.path.join(HERE, 'dist')
BOOK_VERSION = '1.0'

# ───────────────────────── 모양 ─────────────────────────
FONT = '맑은 고딕'
NAVY, INK, MUTED, LINE = '223189', '14183C', '6B7080', 'D5D9E6'
F_BASE = Font(name=FONT, size=10, color=INK)
F_HINT = Font(name=FONT, size=9, color=MUTED)
F_HEAD = Font(name=FONT, size=10, bold=True, color='FFFFFF')
F_SEC = Font(name=FONT, size=10, bold=True, color=NAVY)
F_TITLE = Font(name=FONT, size=16, bold=True, color=NAVY)
F_SUB = Font(name=FONT, size=10, color=MUTED)
F_LINK = Font(name=FONT, size=10, color='2F4AC0', underline='single')
F_CALC = Font(name=FONT, size=10, color='3D4260')
FILL_HEAD = PatternFill('solid', fgColor=NAVY)
FILL_SEC = PatternFill('solid', fgColor='E8EBF7')
FILL_CALC = PatternFill('solid', fgColor='F1F2F6')
FILL_INPUT = PatternFill('solid', fgColor='FFF7D6')
FILL_GROUP = PatternFill('solid', fgColor='DDE2F3')
THIN = Side(style='thin', color=LINE)
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical='top')
WRAP_C = Alignment(wrap_text=True, vertical='center', horizontal='center')
CENTER = Alignment(horizontal='center', vertical='center')
TOP = Alignment(vertical='top')

# 조건부 서식 색
CF_HIDE = dict(fill=PatternFill('solid', fgColor='E6E7EC', bgColor='E6E7EC'), font=Font(color='9A9EB0'))
CF_REQ = dict(fill=PatternFill('solid', fgColor='FDE2DF', bgColor='FDE2DF'))
CF_BAD = dict(fill=PatternFill('solid', fgColor='F8C9C4', bgColor='F8C9C4'), font=Font(color='9B1C12', bold=True))
CF_WARN = dict(fill=PatternFill('solid', fgColor='FCE9C2', bgColor='FCE9C2'), font=Font(color='7A4A00'))
CF_GOOD = dict(fill=PatternFill('solid', fgColor='DDF1E5', bgColor='DDF1E5'), font=Font(color='0F5A35'))
CF_GREY = dict(font=Font(color='9A9EB0'))

TAB = {'checklist': '3D5AFE', 'incident': 'D42A1E', 'report': '223189', 'ledger': '187A4C',
       'plan': '7B4BB7', 'meeting': '5B6178', 'request': '5B6178'}

# ───────────────────────── 양식별 규칙 ─────────────────────────
SHEET = {  # 양식 시트 이름(31자 이내)
    'F01': 'F01 위험성평가', 'F01B': 'F01B 참여회의', 'F02': 'F02 소통센터', 'F03': 'F03 평가요청',
    'F04': 'F04 재해사고', 'F05': 'F05 수칙위반', 'F06': 'F06 폭염점검', 'F07': 'F07 일일점검',
    'F08A': 'F08A 보호구지급', 'F08B': 'F08B 보호구실사', 'F08C': 'F08C 장비점검', 'F09': 'F09 월간보고',
    'F10': 'F10 작업중지', 'F10B': 'F10B 중지권점검', 'N1': 'N1 안전교육', 'N2': 'N2 비상훈련',
    'N3': 'N3 작업허가', 'N4': 'N4 분기점검',
}
CHILD = {  # 하위 표 → 별도 시트(기록번호로 연결)
    ('F01', 'sec_tasks'): ('F01-1 평가대상작업', 120), ('F01', 'sec_hazards'): ('F01-2 위험요인', 400),
    ('F01B', 'sec_opinions'): ('F01B-1 근로자의견', 200),
    ('F04', 'sec_victims'): ('F04-1 재해자', 60), ('F04', 'sec_witness'): ('F04-2 진술', 60),
    ('F04', 'sec_timeline'): ('F04-3 진행경과', 200), ('F04', 'sec_return'): ('F04-4 복귀·근로손실', 60),
    ('F08B', 'sec_stock'): ('F08B-1 보유실사', 300), ('F08B', 'sec_machineInsp'): ('F08B-2 기계기구', 80),
    ('F09', 'sec_unchecked'): ('F09-1 미점검항목', 200), ('N1', 'sec_makeup'): ('N1-1 보충교육', 300),
    ('N2', 'sec_relay'): ('N2-1 전달교육', 200), ('N3', 'sec_checks'): ('N3-1 작업중점검', 300),
    ('N4', 'sec_d1'): ('N4-1 현장지적', 300), ('N4', 'sec_prev'): ('N4-2 직전지적', 200),
}
ACT_MERGE = {('F02', 'sec_measures'), ('F04', 'sec_measures'), ('F05', 'sec_corrective'),
             ('N2', 'sec_issues'), ('N3', 'sec_shortfall'), ('F10', 'sec_measures')}
LINEFORMS = {'F08A': 'sec_items', 'F08C': 'sec_checks'}   # 기록 1건 = 1줄(표 칸을 그대로 펼침)
ROWFORMS = {'F07'}                                  # 가로 대장(기록 1건 = 1줄)
CAP = {'F01': 12, 'F01B': 12, 'F02': 80, 'F03': 12, 'F04': 24, 'F05': 24, 'F06': 10, 'F07': 1500,
       'F08A': 400, 'F08B': 6, 'F08C': 400, 'F09': 12, 'F10': 12, 'F10B': 4, 'N1': 40, 'N2': 8,
       'N3': 80, 'N4': 6}
ACT_CAP = 1000
HQ_ACT_ROWS = 10000   # 본사 조치대장의 계산 칸(기한경과·본사 확인)을 미리 채워 두는 줄 수
DATE_SRC = {'F01': 'evalDate', 'F01B': 'meetDate', 'F02': 'foundAt', 'F04': 'occurredAt',
            'F05': 'occurredAt', 'F08A': 'txnDate', 'F09': 'reportMonth', 'F10': 'hazardAt',
            'N3': 'planStart', 'N1': ('eduDate', 'planDate'), 'N2': ('drillDate', 'planDate')}
DATE_LABEL = {'F03': '요청일', 'F06': '점검일', 'F07': '근무일', 'F08B': '실사일', 'F08C': '점검일',
              'F10B': '점검일', 'N4': '점검일'}
F07_SHORT = {
    'D01': '출입구·차단기 작동', 'D02': '순찰로·바닥 미끄럼·장애물', 'D03': '순찰로·계단 조명',
    'D04': '위험구역 출입금지·차단', 'D19': '취약 순찰구간 2인 순찰', 'D05': '콘센트·전선 상태',
    'D06': '분전반 닫힘·앞 공간', 'D07': '승인 없는 전열기구 없음', 'D08': '자리 비울 때 전열기 끔',
    'D09': '소화기 위치·압력', 'D10': '비상구·피난통로 확보', 'D21': 'AED·구급함·비상연락망',
    'D20': '폭언·폭행 대응·비상벨', 'D18': '휴게실·화장실·식수', 'D11': '경광봉·랜턴 상태',
    'D12': '무전기·비상벨 작동', 'D13': '보호구 착용·손상', 'D14': '주차 유도 위치 안전',
    'D15': '세제·약품 경고표지', 'D16': '베임방지 장갑 착용', 'D17': '사다리 점검·2인 1조',
}
FREQ_LABEL = {'daily': '매일(근무조마다)', 'monthly': '매월', 'season': '폭염 시즌(4~9월) 매월',
              'quarterly': '분기마다', 'half': '반기마다', 'annual': '매년', 'event': '일이 생길 때'}

ACT_STATUS = ['등록', '조치중', '완료', '보류', '고객사 이관']
RISK = ['높음', '보통', '낮음']


@dataclass
class Fld:
    key: str
    label: str
    kind: str                     # select multi bool number date datetime time text people textarea calc check photo
    options: Optional[list] = None
    required: bool = False
    show: Optional[dict] = None
    req_if: list = field(default_factory=list)   # [(key, value|None)]
    cmp: list = field(default_factory=list)      # [(op, key, msg)]
    unit: str = ''
    hint: str = ''
    calc: Optional[str] = None
    args: Optional[dict] = None
    sec: str = ''
    short: str = ''
    full: str = ''
    nmin: Optional[float] = None
    nmax: Optional[float] = None
    meta: bool = False
    fmt: Optional[str] = None     # calc 결과 표시 형식
    note_for: Optional[str] = None   # checklist 비고: 해당 점검 섹션 id
    note_on: Optional[list] = None


@dataclass
class Book:
    name: str            # 시트 이름
    code: str            # 양식 코드(조치대장은 ACT)
    layout: str          # col | row
    fields: list
    cap: int
    title: str = ''
    form: Optional[dict] = None
    parent: Optional['Book'] = None
    sec_id: str = ''
    kind: str = 'main'   # main | child | act
    pos: dict = field(default_factory=dict)      # key → 행 번호(col) 또는 열 번호(row)
    sec_rows: list = field(default_factory=list)  # col 레이아웃의 구분 행 [(행, 제목)]
    groups: list = field(default_factory=list)    # row 레이아웃의 묶음 [(시작열, 끝열, 제목)]
    item_secs: dict = field(default_factory=dict)  # 점검 섹션 id → [item keys]


def jump(cell, sheet, addr='A1'):
    """같은 파일 안의 시트로 가는 링크(외부 관계 없이 location으로)."""
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"'{sheet}'!{addr}")


def esc_label(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def load_forms():
    with open(SRC, encoding='utf-8') as f:
        return json.load(f)


# ───────────────────────── 양식 → 칸 목록 ─────────────────────────
def hq_only_sections(form):
    out = set()
    for st in form.get('stages') or []:
        if str(st.get('who', '')).startswith('본사'):
            out.update(st.get('sections') or [])
    for s in form['sections']:
        if s['id'] in ('sec_review', 'sec_hq'):
            out.add(s['id'])
    return out


def site_stages(form):
    hq = hq_only_sections(form)
    return [st['label'] for st in (form.get('stages') or [])
            if not set(st.get('sections') or []) <= hq]


def fld_from_def(x, sec_title):
    t = x['type']
    kind = {'select': 'select', 'multi': 'multi', 'bool': 'bool', 'number': 'number', 'date': 'date',
            'datetime': 'datetime', 'time': 'time', 'text': 'text', 'person': 'text', 'ref': 'text',
            'people': 'people', 'textarea': 'textarea', 'computed': 'calc', 'photo': 'photo'}[t]
    hint = esc_label(x.get('hint', ''))
    if t == 'ref':
        refs = x.get('refForms') or []
        if hint:
            hint = hint.rstrip('. ') + '. 기록번호를 적습니다.'
        else:
            hint = '연결할 기록번호를 적습니다' + (f"({', '.join(refs)})" if refs else '') + '.'
    if t == 'people':
        hint = (hint + ' ' if hint else '') + '여러 명이면 쉼표(,)로 구분합니다.'
    if t == 'multi':
        hint = (hint + ' ' if hint else '') + '여러 개면 쉼표(,)로 구분해 적습니다.'
    if t == 'person':
        hint = hint or '이름을 적습니다.'
    req_if, cmp = [], []
    for v in x.get('validate') or []:
        if v.get('rule') == 'requiredIf':
            req_if.append((v['field'], v.get('value')))
        elif v.get('rule') in ('lte', 'gte') and v.get('field'):
            cmp.append((v['rule'], v['field'], v.get('message', '')))
    unit = x.get('unit', '') or ''
    label = esc_label(x['label'])
    f = Fld(key=x['id'], label=label, kind=kind, options=x.get('options'), required=bool(x.get('required')),
            show=x.get('showIf'), req_if=req_if, cmp=cmp, unit=unit, hint=hint, calc=x.get('calc'),
            args=x.get('args'), sec=sec_title, nmin=x.get('min'), nmax=x.get('max'))
    if t == 'bool':
        f.options = ['예', '아니오']
    if t == 'photo':
        f.options = ['있음', '없음']
    if f.calc in ('ratio', 'checklistRate'):
        f.fmt = '0%'
    return f


def meta_fields(form, layout):
    code = form['code']
    out = [Fld('_site', '사업장', 'calc', meta=True, sec='기록 정보', hint='시작 시트의 사업장 코드가 자동으로 들어갑니다.'),
           Fld('_id', '기록번호', 'calc', meta=True, sec='기록 정보', hint='기준일을 넣으면 자동으로 붙습니다. 다른 기록·조치대장에 연결할 때 이 번호를 씁니다.')]
    src = DATE_SRC.get(code)
    if src:
        lab = '기준일(자동)'
        out.append(Fld('_date', lab, 'calc', meta=True, sec='기록 정보', fmt='yyyy-mm-dd',
                       hint='아래 날짜 칸에서 자동으로 가져옵니다.'))
    else:
        out.append(Fld('_date', DATE_LABEL.get(code, '작성일'), 'date', required=True, meta=True, sec='기록 정보',
                       hint='이 칸부터 넣으면 기록번호가 붙습니다.'))
    if form['frequency']['type'] != 'daily':   # 일일 양식은 기간 = 날짜라 생략
        out.append(Fld('_period', '기간', 'calc', meta=True, sec='기록 정보', hint='기준일로 정해지는 보고 기간'))
    if code == 'F07':
        out.append(Fld('_shift', '근무조', 'select', required=True, meta=True, sec='기록 정보',
                       hint='시작 시트에 적은 근무조 중에서 고릅니다.'))
    out.append(Fld('_author', '작성자', 'text', required=True, meta=True, sec='기록 정보'))
    stages = site_stages(form)
    if len(stages) > 1:
        out.append(Fld('_stage', '진행 단계', 'select', options=stages, required=True, meta=True, sec='기록 정보',
                       hint='어느 단계까지 적었는지 고릅니다. ' + ' → '.join(stages)))
    return out


def flatten(form, wb_books):
    """양식 하나를 Book(들)로 바꾼다. 하위 표는 별도 Book."""
    code = form['code']
    hq = hq_only_sections(form)
    layout = 'row' if (code in ROWFORMS or code in LINEFORMS) else 'col'
    fields = meta_fields(form, layout)
    children = []
    item_secs = {}
    has_act = False
    for h in form.get('header') or []:
        fields.append(fld_from_def(h, '기록 정보' if layout == 'row' else '기본 정보'))
    for s in form['sections']:
        sid, st = s['id'], s['type']
        title = esc_label(s.get('title') or '')
        if sid in hq or st == 'notice':
            continue
        if st == 'fields':
            for x in s['fields']:
                fields.append(fld_from_def(x, title))
            if s.get('act'):
                has_act = True
        elif st == 'checklist':
            keys = []
            for it in s['items']:
                grp = it.get('group')
                k = f"{sid}.{it['code']}"
                full = it['text']
                extra = [p for p in (it.get('basis'), ('HEC ' + it['hec']) if it.get('hec') else '') if p]
                fl = Fld(k, f"{it['code']} {esc_label(it['text'])}", 'check', options=list(s['scale']), required=True,
                         sec=f"{title} · {grp}" if grp else title, short=F07_SHORT.get(it['code'], it['code']),
                         full=full + ('\n' + ' / '.join(extra) if extra else ''))
                fields.append(fl)
                keys.append(k)
            item_secs[sid] = keys
            on = s.get('noteRequiredOn') or []
            fields.append(Fld(f"{sid}._note", f"{'·'.join(on)} 항목 내용", 'textarea', sec=title,
                              hint=f"{'·'.join(on)}으로 고른 항목은 '항목번호: 내용·한 조치'로 적습니다.", note_for=sid, note_on=on))
            if s.get('scale') == ['양호', '주의', '불량', '해당없음']:
                fields.append(Fld(f"{sid}._bad", '주의·불량 항목 수', 'calc', calc='countChecklist',
                                  args={'section': sid, 'values': ['주의', '불량']}, sec=title))
                fields.append(Fld(f"{sid}._rate", '양호율', 'calc', calc='checklistRate',
                                  args={'section': sid, 'good': ['양호'], 'exclude': ['해당없음']}, sec=title, fmt='0%'))
            if s.get('act'):
                has_act = True
        elif st == 'table':
            if (code, sid) in ACT_MERGE:
                has_act = True
                fields.append(Fld(f"{sid}._acts", f"{title} → 조치대장 등록 건수", 'calc', calc='actCount', sec=title,
                                  hint='이 표의 대책·조치는 조치대장 시트에 한 줄씩 적습니다(출처 기록번호에 이 기록번호). 여기 숫자는 자동으로 셉니다.'))
            elif code in LINEFORMS and LINEFORMS[code] == sid:
                for c in s['columns']:
                    fields.append(fld_from_def(c, title))
                if s.get('act'):
                    has_act = True
            else:
                name, cap = CHILD[(code, sid)]
                cf = [Fld('_site', '사업장', 'calc', meta=True, sec='연결'),
                      Fld('_parent', '기록번호(연결)', 'select', required=True, meta=True, sec='연결',
                          hint=f"{SHEET[code]} 시트의 기록번호를 고릅니다. 한 기록에 여러 줄을 적을 수 있습니다."),
                      Fld('_date', '기준일(자동)', 'calc', meta=True, sec='연결', fmt='yyyy-mm-dd')]
                for c in s['columns']:
                    cf.append(fld_from_def(c, title))
                children.append(Book(name, code, 'row', cf, cap, title=f"{SHEET[code]} — {title}", form=form,
                                     sec_id=sid, kind='child'))
                if s.get('act'):
                    has_act = True
        elif st == 'signatures':
            if s.get('roles'):
                for i, r in enumerate(s['roles']):
                    fields.append(Fld(f"{sid}.{i}", f"서명: {r}", 'text', sec=title or '서명',
                                      hint='서명한 사람 이름. 서명은 출력본에 받습니다.'))
            else:
                fields.append(Fld(f"{sid}.paper", title or '서명', 'select', options=['서명지 보관', '서명 못 받음'],
                                  sec=title or '서명', hint='명단을 출력해 서명을 받고 보관합니다.'))
        elif st == 'photos':
            labels = s.get('labels') or []
            mc = s.get('minCount') or 0
            fields.append(Fld(sid, f"사진: {title}", 'select', options=['있음', '없음'], required=mc > 0, sec=title,
                              hint=(', '.join(labels) + ' — ' if labels else '') +
                              "사진 파일은 기록번호로 이름을 붙여 사진 폴더에 보관합니다." + (f" {mc}장 이상 필요." if mc else '')))
    if has_act:
        fields.append(Fld('_acts', '조치대장 등록 건수', 'calc', calc='actCount', sec='조치 연결',
                          hint='조치대장에서 출처 기록번호가 이 기록인 줄 수. 주의·불량·이상이 있는데 0이면 노란색으로 표시됩니다.'))
    cap = CAP[code]
    main = Book(SHEET[code], code, layout, fields, cap, title=f"{code} {form['title']}", form=form, item_secs=item_secs)
    for c in children:
        c.parent = main
    return main, children


def act_book():
    fs = [
        Fld('_site', '사업장', 'calc', meta=True, sec='조치'),
        Fld('_id', '조치번호', 'calc', meta=True, sec='조치', hint='발견일을 넣으면 자동으로 붙습니다(ACT-사업장-연월-순번).'),
        Fld('srcForm', '출처 양식', 'select', required=True, sec='어디서 나왔나',
            options=[f"{c} {SHEET[c].split(' ', 1)[1]}" for c in SHEET] + ['기타(고객사 요청 등)']),
        Fld('srcId', '출처 기록번호', 'text', sec='어디서 나왔나', hint='해당 양식 시트의 기록번호를 적습니다(기타는 비워 둠).'),
        Fld('srcItem', '항목번호·구분', 'text', sec='어디서 나왔나', hint='점검 항목번호(예: D05) 또는 대책 구분'),
        Fld('_date', '발견일', 'date', required=True, sec='무엇이 문제인가'),
        Fld('title', '발견 내용', 'textarea', required=True, sec='무엇이 문제인가'),
        Fld('measure', '조치 내용(대책)', 'textarea', required=True, sec='어떻게 고치나'),
        Fld('type', '조치 유형', 'select', options=['자체', '본사 지원', '고객사 협조 요청', '구매'], sec='어떻게 고치나'),
        Fld('level', '위험수준', 'select', options=RISK, required=True, sec='어떻게 고치나',
            hint='높음: 다음 날까지 / 보통: 7일 / 낮음: 30일 안에 조치'),
        Fld('owner', '담당자', 'text', required=True, sec='어떻게 고치나'),
        Fld('due', '기한', 'date', required=True, sec='어떻게 고치나', hint='비우면 오른쪽 "기본 기한"을 참고합니다.'),
        Fld('_due0', '기본 기한(자동)', 'calc', calc='defaultDue', sec='어떻게 고치나', fmt='yyyy-mm-dd'),
        Fld('status', '상태', 'select', options=ACT_STATUS, required=True, sec='진행',
            hint='등록 → 조치중 → 완료. 고객사 시설이라 직접 못 고치면 고객사 이관.'),
        Fld('doneAt', '완료일', 'date', sec='진행', req_if=[('status', '완료')]),
        Fld('doneNote', '완료 내용', 'textarea', sec='진행', req_if=[('status', '완료')]),
        Fld('photo', '완료 사진', 'select', options=['있음', '없음', '사진 불가(보안구역 등)'], sec='진행',
            req_if=[('status', '완료')]),
        Fld('decision', '채택 여부(제안·의견일 때)', 'select', options=['채택', '불채택', '보류'], sec='진행'),
        Fld('memo', '비고', 'text', sec='진행'),
        Fld('_overdue', '기한경과', 'calc', calc='overdue', sec='진행'),
    ]
    return Book('조치대장', 'ACT', 'row', fs, ACT_CAP, title='조치대장 — 주의·불량·이상·대책을 한곳에서', kind='act')


def build_books():
    fd = load_forms()
    books = []
    mains = {}
    for form in fd['forms']:
        main, ch = flatten(form, books)
        mains[form['code']] = main
        books.append(main)
        books.extend(ch)
    act = act_book()
    return fd, books, mains, act


# ───────────────────────── 좌표 ─────────────────────────
COL_FIRST = 4      # col 레이아웃: 기록 1이 D열
COL_KEYROW0 = 5    # col 레이아웃: 첫 칸(_site) 행
ROW_FIRST = 7      # row 레이아웃: 첫 데이터 행
ROW_KEYROW = 6


def assign_positions(b: Book):
    b.pos, b.sec_rows, b.groups = {}, [], []
    if b.layout == 'col':
        r = COL_KEYROW0
        cur = '기록 정보'
        for f in b.fields:
            if not f.meta and f.sec != cur:
                b.sec_rows.append((r, f.sec))
                r += 1
                cur = f.sec
            b.pos[f.key] = r
            r += 1
        b.last_row = r - 1
        b.last_col = COL_FIRST + b.cap - 1
    else:
        c = 1
        start, cur = 1, None
        for f in b.fields:
            g = f.sec
            if g != cur:
                if cur is not None:
                    b.groups.append((start, c - 1, cur))
                cur, start = g, c
            b.pos[f.key] = c
            c += 1
        b.groups.append((start, c - 1, cur))
        b.last_col = c - 1
        b.last_row = ROW_FIRST + b.cap - 1


def fmap(b):
    return {f.key: f for f in b.fields}


class Ref:
    """기록 i 의 칸 주소와 전체 범위."""

    def __init__(self, b: Book, sheet_prefix=''):
        self.b, self.p = b, sheet_prefix

    def cell(self, key, i, absolute=False):
        b = self.b
        if b.layout == 'col':
            c, r = CL(COL_FIRST + i), b.pos[key]
            return f"{self.p}{'$' if absolute else ''}{c}${r}"
        c, r = CL(b.pos[key]), ROW_FIRST + i
        return f"{self.p}${c}{'$' if absolute else ''}{r}"

    def rng(self, key):
        b = self.b
        if b.layout == 'col':
            r = b.pos[key]
            return f"{self.p}${CL(COL_FIRST)}${r}:${CL(COL_FIRST + b.cap - 1)}${r}"
        c = CL(b.pos[key])
        return f"{self.p}${c}${ROW_FIRST}:${c}${ROW_FIRST + b.cap - 1}"

    def upto(self, key, i):
        """첫 기록부터 기록 i까지(순번 세기)."""
        b = self.b
        if b.layout == 'col':
            r = b.pos[key]
            return f"${CL(COL_FIRST)}${r}:{CL(COL_FIRST + i)}${r}"
        c = CL(b.pos[key])
        return f"${c}${ROW_FIRST}:${c}{ROW_FIRST + i}"

    def first_rel(self, key):
        """조건부 서식·유효성 검사용 상대 주소(범위 왼쪽 위 기준)."""
        b = self.b
        if b.layout == 'col':
            return f"{CL(COL_FIRST)}${b.pos[key]}"
        return f"${CL(b.pos[key])}{ROW_FIRST}"

    def field_range(self, key):
        b = self.b
        if b.layout == 'col':
            r = b.pos[key]
            return f"{CL(COL_FIRST)}{r}:{CL(COL_FIRST + b.cap - 1)}{r}"
        c = CL(b.pos[key])
        return f"{c}{ROW_FIRST}:{c}{ROW_FIRST + b.cap - 1}"

    def items_range(self, keys, i):
        b = self.b
        if b.layout == 'col':
            c = CL(COL_FIRST + i)
            return f"{c}{b.pos[keys[0]]}:{c}{b.pos[keys[-1]]}"
        r = ROW_FIRST + i
        return f"{CL(b.pos[keys[0]])}{r}:{CL(b.pos[keys[-1]])}{r}"

    def items_rel(self, keys):
        b = self.b
        if b.layout == 'col':
            c = CL(COL_FIRST)
            return f"{c}${b.pos[keys[0]]}:{c}${b.pos[keys[-1]]}"
        return f"${CL(b.pos[keys[0]])}{ROW_FIRST}:${CL(b.pos[keys[-1]])}{ROW_FIRST}"


def q(name):
    return "'" + name.replace("'", "''") + "'!"


def text_period(ftype, d):
    if ftype == 'daily':
        return f'TEXT({d},"yyyy-mm-dd")'
    if ftype in ('monthly', 'season', 'event'):
        return f'YEAR({d})&"년 "&MONTH({d})&"월"'
    if ftype == 'quarterly':
        return f'YEAR({d})&"년 "&INT((MONTH({d})+2)/3)&"분기"'
    if ftype == 'half':
        return f'YEAR({d})&"년 "&IF(MONTH({d})<7,"상","하")&"반기"'
    if ftype == 'annual':
        return f'YEAR({d})&"년"'
    return f'TEXT({d},"yyyy-mm")'


# ───────────────────────── 수식 ─────────────────────────
def formula_for(b: Book, f: Fld, i: int, ctx):
    R = Ref(b)
    c = lambda k: R.cell(k, i)
    F = fmap(b)
    code = b.code
    if b.kind == 'child':
        P = Ref(b.parent, q(b.parent.name))
        if f.key == '_site':
            return f'=IF({c("_parent")}="","",SITE_CODE)'
        if f.key == '_date':
            return f'=IF({c("_parent")}="","",IFERROR(INDEX({P.rng("_date")},MATCH({c("_parent")},{P.rng("_id")},0)),""))'
    if b.kind == 'act':
        if f.key == '_site':
            return f'=IF(AND({c("_date")}="",{c("title")}=""),"",SITE_CODE)'
        if f.key == '_id':
            d = c('_date')
            col = CL(b.pos['_date'])
            upto = f'${col}${ROW_FIRST}:${col}{ROW_FIRST + i}'
            return (f'=IF({d}="","","ACT-"&SITE_CODE&"-"&TEXT({d},"yymm")&"-"&TEXT(COUNTIFS({upto},">="&DATE(YEAR({d}),MONTH({d}),1),{upto},"<="&EOMONTH({d},0)),"000"))')
        if f.calc == 'defaultDue':
            d, lv = c('_date'), c('level')
            return f'=IF(OR({d}="",{lv}=""),"",{d}+IF({lv}="높음",1,IF({lv}="보통",7,30)))'
        if f.calc == 'overdue':
            due, st = c('due'), c('status')
            return f'=IF(OR({due}="",{st}="완료",{st}="보류"),"",IF({due}<TODAY(),"기한경과 "&(TODAY()-{due})&"일",IF({due}-TODAY()<=3,"임박","")))'
    if f.key == '_site':
        return f'=IF({c("_date")}="","",SITE_CODE)'
    if f.key == '_id':
        prefix = b.form['idPrefix']
        d = c('_date')
        return f'=IF({d}="","","{prefix}-"&SITE_CODE&"-"&TEXT({d},"yymmdd")&"-"&TEXT(COUNTIF({R.upto("_date", i)},{d}),"00"))'
    if f.key == '_date':
        src = DATE_SRC[code]
        if isinstance(src, tuple):
            a, bb = c(src[0]), c(src[1])
            return f'=IF({a}<>"",INT({a}),IF({bb}<>"",INT({bb}),""))'
        s = c(src)
        return f'=IF({s}="","",INT({s}))'
    if f.key == '_period':
        d = c('_date')
        return f'=IF({d}="","",{text_period(b.form["frequency"]["type"], d)})'
    a = f.args or {}
    if f.calc == 'ratio':
        n, dd = c(a['num']), c(a['den'])
        return f'=IF(OR({n}="",N({dd})=0),"",{n}/{dd})'
    if f.calc == 'sum':
        refs = ','.join(c(k) for k in a['fields'] if k in b.pos)
        return f'=IF(COUNT({refs})=0,"",SUM({refs}))'
    if f.calc in ('minutesBetween', 'hoursBetween', 'daysBetween'):
        x, y = c(a['from']), c(a['to'])
        both_time = F.get(a['from']) and F[a['from']].kind == 'time' and F.get(a['to']) and F[a['to']].kind == 'time'
        diff = f'MOD({y}-{x},1)' if both_time else f'({y}-{x})'
        if f.calc == 'minutesBetween':
            return f'=IF(OR({x}="",{y}=""),"",ROUND({diff}*1440,0))'
        if f.calc == 'hoursBetween':
            return f'=IF(OR({x}="",{y}=""),"",ROUND({diff}*24,1))'
        return f'=IF(OR({x}="",{y}=""),"",{diff})'
    if f.calc == 'riskScore':
        x, y = c(a['a']), c(a['b'])
        return f'=IF(OR({x}="",{y}=""),"",VALUE(LEFT({x},1))*VALUE(LEFT({y},1)))'
    if f.calc == 'riskGrade':
        s = c(a['score'])
        return f'=IF({s}="","",IF({s}>=6,"높음",IF({s}>=3,"보통","낮음")))'
    if f.calc in ('countChecklist', 'checklistRate'):
        keys = b.item_secs.get(a['section'])
        if not keys:
            return None
        rg = R.items_range(keys, i)
        if f.calc == 'countChecklist':
            parts = '+'.join(f'COUNTIF({rg},"{v}")' for v in a['values'])
            return f'=IF(COUNTA({rg})=0,"",{parts})'
        ex = '+'.join(f'COUNTIF({rg},"{v}")' for v in a.get('exclude', []))
        good = '+'.join(f'COUNTIF({rg},"{v}")' for v in a['good'])
        den = f'(COUNTA({rg})-({ex or 0}))'
        return f'=IF({den}=0,"",({good})/{den})'
    if f.calc == 'countPeople':
        x = c(a['field'])
        return f'=IF(TRIM({x})="","",LEN({x})-LEN(SUBSTITUTE({x},",",""))+1)'
    if f.calc in ('countRows', 'countWhere'):
        ch = ctx['child_of'].get((code, a['table']))
        if ch is None:
            if (code, a['table']) in ACT_MERGE:
                A = Ref(ctx['act'], q(ctx['act'].name))
                return f'=IF({c("_id")}="","",COUNTIF({A.rng("srcId")},{c("_id")}))'
            return None
        C = Ref(ch, q(ch.name))
        if f.calc == 'countRows':
            return f'=IF({c("_id")}="","",COUNTIF({C.rng("_parent")},{c("_id")}))'
        parts = '+'.join(f'COUNTIFS({C.rng("_parent")},{c("_id")},{C.rng(a["column"])},"{v}")' for v in a['values'])
        return f'=IF({c("_id")}="","",{parts})'
    if f.calc == 'actCount':
        A = Ref(ctx['act'], q(ctx['act'].name))
        return f'=IF({c("_id")}="","",COUNTIF({A.rng("srcId")},{c("_id")}))'
    if f.calc == 'autoMonthly':
        return auto_monthly(b, a['metric'], i, ctx)
    return None


def auto_monthly(b, metric, i, ctx):
    R = Ref(b)
    d = R.cell('_date', i)
    s, e = f'DATE(YEAR({d}),MONTH({d}),1)', f'EOMONTH({d},0)'
    M = ctx['mains']

    def rng(code, key):
        bk = M[code]
        return Ref(bk, q(bk.name)).rng(key)

    def cnt(code, extra=''):
        return f'COUNTIFS({rng(code, "_date")},">="&{s},{rng(code, "_date")},"<="&{e}{extra})'
    A = ctx['act']
    AR = lambda k: Ref(A, q(A.name)).rng(k)
    body = {
        'incidents': cnt('F04', f',{rng("F04", "kind")},"재해"'),
        'nearMiss': cnt('F04', f',{rng("F04", "kind")},"아차사고"') + '+' + cnt('F02', f',{rng("F02", "kind")},"아차사고"'),
        'violations': cnt('F05'), 'stopWork': cnt('F10'), 'voices': cnt('F02'), 'eduSessions': cnt('N1'),
        'drills': cnt('N2'), 'ptw': cnt('N3', f',{rng("N3", "decision")},"허가"'),
        'eduAttendees': f'SUMIFS({rng("N1", "attendCount")},{rng("N1", "_date")},">="&{s},{rng("N1", "_date")},"<="&{e})',
        'dailySubmitted': f'COUNTIFS({rng("F07", "_date")},">="&{s},{rng("F07", "_date")},"<="&{e})',
        'dailyExpected': f'MAX(0,MIN({e},TODAY()-1)-{s}+1)*MAX(1,COUNTA(SHIFTS))',
        'actsOpened': f'COUNTIFS({AR("_date")},">="&{s},{AR("_date")},"<="&{e})',
        'actsClosed': f'COUNTIFS({AR("doneAt")},">="&{s},{AR("doneAt")},"<="&{e})',
        'actsOverdue': (f'COUNTIFS({AR("due")},"<="&{e},{AR("due")},"<"&TODAY(),{AR("status")},"<>완료",'
                        f'{AR("status")},"<>보류")'),
    }.get(metric)
    if not body:
        return None
    return f'=IF({d}="","",{body})'


# ───────────────────────── 시트 쓰기(사업장) ─────────────────────────
class Lists:
    """드롭다운 목록을 숨긴 '목록' 시트에 모은다."""

    def __init__(self, ws):
        self.ws, self.map, self.n = ws, {}, 0

    def ref(self, options):
        key = tuple(options)
        if key not in self.map:
            self.n += 1
            col = CL(self.n)
            for j, o in enumerate(options):
                self.ws.cell(row=2 + j, column=self.n, value=o)
            self.ws.cell(row=1, column=self.n, value=f'목록{self.n}')
            self.map[key] = f"'목록'!${col}$2:${col}${1 + len(options)}"
        return self.map[key]


def cond_expr(R: Ref, F, cond, rel=True, i=0):
    """showIf/requiredIf 조건 → 엑셀 식(참이면 칸이 보임)."""
    k = cond['field']
    if k not in R.b.pos:
        return None
    ref = R.first_rel(k) if rel else R.cell(k, i)
    if 'in' in cond:
        vals = cond['in']
        if F.get(k) and F[k].kind in ('multi', 'people'):
            return 'OR(' + ','.join(f'ISNUMBER(SEARCH("{v}",{ref}))' for v in vals) + ')'
        return 'OR(' + ','.join(f'{ref}="{v}"' for v in vals) + ')'
    if 'lte' in cond:
        return f'AND({ref}<>"",{ref}<={cond["lte"]})'
    return None


def add_dv(ws, f: Fld, rng, lists: Lists, extra_list_formula=None):
    dv = None
    title = esc_label(f.label)[:30]
    prompt = esc_label(f.hint)[:250] if f.hint else None
    if f.kind in ('select', 'bool', 'check', 'photo', 'multi') and (f.options or extra_list_formula):
        dv = DataValidation(type='list', formula1=extra_list_formula or lists.ref(f.options), allow_blank=True)
        if f.kind == 'multi':
            dv.showErrorMessage = False
        else:
            dv.showErrorMessage = True
            dv.errorTitle, dv.error = '목록에서 고르세요', '칸 오른쪽 화살표를 눌러 목록에서 고릅니다.'
    elif f.kind == 'number':
        lo = f.nmin if f.nmin is not None else -1e9
        hi = f.nmax if f.nmax is not None else 1e9
        dv = DataValidation(type='decimal', operator='between', formula1=str(lo), formula2=str(hi), allow_blank=True)
        dv.showErrorMessage = True
        dv.errorTitle, dv.error = '숫자를 넣으세요', f'{lo:g} ~ {hi:g} 사이의 숫자만 넣을 수 있습니다.'
    elif f.kind in ('date', 'datetime'):
        dv = DataValidation(type='date', operator='between', formula1='43831', formula2='73050', allow_blank=True)
        dv.showErrorMessage = True
        dv.errorTitle = '날짜를 넣으세요'
        dv.error = '2026-11-03 처럼 넣습니다.' + (' 시각은 2026-11-03 14:30 처럼 넣습니다.' if f.kind == 'datetime' else '')
    elif f.kind == 'time':
        dv = DataValidation(type='time', operator='between', formula1='0', formula2='0.999988', allow_blank=True)
        dv.showErrorMessage = True
        dv.errorTitle, dv.error = '시각을 넣으세요', '14:30 처럼 넣습니다.'
    elif f.hint:
        dv = DataValidation(type='custom', formula1='TRUE', allow_blank=True)
        dv.showErrorMessage = False
    if dv is None:
        return
    assert not str(dv.formula1 or '').startswith('='), dv.formula1
    if prompt:
        dv.showInputMessage = True
        dv.promptTitle, dv.prompt = title, prompt
    ws.add_data_validation(dv)
    dv.add(rng)


NUMFMT = {'date': 'yyyy-mm-dd', 'datetime': 'yyyy-mm-dd hh:mm', 'time': 'hh:mm'}


def label_rich(f: Fld, required):
    parts = [TextBlock(InlineFont(rFont=FONT, sz=10, b=True, color=INK), f.label + (f' ({f.unit})' if f.unit and f.unit not in f.label else ''))]
    if required:
        parts.append(TextBlock(InlineFont(rFont=FONT, sz=10, b=True, color='D42A1E'), ' *'))
    if f.show:
        parts.append(TextBlock(InlineFont(rFont=FONT, sz=8, color=MUTED), '  조건부'))
    return CellRichText(parts)


def is_required(f):
    return f.required or bool(f.req_if)


def write_sheet(wb, b: Book, lists: Lists, ctx, site=True):
    ws = wb.create_sheet(b.name)
    R = Ref(b)
    F = fmap(b)
    form = b.form or {}
    cat = form.get('category', 'ledger') if b.kind != 'act' else 'ledger'
    ws.sheet_properties.tabColor = TAB.get(cat, '5B6178') if b.kind != 'child' else 'A9B1D6'
    ws.sheet_view.zoomScale = 90
    # 제목
    ws['B1'] = b.title if b.layout == 'col' else None
    tcell = ws['B1'] if b.layout == 'col' else ws['A1']
    tcell.value = b.title
    tcell.font = F_TITLE
    info = []
    if b.kind == 'main':
        fr = form['frequency']
        info = [f"작성: {FREQ_LABEL.get(fr['type'], '')} · 마감: {esc_label(fr.get('due', ''))}",
                f"누가: {esc_label(form.get('fillBy', ''))}  ·  문서번호 {form.get('docNo', '')} {form.get('version', '')}"]
    elif b.kind == 'child':
        info = [f"{b.parent.name} 시트의 기록 1건에 여러 줄을 적습니다. 첫 칸에서 연결할 기록번호를 고르세요.", '']
    else:
        info = ['점검에서 주의·불량·이상이 나오거나 보고서에 대책을 적으면 여기에 한 줄씩 적습니다. 출처 기록번호로 원래 기록과 이어집니다.',
                '상태가 완료가 아니고 기한이 지나면 "기한경과"로 빨갛게 표시됩니다.']
    tc = 'B' if b.layout == 'col' else 'A'
    ws[f'{tc}2'] = info[0]
    ws[f'{tc}2'].font = F_SUB
    if info[1]:
        ws[f'{tc}3'] = info[1]
        ws[f'{tc}3'].font = F_SUB
    if site and b.kind == 'main':
        link_col = CL(COL_FIRST) if b.layout == 'col' else 'H'
        lc = ws[f'{link_col}1']
        lc.value = '작성 안내 보기 →'
        jump(lc, f"양식 안내", f"A{ctx['guide_row'].get(b.code, 1)}")
        lc.font = F_LINK
    if b.layout == 'col':
        write_col(ws, b, R, F, lists, ctx, site)
    else:
        write_row(ws, b, R, F, lists, ctx, site)
    return ws


def write_col(ws, b, R, F, lists, ctx, site):
    hdr = 4
    ws.column_dimensions['A'].width = 3
    ws.column_dimensions['A'].hidden = True
    ws.column_dimensions['B'].width = 38
    ws.column_dimensions['C'].width = 34
    for i in range(b.cap):
        ws.column_dimensions[CL(COL_FIRST + i)].width = 22
    for c, v in ((1, '#key'), (2, '항목'), (3, '작성 안내')):
        cell = ws.cell(row=hdr, column=c, value=v)
        cell.font, cell.fill, cell.alignment = F_HEAD, FILL_HEAD, CENTER
    for i in range(b.cap):
        cell = ws.cell(row=hdr, column=COL_FIRST + i, value=f'기록 {i + 1}')
        cell.font, cell.fill, cell.alignment = F_HEAD, FILL_HEAD, CENTER
    last = CL(COL_FIRST + b.cap - 1)
    for r, title in b.sec_rows:
        ws.cell(row=r, column=1, value='#sec')
        cell = ws.cell(row=r, column=2, value=title)
        cell.font = F_SEC
        for c in range(2, COL_FIRST + b.cap):
            ws.cell(row=r, column=c).fill = FILL_SEC
        ws.row_dimensions[r].height = 20
    for f in b.fields:
        r = b.pos[f.key]
        ws.cell(row=r, column=1, value=f.key).font = Font(size=7, color='BBBBBB')
        lc = ws.cell(row=r, column=2, value=label_rich(f, is_required(f) or (f.kind == 'check')))
        lc.alignment = WRAP
        hc = ws.cell(row=r, column=3, value=('자동 계산' if f.kind == 'calc' and not f.hint else f.hint) or None)
        hc.font, hc.alignment = F_HINT, WRAP
        if f.full:
            lc.comment = Comment(f.full, 'HDS', width=320, height=140)
        nlines = max(1, len(f.label) // 20 + 1, len(f.hint or '') // 26 + 1 if f.hint else 1)
        h = min(15 * nlines + 3, 120)
        if f.kind == 'textarea':
            h = max(h, 48)
        ws.row_dimensions[r].height = max(h, 18)
        rng = R.field_range(f.key)
        for i in range(b.cap):
            cell = ws.cell(row=r, column=COL_FIRST + i)
            cell.border = BOX
            cell.alignment = WRAP if f.kind in ('textarea', 'text', 'people', 'multi') else Alignment(vertical='top', horizontal='left')
            if f.kind == 'calc' or (f.meta and f.kind == 'calc'):
                cell.fill, cell.font = FILL_CALC, F_CALC
                fx = formula_for(b, f, i, ctx)
                if fx:
                    cell.value = fx
            else:
                cell.font = F_BASE
            nf = f.fmt or NUMFMT.get(f.kind)
            if nf:
                cell.number_format = nf
        if f.kind != 'calc':
            extra = 'SHIFTS' if f.key == '_shift' else None
            add_dv(ws, f, rng, lists, extra)
        add_cf(ws, b, R, F, f, rng)
    ws.freeze_panes = f'{CL(COL_FIRST)}{hdr + 1}'
    ws.print_title_cols = 'B:C'
    ws.print_title_rows = f'{hdr}:{hdr}'
    ws.page_setup.orientation = 'portrait'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.gridLines = False


def row_width(f: Fld):
    if f.key in ('_parent', 'srcId') or f.key.endswith('Ref') or f.key.endswith('Id'):
        return 20                      # 기록번호(예: AC-S003-261118-01)가 다 보이게
    if f.key == '_overdue':
        return 13
    if f.fmt and f.fmt.startswith('yyyy'):
        return 11.5
    if f.kind == 'check':
        return 9
    if f.kind in ('date',):
        return 11.5
    if f.kind == 'datetime':
        return 16
    if f.kind == 'time':
        return 7.5
    if f.kind in ('number', 'calc'):
        return 10 if f.key not in ('_id',) else 22
    if f.kind in ('textarea',):
        return 30
    if f.kind in ('select', 'bool', 'photo'):
        m = max((len(o) for o in (f.options or [''])), default=4)
        return max(9, min(24, m * 1.6 + 2))
    if f.kind in ('multi', 'people'):
        return 22
    return 14


def write_row(ws, b, R, F, lists, ctx, site):
    grow, lrow, krow = 4, 5, ROW_KEYROW
    for (c1, c2, title) in b.groups:
        cell = ws.cell(row=grow, column=c1, value=title)
        cell.font, cell.fill, cell.alignment = F_SEC, FILL_GROUP, Alignment(vertical='center', horizontal='left', indent=1)
        for c in range(c1, c2 + 1):
            ws.cell(row=grow, column=c).fill = FILL_GROUP
            ws.cell(row=grow, column=c).border = Border(left=THIN if c == c1 else None, top=THIN)
        if c2 > c1:
            ws.merge_cells(start_row=grow, start_column=c1, end_row=grow, end_column=c2)
    ws.row_dimensions[grow].height = 20
    maxlab = 1
    for f in b.fields:
        c = b.pos[f.key]
        col = CL(c)
        lab = f.short if (f.kind == 'check' and f.short) else f.label
        if f.kind == 'check':
            lab = f"{f.key.split('.')[-1]}\n{f.short}"
        text = lab + (f' ({f.unit})' if f.unit and f.unit not in lab else '') + (' *' if (is_required(f) and f.kind != 'check') else '')
        cell = ws.cell(row=lrow, column=c, value=text)
        cell.font = F_HEAD
        cell.fill = FILL_HEAD if not f.show else PatternFill('solid', fgColor='4A58A6')
        cell.alignment = WRAP_C
        cell.border = BOX
        com = f.full or f.hint
        if com:
            cell.comment = Comment((f.label + '\n' if f.kind == 'check' else '') + com, 'HDS', width=320, height=150)
        w = row_width(f)
        ws.column_dimensions[col].width = w
        maxlab = max(maxlab, len(text) / max(1, (w / 1.9)) + text.count('\n'))
        ws.cell(row=krow, column=c, value=f.key)
        rng = R.field_range(f.key)
        nf = f.fmt or NUMFMT.get(f.kind)
        for i in range(b.cap):
            cell = ws.cell(row=ROW_FIRST + i, column=c)
            if f.kind == 'calc':
                fx = formula_for(b, f, i, ctx)
                if fx:
                    cell.value = fx
                cell.fill, cell.font = FILL_CALC, F_CALC
            else:
                cell.font = F_BASE
            if nf:
                cell.number_format = nf
            if f.kind in ('textarea',):
                cell.alignment = Alignment(wrap_text=True, vertical='top')
        if f.kind != 'calc':
            extra = 'SHIFTS' if f.key == '_shift' else None
            if f.key == '_parent' and b.parent is not None:
                P = Ref(b.parent, q(b.parent.name))
                extra = P.rng('_id')
            add_dv(ws, f, rng, lists, extra)
        add_cf(ws, b, R, F, f, rng)
    ws.row_dimensions[lrow].height = min(max(32, 14 * (maxlab + 1)), 96)
    ws.row_dimensions[krow].hidden = True
    # 얇은 테두리: 전체 입력 범위
    first_input = CL(b.pos['_site'])
    freeze_key = '_shift' if '_shift' in b.pos else ('_parent' if '_parent' in b.pos else ('_id' if b.kind == 'act' else '_date'))
    ws.freeze_panes = f'{CL(b.pos[freeze_key] + 1)}{ROW_FIRST}'
    ws.auto_filter.ref = f'A{lrow}:{CL(b.last_col)}{b.last_row}'
    ws.print_title_rows = f'{grow}:{lrow}'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    # 표 테두리(가벼운 회색 줄): 조건부 서식으로 기록이 있는 줄만
    ws.conditional_formatting.add(
        f'A{ROW_FIRST}:{CL(b.last_col)}{b.last_row}',
        FormulaRule(formula=[f'${first_input}{ROW_FIRST}<>""'], border=BOX))


def add_cf(ws, b, R, F, f: Fld, rng):
    started = f'{R.first_rel("_site")}<>""'
    me = R.first_rel(f.key)
    show = cond_expr(R, F, f.show) if f.show else None
    if show:
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND({started},NOT({show}))'], stopIfTrue=True, **CF_HIDE))
    req_parts = []
    if f.required or f.kind == 'check':
        req_parts.append(show or 'TRUE')
    for (k, v) in f.req_if:
        if k not in b.pos:
            continue
        ref = R.first_rel(k)
        if v is None:
            req_parts.append(f'{ref}<>""')
        elif F.get(k) and F[k].kind in ('multi', 'people'):
            req_parts.append(f'ISNUMBER(SEARCH("{v}",{ref}))')
        else:
            req_parts.append(f'{ref}="{v}"')
    if f.note_for:
        keys = b.item_secs[f.note_for]
        ir = R.items_rel(keys)
        req_parts.append('(' + '+'.join(f'COUNTIF({ir},"{v}")' for v in (f.note_on or ['주의', '불량'])) + ')>0')
    if req_parts and f.kind != 'calc':
        cond = req_parts[0] if len(req_parts) == 1 else 'OR(' + ','.join(req_parts) + ')'
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND({started},{me}="",{cond})'], **CF_REQ))
    for (op, k, msg) in f.cmp:
        if k not in b.pos:
            continue
        o = R.first_rel(k)
        bad = f'{me}>{o}' if op == 'lte' else f'{me}<{o}'
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND({me}<>"",{o}<>"",{bad})'], **CF_BAD))
    if f.kind == 'check':
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{me}="불량"'], **CF_BAD))
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR({me}="주의",{me}="있음",{me}="확인 불가")'], **CF_WARN))
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{me}="해당없음"'], **CF_GREY))
    if f.key == '_overdue':
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({me},4)="기한경과"'], **CF_BAD))
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{me}="임박"'], **CF_WARN))
    if f.key == 'level':
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{me}="높음"'], font=Font(color='B42318', bold=True)))
    if f.key == '_acts' and b.item_secs:
        bad = '+'.join(f'COUNTIF({R.items_rel(k)},"주의")+COUNTIF({R.items_rel(k)},"불량")' for k in b.item_secs.values())
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND({started},N({me})=0,({bad})>0)'], **CF_WARN))
    if f.key == 'status':
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{me}="완료"'], **CF_GOOD))


# ───────────────────────── 시작·안내 시트(사업장) ─────────────────────────
def write_site_start(wb, ctx, books):
    ws = wb.active
    ws.title = '시작'
    ws.sheet_properties.tabColor = NAVY
    ws.sheet_view.showGridLines = False
    for c, w in zip('ABCDEFGH', (2, 16, 34, 20, 46, 44, 10, 2)):
        ws.column_dimensions[c].width = w
    ws['B1'] = 'HDS 안전장부 · 사업장용'
    ws['B1'].font = F_TITLE
    ws['B2'] = '표준 안전보건 양식 18종을 한 파일에 모았습니다. 사업장마다 1년에 이 파일 하나를 씁니다.'
    ws['B2'].font = F_SUB
    ws['B4'] = '① 처음 한 번 적는 칸'
    ws['B4'].font = F_SEC
    rows = [('사업장 코드', 'C5', '본사가 정해 준 코드(예: S001). 기록번호에 들어갑니다.'),
            ('사업장 이름', 'C6', ''), ('고객사', 'C7', ''), ('안전보건 담당자', 'C8', ''), ('연락처', 'C9', ''),
            ('근무조 1', 'C10', '일일점검에서 고를 근무조 이름(예: 주간, 야간). 1개만 있으면 1칸만.'),
            ('근무조 2', 'C11', ''), ('근무조 3', 'C12', ''), ('근무조 4', 'C13', ''), ('장부 연도', 'C14', '예: 2027. 1년에 파일 하나를 씁니다.')]
    for i, (lab, addr, hint) in enumerate(rows):
        r = 5 + i
        ws.cell(row=r, column=2, value=lab).font = F_BASE
        cell = ws[addr]
        cell.fill, cell.border, cell.font = FILL_INPUT, BOX, Font(name=FONT, size=11, bold=True, color=INK)
        if hint:
            ws.cell(row=r, column=4, value=hint).font = F_HINT
    ws['C10'] = '주간'
    ws['C11'] = '야간'
    ws['C14'] = None
    ws['B16'] = '파일 종류'
    ws['C16'] = '사업장 장부'
    ws['B17'] = '양식 버전'
    ws['C17'] = f"{BOOK_VERSION} (양식 정의 {ctx['fd_version']})"
    for a in ('B16', 'C16', 'B17', 'C17'):
        ws[a].font = F_HINT
    wb.defined_names['SITE_CODE'] = DefinedName('SITE_CODE', attr_text="'시작'!$C$5")
    wb.defined_names['SITE_NAME'] = DefinedName('SITE_NAME', attr_text="'시작'!$C$6")
    wb.defined_names['SHIFTS'] = DefinedName('SHIFTS', attr_text="'시작'!$C$10:$C$13")
    ws['B19'] = '② 쓰는 방법'
    ws['B19'].font = F_SEC
    steps = [
        '1. 아래 표에서 양식 이름을 누르면 그 시트로 갑니다. 각 시트 위쪽 "작성 안내 보기"에 언제·누가·무엇을 쓰는지 있습니다.',
        '2. 세로형 양식(대부분)은 "기록 1" 열부터 위에서 아래로 채웁니다. 다음 기록은 오른쪽 "기록 2" 열에 씁니다.',
        '3. 가로형 대장(F07 일일점검·F08A·F08C·조치대장·하위 표)은 한 줄에 기록 1건입니다. 아래로 이어 씁니다.',
        '4. 날짜(기준일)부터 넣으면 기록번호가 자동으로 붙습니다. 회색 칸은 자동 계산이니 비워 두세요.',
        '5. 빨간 칸은 꼭 채워야 하는데 비어 있는 칸입니다. 짙은 회색 칸은 지금 조건에서 쓰지 않는 칸입니다.',
        '6. 점검에서 주의·불량이 나오거나 대책을 세우면 "조치대장"에 한 줄 적습니다(출처 기록번호에 그 기록번호).',
        '7. 매달 5일까지 이 파일을 본사에 보냅니다(지난달까지 쓴 그대로, 파일 이름은 사업장 코드로).',
    ]
    for i, s in enumerate(steps):
        c = ws.cell(row=20 + i, column=2, value=s)
        c.font = F_BASE
        ws.merge_cells(start_row=20 + i, start_column=2, end_row=20 + i, end_column=7)
    r0 = 28
    ws.cell(row=r0, column=2, value='③ 양식 목록').font = F_SEC
    heads = ['번호', '양식(누르면 이동)', '언제 쓰나', '마감', '누가', '올해 기록']
    for j, h in enumerate(heads):
        c = ws.cell(row=r0 + 1, column=2 + j, value=h)
        c.font, c.fill, c.alignment = F_HEAD, FILL_HEAD, CENTER
    r = r0 + 2
    act = ctx['act']
    for b in [x for x in books if x.kind == 'main'] + [act]:
        form = b.form or {}
        fr = form.get('frequency', {})
        vals = [b.code if b.code != 'ACT' else '공통', b.name if b.kind == 'main' else '조치대장',
                FREQ_LABEL.get(fr.get('type'), '주의·불량·대책이 생길 때'),
                esc_label(fr.get('due', '발견 즉시 기록, 기한 안에 조치')),
                esc_label(form.get('fillBy', '해당 기록 작성자·조치 담당자'))]
        for j, v in enumerate(vals):
            c = ws.cell(row=r, column=2 + j, value=v)
            c.font, c.alignment, c.border = F_BASE, WRAP, BOX
        link = ws.cell(row=r, column=3)
        link.value = f"{b.title}" if b.kind == 'main' else '조치대장'
        jump(link, f"{b.name}", f"A1")
        link.font = F_LINK
        cnt = ws.cell(row=r, column=7, value=f'=COUNTIF({Ref(b, q(b.name)).rng("_site")},"?*")')
        cnt.font, cnt.alignment, cnt.border = F_BASE, CENTER, BOX
        ws.row_dimensions[r].height = max(30, 14 * max(-(-len(vals[3]) // 27), -(-len(vals[4]) // 26)) + 4)
        r += 1
    ws.freeze_panes = 'A4'


def write_guide(wb, ctx, books, fd):
    ws = wb.create_sheet('양식 안내')
    ws.sheet_properties.tabColor = '8C92AC'
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 2
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['D'].width = 90
    ws.column_dimensions['E'].width = 26
    ws['B1'] = '양식 안내 — 양식마다 언제·누가·무엇을 쓰는지'
    ws['B1'].font = F_TITLE
    ws['B2'] = '시트 이름을 누르면 그 양식으로 갑니다. 점검 항목의 법령 근거와 HEC 항목도 여기에 있습니다.'
    ws['B2'].font = F_SUB
    r = 4
    for b in [x for x in books if x.kind == 'main']:
        form = b.form
        ctx['guide_row'][b.code] = r
        c = ws.cell(row=r, column=2, value=f"{b.code}  {form['title']}")
        c.font = Font(name=FONT, size=13, bold=True, color=NAVY)
        jump(c, f"{b.name}", f"A1")
        ws.cell(row=r, column=5, value=f"{form.get('docNo', '')} {form.get('version', '')}").font = F_HINT
        r += 1

        def line(lab, txt):
            nonlocal r
            if not txt:
                return
            ws.cell(row=r, column=2, value=lab).font = Font(name=FONT, size=10, bold=True, color=MUTED)
            cc = ws.cell(row=r, column=3, value=txt)
            cc.font, cc.alignment = F_BASE, WRAP
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
            ws.row_dimensions[r].height = max(16, 15 * (len(txt) // 70 + 1 + txt.count('\n')))
            r += 1
        fr = form['frequency']
        line('목적', esc_label(form.get('purpose')))
        line('작성 주기', FREQ_LABEL.get(fr['type'], ''))
        line('마감', esc_label(fr.get('due')))
        line('누가', esc_label(form.get('fillBy')))
        line('결재', ' → '.join(form.get('approvals') or []))
        line('근거', '\n'.join('· ' + esc_label(x) for x in form.get('basis') or []))
        if form.get('hec'):
            line('HEC 항목', ', '.join(form['hec']))
        hq = hq_only_sections(form)
        notes = [esc_label(s.get('text')) for s in form['sections'] if s['type'] == 'notice' and s['id'] not in hq and s.get('text')]
        for n in notes:
            line('안내', n)
        if hq:
            titles = [esc_label(s.get('title')) for s in form['sections'] if s['id'] in hq and s.get('title')]
            line('본사가 할 일', '이 부분은 사업장 장부에 없습니다(본사 파일의 "본사 확인" 시트에 기록): ' + ', '.join(titles))
        for s in form['sections']:
            if s['type'] != 'checklist' or s['id'] in hq:
                continue
            ws.cell(row=r, column=2, value=esc_label(s.get('title'))).font = F_SEC
            ws.cell(row=r, column=3, value='판정: ' + ' / '.join(s['scale'])).font = F_HINT
            r += 1
            for it in s['items']:
                ws.cell(row=r, column=2, value=it['code']).font = Font(name=FONT, size=10, bold=True, color=INK)
                ws.cell(row=r, column=3, value=it.get('group') or '').font = F_HINT
                cc = ws.cell(row=r, column=4, value=esc_label(it['text']))
                cc.font, cc.alignment = F_BASE, WRAP
                e = ws.cell(row=r, column=5, value=esc_label((it.get('basis') or '') + (f"  [HEC {it['hec']}]" if it.get('hec') else '')))
                e.font, e.alignment = F_HINT, WRAP
                ws.row_dimensions[r].height = max(16, 15 * max(len(it['text']) // 62 + 1, len(e.value or '') // 22 + 1))
                r += 1
        r += 1
        for c in range(2, 6):
            ws.cell(row=r, column=c).border = Border(top=Side(style='thin', color=LINE))
        r += 1
    return ws


# ───────────────────────── 사업장 파일 ─────────────────────────
def build_site(fd, books, mains, act):
    wb = Workbook()
    ctx = {'act': act, 'mains': mains, 'guide_row': {}, 'fd_version': fd.get('version', ''),
           'child_of': {(b.code, b.sec_id): b for b in books if b.kind == 'child'}}
    for b in books + [act]:
        assign_positions(b)
    write_site_start(wb, ctx, books)
    write_guide(wb, ctx, books, fd)
    lists_ws = wb.create_sheet('목록')
    lists = Lists(lists_ws)
    write_sheet(wb, act, lists, ctx)
    for b in books:
        write_sheet(wb, b, lists, ctx)
    # 시작 시트의 링크 행 번호는 양식 안내를 쓴 뒤에 정해진다 → 시트 머리 링크는 write_sheet에서 이미 사용
    lists_ws.sheet_state = 'hidden'
    wb.move_sheet('목록', offset=len(wb.sheetnames))
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    return wb, ctx


# ───────────────────────── 본사 파일 ─────────────────────────
def mirror_fields(b: Book):
    fs = [f for f in b.fields]
    return fs


def write_mirror(wb, b: Book, extra_calc):
    """본사 취합 시트: 사업장 시트와 같은 이름·같은 키, 늘 가로형."""
    ws = wb.create_sheet(b.name)
    form = b.form or {}
    ws.sheet_properties.tabColor = 'A9B1D6' if b.kind == 'child' else TAB.get(form.get('category', 'ledger'), '5B6178')
    ws.sheet_view.zoomScale = 90
    ws['A1'] = b.title
    ws['A1'].font = F_TITLE
    ws['A2'] = '취합 매크로가 채우는 시트입니다. 직접 고치면 다음 취합 때 지워집니다(본사 의견은 "본사 확인" 시트에).'
    ws['A2'].font = F_SUB
    m = Book(b.name, b.code, 'row', [f for f in b.fields if not (b.kind == 'act' and f.key == '_overdue')], 0,
             title=b.title, form=b.form, kind=b.kind)
    assign_positions(m)
    c = m.last_col
    for (c1, c2, title) in m.groups:
        cell = ws.cell(row=4, column=c1, value=title)
        cell.font, cell.fill = F_SEC, FILL_GROUP
        for x in range(c1, c2 + 1):
            ws.cell(row=4, column=x).fill = FILL_GROUP
    for f in m.fields:
        col = m.pos[f.key]
        lab = f"{f.key.split('.')[-1]} {f.short}" if f.kind == 'check' else f.label
        cell = ws.cell(row=5, column=col, value=lab)
        cell.font, cell.fill, cell.alignment, cell.border = F_HEAD, FILL_HEAD, WRAP_C, BOX
        ws.cell(row=6, column=col, value=f.key)
        ws.column_dimensions[CL(col)].width = min(row_width(f), 24)
        nf = f.fmt or NUMFMT.get(f.kind)
        if nf:
            ws.column_dimensions[CL(col)].number_format = nf
    m.mirror_calc = {}
    for (key, label, fx_fn, nf) in extra_calc:
        c += 1
        cell = ws.cell(row=5, column=c, value=label)
        cell.font, cell.fill, cell.alignment, cell.border = F_HEAD, PatternFill('solid', fgColor='5B6178'), WRAP_C, BOX
        ws.cell(row=6, column=c, value='#calc')
        ws.column_dimensions[CL(c)].width = 14
        for r in range(ROW_FIRST, ROW_FIRST + HQ_ACT_ROWS):
            cl = ws.cell(row=r, column=c, value=fx_fn(m, r))
            cl.fill, cl.font = FILL_CALC, F_CALC
            if nf:
                cl.number_format = nf
        m.mirror_calc[key] = c
    ws.row_dimensions[5].height = 48
    ws.row_dimensions[6].hidden = True
    ws.freeze_panes = f'C{ROW_FIRST}'
    ws.auto_filter.ref = f'A5:{CL(c)}5'
    return ws, m


def hq_col(mm, sheet, key):
    b = mm[sheet]
    col = CL(b.pos[key])
    return f"{q(sheet)}${col}:${col}"


def build_hq(fd, books, mains, act):
    wb = Workbook()
    ws = wb.active
    ws.title = '시작'
    ws.sheet_properties.tabColor = NAVY
    ws.sheet_view.showGridLines = False
    for c, w in zip('ABCDEF', (2, 22, 46, 30, 30, 2)):
        ws.column_dimensions[c].width = w
    ws['B1'] = 'HDS 안전장부 · 본사 취합'
    ws['B1'].font = F_TITLE
    ws['B2'] = '사업장 파일을 한 폴더에 모아 두고 취합 매크로를 실행하면, 모든 사업장 기록이 이 파일로 들어옵니다.'
    ws['B2'].font = F_SUB
    ws['B4'] = '설정'
    ws['B4'].font = F_SEC
    labels = [('사업장 파일 폴더', 'C5', '비워 두면 이 파일과 같은 폴더의 "사업장 파일" 폴더를 읽습니다.'),
              ('기준 월', 'C6', '제출 현황을 볼 달(예: 2026-11). 비우면 이번 달.'),
              ('마지막 취합', 'C7', '매크로가 적습니다.'), ('읽은 파일 수', 'C8', '매크로가 적습니다.')]
    for i, (lab, addr, hint) in enumerate(labels):
        r = 5 + i
        ws.cell(row=r, column=2, value=lab).font = F_BASE
        cl = ws[addr]
        cl.border, cl.font = BOX, Font(name=FONT, size=11, bold=True, color=INK)
        if i < 2:
            cl.fill = FILL_INPUT
        ws.cell(row=r, column=4, value=hint).font = F_HINT
    ws['C6'].number_format = 'yyyy-mm'
    ws['C7'].number_format = 'yyyy-mm-dd hh:mm'
    dv = DataValidation(type='date', operator='between', formula1='43831', formula2='73050', allow_blank=True)
    dv.showErrorMessage, dv.errorTitle, dv.error = True, '날짜', '2026-11 처럼 넣습니다.'
    ws.add_data_validation(dv)
    dv.add('C6')
    wb.defined_names['BASE_MONTH'] = DefinedName(
        'BASE_MONTH', attr_text="IF(ISNUMBER('시작'!$C$6),DATE(YEAR('시작'!$C$6),MONTH('시작'!$C$6),1),DATE(YEAR(TODAY()),MONTH(TODAY()),1))")
    for nm, ref in (('HQ_FOLDER', "'시작'!$C$5"), ('HQ_LAST', "'시작'!$C$7"), ('HQ_COUNT', "'시작'!$C$8"),
                    ('HQ_LOG', "'취합 기록'!$A$4"), ('HQ_SITES', "'사업장'!$A$5:$A$104")):
        wb.defined_names[nm] = DefinedName(nm, attr_text=ref)
    ws['B10'] = '쓰는 순서'
    ws['B10'].font = F_SEC
    steps = [
        '1. "사업장" 시트에 사업장 코드·이름·근무조 수를 적습니다. 코드는 사업장 파일 시작 시트의 코드와 같아야 합니다.',
        '2. 사업장용 파일(HDS_안전장부_사업장용.xlsx)을 복사해 사업장마다 보내고, 시작 시트에 코드를 적게 합니다.',
        '3. 매달 받은 사업장 파일을 "사업장 파일" 폴더에 넣습니다. 이름은 상관없고, 같은 사업장 파일이 여러 개면 가장 최근 파일만 읽습니다.',
        '4. Alt+F8 → "CollectSiteFiles" → 실행. 폴더의 파일을 처음부터 다시 읽어 시트를 새로 채웁니다(몇 번을 돌려도 같은 결과).',
        '5. "제출 현황"에서 기준 월에 빠진 제출을, "조치 현황"에서 기한 넘긴 조치를, "월별 요약"에서 사고·점검 추이를 봅니다.',
        '6. 확인·반려·의견은 "본사 확인" 시트에 적습니다. 취합 시트(양식 이름 시트)는 매크로가 다시 쓰므로 직접 고치지 않습니다.',
    ]
    for i, s in enumerate(steps):
        c = ws.cell(row=11 + i, column=2, value=s)
        c.font = F_BASE
        ws.merge_cells(start_row=11 + i, start_column=2, end_row=11 + i, end_column=5)
    ws['B18'] = '매크로 넣기(처음 한 번)'
    ws['B18'].font = F_SEC
    msteps = [
        '1. 이 파일을 연 상태에서 Alt+F11 (Visual Basic 편집기)',
        '2. 메뉴 파일 → 파일 가져오기 → "본사취합_매크로.bas" 선택 → 편집기 닫기',
        '3. 파일 → 다른 이름으로 저장 → 파일 형식 "Excel 매크로 사용 통합 문서(*.xlsm)"로 저장',
        '4. 다음부터 이 .xlsm 파일을 열고, 위쪽 노란 띠의 "콘텐츠 사용"을 누른 뒤 Alt+F8로 실행합니다.',
    ]
    for i, s in enumerate(msteps):
        c = ws.cell(row=19 + i, column=2, value=s)
        c.font = F_BASE
        ws.merge_cells(start_row=19 + i, start_column=2, end_row=19 + i, end_column=5)
    ws['B24'] = '매크로를 못 쓰면: 사업장 파일 시트와 이 파일의 같은 이름 시트는 칸 순서가 같습니다(세로형 양식은 행·열이 바뀜). 기록 부분을 복사해 "값 붙여넣기"로 맨 아래에 붙여도 됩니다.'
    ws['B24'].font = F_HINT
    ws['B24'].alignment = WRAP
    ws.merge_cells('B24:E24')
    ws.row_dimensions[24].height = 32

    # 사업장 목록
    sw = wb.create_sheet('사업장')
    sw.sheet_properties.tabColor = NAVY
    sw['A1'] = '사업장 목록'
    sw['A1'].font = F_TITLE
    sw['A2'] = '코드는 사업장 파일 시작 시트의 "사업장 코드"와 같게 적습니다. 상태가 종료면 제출 현황에서 뺍니다.'
    sw['A2'].font = F_SUB
    scols = [('코드', 10, None), ('사업장 이름', 22, None), ('고객사', 16, None), ('근무조 수', 9, None),
             ('상태', 8, ['운영', '종료']), ('폭염 점검 대상', 10, ['예', '아니오']), ('HEC 평가 대상', 10, ['예', '아니오']),
             ('다음 HEC 평가일', 13, None), ('안전보건 담당자', 14, None), ('연락처', 14, None),
             ('마지막으로 읽은 파일', 30, None), ('메모', 24, None)]
    for j, (h, w, opts) in enumerate(scols):
        c = sw.cell(row=4, column=1 + j, value=h)
        c.font, c.fill, c.alignment = F_HEAD, FILL_HEAD, WRAP_C
        sw.column_dimensions[CL(1 + j)].width = w
        if opts:
            dvx = DataValidation(type='list', formula1='"' + ','.join(opts) + '"', allow_blank=True)
            sw.add_data_validation(dvx)
            dvx.add(f'{CL(1 + j)}5:{CL(1 + j)}104')
    for r in range(5, 105):
        for j in range(len(scols)):
            sw.cell(row=r, column=1 + j).border = BOX
        sw.cell(row=r, column=8).number_format = 'yyyy-mm-dd'
        sw.cell(row=r, column=11, value=f"=IF(A{r}=\"\",\"\",IFERROR(LOOKUP(2,1/('취합 기록'!$C$5:$C$500=A{r}),'취합 기록'!$B$5:$B$500),\"아직 없음\"))").font = F_CALC
    sw.row_dimensions[4].height = 32
    sw.freeze_panes = 'C5'

    # 취합 시트(사업장 시트와 같은 이름)
    for b in books + [act]:
        assign_positions(b)
    mm = {}
    for b in [act] + books:
        extra = []
        if b.kind == 'act':
            extra = [('overdue', '기한경과(오늘 기준)',
                      lambda m, r: (f'=IF(OR(${CL(m.pos["_site"])}{r}="",${CL(m.pos["due"])}{r}="",${CL(m.pos["status"])}{r}="완료",${CL(m.pos["status"])}{r}="보류"),"",'
                                    f'IF(${CL(m.pos["due"])}{r}<TODAY(),"기한경과 "&(TODAY()-${CL(m.pos["due"])}{r})&"일",""))'), None),
                     ('hq', '본사 확인',
                      lambda m, r: f'=IF(${CL(m.pos["_id"])}{r}="","",IFERROR(INDEX(\'본사 확인\'!$E:$E,MATCH(${CL(m.pos["_id"])}{r},\'본사 확인\'!$C:$C,0)),""))', None)]
        wsx, m = write_mirror(wb, b, extra)
        mm[b.name] = m
        if b.kind == 'act':
            oc = CL(m.mirror_calc['overdue'])
            wsx.conditional_formatting.add(f'{oc}{ROW_FIRST}:{oc}{ROW_FIRST + HQ_ACT_ROWS - 1}',
                                           FormulaRule(formula=[f'LEFT({oc}{ROW_FIRST},4)="기한경과"'], **CF_BAD))

    write_status(wb, mm, mains, act)
    write_act_status(wb, mm, act)
    write_monthly(wb, mm, mains, act)
    write_review(wb)
    write_log(wb)
    # 순서: 시작, 사업장, 제출 현황, 조치 현황, 월별 요약, 본사 확인, 취합 기록, (취합 시트들)
    order = ['시작', '사업장', '제출 현황', '조치 현황', '월별 요약', '본사 확인', '취합 기록']
    for i, name in enumerate(order):
        wb.move_sheet(name, offset=i - wb.sheetnames.index(name))
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    return wb, mm


def site_rows(ws, r0, n=60, col_code='A', col_name='B'):
    for i in range(n):
        r = r0 + i
        sr = 5 + i
        ws[f'{col_code}{r}'] = f"=IF(OR('사업장'!$A{sr}=\"\",'사업장'!$E{sr}=\"종료\"),\"\",'사업장'!$A{sr})"
        ws[f'{col_name}{r}'] = f"=IF({col_code}{r}=\"\",\"\",'사업장'!$B{sr})"


def write_status(wb, mm, mains, act):
    ws = wb.create_sheet('제출 현황')
    ws.sheet_properties.tabColor = 'D42A1E'
    ws.sheet_view.showGridLines = False
    ws['A1'] = '제출 현황'
    ws['A1'].font = F_TITLE
    ws['A2'] = ('="기준 월 "&YEAR(BASE_MONTH)&"년 "&MONTH(BASE_MONTH)&"월  ·  월간보고 "&MONTH($Z$7)&"월분  ·  분기 양식 "&YEAR($Z$3)&"년 "'
                '&INT((MONTH($Z$3)+2)/3)&"분기  ·  반기 양식 "&YEAR($Z$5)&"년 "&IF(MONTH($Z$5)<7,"상","하")&"반기'
                '   (기준 월은 시작 시트에서 바꿉니다)"')
    ws['A2'].font = F_SUB
    # 숨은 계산 칸: 기간 시작·끝, 마감일
    H = {'ms': 'Z1', 'me': 'Z2', 'qs': 'Z3', 'qe': 'Z4', 'hs': 'Z5', 'he': 'Z6'}
    ws['Y1'], ws['Z1'] = '월 시작', '=BASE_MONTH'
    ws['Y2'], ws['Z2'] = '월 끝', '=EOMONTH(BASE_MONTH,0)'
    # 분기·반기·월간보고는 '기준 월 바로 전 달'이 속한 기간을 본다: 그 기간의 마감이 기준 월에 돌아온다.
    ws['Y7'], ws['Z7'] = '지난달 시작', '=DATE(YEAR(BASE_MONTH),MONTH(BASE_MONTH)-1,1)'
    ws['Y8'], ws['Z8'] = '지난달 끝', '=EOMONTH(Z7,0)'
    ws['Y3'], ws['Z3'] = '분기 시작', '=DATE(YEAR(Z7),INT((MONTH(Z7)-1)/3)*3+1,1)'
    ws['Y4'], ws['Z4'] = '분기 끝', '=EOMONTH(Z3,2)'
    ws['Y5'], ws['Z5'] = '반기 시작', '=DATE(YEAR(Z7),IF(MONTH(Z7)<7,1,7),1)'
    ws['Y6'], ws['Z6'] = '반기 끝', '=EOMONTH(Z5,5)'
    for a in ('Z1', 'Z2', 'Z3', 'Z4', 'Z5', 'Z6', 'Z7', 'Z8'):
        ws[a].number_format = 'yyyy-mm-dd'
    ws.column_dimensions['Y'].hidden = True
    ws.column_dimensions['Z'].hidden = True
    A = lambda sheet, key: hq_col(mm, sheet, key)
    S = lambda code: mains[code].name

    def cnt(code, s, e, extra=''):
        sh = S(code)
        return f'COUNTIFS({A(sh, "_site")},$A{{r}},{A(sh, "_date")},">="&{s},{A(sh, "_date")},"<="&{e}{extra})'

    def due_status(count_expr, due_expr, ok_word='제출', miss_word='미제출'):
        return f'=IF($A{{r}}="","",IF({count_expr}>0,"{ok_word} "&{count_expr},IF(TODAY()>{due_expr},"{miss_word}","마감 전")))'
    ms, me, qs, qe, hs, he, ps, pe = '$Z$1', '$Z$2', '$Z$3', '$Z$4', '$Z$5', '$Z$6', '$Z$7', '$Z$8'
    SW = q('사업장')
    AC = act.name
    open_crit = f',{A(AC, "status")},"<>완료",{A(AC, "status")},"<>보류"'
    cols = [
        ('코드', 9, None), ('사업장', 18, None),
        ('일일점검\n제출', 8, f'=IF($A{{r}}="","",{cnt("F07", ms, me)})'),
        ('일일점검\n기대', 8, f'=IF($A{{r}}="","",MAX(0,MIN({me},TODAY()-1)-{ms}+1)*MAX(1,N(INDEX({SW}$D:$D,MATCH($A{{r}},{SW}$A:$A,0)))))'),
        ('일일점검\n제출률', 9, '=IF(OR($A{r}="",N($D{r})=0),"",MIN(1,$C{r}/$D{r}))'),
        ('월간보고\n(지난달 분)', 11, due_status(cnt('F09', ps, pe), f'DATE(YEAR({ps}),MONTH({ps})+1,5)')),
        ('폭염 점검\n(4~9월)', 11, f'=IF($A{{r}}="","",IF(OR(MONTH({ms})<4,MONTH({ms})>9,INDEX({SW}$F:$F,MATCH($A{{r}},{SW}$A:$A,0))="아니오"),"해당없음",'
                                  + due_status(cnt('F06', ms, me), me)[1:] + '))'),
        ('보호구 실사\n(분기)', 11, due_status(cnt('F08B', qs, qe), f'{qe}+10')),
        ('분기 점검\n(N4)', 11, due_status(cnt('N4', qs, qe), f'{qe}+10')),
        ('중지권 점검\n(반기)', 11, due_status(cnt('F10B', hs, he), f'{he}+10')),
        ('안전교육\n(반기)', 11, due_status(cnt('N1', hs, he), f'{he}+7', '실시', '미실시')),
        ('비상훈련\n(반기)', 11, due_status(cnt('N2', hs, he), f'{he}+7', '실시', '미실시')),
        ('위험성평가\n최근일', 11, f'=IF($A{{r}}="","",IFERROR(1/(1/SUMPRODUCT(MAX(({q(S("F01"))}$A$7:$A$20000=$A{{r}})*({q(S("F01"))}${CL(mm[S("F01")].pos["_date"])}$7:${CL(mm[S("F01")].pos["_date"])}$20000)))),"없음"))'),
        ('위험성평가\n다음 기한', 11, '=IF(OR($A{r}="",$M{r}="없음"),"",$M{r}+365-TODAY())'),
        ('사고\n(이 달)', 7, f'=IF($A{{r}}="","",{cnt("F04", ms, me, "," + A(S("F04"), "kind") + ",\"재해\"")})'),
        ('아차\n(이 달)', 7, f'=IF($A{{r}}="","",{cnt("F04", ms, me, "," + A(S("F04"), "kind") + ",\"아차사고\"")}+{cnt("F02", ms, me, "," + A(S("F02"), "kind") + ",\"아차사고\"")})'),
        ('수칙위반\n(이 달)', 8, f'=IF($A{{r}}="","",{cnt("F05", ms, me)})'),
        ('작업중지\n(이 달)', 8, f'=IF($A{{r}}="","",{cnt("F10", ms, me)})'),
        ('소통센터\n(이 달)', 8, f'=IF($A{{r}}="","",{cnt("F02", ms, me)})'),
        ('미결 조치', 8, f'=IF($A{{r}}="","",COUNTIFS({A(AC, "_site")},$A{{r}}{open_crit}))'),
        ('기한경과\n조치', 8, f'=IF($A{{r}}="","",COUNTIFS({A(AC, "_site")},$A{{r}}{open_crit},{A(AC, "due")},"<"&TODAY()))'),
        ('높음\n미결', 7, f'=IF($A{{r}}="","",COUNTIFS({A(AC, "_site")},$A{{r}}{open_crit},{A(AC, "level")},"높음"))'),
    ]
    hr = 4
    for j, (h, w, _) in enumerate(cols):
        c = ws.cell(row=hr, column=1 + j, value=h)
        c.font, c.fill, c.alignment, c.border = F_HEAD, FILL_HEAD, WRAP_C, BOX
        ws.column_dimensions[CL(1 + j)].width = w
    ws.row_dimensions[hr].height = 34
    n = 60
    site_rows(ws, hr + 1, n)
    for i in range(n):
        r = hr + 1 + i
        for j, (h, w, fx) in enumerate(cols):
            cell = ws.cell(row=r, column=1 + j)
            if fx:
                cell.value = fx.format(r=r)
            cell.border, cell.font = BOX, F_BASE
            cell.alignment = CENTER if j >= 2 else Alignment(vertical='center')
        ws[f'E{r}'].number_format = '0%'
        ws[f'M{r}'].number_format = 'yyyy-mm-dd'
        ws[f'N{r}'].number_format = '"D-"0;"경과 "0"일";"오늘"'
    last = hr + n
    rng = f'F{hr + 1}:L{last}'
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT(F{hr + 1},2)="미제"'], **CF_BAD))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT(F{hr + 1},2)="미실"'], **CF_BAD))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR(LEFT(F{hr + 1},2)="제출",LEFT(F{hr + 1},2)="실시")'], **CF_GOOD))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR(F{hr + 1}="마감 전",F{hr + 1}="해당없음")'], **CF_GREY))
    ws.conditional_formatting.add(f'E{hr + 1}:E{last}', FormulaRule(formula=[f'AND(E{hr + 1}<>"",E{hr + 1}<0.85)'], **CF_BAD))
    ws.conditional_formatting.add(f'E{hr + 1}:E{last}', FormulaRule(formula=[f'AND(E{hr + 1}<>"",E{hr + 1}<0.95)'], **CF_WARN))
    ws.conditional_formatting.add(f'E{hr + 1}:E{last}', FormulaRule(formula=[f'AND(E{hr + 1}<>"",E{hr + 1}>=0.95)'], **CF_GOOD))
    ws.conditional_formatting.add(f'N{hr + 1}:N{last}', FormulaRule(formula=[f'AND(ISNUMBER(N{hr + 1}),N{hr + 1}<0)'], **CF_BAD))
    ws.conditional_formatting.add(f'N{hr + 1}:N{last}', FormulaRule(formula=[f'AND(ISNUMBER(N{hr + 1}),N{hr + 1}<=30)'], **CF_WARN))
    ws.conditional_formatting.add(f'M{hr + 1}:M{last}', FormulaRule(formula=[f'M{hr + 1}="없음"'], **CF_BAD))
    for col in ('O', 'U', 'V'):      # 사고·기한경과 조치·높음 미결
        ws.conditional_formatting.add(f'{col}{hr + 1}:{col}{last}', FormulaRule(formula=[f'N({col}{hr + 1})>0'], **CF_BAD))
    for col in ('P', 'Q', 'R', 'T'):
        ws.conditional_formatting.add(f'{col}{hr + 1}:{col}{last}', FormulaRule(formula=[f'N({col}{hr + 1})>0'], **CF_WARN))
    ws.freeze_panes = f'C{hr + 1}'
    lg = last + 2
    ws.cell(row=lg, column=1, value='읽는 법').font = F_SEC
    notes = ['· 제출 n: 기준 기간에 n건 있음  · 마감 전: 아직 마감이 안 됨  · 미제출·미실시: 마감이 지났는데 없음',
             '· 일일점검 기대 = 지난 날짜 수 × 근무조 수(오늘은 빼고 셈). 제출률 95% 이상 초록, 85~95% 노랑, 85% 미만 빨강',
             '· 월간보고는 지난달 실적(기준 월 5일 마감). 분기·반기 양식은 기준 월 바로 전 달이 속한 기간을 봅니다(마감: 기간 끝 + 10일, 교육·훈련은 + 7일).',
             '  그래서 1월에 보면 지난해 4분기·하반기 제출 여부가, 2월부터는 새 기간이 보입니다. 지난 기간은 시작 시트의 기준 월을 바꿔 봅니다.',
             '· 위험성평가 다음 기한 = 최근 평가일 + 1년. 30일 안이면 노랑, 지나면 빨강']
    for i, t in enumerate(notes):
        ws.cell(row=lg + 1 + i, column=1, value=t).font = F_HINT
    return ws


def write_act_status(wb, mm, act):
    ws = wb.create_sheet('조치 현황')
    ws.sheet_properties.tabColor = 'D42A1E'
    ws.sheet_view.showGridLines = False
    ws['A1'] = '조치 현황'
    ws['A1'].font = F_TITLE
    ws['A2'] = '사업장별 미결 조치. 목록 전체는 "조치대장" 시트에서 필터(기한경과 열)로 봅니다.'
    ws['A2'].font = F_SUB
    A = lambda key: hq_col(mm, act.name, key)
    open_c = f',{A("status")},"<>완료",{A("status")},"<>보류"'
    heads = [('코드', 9), ('사업장', 18), ('전체 조치', 9), ('미결', 8), ('기한경과', 9), ('임박(3일 안)', 10),
             ('높음 미결', 9), ('고객사 이관', 10), ('기준 월\n완료', 10), ('적기 완료율\n(올해)', 11)]
    for j, (h, w) in enumerate(heads):
        c = ws.cell(row=4, column=1 + j, value=h)
        c.font, c.fill, c.alignment, c.border = F_HEAD, FILL_HEAD, WRAP_C, BOX
        ws.column_dimensions[CL(1 + j)].width = w
    ws.row_dimensions[4].height = 34
    site_rows(ws, 5)
    for i in range(60):
        r = 5 + i
        f = {
            'C': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r}))',
            'D': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r}{open_c}))',
            'E': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r}{open_c},{A("due")},"<"&TODAY()))',
            'F': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r}{open_c},{A("due")},">="&TODAY(),{A("due")},"<="&TODAY()+3))',
            'G': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r}{open_c},{A("level")},"높음"))',
            'H': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r},{A("status")},"고객사 이관"))',
            'I': f'=IF($A{r}="","",COUNTIFS({A("_site")},$A{r},{A("doneAt")},">="&BASE_MONTH,{A("doneAt")},"<="&EOMONTH(BASE_MONTH,0)))',
            'J': (f'=IF($A{r}="","",IFERROR(SUMPRODUCT(({q(act.name)}${CL(mm[act.name].pos["_site"])}$7:${CL(mm[act.name].pos["_site"])}${ROW_FIRST + HQ_ACT_ROWS - 1}=$A{r})'
                  f'*ISNUMBER({q(act.name)}${CL(mm[act.name].pos["doneAt"])}$7:${CL(mm[act.name].pos["doneAt"])}${ROW_FIRST + HQ_ACT_ROWS - 1})'
                  f'*ISNUMBER({q(act.name)}${CL(mm[act.name].pos["due"])}$7:${CL(mm[act.name].pos["due"])}${ROW_FIRST + HQ_ACT_ROWS - 1})'
                  f'*({q(act.name)}${CL(mm[act.name].pos["doneAt"])}$7:${CL(mm[act.name].pos["doneAt"])}${ROW_FIRST + HQ_ACT_ROWS - 1}<={q(act.name)}${CL(mm[act.name].pos["due"])}$7:${CL(mm[act.name].pos["due"])}${ROW_FIRST + HQ_ACT_ROWS - 1}))'
                  f'/COUNTIFS({A("_site")},$A{r},{A("doneAt")},">="&DATE(YEAR(TODAY()),1,1)),""))'),
        }
        for col, fx in f.items():
            ws[f'{col}{r}'] = fx
        for j in range(len(heads)):
            cell = ws.cell(row=r, column=1 + j)
            cell.border, cell.font = BOX, F_BASE
            cell.alignment = CENTER if j >= 2 else Alignment(vertical='center')
        ws[f'J{r}'].number_format = '0%'
    ws.conditional_formatting.add('E5:E64', FormulaRule(formula=['N(E5)>0'], **CF_BAD))
    ws.conditional_formatting.add('F5:G64', FormulaRule(formula=['N(F5)>0'], **CF_WARN))
    ws.freeze_panes = 'C5'


def write_monthly(wb, mm, mains, act):
    ws = wb.create_sheet('월별 요약')
    ws.sheet_properties.tabColor = '187A4C'
    ws.sheet_view.showGridLines = False
    ws['A1'] = '월별 요약'
    ws['A1'].font = F_TITLE
    ws['A2'] = '연도와 사업장을 고르면 달마다 건수가 나옵니다(사업장 칸에 "전체" 또는 코드).'
    ws['A2'].font = F_SUB
    ws['A3'], ws['B3'] = '연도', '=YEAR(BASE_MONTH)'
    ws['C3'], ws['D3'] = '사업장', '전체'
    for a in ('B3', 'D3'):
        ws[a].fill, ws[a].border, ws[a].font = FILL_INPUT, BOX, Font(name=FONT, size=11, bold=True)
    dv = DataValidation(type='custom', formula1='TRUE', allow_blank=True)
    dv.showInputMessage, dv.promptTitle, dv.prompt = True, '사업장', '"전체" 또는 사업장 코드(예: S001)'
    ws.add_data_validation(dv)
    dv.add('D3')
    crit = 'IF($D$3="전체","*",$D$3)'
    A = lambda sheet, key: hq_col(mm, sheet, key)
    S = lambda code: mains[code].name

    def c(code, extra=''):
        sh = S(code)
        return (f'COUNTIFS({A(sh, "_site")},{crit},{A(sh, "_date")},">="&$Y{{r}},{A(sh, "_date")},"<="&$Z{{r}}{extra})')
    AC = act.name
    cols = [
        ('월', 6, '={m}'),
        ('사고', 7, '=' + c('F04', ',' + A(S('F04'), 'kind') + ',"재해"')),
        ('아차사고', 8, '=' + c('F04', ',' + A(S('F04'), 'kind') + ',"아차사고"') + '+' + c('F02', ',' + A(S('F02'), 'kind') + ',"아차사고"')),
        ('수칙위반', 8, '=' + c('F05')),
        ('작업중지', 8, '=' + c('F10')),
        ('소통센터\n접수', 9, '=' + c('F02')),
        ('일일점검\n제출', 9, '=' + c('F07')),
        ('일일점검\n평균 양호율', 11, f'=IFERROR(AVERAGEIFS({A(S("F07"), "sec_items._rate")},{A(S("F07"), "_site")},{crit},{A(S("F07"), "_date")},">="&$Y{{r}},{A(S("F07"), "_date")},"<="&$Z{{r}}),"")'),
        ('일일점검\n주의·불량', 10, f'=SUMIFS({A(S("F07"), "sec_items._bad")},{A(S("F07"), "_site")},{crit},{A(S("F07"), "_date")},">="&$Y{{r}},{A(S("F07"), "_date")},"<="&$Z{{r}})'),
        ('안전교육\n실시', 9, '=' + c('N1')),
        ('교육 참석\n연인원', 9, f'=SUMIFS({A(S("N1"), "attendCount")},{A(S("N1"), "_site")},{crit},{A(S("N1"), "_date")},">="&$Y{{r}},{A(S("N1"), "_date")},"<="&$Z{{r}})'),
        ('비상훈련', 8, '=' + c('N2')),
        ('작업허가\n발행', 9, '=' + c('N3', ',' + A(S('N3'), 'decision') + ',"허가"')),
        ('신규 조치', 9, f'=COUNTIFS({A(AC, "_site")},{crit},{A(AC, "_date")},">="&$Y{{r}},{A(AC, "_date")},"<="&$Z{{r}})'),
        ('완료 조치', 9, f'=COUNTIFS({A(AC, "_site")},{crit},{A(AC, "doneAt")},">="&$Y{{r}},{A(AC, "doneAt")},"<="&$Z{{r}})'),
    ]
    for j, (h, w, _) in enumerate(cols):
        cell = ws.cell(row=5, column=1 + j, value=h)
        cell.font, cell.fill, cell.alignment, cell.border = F_HEAD, FILL_HEAD, WRAP_C, BOX
        ws.column_dimensions[CL(1 + j)].width = w
    ws.row_dimensions[5].height = 34
    for m in range(1, 13):
        r = 5 + m
        ws[f'Y{r}'] = f'=DATE($B$3,{m},1)'
        ws[f'Z{r}'] = f'=EOMONTH(Y{r},0)'
        for j, (h, w, fx) in enumerate(cols):
            cell = ws.cell(row=r, column=1 + j, value=fx.format(r=r, m=m) if j else f'{m}월')
            cell.border, cell.font, cell.alignment = BOX, F_BASE, CENTER
        ws[f'H{r}'].number_format = '0.0%'
    r = 18
    ws.cell(row=r, column=1, value='합계').font = Font(name=FONT, size=10, bold=True)
    for j in range(1, len(cols)):
        col = CL(1 + j)
        if col == 'H':
            continue
        cell = ws.cell(row=r, column=1 + j, value=f'=SUM({col}6:{col}17)')
        cell.font, cell.alignment, cell.border = Font(name=FONT, size=10, bold=True), CENTER, BOX
    ws.column_dimensions['Y'].hidden = True
    ws.column_dimensions['Z'].hidden = True
    for col in ('B', 'C', 'D', 'E'):
        ws.conditional_formatting.add(f'{col}6:{col}17', FormulaRule(formula=[f'N({col}6)>0'], **CF_WARN))


def write_review(wb):
    ws = wb.create_sheet('본사 확인')
    ws.sheet_properties.tabColor = '5B6178'
    ws['A1'] = '본사 확인'
    ws['A1'].font = F_TITLE
    ws['A2'] = '본사 검토·종결·반려·불리한 처우 확인(D+30) 같은 본사 몫의 기록을 여기에 적습니다. 매크로가 지우지 않습니다.'
    ws['A2'].font = F_SUB
    heads = [('사업장', 9, None), ('양식', 16, [f"{c} {n.split(' ', 1)[1]}" for c, n in SHEET.items()] + ['조치대장']),
             ('기록번호·조치번호', 24, None), ('구분', 14, ['검토', '종결', '불리한 처우 확인', '경영책임자 보고', '기타']),
             ('결과', 10, ['확인', '반려', '보완 요청']), ('확인일', 11, None), ('확인자', 10, None), ('의견·반려 사유', 50, None)]
    for j, (h, w, opts) in enumerate(heads):
        c = ws.cell(row=4, column=1 + j, value=h)
        c.font, c.fill, c.alignment = F_HEAD, FILL_HEAD, WRAP_C
        ws.column_dimensions[CL(1 + j)].width = w
        if opts:
            dv = DataValidation(type='list', formula1='"' + ','.join(opts) + '"' if len(','.join(opts)) < 250 else None, allow_blank=True)
            if dv.formula1 is None:
                for k, o in enumerate(opts):
                    ws.cell(row=1 + k, column=30, value=o)
                ws.column_dimensions['AD'].hidden = True
                dv.formula1 = f'$AD$1:$AD${len(opts)}'
            ws.add_data_validation(dv)
            dv.add(f'{CL(1 + j)}5:{CL(1 + j)}1004')
    for r in range(5, 1005):
        ws.cell(row=r, column=6).number_format = 'yyyy-mm-dd'
    ws.freeze_panes = 'A5'


def write_log(wb):
    ws = wb.create_sheet('취합 기록')
    ws.sheet_properties.tabColor = '8C92AC'
    ws['A1'] = '취합 기록'
    ws['A1'].font = F_TITLE
    ws['A2'] = '매크로를 돌릴 때마다 새로 씁니다. 사업장 코드가 목록에 없거나 시트가 빠진 파일은 메모에 적힙니다.'
    ws['A2'].font = F_SUB
    heads = [('취합 시각', 18), ('파일 이름', 34), ('사업장 코드', 11), ('사업장 이름', 18), ('읽은 기록 수', 11),
             ('파일 저장 시각', 18), ('메모', 60)]
    for j, (h, w) in enumerate(heads):
        c = ws.cell(row=4, column=1 + j, value=h)
        c.font, c.fill, c.alignment = F_HEAD, FILL_HEAD, WRAP_C
        ws.column_dimensions[CL(1 + j)].width = w
    ws.freeze_panes = 'A5'


# ───────────────────────── 매크로(.bas) ─────────────────────────
def u(s):
    """한글을 \\uXXXX로 바꿔 VBA 문자열 안에서 U()로 되돌린다(어느 나라 윈도에서도 깨지지 않게)."""
    return ''.join(ch if ord(ch) < 128 else '\\u%04X' % ord(ch) for ch in s)


def bas_source():
    S = lambda s: f'U("{u(s)}")'
    code = f"""Attribute VB_Name = "HDSCollect"
' HDS safety ledger - collect site workbooks into this HQ workbook.
' Run: Alt+F8 -> CollectSiteFiles.
' Korean text is stored as \\uXXXX and decoded by U(), so the module imports cleanly on any Windows code page.
' Cells are found by defined names: HQ_FOLDER, HQ_LAST, HQ_COUNT, HQ_LOG, HQ_SITES (HQ book) and SITE_CODE, SITE_NAME (site book).
Option Explicit

Private Const DATA_ROW As Long = 7
Private Const KEY_ROW As Long = 6
Private Const COL_KEY_ROW0 As Long = 5
Private Const COL_FIRST As Long = 4

Public Sub CollectSiteFiles()
    Dim hq As Workbook, folder As String, sep As String
    Dim cFolder As Range, cLast As Range, cCount As Range, logTop As Range, logWs As Worksheet
    Dim oldCalc As Long, changed As Boolean
    Set hq = ThisWorkbook
    Set cFolder = NamedCell(hq, "HQ_FOLDER")
    Set cLast = NamedCell(hq, "HQ_LAST")
    Set cCount = NamedCell(hq, "HQ_COUNT")
    Set logTop = NamedCell(hq, "HQ_LOG")
    If cFolder Is Nothing Or logTop Is Nothing Then
        Notify {S("본사 취합 파일이 아닙니다(이름 정의 HQ_FOLDER·HQ_LOG를 찾지 못함).")}, vbExclamation
        Exit Sub
    End If
    Set logWs = logTop.Worksheet
    sep = "\\"
    If InStr(hq.Path, "/") > 0 Then sep = "/"
    folder = Trim(S2(cFolder.Cells(1, 1).Value))
    If folder = "" Then folder = hq.Path & sep & {S("사업장 파일")}
    If Right(folder, 1) <> sep Then folder = folder & sep
    If Not FolderExists(folder) Then
        Notify {S("폴더가 없습니다: ")} & folder, vbExclamation
        Exit Sub
    End If

    ' 1) list the workbooks in the folder
    Dim files() As String, n As Long, f As String
    ReDim files(0)
    f = Dir(folder & "*.xls*")
    Do While f <> ""
        If Left(f, 2) <> "~$" And LCase(f) <> LCase(hq.Name) Then
            n = n + 1
            ReDim Preserve files(n)
            files(n) = f
        End If
        f = Dir()
    Loop
    If n = 0 Then
        Notify {S("폴더에 엑셀 파일이 없습니다: ")} & folder, vbExclamation
        Exit Sub
    End If

    On Error GoTo Fail
    oldCalc = Application.Calculation
    changed = True
    Application.ScreenUpdating = False
    Application.DisplayAlerts = False
    Application.EnableEvents = False
    Application.Calculation = xlCalculationManual

    ' 2) clear the collected sheets and the log
    Dim ws As Worksheet, k As Long, nextRows() As Long
    ReDim nextRows(1 To hq.Worksheets.Count)
    For k = 1 To hq.Worksheets.Count
        Set ws = hq.Worksheets(k)
        nextRows(k) = DATA_ROW
        If S2(ws.Cells(KEY_ROW, 1).Value) = "_site" Then ClearData ws
    Next k
    Dim lastLog As Long, logRow As Long
    logRow = logTop.Row + 1
    lastLog = LastUsedRow(logWs)
    If lastLog >= logRow Then logWs.Range(logWs.Cells(logRow, logTop.Column), logWs.Cells(lastLog, logTop.Column + 6)).ClearContents

    ' 3) read the site code and saved time of every file; keep the newest file per site
    Dim codes() As String, stamps() As Date, ok() As Boolean, i As Long, j As Long
    Dim wb As Workbook, wasOpen As Boolean, cSite As Range, nowStamp As Date
    ReDim codes(n): ReDim stamps(n): ReDim ok(n)
    nowStamp = Now
    For i = 1 To n
        stamps(i) = FileStamp(folder & files(i))
        Set wb = OpenBook(folder, files(i), wasOpen)
        If wb Is Nothing Then
            WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), "", "", 0, stamps(i), {S("열지 못했습니다.")}
        Else
            Set cSite = NamedCell(wb, "SITE_CODE")
            If cSite Is Nothing Then
                WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), "", "", 0, stamps(i), {S("사업장 장부가 아닙니다(건너뜀).")}
            Else
                codes(i) = Trim(S2(cSite.Cells(1, 1).Value))
                If codes(i) = "" Then
                    WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), "", "", 0, stamps(i), {S("시작 시트에 사업장 코드가 비어 있습니다(건너뜀).")}
                Else
                    ok(i) = True
                End If
            End If
            If Not wasOpen Then wb.Close SaveChanges:=False
        End If
    Next i
    For i = 1 To n
        If ok(i) Then
            For j = 1 To n
                If j <> i And ok(j) And codes(j) = codes(i) Then
                    If stamps(j) > stamps(i) Or (stamps(j) = stamps(i) And j > i) Then
                        ok(i) = False
                        WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), codes(i), "", 0, stamps(i), {S("같은 사업장의 더 최근 파일이 있어 건너뜀: ")} & files(j)
                        Exit For
                    End If
                End If
            Next j
        End If
    Next i

    ' 4) copy the records
    Dim total As Long, cnt As Long, used As Long, note As String, src As Worksheet
    For i = 1 To n
        If ok(i) Then
            Set wb = OpenBook(folder, files(i), wasOpen)
            If wb Is Nothing Then
                WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), codes(i), "", 0, stamps(i), {S("열지 못했습니다.")}
            Else
                cnt = 0
                note = ""
                For k = 1 To hq.Worksheets.Count
                    Set ws = hq.Worksheets(k)
                    If S2(ws.Cells(KEY_ROW, 1).Value) = "_site" Then
                        Set src = GetSheet(wb, ws.Name)
                        If src Is Nothing Then
                            note = note & {S("시트 없음: ")} & ws.Name & "; "
                        Else
                            cnt = cnt + CopySheet(src, ws, nextRows(k))
                        End If
                    End If
                Next k
                If Not SiteKnown(hq, codes(i)) Then note = note & {S("사업장 시트에 없는 코드입니다. ")}
                WriteLog logWs, logTop.Column, logRow, nowStamp, files(i), codes(i), NamedText(wb, "SITE_NAME"), cnt, stamps(i), note
                total = total + cnt
                used = used + 1
                If Not wasOpen Then wb.Close SaveChanges:=False
            End If
        End If
    Next i

    If Not cLast Is Nothing Then cLast.Cells(1, 1).Value = nowStamp
    If Not cCount Is Nothing Then cCount.Cells(1, 1).Value = used
    RestoreApp oldCalc
    Notify {S("취합을 마쳤습니다.")} & vbCrLf & {S("읽은 사업장 파일: ")} & used & vbCrLf & {S("가져온 기록·조치 줄 수: ")} & total & vbCrLf & {S("자세한 내용은 취합 기록 시트에 있습니다.")}, vbInformation
    Exit Sub
Fail:
    Dim msg As String
    msg = Err.Description
    If changed Then RestoreApp oldCalc
    Notify {S("취합 중 오류가 났습니다: ")} & msg, vbCritical
End Sub

Private Sub RestoreApp(oldCalc As Long)
    On Error Resume Next
    Application.Calculation = oldCalc
    Application.Calculate
    Application.EnableEvents = True
    Application.DisplayAlerts = True
    Application.ScreenUpdating = True
End Sub

Private Sub Notify(msg As String, style As Long)
    MsgBox msg, style, "HDS"
End Sub

Private Function NamedCell(wb As Workbook, nm As String) As Range
    On Error Resume Next
    Set NamedCell = wb.Names(nm).RefersToRange
    If Err.Number <> 0 Then Set NamedCell = Nothing
    Err.Clear
End Function

Private Function NamedText(wb As Workbook, nm As String) As String
    Dim c As Range
    Set c = NamedCell(wb, nm)
    If Not c Is Nothing Then NamedText = S2(c.Cells(1, 1).Value)
End Function

Private Function FolderExists(p As String) As Boolean
    On Error Resume Next
    FolderExists = (Len(Dir(p, vbDirectory)) > 0)
    Err.Clear
End Function

Private Function FileStamp(p As String) As Date
    On Error Resume Next
    FileStamp = FileDateTime(p)
    Err.Clear
End Function

Private Function GetSheet(wb As Workbook, nm As String) As Worksheet
    On Error Resume Next
    Set GetSheet = wb.Worksheets(nm)
    If Err.Number <> 0 Then Set GetSheet = Nothing
    Err.Clear
End Function

' Opens a site workbook read-only. A workbook that is already open is used as it is and left open.
Private Function OpenBook(folder As String, fileName As String, wasOpen As Boolean) As Workbook
    Dim w As Workbook, nm As String
    wasOpen = False
    On Error Resume Next
    For Each w In Application.Workbooks
        nm = ""
        nm = w.Name
        If Len(nm) > 0 Then
            If LCase(nm) = LCase(fileName) Then
                Set OpenBook = w
                wasOpen = True
                Exit Function
            End If
        End If
    Next w
    Err.Clear
    Set OpenBook = Workbooks.Open(Filename:=folder & fileName, UpdateLinks:=0, ReadOnly:=True)
    If Err.Number <> 0 Then Set OpenBook = Nothing
    Err.Clear
End Function

Private Sub ClearData(ws As Worksheet)
    Dim lastRow As Long, lastCol As Long
    lastCol = DataColumns(ws)
    lastRow = LastUsedRow(ws)
    If lastRow >= DATA_ROW And lastCol > 0 Then
        ws.Range(ws.Cells(DATA_ROW, 1), ws.Cells(lastRow, lastCol)).ClearContents
    End If
End Sub

Private Function LastUsedRow(ws As Worksheet) As Long
    With ws.UsedRange
        LastUsedRow = .Row + .Rows.Count - 1
    End With
End Function

Private Function LastUsedCol(ws As Worksheet) As Long
    With ws.UsedRange
        LastUsedCol = .Column + .Columns.Count - 1
    End With
End Function

Private Function DataColumns(ws As Worksheet) As Long
    Dim c As Long
    c = 1
    Do While S2(ws.Cells(KEY_ROW, c).Value) <> "" And S2(ws.Cells(KEY_ROW, c).Value) <> "#calc"
        c = c + 1
    Loop
    DataColumns = c - 1
End Function

' Copies the records of one site sheet (row or column layout) to row nextRow of the HQ sheet and moves nextRow
' past them. Returns the record count.
Private Function CopySheet(src As Worksheet, dst As Worksheet, nextRow As Long) As Long
    Dim nDst As Long, keys() As String, c As Long, isCol As Boolean
    nDst = DataColumns(dst)
    If nDst = 0 Then Exit Function
    ReDim keys(1 To nDst)
    For c = 1 To nDst
        keys(c) = S2(dst.Cells(KEY_ROW, c).Value)
    Next c
    If S2(src.Cells(KEY_ROW, 1).Value) = "_site" Then
        isCol = False
    ElseIf S2(src.Cells(COL_KEY_ROW0, 1).Value) = "_site" Then
        isCol = True
    Else
        Exit Function
    End If

    Dim lastR As Long, lastC As Long, data As Variant, srcIdx() As Long, k As Long, r As Long
    ReDim srcIdx(1 To nDst)
    lastR = LastUsedRow(src)
    lastC = LastUsedCol(src)
    If isCol Then
        If lastC < COL_FIRST Then Exit Function
        data = src.Range(src.Cells(1, 1), src.Cells(lastR, lastC)).Value
        For c = 1 To nDst
            srcIdx(c) = 0
            For r = COL_KEY_ROW0 To lastR
                If S2(data(r, 1)) = keys(c) Then
                    srcIdx(c) = r
                    Exit For
                End If
            Next r
        Next c
    Else
        If lastR < DATA_ROW Then Exit Function
        data = src.Range(src.Cells(1, 1), src.Cells(lastR, lastC)).Value
        For c = 1 To nDst
            srcIdx(c) = 0
            For k = 1 To lastC
                If S2(data(KEY_ROW, k)) = keys(c) Then
                    srcIdx(c) = k
                    Exit For
                End If
            Next k
        Next c
    End If
    If srcIdx(1) = 0 Then Exit Function

    ' a record is a column (or row) whose _site cell is not empty
    Dim recs() As Long, nRec As Long, a As Long
    ReDim recs(0)
    If isCol Then
        For a = COL_FIRST To lastC
            If S2(data(srcIdx(1), a)) <> "" Then
                nRec = nRec + 1
                ReDim Preserve recs(nRec)
                recs(nRec) = a
            End If
        Next a
    Else
        For a = DATA_ROW To lastR
            If S2(data(a, srcIdx(1))) <> "" Then
                nRec = nRec + 1
                ReDim Preserve recs(nRec)
                recs(nRec) = a
            End If
        Next a
    End If
    If nRec = 0 Then Exit Function

    Dim outArr() As Variant, v As Variant
    ReDim outArr(1 To nRec, 1 To nDst)
    For a = 1 To nRec
        For c = 1 To nDst
            If srcIdx(c) > 0 Then
                If isCol Then
                    v = data(srcIdx(c), recs(a))
                Else
                    v = data(recs(a), srcIdx(c))
                End If
                outArr(a, c) = CleanValue(v)
            End If
        Next c
    Next a
    dst.Range(dst.Cells(nextRow, 1), dst.Cells(nextRow + nRec - 1, nDst)).Value = outArr
    nextRow = nextRow + nRec
    CopySheet = nRec
End Function

' Errors and empty strings become empty cells. Text that Excel would turn into a number, date or formula
' (for example a Korean year-month label or 3-1) keeps a leading apostrophe so it stays text.
Private Function CleanValue(v As Variant) As Variant
    If IsError(v) Then
        CleanValue = Empty
    ElseIf VarType(v) = vbString Then
        If Len(v) = 0 Then
            CleanValue = Empty
        ElseIf IsNumeric(v) Or IsDate(v) Or InStr(1, "=+-@", Left(v, 1)) > 0 Then
            CleanValue = "'" & v
        Else
            CleanValue = v
        End If
    Else
        CleanValue = v
    End If
End Function

Private Function SiteKnown(hq As Workbook, code As String) As Boolean
    Dim rg As Range, c As Range
    Set rg = NamedCell(hq, "HQ_SITES")
    If rg Is Nothing Then
        SiteKnown = True
        Exit Function
    End If
    For Each c In rg.Cells
        If Trim(S2(c.Value)) = code Then
            SiteKnown = True
            Exit Function
        End If
    Next c
End Function

Private Sub WriteLog(ws As Worksheet, c0 As Long, r As Long, t As Date, fileName As String, code As String, nm As String, cnt As Long, saved As Date, note As String)
    ws.Cells(r, c0).Value = t
    ws.Cells(r, c0).NumberFormat = "yyyy-mm-dd hh:mm"
    ws.Cells(r, c0 + 1).Value = CleanValue(fileName)
    ws.Cells(r, c0 + 2).Value = CleanValue(code)
    ws.Cells(r, c0 + 3).Value = CleanValue(nm)
    ws.Cells(r, c0 + 4).Value = cnt
    If saved > 0 Then
        ws.Cells(r, c0 + 5).Value = saved
        ws.Cells(r, c0 + 5).NumberFormat = "yyyy-mm-dd hh:mm"
    End If
    ws.Cells(r, c0 + 6).Value = CleanValue(note)
    r = r + 1
End Sub

Private Function S2(v As Variant) As String
    If IsError(v) Then
        S2 = ""
    ElseIf IsEmpty(v) Or IsNull(v) Then
        S2 = ""
    Else
        S2 = CStr(v)
    End If
End Function

' Decodes \\uXXXX escapes.
Private Function U(s As String) As String
    Dim i As Long, k As Long, cp As Long, outS As String
    i = 1
    Do While i <= Len(s)
        If Mid(s, i, 2) = "\\u" And i + 5 <= Len(s) Then
            cp = 0
            For k = 1 To 4
                cp = cp * 16 + InStr(1, "0123456789ABCDEF", UCase(Mid(s, i + 1 + k, 1))) - 1
            Next k
            outS = outS & ChrW(cp)
            i = i + 6
        Else
            outS = outS & Mid(s, i, 1)
            i = i + 1
        End If
    Loop
    U = outS
End Function
"""
    code = code.replace('\r\n', '\n')
    assert all(ord(ch) < 128 for ch in code), 'bas must be ASCII'
    return code


def write_bas(path):
    code = bas_source().replace('\n', '\r\n')
    with open(path, 'w', encoding='ascii', newline='') as fh:
        fh.write(code)


# ───────────────────────── main ─────────────────────────
def layout_json(books, act, mm=None):
    out = {}
    for b in books + [act]:
        out[b.name] = {'code': b.code, 'kind': b.kind, 'layout': b.layout, 'cap': b.cap,
                       'parent': b.parent.name if b.parent else None,
                       'fields': [{'key': f.key, 'label': f.label, 'kind': f.kind, 'options': f.options,
                                   'required': f.required, 'show': f.show, 'meta': f.meta, 'calc': f.calc,
                                   'pos': b.pos[f.key], 'nmin': f.nmin, 'nmax': f.nmax, 'req_if': f.req_if}
                                  for f in b.fields]}
        if mm and b.name in mm:
            out[b.name]['hq_pos'] = mm[b.name].pos
    return out


def main():
    os.makedirs(DIST, exist_ok=True)
    fd, books, mains, act = build_books()
    wb, ctx = build_site(fd, books, mains, act)
    site_path = os.path.join(DIST, 'HDS_안전장부_사업장용.xlsx')
    wb.save(site_path)
    fd2, books2, mains2, act2 = build_books()
    hq, mm = build_hq(fd2, books2, mains2, act2)
    hq_path = os.path.join(DIST, 'HDS_안전장부_본사취합.xlsx')
    hq.save(hq_path)
    write_bas(os.path.join(DIST, '본사취합_매크로.bas'))
    with open(os.path.join(DIST, 'layout.json'), 'w', encoding='utf-8') as fh:
        json.dump(layout_json(books2, act2, mm), fh, ensure_ascii=False, indent=1)
    n_sheets = len(wb.sheetnames)
    print(f'사업장용: {site_path} ({n_sheets} sheets)')
    print(f'본사용:   {hq_path} ({len(hq.sheetnames)} sheets)')


if __name__ == '__main__':
    main()
