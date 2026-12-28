"""
7번 일일 안전보건 점검 — 두 가지 가운데 하나를 골라 쓴다.

  가. 매일 한 장   사업장용_일일점검_매일한장.xlsx (build_daily.py) — A4 세로 한 장, 그날그날 보낸다.
  나. 한 달 한 장  안전장부 안의 '일일점검(주간)'·'일일점검(야간)' — 가로로 1~31일, 문제가 없는 날은 ○ 하나로 끝난다.

여기에는 두 방식이 같이 쓰는 점검 항목과, 나 방식의 월 체크리스트·이상·조치 기록이 있다.
취합(양식 F07)의 구분
  요약  근무조별 점검한 날 수·인원 합계·△·× 수(비고 = 근무조), 이상·조치 기록 줄 수
  일별  항목코드 d01~d31, 값 1 = 이상 없음 · 100 = △나 ×가 있음 · 0 = 휴무(비고 = 근무조). 대시보드의 날짜별 표가 쓴다
  점검  (가 방식) 점검 항목별 판정 / 조치  (나 방식) 이상·조치 기록 한 줄씩
"""
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter as L

import hdsxl as X
from hdsxl import CALC, INK, MUTED, NAVY, TINT, addr, box, fill, font

SHIFTS = ['주간', '야간']
DAYS = 31
LOG_SHEET = '이상·조치 기록'
MONTH = {'주간': '일일점검(주간)', '야간': '일일점검(야간)'}
GOOD, BAD = ['○', 'o', '0', '◯'], ['△', '▲', '×', 'x']
MARKS = ['○', '△', '×', '−']

# 종이에 싣는 점검 항목: 코드 → (들고 다니며 읽을 짧은 말, 기록에서 고를 이름). 순서·묶음은 FormsData 를 따른다.
ITEMS = {
    'D01': ('초소·출입문·차단기 파손 없음, 정상 작동', '초소·출입문·차단기'),
    'D02': ('순찰로·계단·통로 미끄럼·걸림 위험 없음', '통로·계단 미끄럼·장애물'),
    'D03': ('순찰로·주차장·계단 조명 정상 점등, 어두운 구간 없음', '순찰로·주차장 조명'),
    'D04': ('공사구역·개구부·옥상 등 위험구역 출입금지 표지·차단시설 설치', '위험구역 출입금지·차단'),
    'D19': ('옥상·지하·외곽 취약구간 2인 순찰 및 무전 보고 실시 (보안)', '취약 순찰구간'),
    'D05': ('콘센트·멀티탭·전선 손상·과열 없음, 문어발식 연결 없음', '콘센트·전선'),
    'D06': ('분전반 문 닫힘, 전면 70cm 이내 적치물 없음', '분전반'),
    'D07': ('고객사 미승인 전열기구 사용 없음', '미승인 전열기구'),
    'D08': ('자리 비움·퇴근 시 난방기·전열기 전원 차단', '전열기 전원 차단'),
    'D09': ('소화기 지정 위치 비치, 압력 정상, 사용연한 10년 이내', '소화기'),
    'D10': ('비상구·피난통로 적치물 없음, 문 개방 가능, 유도등 점등', '비상구·피난통로'),
    'D21': ('AED·구급함 위치 숙지, 비상연락망 근무지 게시', 'AED·비상연락망'),
    'D20': ('폭언·폭행 대응 절차·대피 장소 숙지, 비상벨·CCTV 정상 작동', '폭언·폭행 대비'),
    'D18': ('휴게실·화장실 청결, 냉난방·환기 정상, 식수 비치', '휴게실·화장실·식수'),
    'D11': ('경광봉·랜턴 정상 점등, 배터리 충분 (보안)', '경광봉·랜턴'),
    'D12': ('무전기·휴대전화·비상벨 정상 작동, 배터리 충분', '무전기·비상벨'),
    'D13': ('안전화·반사조끼·장갑 등 보호구 착용, 손상 없음', '보호구 착용'),
    'D14': ('주차 유도 위치 차량 동선 밖 확보, 반사조끼·경광봉 사용 (주차)', '주차 유도 위치'),
    'D15': ('세제·약품 용기 명칭·경고표지 부착, 혼합 사용 없음 (미화)', '세제·약품 표지'),
    'D16': ('분리수거·폐기물 처리 시 베임방지 장갑 착용 (미화)', '베임방지 장갑'),
    'D17': ('사다리 발판·잠금장치 이상 없음, 2인 1조 사용 (시설)', '사다리'),
}
# 이상·조치 기록의 구분 → 항목코드. 앱의 필드 id 와 맞춘다.
KINDS = [('점검 이상', 'sec_items'), ('사고', 'accidentCount'), ('아차사고', 'nearMissCount'),
         ('특이 작업', 'specialWorkDetail'), ('새로운 위험', 'newHazardNote'), ('폭염·한파', 'sec_weather'),
         ('안부 미응답', 'noReplyAction'), ('고객 요청', 'clientNotice'), ('인수인계', 'handoverNote'),
         ('근로자 건의', 'workerVoice'), ('기타', None)]

