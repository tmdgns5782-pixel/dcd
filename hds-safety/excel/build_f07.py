"""
07 일일 안전보건 점검 — 월간 대장 빌더.

  cd excel && python3 build_f07.py      → out/07_일일 안전보건 점검(월간).xlsx

한 파일 = 사업장 1곳 × 1개월. 날마다 파일을 만들지 않고, 날짜가 칸인 대장에 하루 한 칸(세로)씩 채운다.
제출 파일 이름: S001_F07_2026-11.xlsx (머리의 수식이 보여 준다). 월중에 같은 이름으로 다시 보내면 덮어쓴다.

시트
  작성 안내 · 주간 · 야간 · 이상·조치 기록 · 사진 · 취합(표 취합_F07) · 목록(숨김)

취합 표(README 18열 규격) 구분
  META  파일당 1줄
  요약  순번 0. 근무조별 월 요약(비고 = 근무조) + 파일 전체(이상·조치 기록 줄 수·미완료 조치, 비고 빈칸)
  조치  순번 = 이상·조치 기록 줄 번호. 항목코드 = 관련 항목코드(없으면 구분에 맞는 필드 id), 항목명 = 구분,
        값 = 일자, 판정, 비고 = [근무조] 내용, 조치내용(+담당), 조치완료일
  일별  순번 = 일(1~31). 항목코드 = 필드 id 또는 점검 코드. 점검 항목은 판정(양호/주의/불량/해당없음),
        나머지는 값. 비고 = 근무조. 칸이 비었거나 그 달에 없는 날이면 값·판정·비고가 모두 빈칸.
"""
import math
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, Protection, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break

import hdsxl as X
from hdsxl import CALC, INK, MUTED, NAVY, TINT, addr, box, fill, font

CODE = 'F07'
OUT = Path(__file__).resolve().parent / 'out'
FILE_NAME = '07_일일 안전보건 점검(월간).xlsx'
SHIFTS = ['주간', '야간']
DAYS = 31
LOG_ROWS = 60

# ---------------------------------------------------------------- 대장 시트 배치
C_CODE, C_LABEL, C_D1 = 1, 2, 3
C_SUM = C_D1 + DAYS                     # AH: 월 요약
W_CODE, W_LABEL, W_DAY, W_SUM = 4.6, 25.0, 4.4, 7.4
ROW_H = 12.4                            # 대장 한 줄 높이(pt) — 8pt 글자
R_HLAB, R_HVAL, R_NOTE = 5, 6, 7        # 머리 이름표 / 값 / 안내
R_DAY, R_WK, R_TOP = 9, 10, 11          # 날짜 줄 / 요일 줄 / 첫 대장 줄
DAY_L = L(C_D1)
DAY_R = L(C_D1 + DAYS - 1)
# 머리 칸: (키, 이름표, 첫 열, 끝 열)
HEAD = [('site', '사업장코드 *', 1, 2), ('siteName', '사업장명 *', 3, 10), ('month', '점검 월 *', 11, 14),
        ('writer', '작성자', 15, 19), ('status', '상태', 20, 22),
        ('file', '이 파일을 저장할 이름 (본사에 보낼 때 이 이름 그대로)', 23, C_SUM)]

# 점검 기호 → 판정(취합). 손으로 친 비슷한 글자도 받아 준다(VLOOKUP 은 대소문자 무시).
SYMBOLS = ['○', '△', '×', '−']
SYM_MAP = [('○', '양호'), ('o', '양호'), ('◯', '양호'), ('〇', '양호'), ('△', '주의'), ('▲', '주의'),
           ('×', '불량'), ('x', '불량'), ('✕', '불량'), ('−', '해당없음'), ('-', '해당없음'), ('–', '해당없음')]
GOOD, WARN, BAD, NA = ['○', 'o'], ['△'], ['×', 'x'], ['−', '-']

# 대장에 줄로 넣는 필드 형식. 그 밖(textarea·text·ref·person…)은 '이상·조치 기록'으로 보낸다.
ROW_TYPES = ('number', 'select', 'bool', 'multi', 'time', 'computed')

# 줄로 넣지 않는 필드(인수자와 짝인 인계 시각 — 인수인계는 '이상·조치 기록'에)
SKIP_IDS = {'handoverAt'}

# 대장 줄 이름(짧게). 원래 이름·도움말은 메모와 취합 항목명에 그대로 쓴다.
FIELD_SHORT = {
    'checkTime': '점검 시각', 'attend': '출근 인원', 'healthChecked': '건강확인 인원',
    'healthIssue': '건강 이상 인원', 'supportNeeded': '지원 필요 인원', 'healthRate': '건강확인율 (자동)',
    'healthAction': '이상·지원 인원 조치(번호)', 'outdoorCount': '옥외근무 인원',
    'weather': '날씨', 'tempAir': '기온', 'feelsLikeFcst': '체감온도 예보(최고)', 'dust': '미세먼지',
    'alert': '기상특보', 'heatStage': '체감온도 단계',
    'heatMeasured': '폭염 · 실측 체감온도', 'heatMeasuredAt': '폭염 · 측정 시각', 'heatMethod': '폭염 · 측정 방법',
    'heatRest': '폭염 · 휴식 부여', 'heatMeasures': '폭염 · 시행 대책(번호)', 'heatSymptom': '폭염 · 온열 이상증상',
    'coldMeasures': '한파 · 시행 대책(번호)', 'coldSymptom': '한파 · 한랭 이상증상',
    'weatherMeasures': '호우·대설·강풍 대책(번호)',
    'tbmTime': 'TBM 실시 시각', 'tbmTarget': 'TBM 대상 인원', 'tbmAttend': 'TBM 참석 인원',
    'tbmMakeup': '불참자 보충 전달', 'tbmRate': 'TBM 참석률 (자동)',
    'nightSolo': '야간·단독근무 인원', 'welfareChecks': '안부확인 실시', 'noReply': '안부확인 미응답',
    'accidentCount': '사고(부상·재해)', 'nearMissCount': '아차사고',
    'specialWork': '특이 작업(공사·고소 등)', 'newHazard': '새로운 위험(변경)',
}
ITEM_SHORT = {
    'D01': '초소·출입구·차단기 작동', 'D02': '통로·계단 미끄럼·장애물', 'D03': '순찰로·주차장·계단 조명',
    'D04': '위험구역 출입금지·차단', 'D19': '취약 순찰구간 추락·고립', 'D05': '콘센트·멀티탭·전선 상태',
    'D06': '분전반 닫힘·앞 70cm 비움', 'D07': '미승인 전열기구 사용 안 함', 'D08': '자리 비울 때 전열기 끔',
    'D09': '소화기 위치·압력·연한', 'D10': '비상구·피난통로·유도등', 'D21': 'AED·구급함·비상연락망',
    'D20': '폭언·폭행 대비 비상벨', 'D18': '휴게실·화장실·식수', 'D11': '경광봉·랜턴 점등·충전',
    'D12': '무전기·비상벨 작동', 'D13': '직무별 보호구 착용', 'D14': '주차 유도 위치·반사조끼',
    'D15': '세제·약품 경고표지', 'D16': '분리수거 베임방지 장갑', 'D17': '사다리 점검·2인 1조',
}
# 선택 줄은 좁은 날짜 칸에 맞게 줄인 말로 고르고, 취합에는 원래 선택지로 바꿔 싣는다(앱과 같은 값).
ALIAS = {
    'weather': {'맑음': '맑음', '구름 많음': '구름', '흐림': '흐림', '비': '비', '눈': '눈', '안개·황사': '안개'},
    'dust': {'좋음·보통': '보통', '나쁨': '나쁨', '매우나쁨': '매우'},
    'alert': {'없음': '없음', '폭염주의보': '폭염주', '폭염경보': '폭염경', '한파주의보': '한파주', '한파경보': '한파경',
              '호우': '호우', '대설': '대설', '강풍·태풍': '강풍', '기타': '기타'},
    'heatStage': {'31℃ 미만': '미만', '관심(31℃ 이상)': '관심', '주의(33℃ 이상)': '주의',
                  '경고(35℃ 이상)': '경고', '위험(38℃ 이상)': '위험'},
    'heatMethod': {'온습도계 실측(체감온도 환산)': '실측', '기상청 체감온도(실측 불가)': '예보'},
    'heatRest': {'기준대로 부여': '부여', '일부 근무자·시간대 미부여': '일부', '미부여': '미부여',
                 '옥외·폭염 노출 근무 없음': '−'},
}
# 선택 줄의 '눈여겨볼 값'(월 요약·취합 요약에서 그 날 수를 센다): (줄인 말들, 요약 이름)
NOTABLE = {
    'dust': (['나쁨', '매우'], '나쁨 이상인 날'),
    'alert': (None, '특보 있는 날'),           # None = '없음' 아닌 모든 값
    'heatStage': (['관심', '주의', '경고', '위험'], '31℃ 이상인 날'),
    'heatMethod': (['예보'], '실측 못 한 날'),
    'heatRest': (['일부', '미부여'], '휴식 미부여 날'),
    'specialWork': (['있음'], '특이 작업 있는 날'),
    'newHazard': (['있음'], '새 위험 있는 날'),
}
# 이상·조치 기록의 구분 → 항목코드(관련 항목코드를 안 고른 줄). 앱의 필드 id 와 맞춘다.
KINDS = [('점검 이상', 'sec_items'), ('사고', 'accidentCount'), ('아차사고', 'nearMissCount'),
         ('특이 작업', 'specialWorkDetail'), ('새로운 위험', 'newHazardNote'), ('폭염·한파', 'sec_weather'),
         ('안부 미응답', 'noReplyAction'), ('고객 요청', 'clientNotice'), ('인수인계', 'handoverNote'),
         ('근로자 건의', 'workerVoice'), ('기타', None)]