# 이상·조치 기록 열: (키, 머리글, 너비). 앞의 네 칸(날짜·문제·조치·고친 날)만 사람이 적고, 나머지는 일일점검에서 따라온다.
LOG_COLS = [('no', '번호', 4.4), ('date', '발생일 *', 11), ('text', '이상 내용 *', 34), ('action', '조치 내용', 30), ('done', '조치 완료일', 11),
            ('item', '점검 항목', 21), ('judge', '판정', 6.2), ('shift', '근무조', 6.2), ('kind', '구분', 9.5), ('owner', '담당', 8),
            ('due', '기한', 10.2), ('state', '상태', 8.4)]
LOG_HAND = ('date', 'text', 'action', 'done')
LOG_TOP = 5
LOG_ROWS = 60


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


def items_of(form):
    """[(번호, 코드, 묶음, 종이에 쓸 말, 기록에서 고를 이름)]"""
    sec = next(s for s in form['sections'] if s['type'] == 'checklist')
    assert {it['code'] for it in sec['items']} == set(ITEMS), '점검 항목이 바뀌었습니다. ITEMS 를 맞춰 주세요.'
    return [(i, it['code'], it['group'], *ITEMS[it['code']]) for i, it in enumerate(sec['items'], 1)]


def count_of(rng, marks):
    return '+'.join(f'COUNTIF({rng},"{m}")' for m in marks)


def marks_dv(lists, ws, rng, options, prompt):
    """고르는 칸. 손으로 친 o, x 도 받는다(오류 창을 띄우지 않는다)."""
    lists.apply(ws, rng, options, prompt).showErrorMessage = False


def mark_colors(ws, rng, tl):
    f = lambda c, **k: dict(font=Font(name=X.FONT, color=c, bold=True), **k)
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR({tl}="×",{tl}="x")'], **f('B3261E', fill=fill('F8C9C4'))))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR({tl}="△",{tl}="▲")'], **f('7A4F00', fill=fill('FFE7A8'))))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'OR({tl}="○",{tl}="o")'], **f('1E6B3A')))


# ---------------------------------------------------------------- 나. 한 달 체크리스트
D1 = 3                                     # 1일 칸(열)
DL, DR = L(D1), L(D1 + DAYS - 1)
SUM = L(D1 + DAYS)
GUIDE = "일자별 필수 입력: ① 출근 인원 (휴무일은 0)  ② TBM 참석 인원  ③ 이상 없음 ○          이상 발견 시: 해당 항목에 △(주의) 또는 ×(불량) 선택 → 상단 '이상 내용 기재' 클릭"
R_DAY, R_WK, R_ATT, R_TBM, R_ALL, R_ITEM = 5, 6, 7, 8, 9, 10
R_LAST = R_ITEM + len(ITEMS) - 1
R_BAD, R_MISS, R_WHO = R_LAST + 1, R_LAST + 2, R_LAST + 3
ROW_OF = dict(attend=R_ATT, tbm=R_TBM, all=R_ALL, who=R_WHO)