# 이상·조치 기록 열: (키, 머리글, 너비)
LOG_COLS = [('no', '번호', 4.4), ('date', '일자 *', 10.2), ('shift', '근무조', 6.2), ('kind', '구분 *', 10.5),
            ('item', '관련 항목(점검 코드)', 21), ('judge', '판정', 6.2), ('text', '내용 (위치·상태·한 일)', 29),
            ('action', '조치 내용', 25), ('owner', '담당', 8), ('due', '기한 (자동)', 10.2),
            ('done', '완료일', 10.2), ('state', '상태 (자동)', 8.4)]
LOG_TOP = 5
LOG_SHEET = '이상·조치 기록'


# ---------------------------------------------------------------- 작은 도우미
def tip(text, width=300):
    lines = X.est_lines(text, 40, 9)
    return Comment(text[:1500], 'HDS', width=width, height=min(420, max(60, lines * 15 + 16)))


def page_setup(ws, title_rows=None, landscape=True, margins=(0.3, 0.4, 0.45)):
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = 'landscape' if landscape else 'portrait'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    lr, top, bot = margins
    ws.page_margins.left = ws.page_margins.right = lr
    ws.page_margins.top = top
    ws.page_margins.bottom = bot
    ws.page_margins.header = 0.2
    ws.page_margins.footer = 0.2
    ws.oddFooter.center.text = '&P / &N'
    ws.oddFooter.center.size = 8
    ws.oddFooter.right.text = '&A'
    ws.oddFooter.right.size = 8
    if title_rows:
        ws.print_title_rows = title_rows


class Lookup:
    """'목록' 시트 오른쪽(AN 열부터)에 2열 찾기표를 둔다. hdsxl.Lists 의 드롭다운 열과 겹치지 않게."""

    def __init__(self, lists, start=40):
        self.ws = lists.ws
        self.c = start

    def table(self, pairs):
        c = self.c
        for i, (k, v) in enumerate(pairs, 1):
            self.ws.cell(i, c, k)
            self.ws.cell(i, c + 1, v)
        self.c += 3
        return f'목록!${L(c)}$1:${L(c + 1)}${len(pairs)}'


def dv_list(lists, ws, ranges, options, prompt=None):
    dv = lists.apply(ws, ranges[0], options, prompt)
    for r in ranges[1:]:
        dv.add(r)
    return dv


def any_of(rng, values, extra=''):
    """COUNTIF(S) 합: 범위에서 values 중 하나와 같은 칸 수. extra 는 COUNTIFS 추가 조건."""
    fn = 'COUNTIFS' if extra else 'COUNTIF'
    return '+'.join(f'{fn}({rng},"{v}"{extra})' for v in values)


# ---------------------------------------------------------------- 대장 줄 정의
def ledger_spec(form):
    """양식 정의 → 대장 줄 목록. 반환: (rows, excluded_fields, item_list)"""
    rows, excluded, items = [], [], []
    secs = form['sections']

    def field_row(fl):
        t = fl['type']
        if t not in ROW_TYPES:
            excluded.append(fl)
            return
        unit = fl.get('unit') or ''
        short = FIELD_SHORT.get(fl['id']) or fl['label'].split('(')[0].strip()
        lab = short + (f' ({unit})' if unit and t != 'computed' else (' (%)' if t == 'computed' and unit == '%' else ''))
        row = dict(kind='field', id=fl['id'], type=t, label=lab, short=short, full=fl['label'], unit=unit, fl=fl)
        if t == 'select':
            opts = [str(o) for o in fl.get('options') or []]
            amap = ALIAS.get(fl['id'], {})
            pairs = []
            for o in opts:
                a = amap.get(o)
                if a is None:
                    if len(o) > 3:
                        print(f'  주의: {fl["id"]} 선택지 "{o}" 에 줄인 말이 없어 그대로 씁니다.')
                    a = o
                pairs.append((a, o))
            row['pairs'] = pairs
        if t == 'bool':
            row['type'] = 'select'
            row['pairs'] = [('예', '예'), ('아니오', '아니오')]
        if t == 'multi':
            row['options'] = [str(o) for o in fl.get('options') or []]
        if t == 'computed' and fl.get('calc') != 'ratio':
            excluded.append(fl)            # 대장에서는 비율 계산만 줄로 둔다
            return
        rows.append(row)

    # 대장 1쪽 = 필드 묶음(인원·날씨·TBM·안부·사고), 2쪽 = 점검표·집계·확인. 머리 필드(점검 시각)는 첫 묶음 맨 앞에.
    head_fields = [f for f in form.get('header') or []]
    first = True
    order = [s for s in secs if s['type'] == 'fields'] + [s for s in secs if s['type'] == 'checklist']
    for sec in order:
        t = sec['type']
        if t == 'fields':
            fl_rows = [f for f in sec.get('fields') or [] if f['type'] in ROW_TYPES and f['id'] not in SKIP_IDS]
            for f in sec.get('fields') or []:
                if f['type'] not in ROW_TYPES or f['id'] in SKIP_IDS:
                    excluded.append(f)
            if not fl_rows and not (first and head_fields):
                continue
            rows.append(dict(kind='band', label=sec.get('title') or sec['id']))
            if first:
                for f in head_fields:
                    field_row(f)
                first = False
            for f in fl_rows:
                field_row(f)
        elif t == 'checklist':
            rows.append(dict(kind='band', label=(sec.get('title') or '점검') + '   ○ 양호  △ 주의  × 불량  − 해당없음  (빈칸 = 점검 안 함)',
                             items_start=True))
            group = None
            for it in sec['items']:
                g = it.get('group')
                if g and g != group:
                    gl = g + ('   — 그 직무가 없는 사업장은 −' if g == '직무별' else '')
                    rows.append(dict(kind='group', label=gl))
                    group = g
                text = it.get('text') or it.get('label') or ''
                short = ITEM_SHORT.get(it['code'])
                if not short:
                    short = text[:13] + '…'
                    print(f'  주의: 점검 항목 {it["code"]} 의 짧은 이름이 없어 앞부분을 씁니다.')
                rows.append(dict(kind='item', id=it['code'], type='item', label=short, short=short, full=text, it=it))
                items.append(it)
    # 자동 집계(날마다)
    rows.append(dict(kind='band', label='자동 집계 (고치지 마세요)'))
    rows += [
        dict(kind='calc', id='checkedCount', type='calc', label='점검한 항목 수', short='점검한 항목 수', full='점검한 항목 수(○△×− 적은 칸)'),
        dict(kind='calc', id='badCount', type='calc', label='주의·불량 항목 수', short='주의·불량 항목 수', full='이상 항목(주의·불량) 수'),
        dict(kind='calc', id='goodRate', type='calc', label='양호율 (%)', short='양호율', full='양호율(%) — 해당없음 제외'),
        dict(kind='calc', id='unlogged', type='calc', label='조치 기록 빠진 이상', short='조치 기록 빠진 이상',
             full="△·× 수 − 그날 그 근무조 '이상·조치 기록'의 '점검 이상' 줄 수"),
    ]
    sign = next((s for s in secs if s['type'] == 'signatures'), None)
    roles = (sign or {}).get('roles') or ['점검자', '현장책임자 확인']
    sid = (sign or {}).get('id') or 'sec_sign'
    rows.append(dict(kind='band', label='확인 (그날 이름)'))
    for role in roles:
        role = role if isinstance(role, str) else (role.get('label') or role.get('role'))
        rows.append(dict(kind='sign', id=f'{sid}.{role}', type='sign', label=f'{role} (이름)', short=role, full=f'{role} 이름'))
    return rows, excluded, items