def month_sheet(wb, lists, head, items, shift):
    """가로로 1~31일. 뽑아서 벽에 붙여 두고 손으로 적어도 되고, 화면에서 바로 적어도 된다."""
    ws = wb.create_sheet(MONTH[shift])
    page_setup(ws, margins=(0.3, 0.35, 0.3))
    ws.page_setup.fitToHeight = 1
    ws.oddFooter.center.text = ws.oddFooter.right.text = None
    last = D1 + DAYS
    ws.column_dimensions['A'].width, ws.column_dimensions['B'].width, ws.column_dimensions[SUM].width = 4, 54, 7
    for d in range(DAYS):
        ws.column_dimensions[L(D1 + d)].width = 4.4
    mo = head['month']
    word = {'주간': '주간', '야간': '야간'}[shift]
    box(ws, 1, 1, 1, last, f'="일일 안전점검표 ({word})      "&{head["siteName"]}&IF({mo}="","","      "&YEAR({mo})&"년 "&MONTH({mo})&"월")',
        f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 18
    ahead = f'SUMPRODUCT(ISNUMBER(${DL}$4:${DR}$4)*(${DL}$4:${DR}$4>TODAY())*((${DL}${R_ALL}:${DR}${R_ALL}<>"")+(${DL}${R_BAD}:${DR}${R_BAD}>0)>0))'
    box(ws, 3, 1, 3, last, f'=IF({ahead}>0,"오늘 이후 날짜에 기재된 기록 "&{ahead}&"일 — 이전 달 파일을 재사용한 경우 배포받은 빈 파일에 새로 작성","{GUIDE}")', f=font(10, True, color='363A58'), bg='FFF8E1', border=False,
        al=Alignment(wrap_text=True, vertical='center', indent=1))
    ws.conditional_formatting.add(f'A3:{SUM}3', FormulaRule(formula=['LEFT($A$3,5)="오늘 이후"'], fill=fill('E03024'), font=Font(name=X.FONT, color='FFFFFF', bold=True)))
    ws.row_dimensions[3].height = 22
    ws.row_dimensions[4].height = 4
    hf = dict(f=font(10, True, 'FFFFFF'), bg=NAVY, al=X.CENTER)
    box(ws, R_DAY, 1, R_WK, 2, '점검 항목', **hf)
    box(ws, R_DAY, last, R_WK, last, '합계', **hf)
    for d in range(1, DAYS + 1):
        c = L(D1 + d - 1)
        box(ws, R_DAY, D1 + d - 1, R_DAY, D1 + d - 1, d, **hf)
        dt = f'DATE(YEAR({mo}),MONTH({mo}),{c}${R_DAY})'
        box(ws, R_WK, D1 + d - 1, R_WK, D1 + d - 1, f'=IF({mo}="","",IF(DAY({dt})<>{c}${R_DAY},"−",CHOOSE(WEEKDAY({dt}),"일","월","화","수","목","금","토")))',
            f=font(9, True, MUTED), bg=TINT, al=X.CENTER)
    big = dict(f=font(11), lock=False, al=Alignment(horizontal='center', vertical='center', shrink_to_fit=True))

    def label(r, no, text, bold=False, bg=None):
        if no is None:
            box(ws, r, 1, r, 2, text, f=font(9.5, True, NAVY), bg=bg or TINT, al=Alignment(vertical='center', indent=1))
        else:
            box(ws, r, 1, r, 1, no, f=font(8.5, color=MUTED), al=X.CENTER)
            box(ws, r, 2, r, 2, text, f=font(9.5, bold), al=Alignment(vertical='center', shrink_to_fit=True))
    wk = f'${DL}${R_WK}:${DR}${R_WK}'
    row = lambda r: f'${DL}{r}:${DR}{r}'
    zero = '#,##0;-#,##0;"·"'
    for r, t in ((R_ATT, '출근 인원 (명)'), (R_TBM, '작업 전 안전회의(TBM) 참석 (명)'), (R_ALL, "이상 없음 (전 항목 양호 시 ○)")):
        label(r, None, t, bg='E3F1E7' if r == R_ALL else None)
        for d in range(DAYS):
            box(ws, r, D1 + d, r, D1 + d, None, **big)
    for i, (no, code, _, text, _) in enumerate(items):
        label(R_ITEM + i, no, text)
        for d in range(DAYS):
            box(ws, R_ITEM + i, D1 + d, R_ITEM + i, D1 + d, None, **big)
        box(ws, R_ITEM + i, last, R_ITEM + i, last, f'={count_of(row(R_ITEM + i), BAD)}', f=font(9.5, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
    label(R_BAD, None, '△·× 개수 (자동)', bg=CALC)
    label(R_MISS, None, "이상 내용 미기재 건수 (자동)", bg=CALC)
    label(R_WHO, None, '점검자 (작성자와 다를 경우 수정)')
    want = '"야간"' if shift == '야간' else '"<>야간"'
    for d in range(1, DAYS + 1):
        c, ci = L(D1 + d - 1), D1 + d - 1
        n = count_of(f'{c}{R_ITEM}:{c}{R_LAST}', BAD)
        dt = f'DATE(YEAR({mo}),MONTH({mo}),{c}${R_DAY})'
        got = f'COUNTIFS({log_ref("date")},{dt},{log_ref("kind")},"점검 이상",{log_ref("shift")},{want},{log_ref("text")},"?*")'
        box(ws, R_BAD, ci, R_BAD, ci, f'={n}', f=font(10, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
        box(ws, R_MISS, ci, R_MISS, ci, f'=IF(OR({mo}="",{c}{R_WK}="−"),0,MAX(0,{c}{R_BAD}-{got}))', f=font(10, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
        box(ws, R_WHO, ci, R_WHO, ci, f'=IF(COUNTA({c}{R_ALL}:{c}{R_LAST})>0,{head["writer"]}&"","")', f=font(8.5), lock=False, al=Alignment(horizontal='center', vertical='center', textRotation=255, shrink_to_fit=True))
    for r in (R_ATT, R_TBM, R_BAD, R_MISS):
        box(ws, r, last, r, last, f'=SUMIFS({row(r)},{wk},"<>−")', f=font(9.5, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
    box(ws, R_ALL, last, R_ALL, last, f'={checked(shift, own=False)}&"일"', f=font(9.5, True, NAVY), bg=CALC, al=X.CENTER)
    box(ws, R_WHO, last, R_WHO, last, None, bg=CALC)
    for r in range(R_DAY, R_WHO):
        ws.row_dimensions[r].height = 22.5
    ws.row_dimensions[R_WK].height = 15
    ws.row_dimensions[R_WHO].height = 44
    X.number_validation(ws, f'{DL}{R_ATT}:{DR}{R_TBM}', 0, 9999)
    marks_dv(lists, ws, f'{DL}{R_ALL}:{DR}{R_ALL}', ['○'], '전 항목 이상 없음 확인 시 ○ 입력(항목별 입력 불필요)')
    marks_dv(lists, ws, f'{DL}{R_ITEM}:{DR}{R_LAST}', MARKS, '○ 양호 · △ 주의 · × 불량 · − 해당없음')
    # 색: 없는 날 → 회색, 기호, 남은 기록, 주말 글자
    grid = f'{DL}{R_DAY}:{DR}{R_WHO}'
    ws.conditional_formatting.add(f'{DL}{R_TBM}:{DR}{R_WHO}', FormulaRule(formula=[f'AND({DL}${R_ATT}<>"",{DL}${R_ATT}=0,COUNTA({DL}${R_ALL}:{DL}${R_LAST})=0)'], fill=fill(X.SKIP)))      # 휴무일
    ws.conditional_formatting.add(grid, FormulaRule(formula=[f'{DL}${R_WK}="−"'], fill=fill('C9CCD9'), font=Font(name=X.FONT, color='8A8FA3'), stopIfTrue=True))
    mark_colors(ws, f'{DL}{R_ALL}:{DR}{R_LAST}', f'{DL}{R_ALL}')
    ws.conditional_formatting.add(f'{DL}{R_MISS}:{SUM}{R_MISS}', FormulaRule(formula=[f'{DL}{R_MISS}>0'], fill=fill('E03024'), font=Font(name=X.FONT, color='FFFFFF', bold=True)))
    for d in range(DAYS):                               # 그날 날짜(조건부 서식은 다른 시트를 못 보므로 4번 줄에 숨겨 둔다)
        c = L(D1 + d)
        ws[f'{c}4'] = f'=IF({mo}="","",IF({c}${R_WK}="−","",DATE(YEAR({mo}),MONTH({mo}),{c}${R_DAY})))'
        ws[f'{c}4'].number_format = ';;;'
    past = lambda c0: f'AND(ISNUMBER({DL}$4),{DL}$4<=TODAY(),{c0})'      # 오늘까지인데 안 적은 날은 노랗게
    ws.conditional_formatting.add(f'{DL}{R_ATT}:{DR}{R_TBM}', FormulaRule(formula=[past(f'{DL}{R_ATT}="",OR({DL}${R_ATT}="",{DL}${R_ATT}<>0)')], fill=fill(X.MUST)))
    ws.conditional_formatting.add(f'{DL}{R_ALL}:{DR}{R_ALL}', FormulaRule(formula=[past(f'COUNTA({DL}${R_ALL}:{DL}${R_LAST})=0,OR({DL}${R_ATT}="",{DL}${R_ATT}<>0)')], fill=fill(X.MUST)))
    for w, fg, bg in (('일', 'C8281D', 'FBE3E1'), ('토', '2350B8', 'E2E9FA')):
        ws.conditional_formatting.add(f'{DL}{R_WK}:{DR}{R_WK}', FormulaRule(formula=[f'{DL}{R_WK}="{w}"'], font=Font(name=X.FONT, color=fg, bold=True), fill=fill(bg)))
    r = R_WHO + 1
    box(ws, r, 1, r, last, '○ 양호    △ 주의    × 불량    − 해당없음          ※ 조치 완료 후에도 △·× 표시 유지          ※ 사고·긴급 위험은 즉시 유선 보고          ※ 개인 성명·병명 기재 금지',
        f=font(9, color=MUTED), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[r].height = 16
    ws.print_area = f'A1:{SUM}{r}'
    ws.freeze_panes = f'{DL}{R_ATT}'
    return ws


def cells(shift, r, own=True):
    p = f"'{MONTH[shift]}'!" if own else ''
    return f'{p}${DL}${r}:${DR}${r}'


def rest(shift):
    """휴무일 수: 출근 인원에 0 을 적은 날."""
    return f'COUNTIF({cells(shift, R_ATT)},0)'


def checked(shift, own=True):
    """점검한 날 수: '이상 없음 ○' 나 항목을 하나라도 적은 날(출근 인원만 적은 날은 점검한 것이 아니다)."""
    p = f"'{MONTH[shift]}'!" if own else ''
    return '(' + '+'.join(f'(COUNTA({p}{c}${R_ALL}:{c}${R_LAST})>0)*({p}{c}${R_WK}<>"−")' for c in (f'${L(D1 + d)}' for d in range(DAYS))) + ')'


def log_col(key):
    return [k for k, _, _ in LOG_COLS].index(key) + 1


def log_ref(key):
    c = L(log_col(key))
    return f"'{LOG_SHEET}'!${c}${LOG_TOP}:${c}${LOG_TOP + LOG_ROWS - 1}"


# ---------------------------------------------------------------- 이상·조치 기록
def log_sheet(wb, lists, head, items):
    ws = wb.create_sheet(LOG_SHEET)
    page_setup(ws, f'{LOG_TOP - 1}:{LOG_TOP - 1}', margins=(0.35, 0.45, 0.5))
    n = len(LOG_COLS)
    for i, (_, _, w) in enumerate(LOG_COLS, 1):
        ws.column_dimensions[L(i)].width = w
    box(ws, 1, 1, 1, n, '이상·조치 기록', f=font(15, True, INK), border=False)
    ws.row_dimensions[1].height = 24
    mo = head['month']
    box(ws, 2, 1, 2, 2, f'={head["siteName"]}&""', f=font(9, True, NAVY), border=False, al=Alignment(vertical='center', shrink_to_fit=True))
    box(ws, 2, n - 2, 2, n - 2, '점검 월', f=font(8, True, MUTED), bg=TINT, al=X.CENTER)
    box(ws, 2, n - 1, 2, n, f'=IF({mo}="","",{mo})', f=font(10, True, NAVY), bg=CALC, al=X.CENTER, fmt='yyyy-mm')
    month_local = f'${L(n - 1)}$2'
    ws.row_dimensions[2].height = 18
    # 아직 안 적은 문제: 몇 건이고 며칠 것부터인지
    miss = {sh: f"'{MONTH[sh]}'!${DL}${R_MISS}:${DR}${R_MISS}" for sh in SHIFTS}
    left = '+'.join(f'SUM({m})' for m in miss.values())
    first = '32-MAX(' + ','.join(f"SUMPRODUCT(MAX(({m}>0)*(32-'{MONTH[sh]}'!${DL}${R_DAY}:${DR}${R_DAY})))" for sh, m in miss.items()) + ')'
    box(ws, 3, 1, 3, n, f'=IF({left}=0,"입력 항목: 발생일 · 이상 내용 · 조치 내용 · 조치 완료일  (회색 칸은 일일점검에서 자동 입력)",'
f'"이상 내용 미기재 "&({left})&"건 ("&({first})&"일분부터) — 발생일과 이상 내용을 기재하고, 조치 후 조치 내용과 완료일을 기재")',
        f=font(10, True, '7A4F00'), bg=X.MUST, border=False, al=Alignment(wrap_text=True, vertical='center', indent=1))
    ws.row_dimensions[3].height = 26
    hr = LOG_TOP - 1
    for i, (k, h, _) in enumerate(LOG_COLS, 1):
        box(ws, hr, i, hr, i, h, f=font(9 if k in LOG_HAND else 8.5, True, 'FFFFFF' if k in LOG_HAND else MUTED), bg=NAVY if k in LOG_HAND else 'D9DCE8', al=X.CENTER)
    ws.row_dimensions[hr].height = 24
    top, bot = LOG_TOP, LOG_TOP + LOG_ROWS - 1
    C = {k: L(log_col(k)) for k, _, _ in LOG_COLS}
    names = lists.ref([f'{no}. {short}' for no, _, _, _, short in items])
    HD, HN, HI, HM = (L(n + 1 + i) for i in range(4))          # 숨긴 열: 그날 △·× 개수(낮·밤), 하나뿐이면 그 항목 번호, 고른 항목의 기호
    grid = {sh: f"'{MONTH[sh]}'!${DL}${R_ITEM}:${DR}${R_LAST}" for sh in SHIFTS}
    for k in range(LOG_ROWS):
        r = top + k
        x = {key: f'{C[key]}{r}' for key in C}
        b = x['date']
        inmonth = f'IF(OR({b}="",{month_local}=""),FALSE,TEXT({b},"yyyymm")=TEXT({month_local},"yyyymm"))'
        for h, sh in ((HD, '주간'), (HN, '야간')):
            ws[f'{h}{r}'] = f"=IF({inmonth},INDEX('{MONTH[sh]}'!${DL}${R_BAD}:${DR}${R_BAD},DAY({b})),0)"

        def pick(sh):
            f = '0'
            for m in reversed(BAD):
                f = f'IFERROR(MATCH("{m}",INDEX({grid[sh]},0,DAY({b})),0),{f})'
            return f
        night = f'{x["shift"]}="야간"'
        ws[f'{HI}{r}'] = f'=IF(IF({night},{HN}{r},{HD}{r})<>1,0,IF({night},{pick("야간")},{pick("주간")}))'
        no = f'VALUE(LEFT({x["item"]},FIND(".",{x["item"]})-1))'
        ws[f'{HM}{r}'] = f'=IF(OR({x["item"]}="",{HD}{r}+{HN}{r}=0),"",IFERROR(IF({night},INDEX({grid["야간"]},{no},DAY({b})),INDEX({grid["주간"]},{no},DAY({b})))&"",""))'
        auto = dict(
            no=k + 1,
            shift=f'=IF({HD}{r}*{HN}{r}>0,"",IF({HN}{r}>0,"야간",IF({HD}{r}>0,"주간","")))',
            kind=f'=IF({HD}{r}+{HN}{r}>0,"점검 이상","")',
            item=f'=IF({HI}{r}=0,"",INDEX({names},{HI}{r}))',
            judge=f'=IF(OR({HM}{r}="×",{HM}{r}="x"),"불량",IF(OR({HM}{r}="△",{HM}{r}="▲"),"주의",""))',
            owner=f'=IF({b}="","",{head["writer"]}&"")',
            due=f'=IF(OR({b}="",AND({x["judge"]}<>"불량",{x["judge"]}<>"주의")),"",{b}+IF({x["judge"]}="불량",1,7))',
            state=f'=IF(AND({b}="",{x["kind"]}="",{x["text"]}=""),"",IF({x["done"]}<>"","완료",IF({x["due"]}="","",IF(TODAY()>{x["due"]},"기한 경과","진행중"))))')
        for i, (key, _, _) in enumerate(LOG_COLS, 1):
            hand = key in LOG_HAND
            cell = box(ws, r, i, r, i, auto.get(key), f=font(9.5 if hand else 9, color=INK if hand else MUTED), lock=key in ('no', 'due', 'state'),
                       al=WRAP_TOP9 if key in ('text', 'action', 'item') else X.CENTER, bg=None if hand or key == 'no' else CALC)
            if key in ('date', 'due', 'done'):
                cell.number_format = 'yyyy-mm-dd'
        ws.cell(r, log_col('no')).font = font(8.5, color=MUTED)
        ws.row_dimensions[r].height = 27
    for h in (HD, HN, HI, HM):
        ws.column_dimensions[h].hidden = True
    ws.print_area = f'A1:{L(n)}{bot}'
    # 적을 차례인 칸은 노랗게
    b0, t0 = f'${C["date"]}{top}', f'${C["text"]}{top}'
    must = lambda key, f: ws.conditional_formatting.add(f'{C[key]}{top}:{C[key]}{bot}', FormulaRule(formula=[f], fill=fill(X.MUST)))
    must('date', f'AND({b0}="",OR({t0}<>"",AND(LEFT($A$3,5)="이상 내용",COUNT(${C["date"]}${top}:{b0})=ROW()-{top})))')
    must('text', f'AND({t0}="",{b0}<>"")')
    must('item', f'AND(${C["item"]}{top}="",{t0}<>"",${HD}{top}+${HN}{top}>0)')
    must('shift', f'AND(${C["shift"]}{top}="",${HD}{top}*${HN}{top}>0)')
    must('kind', f'AND(${C["kind"]}{top}="",{t0}<>"",{b0}<>"")')
    must('done', f'AND(${C["done"]}{top}="",${C["action"]}{top}<>"")')
    col = lambda key: f'{C[key]}{top}:{C[key]}{bot}'
    X.date_validation(ws, col('date'))
    X.date_validation(ws, col('done'))
    lists.apply(ws, col('shift'), SHIFTS)
    lists.apply(ws, col('kind'), [k for k, _ in KINDS], "일일점검 이상 건은 자동 입력. 고객 요청·인수인계 등 별도 기록 시에만 선택.")
    lists.apply(ws, col('item'), [f'{no}. {short}' for no, _, _, _, short in items], '당일 이상이 1건이면 자동 입력. 2건 이상이면 해당 항목 선택.')
    lists.apply(ws, col('judge'), ['주의', '불량'], '자동 입력. 조치 기한: 불량 = 익일, 주의 = 7일 이내.')
    X.judge_colors(ws, col('judge'))
    st = col('state')
    s0 = f'{C["state"]}{top}'
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="기한 경과"'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="진행중"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="완료"'], fill=fill('EAF4EE'), font=Font(name=X.FONT, color='1E6B3A')))
    d0 = f'{C["date"]}{top}'
    ws.conditional_formatting.add(col('date'), FormulaRule(
        formula=[f'AND(ISNUMBER({d0}),ISNUMBER({month_local}),TEXT({d0},"yyyymm")<>TEXT({month_local},"yyyymm"))'],
        fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.cell(hr, log_col('date')).comment = tip('일일점검에 △·×를 입력한 날짜(예: 2026-11-05). 점검 월과 다르면 적색 표시.')
    ws.cell(hr, log_col('due')).comment = tip('불량 = 익일, 주의 = 7일 이내. 자동 산출.')
    ws.cell(hr, log_col('state')).comment = tip('조치 완료일 기재 시 완료로 변경.')
    ws.freeze_panes = f'C{top}'
    return ws, C, top, bot


WRAP_TOP9 = Alignment(wrap_text=True, vertical='center')


# ---------------------------------------------------------------- 취합 줄
def collect_rows(col, lk, log):
    ws_log, C, top, bot = log
    q = log_ref
    used = f'SUMPRODUCT(--((({q("date")}<>"")+({q("kind")}<>"")+({q("text")}<>""))>0))'
    open_ = f'SUMPRODUCT((({q("judge")}="주의")+({q("judge")}="불량"))*({q("done")}=""))'
    for shift in SHIFTS:
        t = f"'{MONTH[shift]}'!"
        n = f'{t}${SUM}$'
        on = f'LEFT({n}{R_ALL},1)<>"0"'
        for code, name, f in (('checkedCount', '점검한 날 수', f'VALUE(SUBSTITUTE({n}{R_ALL},"일",""))'), ('attend', '출근 인원 합계', f'{n}{R_ATT}'),
                              ('tbmAttend', 'TBM 참석 인원 합계', f'{n}{R_TBM}'), ('badCount', '주의·불량 개수 합계', f'{n}{R_BAD}')):
            col.add('요약', code, name, f'=IF({on},{f},"")', note=f'=IF({on},"{shift}","")')
        for d in range(1, DAYS + 1):
            c = f'${L(D1 + d - 1)}$'
            has = f'AND(COUNTA({t}{c}{R_ALL}:{c}{R_LAST})>0,{t}{c}{R_WK}<>"−")'
            off = f'AND({t}{c}{R_ATT}<>"",{t}{c}{R_ATT}=0,{t}{c}{R_WK}<>"−")'
            col.add('일별', f'd{d:02d}', '점검한 날', f'=IF({has},IF({t}{c}{R_BAD}>0,100,1),IF({off},0,""))', note=f'=IF({has},"{shift}",IF({off},"{shift} 휴무",""))', seq=d)
    col.add('요약', 'log.rows', '이상·조치 기록 줄 수', f'={used}')
    col.add('요약', 'log.open', '이상·조치 기록 미완료 조치(주의·불량, 완료일 없음)', f'={open_}')
    for k in range(LOG_ROWS):
        r = top + k
        c = {key: f"'{LOG_SHEET}'!${C[key]}${r}" for key in C}
        u = f'OR({c["date"]}<>"",{c["kind"]}<>"",{c["text"]}<>"")'
        code = (f'=IF(NOT({u}),"",IFERROR(VLOOKUP({c["item"]},{lk["item"]},2,FALSE),IFERROR(VLOOKUP({c["kind"]},{lk["kind"]},2,FALSE),"")))')
        note = f'=IF(NOT({u}),"",IF({c["shift"]}<>"","["&{c["shift"]}&"] ","")&{c["text"]})'
        act = (f'=IF(AND({c["action"]}="",{c["owner"]}=""),"",{c["action"]}&'
               f'IF({c["owner"]}<>"",IF({c["action"]}<>""," ","")&"(담당 "&{c["owner"]}&")",""))')
        name = f'=IF({c["item"]}<>"",{c["item"]},{c["kind"]}&"")'
        col.rows.append(dict(kind='조치', seq=k + 1, code=code, name=name,
                             value=X.ref_value(c['date'], 'date'), judge=X.ref_value(c['judge']), note=note,
                             action=act, done=X.ref_value(c['done'], 'date')))