def notable_list(row):
    if row['id'] not in NOTABLE:
        return None, None
    vals, name = NOTABLE[row['id']]
    if vals is None:
        vals = [a for a, o in row['pairs'] if o != '없음']
    return vals, name


# ---------------------------------------------------------------- 대장 시트
def ledger_sheet(wb, ws, shift, form, rows, lists, src=None):
    """주간/야간 대장. src 가 있으면(야간) 머리 값을 주간 시트에서 수식으로 따라간다.
    반환: dict(head 칸 주소, 줄 위치 pos, items 범위 …)"""
    page_setup(ws, f'{R_DAY}:{R_WK}')
    ws.column_dimensions[L(C_CODE)].width = W_CODE
    ws.column_dimensions[L(C_LABEL)].width = W_LABEL
    for d in range(DAYS):
        ws.column_dimensions[L(C_D1 + d)].width = W_DAY
    ws.column_dimensions[L(C_SUM)].width = W_SUM

    # --- 제목·결재란
    apps = (form.get('approvals') or ['점검', '현장책임자 확인'])[:2]
    a_spans = [(C_SUM - 9, C_SUM - 5), (C_SUM - 4, C_SUM)]
    box(ws, 1, 1, 2, a_spans[0][0] - 2, f"{form['title']} 대장 (월간)  —  {shift}",
        f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    for (c1, c2), a in zip(a_spans, apps):
        box(ws, 1, c1, 1, c2, a, f=font(8, True), bg=TINT, al=X.CENTER)
        box(ws, 2, c1, 2, c2, None)
    ws.row_dimensions[1].height = 16
    ws.row_dimensions[2].height = 26
    box(ws, 3, 1, 3, C_SUM, f"{form.get('docNo', '')}  ·  HDS(주) 안전경영지원실  ·  양식 {X.VERSION}  ·  "
        f"{form.get('fillBy', '')}  ·  사업장 1곳 × 1개월 = 파일 1개",
        f=font(8, color=MUTED), border=False)
    ws.row_dimensions[3].height = 13
    ws.row_dimensions[4].height = 5

    # --- 머리 칸
    refs = {}
    for key, lab, c1, c2 in HEAD:
        box(ws, R_HLAB, c1, R_HLAB, c2, lab, f=font(8, True, MUTED), bg=TINT)
        refs[key] = (R_HVAL, c1)
    ws.row_dimensions[R_HLAB].height = 14
    ws.row_dimensions[R_HVAL].height = 22
    month = addr(ws, *refs['month'])
    if src is None:
        for key, lab, c1, c2 in HEAD:
            if key == 'file':
                continue
            box(ws, R_HVAL, c1, R_HVAL, c2, '작성중' if key == 'status' else None, f=font(10.5, True), lock=False,
                al=X.CENTER if key in ('month', 'status', 'site') else X.WRAP)
        mc = ws.cell(*refs['month'])
        mc.number_format = 'yyyy-mm'
        X.date_validation(ws, addr(ws, *refs['month'], sheet=False))
        mc.comment = tip('점검하는 달의 아무 날짜를 적습니다(예: 2026-11-01). 날짜 칸 위에 요일이 나오고, 파일 이름이 정해집니다.')
        ws.cell(*refs['site']).comment = tip('본사가 정해 준 사업장 코드(예: S001). 모든 양식에 같은 코드를 씁니다.')
        st = addr(ws, *refs['status'], sheet=False)
        lists.apply(ws, st, X.STATUS, '월중에는 "작성중". 다음 달 3일까지 최종본을 보낼 때 "제출"로 바꿉니다.')
        ws.conditional_formatting.add(st, FormulaRule(formula=[f'{st}="제출"'], fill=fill('E6EAF7'),
                                                      font=Font(name=X.FONT, color=NAVY, bold=True)))
        head = {k: addr(ws, *refs[k]) for k in ('site', 'siteName', 'month', 'writer', 'status')}
    else:
        for key, lab, c1, c2 in HEAD:
            if key == 'file':
                continue
            s = src[key]
            box(ws, R_HVAL, c1, R_HVAL, c2, f'=IF({s}="","",{s})', f=font(10.5, True, NAVY), bg=CALC,
                al=X.CENTER if key in ('month', 'status', 'site') else X.WRAP)
        ws.cell(*refs['month']).number_format = 'yyyy-mm'
        ws.cell(R_HLAB, 1).comment = tip("머리 칸은 '주간' 시트에 적은 값을 자동으로 따라옵니다. 여기서는 고치지 않습니다.")
        head = dict(src)
    site = head['site']
    keyf = f'IF({site}="","사업장코드",{site})&"_{CODE}_"&' + X.key_part_formula('daily', head['month'])
    fc1 = HEAD[-1][2]
    box(ws, R_HVAL, fc1, R_HVAL, C_SUM, f'={keyf}&".xlsx"', f=font(10.5, True, NAVY), bg=CALC, al=X.CENTER)

    note = ("날마다 그날 칸(세로 한 줄)을 채웁니다 — 야간조는 근무를 시작한 날 칸.  점검 항목: ○ 양호 · △ 주의 · × 불량 · − 해당없음, "
            "확인 못 한 항목은 빈칸.  △·×가 나오면 '이상·조치 기록' 시트에 한 줄.  월중에도 같은 파일 이름으로 수시로 보내도 되고(덮어씀), "
            "최종본은 다음 달 3일까지 상태를 '제출'로 바꿔 보냅니다.")
    box(ws, R_NOTE, 1, R_NOTE, C_SUM, note, f=font(8, color='363A58'), bg=TINT, border=False,
        al=Alignment(wrap_text=True, vertical='center', indent=1))
    ws.row_dimensions[R_NOTE].height = 24
    ws.row_dimensions[R_NOTE + 1].height = 4

    # --- 날짜 머리
    hdr_f = font(8, True, 'FFFFFF')
    box(ws, R_DAY, C_CODE, R_DAY, C_CODE, '코드', f=hdr_f, bg=NAVY, al=X.CENTER)
    box(ws, R_DAY, C_LABEL, R_DAY, C_LABEL, '항목  ＼  일', f=hdr_f, bg=NAVY, al=X.CENTER)
    box(ws, R_WK, C_CODE, R_WK, C_LABEL, '요일', f=font(7.5, True, MUTED), bg=TINT, al=Alignment(horizontal='right', vertical='center', indent=1))
    m = '$' + L(refs['month'][1]) + '$' + str(R_HVAL)           # 이 시트의 점검 월 칸(야간은 주간을 따라감)
    for d in range(1, DAYS + 1):
        c = C_D1 + d - 1
        cl = L(c)
        box(ws, R_DAY, c, R_DAY, c, d, f=hdr_f, bg=NAVY, al=X.CENTER)
        dt = f'DATE(YEAR({m}),MONTH({m}),{cl}${R_DAY})'
        box(ws, R_WK, c, R_WK, c,
            f'=IF({m}="","",IF(DAY({dt})<>{cl}${R_DAY},"−",CHOOSE(WEEKDAY({dt}),"일","월","화","수","목","금","토")))',
            f=font(7.5, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, R_DAY, C_SUM, R_WK, C_SUM, '월 요약', f=hdr_f, bg=NAVY, al=X.CENTER)
    ws.cell(R_DAY, C_SUM).comment = tip('월 요약: 인원·건수·회수 = 한 달 합계, 기온 = 최저~최고, 비율 = 한 달 전체 비율, '
                                         '선택 줄 = 눈여겨볼 값이 나온 날 수(예: 특보 있는 날), 번호·시각·이름 줄 = 적은 날 수, '
                                         '점검 항목 = 주의·불량(△·×) 수. 그 달에 없는 날(회색)은 빼고 셉니다.')
    ws.row_dimensions[R_DAY].height = 15
    ws.row_dimensions[R_WK].height = 12

    # --- 줄 그리기
    pos = {}
    r = R_TOP
    wk_rng = f'${DAY_L}${R_WK}:${DAY_R}${R_WK}'
    valid = f',{wk_rng},"<>−"'
    item_top = item_bot = None
    items_break = None
    for row in rows:
        k = row['kind']
        if k == 'band':
            box(ws, r, 1, r, C_SUM, row['label'], f=font(8.5, True, 'FFFFFF'), bg='3B4A9E',
                al=Alignment(vertical='center', indent=1), border=False)
            ws.row_dimensions[r].height = 14
            if row.get('items_start'):
                items_break = r
            r += 1
            continue
        if k == 'group':
            box(ws, r, C_CODE, r, C_LABEL, row['label'], f=font(8, True, NAVY), bg='E3E6F1', al=Alignment(vertical='center', indent=1))
            for c in range(C_D1, C_SUM + 1):
                box(ws, r, c, r, c, None, bg='E3E6F1')
            ws.row_dimensions[r].height = 12.5
            r += 1
            continue
        pos[row['id']] = r
        if k == 'item':
            box(ws, r, C_CODE, r, C_CODE, row['id'], f=font(7.5, color=MUTED), al=X.CENTER)
            lc = box(ws, r, C_LABEL, r, C_LABEL, row['label'], f=font(8.5), al=Alignment(vertical='center', shrink_to_fit=True))
            it = row['it']
            t = f"{row['id']} {row['full']}"
            if it.get('basis'):
                t += f"\n근거: {it['basis']}"
            if (it.get('showIf') or {}).get('siteTag'):
                t += f"\n{it['showIf']['siteTag']} 직무가 있는 사업장만 봅니다. 없으면 −(해당없음)."
            lc.comment = tip(t)
            if item_top is None:
                item_top = r
            item_bot = r
        else:
            lab_bg = CALC if k == 'calc' else None
            lc = box(ws, r, C_CODE, r, C_LABEL, row['label'], f=font(8.5, k == 'calc', NAVY if k == 'calc' else INK),
                     bg=lab_bg, al=Alignment(vertical='center', indent=1, shrink_to_fit=True))
            if k == 'field':
                fl = row['fl']
                t = fl['label'] + (f" ({fl['unit']})" if fl.get('unit') else '')
                if fl.get('hint'):
                    t += '\n' + fl['hint']
                if row['type'] == 'select' and any(a != o for a, o in row['pairs']):
                    t += '\n줄인 말: ' + ', '.join(f'{a} = {o}' for a, o in row['pairs'] if a != o)
                if row['type'] == 'multi':
                    t += '\n시행한 번호를 쉼표로(예: 1,3): ' + '  '.join(f'{i} {o}' for i, o in enumerate(row['options'], 1))
                cond = fl.get('showIf')
                if cond:
                    t += f"\n※ '{FIELD_SHORT.get(cond.get('field'), '위 칸')}'이(가) {', '.join(map(str, cond.get('in') or []))}인 날만 씁니다."
                lc.comment = tip(t)
            elif k == 'calc':
                lc.comment = tip(row['full'] + ' — 자동 계산 칸입니다.')
        # 날짜 칸
        for d in range(DAYS):
            c = C_D1 + d
            cell = box(ws, r, c, r, c, None, f=font(8.5 if k == 'item' else 8, k == 'item'),
                       lock=k in ('calc',) or row.get('type') == 'computed',
                       al=Alignment(horizontal='center', vertical='center', shrink_to_fit=True))
            if k == 'calc' or row.get('type') == 'computed':
                cell.fill = fill(CALC)
                cell.font = font(8, True, NAVY)
            if row.get('type') == 'time':
                cell.number_format = 'h:mm'
            elif row.get('type') == 'multi':
                cell.number_format = '@'
            elif k == 'sign':
                cell.alignment = Alignment(horizontal='center', vertical='center', textRotation=255, shrink_to_fit=True)
        box(ws, r, C_SUM, r, C_SUM, None, f=font(8, True, NAVY), bg=CALC, al=Alignment(horizontal='center', vertical='center', shrink_to_fit=True))
        ws.row_dimensions[r].height = 30 if k == 'sign' else ROW_H
        r += 1
    last = r - 1

    # --- 입력 규칙(드롭다운·숫자)
    def rng_of(rr):
        return f'{DAY_L}{rr}:{DAY_R}{rr}'

    item_ranges = [rng_of(pos[x['id']]) for x in rows if x['kind'] == 'item']
    dv_list(lists, ws, item_ranges, SYMBOLS, '○ 양호 · △ 주의 · × 불량 · − 해당없음. 확인 못 했으면 비워 둡니다. △·×는 이상·조치 기록에 한 줄.')
    for row in rows:
        if row['kind'] != 'field':
            continue
        rr, t, fl = pos[row['id']], row['type'], row['fl']
        a = rng_of(rr)
        if t == 'number':
            integer = row['unit'] in ('명', '건', '회')
            X.number_validation(ws, a, fl.get('min'), fl.get('max'), integer=integer)
        elif t == 'select':
            aliases = [p[0] for p in row['pairs']]
            pr = ', '.join(f'{x} = {o}' if x != o else x for x, o in row['pairs'])
            lists.apply(ws, a, aliases, pr)
        elif t == 'time':
            dv = DataValidation(type='time', operator='between', formula1='0', formula2='0.999988426', allow_blank=True)
            dv.error = '시각으로 적어 주세요. 예: 9:30'
            dv.showErrorMessage = True
            ws.add_data_validation(dv)
            dv.add(a)
        elif t == 'multi':
            dv = DataValidation(type='textLength', operator='lessThanOrEqual', formula1='20', allow_blank=True)
            dv.prompt = ('번호를 쉼표로: ' + '  '.join(f'{i} {o}' for i, o in enumerate(row['options'], 1)))[:250]
            dv.promptTitle = FIELD_SHORT.get(row['id'], '')[:32]
            dv.showInputMessage = True
            dv.error = '번호만 쉼표로 적어 주세요. 예: 1,3'
            dv.showErrorMessage = True
            ws.add_data_validation(dv)
            dv.add(a)

    # --- 수식: 계산 필드(비율)·자동 집계·월 요약
    blk = lambda cl: f'{cl}{item_top}:{cl}{item_bot}'
    log_rng = lambda key: f"'{LOG_SHEET}'!${L(log_col(key))}${LOG_TOP}:${L(log_col(key))}${LOG_TOP + LOG_ROWS - 1}"
    for d in range(DAYS):
        c = C_D1 + d
        cl = L(c)
        for row in rows:
            k = row['kind']
            if k == 'field' and row['type'] == 'computed':
                args = row['fl'].get('args') or {}
                num, den = pos.get(args.get('num')), pos.get(args.get('den'))
                if num and den:
                    ws.cell(pos[row['id']], c).value = (f'=IF(OR({cl}${R_WK}="−",{cl}{num}="",N({cl}{den})=0),"",'
                                                        f'ROUND(N({cl}{num})/N({cl}{den})*100,0))')
            elif k == 'calc':
                b = blk(cl)
                cnt = f'COUNTA({b})'
                na = any_of(b, NA)
                if row['id'] == 'checkedCount':
                    f = f'=IF({cnt}=0,"",{cnt})'
                elif row['id'] == 'badCount':
                    f = f'=IF({cnt}=0,"",{any_of(b, WARN + BAD)})'
                elif row['id'] == 'goodRate':
                    f = f'=IF({cnt}-({na})=0,"",ROUND(({any_of(b, GOOD)})/({cnt}-({na}))*100,0))'
                else:   # unlogged
                    bad = f'N({cl}{pos["badCount"]})'
                    logged = (f'COUNTIFS({log_rng("date")},DATE(YEAR({m}),MONTH({m}),{cl}${R_DAY}),'
                              f'{log_rng("shift")},"{shift}",{log_rng("kind")},"점검 이상")')
                    f = (f'=IF(OR({m}="",{cl}${R_WK}="−",{bad}=0),"",'
                         f'IF({bad}-{logged}>0,{bad}-{logged},""))')
                if row['id'] != 'unlogged':           # 그 달에 없는 날(요일 줄 '−')은 비운다
                    f = f'=IF({cl}${R_WK}="−","",{f[1:]})'
                ws.cell(pos[row['id']], c).value = f
    summ = {}
    for row in rows:
        if row['kind'] in ('band', 'group'):
            continue
        rr = pos[row['id']]
        rg = f'${DAY_L}{rr}:${DAY_R}{rr}'
        filled = f'COUNTIFS({rg},"<>"{valid})'
        k, t = row['kind'], row.get('type')
        f = fmt = name = None
        if k == 'item':
            f = f'=IF({filled}=0,"",{any_of(rg, WARN + BAD, valid)})'
            fmt, name = '0"건"', '주의·불량 수'
        elif k == 'field' and t == 'number':
            if row['unit'] == '℃':
                f = f'=IF(COUNT({rg})=0,"",MIN({rg})&"~"&MAX({rg}))'
            else:
                f = f'=IF({filled}=0,"",SUMIFS({rg}{valid}))'
                fmt, name = f'#,##0"{row["unit"]}"', f'월 합계({row["unit"]})'
        elif k == 'field' and t == 'computed':
            args = row['fl'].get('args') or {}
            nr = f'${DAY_L}{pos[args["num"]]}:${DAY_R}{pos[args["num"]]}'
            dr = f'${DAY_L}{pos[args["den"]]}:${DAY_R}{pos[args["den"]]}'
            den = f'SUMIFS({dr},{nr},"<>"{valid})'          # 분자(예: 건강확인 인원)를 적은 날만
            f = f'=IF({den}=0,"",ROUND(SUMIFS({nr}{valid})/{den}*100,1))'
            fmt, name = '0.0"%"', '월 비율(%)'
        elif k == 'field' and t == 'select':
            vals, nname = notable_list(row)
            if vals:
                f = f'=IF({filled}=0,"",{any_of(rg, vals, valid)})'
                fmt, name = '0"일"', nname
            else:
                f = f'=IF({filled}=0,"",{filled})'
                fmt = '0"일"'
        elif k in ('field', 'sign'):          # multi·time·이름: 적은 날 수
            f = f'=IF({filled}=0,"",{filled})'
            fmt = '0"일"'
            if k == 'sign':
                name = '적은 날 수'
        elif k == 'calc':
            if row['id'] == 'checkedCount':
                f = f'=IF(COUNTIFS({rg},">0"{valid})=0,"",COUNTIFS({rg},">0"{valid}))'
                fmt, name = '0"일"', '점검한 날 수'
            elif row['id'] in ('badCount', 'unlogged'):       # 수식 칸: "<>" 대신 COUNT 로 센다
                f = f'=IF(COUNT({rg})=0,"",SUMIFS({rg}{valid}))'
                fmt, name = '0"건"', '월 합계'
            else:   # goodRate: 한 달 전체 칸으로(그 달에 없는 날 제외 — 요일 줄을 곱해 거른다)
                b = f'${DAY_L}${item_top}:${DAY_R}${item_bot}'
                ok = f'({wk_rng}<>"−")'
                eq = lambda vals: '+'.join(f'({b}="{v}")' for v in vals)
                good = f'SUMPRODUCT(({eq(GOOD)})*{ok})'
                den = f'(SUMPRODUCT(({b}<>"")*{ok})-SUMPRODUCT(({eq(NA)})*{ok}))'
                f = f'=IF({den}=0,"",ROUND({good}/{den}*100,1))'
                fmt, name = '0.0"%"', '월 양호율(%)'
        cell = ws.cell(rr, C_SUM, f)
        if fmt:
            # 0 은 '·' 로 흐리게(비율은 0% 도 뜻이 있어 그대로)
            cell.number_format = fmt if '%' in fmt else f'{fmt};-{fmt};"·"'
        if name:
            summ[row['id']] = name

    # --- 조건부 서식 (먼저 넣은 것이 우선)
    grid = f'{DAY_L}{R_TOP}:{DAY_R}{last}'
    tl = f'{DAY_L}{R_TOP}'
    wk0 = f'{DAY_L}${R_WK}'
    ws.conditional_formatting.add(f'{DAY_L}{R_DAY}:{DAY_R}{last}',
                                  FormulaRule(formula=[f'{DAY_L}${R_WK}="−"'], fill=fill('C9CCD9'), font=Font(name=X.FONT, color='8A8FA3')))
    it0 = f'{DAY_L}{item_top}'
    irng = f'{DAY_L}{item_top}:{DAY_R}{item_bot}'
    ws.conditional_formatting.add(irng, FormulaRule(formula=[f'OR({it0}="×",{it0}="x")'], fill=fill('F8C9C4'),
                                                    font=Font(name=X.FONT, color='B3261E', bold=True)))
    ws.conditional_formatting.add(irng, FormulaRule(formula=[f'{it0}="△"'], fill=fill('FFE7A8'),
                                                    font=Font(name=X.FONT, color='7A4F00', bold=True)))
    ws.conditional_formatting.add(irng, FormulaRule(formula=[f'OR({it0}="−",{it0}="-")'], font=Font(name=X.FONT, color='8A8FA3')))
    ws.conditional_formatting.add(irng, FormulaRule(formula=[f'OR({it0}="○",{it0}="o")'], font=Font(name=X.FONT, color='1E6B3A')))
    ur = pos['unlogged']
    ws.conditional_formatting.add(f'{DAY_L}{ur}:{L(C_SUM)}{ur}', FormulaRule(formula=[f'AND(ISNUMBER({DAY_L}{ur}),{DAY_L}{ur}>0)'],
                                                                             fill=fill('E03024'), font=Font(name=X.FONT, color='FFFFFF', bold=True)))
    sr = f'{L(C_SUM)}{item_top}:{L(C_SUM)}{item_bot}'
    ws.conditional_formatting.add(sr, FormulaRule(formula=[f'AND(ISNUMBER({L(C_SUM)}{item_top}),{L(C_SUM)}{item_top}>0)'],
                                                  font=Font(name=X.FONT, color='C8281D', bold=True)))
    br = pos['badCount']
    ws.conditional_formatting.add(f'{DAY_L}{br}:{L(C_SUM)}{br}', FormulaRule(formula=[f'AND(ISNUMBER({DAY_L}{br}),{DAY_L}{br}>0)'],
                                                                             font=Font(name=X.FONT, color='C8281D', bold=True)))
    # 주말: 옅게 / 머리 글자색
    ws.conditional_formatting.add(grid, FormulaRule(formula=[f'OR({wk0}="토",{wk0}="일")'], fill=fill('EEF0F7')))
    hdr = f'{DAY_L}{R_WK}:{DAY_R}{R_WK}'
    ws.conditional_formatting.add(hdr, FormulaRule(formula=[f'{DAY_L}{R_WK}="일"'], font=Font(name=X.FONT, color='C8281D', bold=True), fill=fill('FBE3E1')))
    ws.conditional_formatting.add(hdr, FormulaRule(formula=[f'{DAY_L}{R_WK}="토"'], font=Font(name=X.FONT, color='2350B8', bold=True), fill=fill('E2E9FA')))

    # --- 맨 아래 범례
    r = last + 1
    ws.row_dimensions[r].height = 5
    r += 1
    legend = legend_lines(rows)
    for t in legend:
        box(ws, r, 1, r, C_SUM, t, f=font(7.5, color='363A58'), bg=TINT, border=False,
            al=Alignment(wrap_text=True, vertical='center', indent=1))
        ws.row_dimensions[r].height = X.row_h(X.est_lines(t, 215, 7.5), 7.5, 12)
        r += 1

    # --- 인쇄: 점검 항목부터 새 쪽
    if items_break:
        ws.row_breaks.append(Break(id=items_break - 1))
    ws.print_area = f'A1:{L(C_SUM)}{r - 1}'
    ws.freeze_panes = f'{DAY_L}{R_TOP}'
    return dict(head=head, keyf=keyf, pos=pos, month=m, item_top=item_top, item_bot=item_bot, summ=summ)


def legend_lines(rows):
    out = ['기호  ○ 양호   △ 주의   × 불량   − 해당없음   빈칸 = 점검 안 함      △·×가 나오면 \'이상·조치 기록\'에 한 줄  ·  '
           '월 요약: 인원·건수 = 합계, 기온 = 최저~최고, 선택 = 눈여겨볼 값이 나온 날 수, 번호·시각·이름 = 적은 날 수, 점검 항목 = △·× 수']
    ab = []
    for row in rows:
        if row.get('type') == 'select' and any(a != o for a, o in row.get('pairs') or []):
            ab.append(f"{row['short']}: " + ', '.join(f'{a}={o}' for a, o in row['pairs'] if a != o))
    if ab:
        out.append('줄인 말  ' + '   ·   '.join(ab))
    mu = []
    for row in rows:
        if row.get('type') == 'multi':
            mu.append(f"{row['short'].replace('(번호)', '').strip()}: " + ' '.join(f'{i} {o}' for i, o in enumerate(row['options'], 1)))
    if mu:
        out.append('대책 번호 (쉼표로 여러 개, 예: 1,3)  ' + '   │   '.join(mu))
    return out


def log_col(key):
    return [k for k, _, _ in LOG_COLS].index(key) + 1


# ---------------------------------------------------------------- 이상·조치 기록
def log_sheet(wb, lists, head, items, form):
    ws = wb.create_sheet(LOG_SHEET)
    page_setup(ws, f'{LOG_TOP - 1}:{LOG_TOP - 1}', margins=(0.35, 0.45, 0.5))
    n = len(LOG_COLS)
    for i, (_, _, w) in enumerate(LOG_COLS, 1):
        ws.column_dimensions[L(i)].width = w
    box(ws, 1, 1, 1, n, '이상·조치 기록  —  주의·불량, 사고·아차사고, 특이 작업, 고객 요청, 인수인계', f=font(14, True), border=False)
    ws.row_dimensions[1].height = 22
    s, sn, mo = head['site'], head['siteName'], head['month']
    box(ws, 2, 1, 2, n - 3, f'="사업장 "&IF({s}="","(사업장코드)",{s})&"  "&{sn}&"   ·   {form["title"]} 대장과 한 묶음입니다(같은 파일)."',
        f=font(9, color=MUTED), border=False)
    box(ws, 2, n - 2, 2, n - 2, '점검 월', f=font(8, True, MUTED), bg=TINT, al=X.CENTER)
    mc = box(ws, 2, n - 1, 2, n, f'=IF({mo}="","",{mo})', f=font(10, True, NAVY), bg=CALC, al=X.CENTER, fmt='yyyy-mm')
    month_local = f'${L(n - 1)}$2'
    ws.row_dimensions[2].height = 18
    note = ("대장에 △·×가 나온 항목마다 한 줄(구분 '점검 이상', 관련 항목 고르기). 사고·아차사고·특이 작업·새로운 위험·폭염 휴식 미부여·"
            "안부 미응답·고객 요청·인수인계·근로자 건의도 한 줄씩. 판정을 고르면 기한이 자동으로 정해집니다(불량 = 다음 날, 주의 = 7일). "
            "조치가 끝나면 완료일을 적습니다. 지난달 줄이 이번 달에 끝나면 지난달 파일에 완료일을 채워 같은 이름으로 다시 보냅니다.")
    box(ws, 3, 1, 3, n, note, f=font(8.5, color='363A58'), bg=TINT, border=False, al=Alignment(wrap_text=True, vertical='center', indent=1))
    ws.row_dimensions[3].height = 36
    hr = LOG_TOP - 1
    for i, (_, h, _) in enumerate(LOG_COLS, 1):
        box(ws, hr, i, hr, i, h, f=font(8.5, True, 'FFFFFF'), bg=NAVY, al=X.CENTER)
    ws.row_dimensions[hr].height = 24
    top, bot = LOG_TOP, LOG_TOP + LOG_ROWS - 1
    C = {k: L(log_col(k)) for k, _, _ in LOG_COLS}
    for k in range(LOG_ROWS):
        r = top + k
        for i, (key, _, _) in enumerate(LOG_COLS, 1):
            auto = key in ('no', 'due', 'state')
            al = WRAP_TOP9 if key in ('text', 'action', 'item') else X.CENTER
            cell = box(ws, r, i, r, i, None, f=font(9), lock=auto, al=al, bg=CALC if key in ('due', 'state') else None)
            if key in ('date', 'due', 'done'):
                cell.number_format = 'yyyy-mm-dd'
        ws.cell(r, log_col('no'), k + 1).font = font(8.5, color=MUTED)
        b, f_, kk, g = (f'{C[x]}{r}' for x in ('date', 'judge', 'kind', 'text'))
        ws.cell(r, log_col('due'), f'=IF(OR({b}="",AND({f_}<>"불량",{f_}<>"주의")),"",{b}+IF({f_}="불량",1,7))')
        ws.cell(r, log_col('state'), f'=IF(AND({b}="",{kk}="",{g}=""),"",IF({C["done"]}{r}<>"","완료",'
                                     f'IF({C["due"]}{r}="","",IF(TODAY()>{C["due"]}{r},"기한경과","진행중"))))')
        ws.row_dimensions[r].height = 27
    col = lambda key: f'{C[key]}{top}:{C[key]}{bot}'
    X.date_validation(ws, col('date'))
    X.date_validation(ws, col('done'))
    lists.apply(ws, col('shift'), SHIFTS)
    lists.apply(ws, col('kind'), [k for k, _ in KINDS], "대장의 △·× 는 '점검 이상'. 그 밖은 내용에 맞게 고릅니다.")
    item_opts = [f"{it['code']} {ITEM_SHORT.get(it['code'], (it.get('text') or '')[:12])}" for it in items]
    lists.apply(ws, col('item'), item_opts, "'점검 이상'이면 대장의 그 항목을 고릅니다. 다른 구분이면 비워도 됩니다.")
    lists.apply(ws, col('judge'), ['주의', '불량'], '불량 = 다음 날까지, 주의 = 7일 안에 조치. 기록만 하는 줄은 비워 둡니다.')
    X.judge_colors(ws, col('judge'))
    st = col('state')
    s0 = f'{C["state"]}{top}'
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="기한경과"'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="진행중"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="완료"'], fill=fill('EAF4EE'), font=Font(name=X.FONT, color='1E6B3A')))
    d0 = f'{C["date"]}{top}'
    ws.conditional_formatting.add(col('date'), FormulaRule(
        formula=[f'AND(ISNUMBER({d0}),ISNUMBER({month_local}),TEXT({d0},"yyyymm")<>TEXT({month_local},"yyyymm"))'],
        fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.cell(hr, log_col('date')).comment = tip('그 달 날짜만 적습니다(예: 2026-11-05). 다른 달 날짜면 빨갛게 표시됩니다.')
    ws.cell(hr, log_col('due')).comment = tip('판정이 불량이면 일자 + 1일, 주의면 + 7일. 자동 계산.')
    ws.cell(hr, log_col('state')).comment = tip('완료일이 있으면 완료, 기한이 지났으면 기한경과, 아니면 진행중. 자동 계산.')
    ws.freeze_panes = f'C{top}'
    return ws, C, top, bot


WRAP_TOP9 = Alignment(wrap_text=True, vertical='center')


# ---------------------------------------------------------------- 취합 줄
def collect_rows(col, sheets, rows, form, lk, log):
    """sheets: [(shift, ws, info)]"""
    title_of = {r['id']: r for r in rows if r['kind'] not in ('band', 'group')}
    # 1) 요약 — 파일 전체
    ws_log, C, top, bot = log
    q = lambda key: f"'{LOG_SHEET}'!${C[key]}${top}:${C[key]}${bot}"
    used = f'SUMPRODUCT(--((({q("date")}<>"")+({q("kind")}<>"")+({q("text")}<>""))>0))'
    open_ = f'SUMPRODUCT((({q("judge")}="주의")+({q("judge")}="불량"))*({q("done")}=""))'
    col.add('요약', 'log.rows', '이상·조치 기록 줄 수', f'={used}')
    col.add('요약', 'log.open', '이상·조치 기록 미완료 조치(주의·불량, 완료일 없음)', f'={open_}')
    # 2) 요약 — 근무조별 월 요약
    for shift, ws, info in sheets:
        for rid, name in info['summ'].items():
            r = title_of[rid]
            ref = addr(ws, info['pos'][rid], C_SUM)
            lab = (f"{rid} {r['short']}" if r['kind'] == 'item' else r['short'].replace(' (자동)', ''))
            col.add('요약', rid, f'{lab} · {name}', f'=IF({ref}="","",{ref})', note=f'=IF({ref}="","","{shift}")')
    # 3) 조치 — 이상·조치 기록
    for k in range(LOG_ROWS):
        r = top + k
        c = {key: f"'{LOG_SHEET}'!${C[key]}${r}" for key in C}
        u = f'OR({c["date"]}<>"",{c["kind"]}<>"",{c["text"]}<>"")'
        code = (f'=IF(NOT({u}),"",IF({c["item"]}<>"",LEFT({c["item"]},FIND(" ",{c["item"]}&" ")-1),'
                f'IFERROR(VLOOKUP({c["kind"]},{lk["kind"]},2,FALSE),"")))')
        note = f'=IF(NOT({u}),"",IF({c["shift"]}<>"","["&{c["shift"]}&"] ","")&{c["text"]})'
        act = (f'=IF(AND({c["action"]}="",{c["owner"]}=""),"",{c["action"]}&'
               f'IF({c["owner"]}<>"",IF({c["action"]}<>""," ","")&"(담당 "&{c["owner"]}&")",""))')
        col.rows.append(dict(kind='조치', seq=k + 1, code=code, name=f'=IF({c["kind"]}="","",{c["kind"]})',
                             value=X.ref_value(c['date'], 'date'), judge=X.ref_value(c['judge']), note=note,
                             action=act, done=X.ref_value(c['done'], 'date')))
    # 4) 일별 — 근무조 × 날짜 × 대장 줄
    for shift, ws, info in sheets:
        for d in range(DAYS):
            cc = C_D1 + d
            wk = addr(ws, R_WK, cc)
            for row in rows:
                if row['kind'] in ('band', 'group'):
                    continue
                ref = addr(ws, info['pos'][row['id']], cc)
                cond = f'AND({ref}<>"",{wk}<>"−")'
                t = row.get('type')
                judge = value = None
                if row['kind'] == 'item':
                    judge = f'=IF({cond},IFERROR(VLOOKUP({ref},{lk["sym"]},2,FALSE),{ref}),"")'
                elif t == 'select':
                    value = f'=IF({cond},IFERROR(VLOOKUP("{row["id"]}|"&{ref},{lk["alias"]},2,FALSE),{ref}),"")'
                elif t == 'multi':
                    opts = row['options']
                    hit = '+'.join(f'ISNUMBER(FIND("{i}",{ref}))' for i in range(1, len(opts) + 1))
                    cat = '&'.join(f'IF(ISNUMBER(FIND("{i}",{ref})),", {o}","")' for i, o in enumerate(opts, 1))
                    value = f'=IF({cond},IF({hit}=0,{ref}&"",MID({cat},3,999)),"")'
                elif t == 'time':
                    value = f'=IF({cond},IF(ISNUMBER({ref}),TEXT({ref},"hh:mm"),{ref}),"")'
                else:
                    value = f'=IF({cond},{ref},"")'
                name = row['full'] if row['kind'] != 'item' else row['full'][:120]
                col.rows.append(dict(kind='일별', seq=d + 1, code=row['id'], name=name, value=value, judge=judge,
                                     note=f'=IF({cond},"{shift}","")', action=None, done=None))


# ---------------------------------------------------------------- 안내
def guide_lines(form, rows, excluded, items):
    sel = [r for r in rows if r.get('type') == 'select' and any(a != o for a, o in r.get('pairs') or [])]
    mul = [r for r in rows if r.get('type') == 'multi']
    ex_names = ', '.join(dict.fromkeys(f['label'].split('(')[0].strip() for f in excluded if f['type'] != 'computed'))
    L_ = [
        '# 이 파일은',
        '• 사업장 1곳의 한 달치 일일 안전보건 점검 대장입니다. 날마다 새 파일을 만들지 않고, 이 파일 하나에 하루 한 칸(날짜 아래 세로 한 줄)씩 채웁니다.',
        "• '주간' 시트는 주간 근무조, '야간' 시트는 야간 근무조가 씁니다. 야간 근무가 없는 사업장은 '야간' 시트를 비워 둡니다. "
        '야간조는 근무를 시작한 날 칸에 씁니다(예: 11월 30일 22시~12월 1일 06시 근무 → 11월 파일 30일 칸).',
        '# 쓰는 순서',
        "1. 매달 처음 한 번: '주간' 시트 맨 위에 사업장코드(본사가 정해 준 코드, 예: S001)·사업장명·점검 월(그 달 아무 날짜, 예: 2026-11-01)·작성자를 적습니다. "
        "'야간' 시트 머리는 자동으로 따라갑니다.",
        '2. 점검 월을 적으면 날짜 아래에 요일이 나오고 주말은 옅은 색, 그 달에 없는 날(예: 11월 31일)은 회색이 됩니다. 회색 칸에 적은 것은 본사에 모이지 않습니다.',
        '3. 날마다 근무가 끝나면 그날 칸을 위에서 아래로 채웁니다. 인원·건수는 숫자만, 선택 줄은 칸을 눌러 ▼ 목록에서 고릅니다(Alt+↓ 로도 열립니다).',
        '4. 점검 항목은 실제로 확인한 뒤 ○ 양호 · △ 주의 · × 불량 · − 해당없음 중 고릅니다. 확인하지 못한 항목은 비워 둡니다(빈칸 = 점검 안 함). '
        '우리 사업장에 없는 직무 항목(예: 주차 유도가 없으면 D14)은 −를 고릅니다.',
        "5. △·×가 나오면 '이상·조치 기록' 시트에 그 항목마다 한 줄을 씁니다(일자·근무조·구분 '점검 이상'·관련 항목·판정·내용·조치). "
        "빠뜨리면 대장 아래 '조치 기록 빠진 이상' 줄에 빨간 숫자가 남습니다.",
        f"6. 긴 글은 대장 칸에 쓰지 않고 '이상·조치 기록'에 한 줄씩 씁니다: {ex_names}.",
        "7. 맨 아래 '확인' 줄에 그날 점검자와 현장책임자 이름을 적습니다. 회색 칸(자동 집계·월 요약)은 비워 둡니다.",
        '# 본사에 보내기',
        "• 맨 위 '이 파일을 저장할 이름' 그대로 저장합니다(예: S001_F07_2026-11.xlsx).",
        '• 월중에도 같은 이름으로 수시로(예: 매주 월요일) 보내도 됩니다. 본사는 같은 이름이면 새 파일로 덮어씁니다.',
        "• 최종본은 다음 달 3일까지 맨 위 '상태'를 '제출'로 바꿔 보냅니다.",
        '• 다음 달은 빈 양식을 새로 복사해 씁니다. 지난달 파일을 고쳐 쓰면 지난달 내용이 새 달로 잘못 모입니다.',
        "• 지난달에 끝나지 않은 조치가 끝나면, 지난달 파일 '이상·조치 기록'의 완료일을 채워 같은 이름으로 다시 보냅니다.",
        '# 빠르게 쓰는 요령',
        '• 모든 항목을 실제로 확인했다면 ○ 칸 하나를 복사해 그날 점검 칸 전체에 붙여 넣은 뒤, 다른 칸만 고칩니다. 확인하지 않은 칸을 ○로 두지 마세요.',
    ]
    if sel:
        L_.append('• 날짜 칸이 좁아 선택 줄은 줄인 말을 씁니다. ' + '  /  '.join(
            f"{r['short']}: " + ', '.join(f'{a}={o}' for a, o in r['pairs'] if a != o) for r in sel))
    if mul:
        L_.append("• '대책(번호)' 줄은 시행한 대책 번호를 쉼표로 적습니다(예: 1,3). 번호 뜻은 칸을 누르면 나오고, 대장 맨 아래에도 있습니다.")
    L_ += [
        "• '폭염 ·' 줄은 체감온도 단계가 관심(31℃) 이상인 날만, '한파 ·' 줄은 한파특보 날만, 호우·대설·강풍 대책 줄은 그 특보 날만 씁니다.",
        '• 건강정보는 인원수만 적고 이름·증상·병명은 적지 않습니다.',
        '• 사고·아차사고·급박한 위험은 이 대장을 기다리지 말고 즉시 현장책임자와 본사에 보고합니다(F04 재해사고 보고, F10 작업중지권 행사 보고).',
        '# 지키실 것',
        '• 시트 이름, 줄·칸 순서를 바꾸거나 줄을 끼워 넣거나 지우지 마세요. 본사가 여러 사업장 파일을 자동으로 모을 때 위치를 보고 읽습니다.',
        "• 맨 뒤 '취합' 시트는 본사 취합용입니다. 자동으로 채워지니 손대지 않습니다.",
        "• 이상·조치 기록이 60줄보다 많으면 본사에 말해 주세요. 사진은 '사진' 시트에 붙입니다.",
        '# 점검 항목 기준 (원문과 근거)',
    ]
    for it in items:
        tag = (it.get('showIf') or {}).get('siteTag')
        L_.append(f"{it['code']} [{it.get('group', '')}] {it.get('text', '')}" + (f'  ({tag} 직무 사업장만)' if tag else '')
                  + (f"  — 근거: {it['basis']}" if it.get('basis') else ''))
    L_ += ['# 법적 근거'] + [f'• {b}' for b in form.get('basis') or []]
    return L_


# ---------------------------------------------------------------- 만들기
def build(out_dir=OUT):
    form = X.form_def(CODE)
    rows, excluded, items = ledger_spec(form)
    wb = Workbook()
    lists = X.Lists(wb)
    lk_maker = Lookup(lists)
    lk = {
        'sym': lk_maker.table(SYM_MAP),
        'alias': lk_maker.table([(f"{r['id']}|{a}", o) for r in rows if r.get('type') == 'select' for a, o in r['pairs']]),
        'kind': lk_maker.table([(k, v) for k, v in KINDS if v]),
    }
    ws_day = wb.worksheets[0]
    ws_day.title = SHIFTS[0]
    ws_night = wb.create_sheet(SHIFTS[1])
    info_day = ledger_sheet(wb, ws_day, SHIFTS[0], form, rows, lists)
    info_night = ledger_sheet(wb, ws_night, SHIFTS[1], form, rows, lists, src=info_day['head'])
    log = log_sheet(wb, lists, info_day['head'], items, form)
    X.photo_sheet(wb)

    head = info_day['head']
    chead = dict(site=head['site'], siteName=head['siteName'], date=head['month'],
                 period=X.period_formula('daily', head['month']), writer=head['writer'], status=head['status'],
                 key=info_day['keyf'])
    col = X.Collector()
    collect_rows(col, [(SHIFTS[0], ws_day, info_day), (SHIFTS[1], ws_night, info_night)], rows, form, lk, log)
    X.write_collect_sheet(wb, '취합_' + CODE, CODE, form['title'], chead, col, '취합')
    gform = dict(form, title=form['title'] + ' 대장(월간)')
    g = X.guide_sheet(wb, gform, guide_lines(form, rows, excluded, items))
    page_setup(g, landscape=False, margins=(0.5, 0.5, 0.5))
    path = X.finish(wb, Path(out_dir) / FILE_NAME)
    return path, col, rows


if __name__ == '__main__':
    p, col, rows = build()
    kinds = {}
    for r in col.rows:
        kinds[r['kind']] = kinds.get(r['kind'], 0) + 1
    print(f'{CODE}: {p.name}  취합 {len(col.rows) + 1}행 (META 1 + ' + ', '.join(f'{k} {v}' for k, v in kinds.items()) + ')')
