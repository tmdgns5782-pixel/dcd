"""
7번 일일 안전보건 점검 — 두 가지 가운데 하나를 골라 쓴다.

  가. 매일 한 장   사업장용_일일점검_매일한장.xlsx (build_daily.py) — A4 세로 한 장, 그날그날 보낸다.
  나. 한 달 한 장  안전장부 안의 '일일점검(낮)'·'일일점검(밤)' — 가로로 1~31일, 문제가 없는 날은 ○ 하나로 끝난다.

여기에는 두 방식이 같이 쓰는 점검 항목과, 나 방식의 월 체크리스트·이상·조치 기록이 있다.
취합(양식 F07)의 구분
  요약  근무조별 점검한 날 수·인원 합계·△·× 수(비고 = 근무조), 이상·조치 기록 줄 수
  일별  항목코드 d01~d31, 값 1 = 이상 없음 · 100 = △나 ×가 있음(비고 = 근무조). 대시보드의 날짜별 표가 쓴다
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
MONTH = {'주간': '일일점검(낮)', '야간': '일일점검(밤)'}
GOOD, BAD = ['○', 'o', '0', '◯'], ['△', '▲', '×', 'x']
MARKS = ['○', '△', '×', '−']

# 종이에 싣는 점검 항목: 코드 → (들고 다니며 읽을 짧은 말, 기록에서 고를 이름). 순서·묶음은 FormsData 를 따른다.
ITEMS = {
    'D01': ('초소·출입문·차단기가 부서진 데 없이 잘 움직인다', '초소·출입문·차단기'),
    'D02': ('순찰로·계단·통로에 미끄럽거나 걸려 넘어질 것이 없다', '통로·계단 미끄럼·장애물'),
    'D03': ('순찰로·주차장·계단 조명이 켜져 있고 어두운 곳이 없다', '순찰로·주차장 조명'),
    'D04': ('공사구역·개구부·옥상 등 위험한 곳에 출입금지 표시와 차단시설이 있다', '위험구역 출입금지·차단'),
    'D19': ('옥상·지하·외곽은 위험을 살피고, 2인 순찰·무전 보고로 돈다 (보안)', '취약 순찰구간'),
    'D05': ('콘센트·멀티탭·전선이 벗겨지거나 뜨겁지 않고, 문어발 연결이 없다', '콘센트·전선'),
    'D06': ('분전반 문이 닫혀 있고 앞 70cm 안에 물건이 없다', '분전반'),
    'D07': ('고객사 승인 없이 쓰는 전기난로·히터가 없다', '승인 없는 전열기'),
    'D08': ('자리를 비우거나 퇴근할 때 난방기·전열기 전원을 끈다', '전열기 끄기'),
    'D09': ('소화기가 제자리에 있고 압력이 정상이며 10년이 안 지났다', '소화기'),
    'D10': ('비상구·피난통로에 물건이 없고 문이 열린다. 유도등이 켜져 있다', '비상구·피난통로'),
    'D21': ('AED·구급함 위치를 알고, 비상연락망이 근무 자리에 붙어 있다', 'AED·비상연락망'),
    'D20': ('폭언·폭행 때 도움 요청 방법과 피할 곳을 알고, 비상벨·CCTV가 된다', '폭언·폭행 대비'),
    'D18': ('휴게실·화장실이 깨끗하고 냉난방·환기가 되며 마실 물이 있다', '휴게실·화장실·식수'),
    'D11': ('경광봉·랜턴이 켜지고 배터리가 충분하다 (보안)', '경광봉·랜턴'),
    'D12': ('무전기·휴대전화·비상벨이 되고 배터리가 충분하다', '무전기·비상벨'),
    'D13': ('안전화·반사조끼·장갑 등 보호구를 착용했고 상한 데가 없다', '보호구 착용'),
    'D14': ('주차 유도 위치가 차 다니는 길 밖이고, 반사조끼·경광봉을 쓴다 (주차)', '주차 유도 위치'),
    'D15': ('세제·약품 통에 이름과 경고표지가 있고, 섞어 쓰지 않는다 (미화)', '세제·약품 표지'),
    'D16': ('분리수거·폐기물 처리 때 베임방지 장갑을 낀다 (미화)', '베임방지 장갑'),
    'D17': ('사다리 발판·잠금장치가 멀쩡하고, 2인 1조로 쓴다 (시설)', '사다리'),
}
# 이상·조치 기록의 구분 → 항목코드. 앱의 필드 id 와 맞춘다.
KINDS = [('점검 이상', 'sec_items'), ('사고', 'accidentCount'), ('아차사고', 'nearMissCount'),
         ('특이 작업', 'specialWorkDetail'), ('새로운 위험', 'newHazardNote'), ('폭염·한파', 'sec_weather'),
         ('안부 미응답', 'noReplyAction'), ('고객 요청', 'clientNotice'), ('인수인계', 'handoverNote'),
         ('근로자 건의', 'workerVoice'), ('기타', None)]

# 이상·조치 기록 열: (키, 머리글, 너비). 앞의 네 칸(날짜·문제·조치·고친 날)만 사람이 적고, 나머지는 일일점검에서 따라온다.
LOG_COLS = [('no', '번호', 4.4), ('date', '날짜 *', 11), ('text', '무슨 문제였나 *', 34), ('action', '어떻게 했나', 30), ('done', '고친 날', 11),
            ('item', '어느 항목', 21), ('judge', '정도', 6.2), ('shift', '낮·밤', 6.2), ('kind', '구분', 9.5), ('owner', '담당', 8),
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
    word = {'주간': '낮 근무', '야간': '밤 근무'}[shift]
    box(ws, 1, 1, 1, last, f'="일일 안전점검표 ({word})      "&{head["siteName"]}&IF({mo}="","","      "&YEAR({mo})&"년 "&MONTH({mo})&"월")',
        f=font(16, True, INK), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 18
    box(ws, 3, 1, 3, last, "하루에 세로 한 줄. 노란 칸 세 개만 적으면 끝입니다: ① 출근 인원 ② 안전회의 참석 인원 ③ 문제가 없으면 ○.     문제가 있으면 ○ 대신 그 항목에 △(주의)나 ×(불량)를 고르고, 위의 빨간 글을 누릅니다.", f=font(10, True, color='363A58'), bg='FFF8E1', border=False,
        al=Alignment(wrap_text=True, vertical='center', indent=1))
    ws.row_dimensions[3].height = 22
    ws.row_dimensions[4].height = 4
    hf = dict(f=font(10, True, 'FFFFFF'), bg=NAVY, al=X.CENTER)
    box(ws, R_DAY, 1, R_WK, 2, '확인할 것', **hf)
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
    for r, t in ((R_ATT, '출근 인원 (명)'), (R_TBM, '작업 전 안전회의(TBM) 참석 (명)'), (R_ALL, "문제가 없으면 여기에 ○ 하나")):
        label(r, None, t, bg='E3F1E7' if r == R_ALL else None)
        for d in range(DAYS):
            box(ws, r, D1 + d, r, D1 + d, None, **big)
    for i, (no, code, _, text, _) in enumerate(items):
        label(R_ITEM + i, no, text)
        for d in range(DAYS):
            box(ws, R_ITEM + i, D1 + d, R_ITEM + i, D1 + d, None, **big)
        box(ws, R_ITEM + i, last, R_ITEM + i, last, f'={count_of(row(R_ITEM + i), BAD)}', f=font(9.5, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
    label(R_BAD, None, '△·× 개수 (자동)', bg=CALC)
    label(R_MISS, None, "무슨 문제였는지 아직 안 적은 것 (자동)", bg=CALC)
    label(R_WHO, None, '점검한 사람 (다른 사람이면 고쳐 적기)')
    want = '"야간"' if shift == '야간' else '"<>야간"'
    for d in range(1, DAYS + 1):
        c, ci = L(D1 + d - 1), D1 + d - 1
        n = count_of(f'{c}{R_ITEM}:{c}{R_LAST}', BAD)
        dt = f'DATE(YEAR({mo}),MONTH({mo}),{c}${R_DAY})'
        got = f'COUNTIFS({log_ref("date")},{dt},{log_ref("kind")},"점검 이상",{log_ref("shift")},{want},{log_ref("text")},"?*")'
        box(ws, R_BAD, ci, R_BAD, ci, f'={n}', f=font(10, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
        box(ws, R_MISS, ci, R_MISS, ci, f'=IF(OR({mo}="",{c}{R_WK}="−"),0,MAX(0,{c}{R_BAD}-{got}))', f=font(10, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
        box(ws, R_WHO, ci, R_WHO, ci, f'=IF(COUNTA({c}{R_ATT}:{c}{R_LAST})>0,{head["writer"]}&"","")', f=font(8.5), lock=False, al=Alignment(horizontal='center', vertical='center', textRotation=255, shrink_to_fit=True))
    for r in (R_ATT, R_TBM, R_BAD, R_MISS):
        box(ws, r, last, r, last, f'=SUMIFS({row(r)},{wk},"<>−")', f=font(9.5, True, NAVY), bg=CALC, al=X.CENTER, fmt=zero)
    box(ws, R_ALL, last, R_ALL, last, f'={checked(shift, own=False)}&"일"', f=font(9.5, True, NAVY), bg=CALC, al=X.CENTER)
    box(ws, R_WHO, last, R_WHO, last, None, bg=CALC)
    for r in range(R_DAY, R_WHO):
        ws.row_dimensions[r].height = 22.5
    ws.row_dimensions[R_WK].height = 15
    ws.row_dimensions[R_WHO].height = 44
    X.number_validation(ws, f'{DL}{R_ATT}:{DR}{R_TBM}', 0, 9999)
    marks_dv(lists, ws, f'{DL}{R_ALL}:{DR}{R_ALL}', ['○'], '다 돌아봤고 문제가 하나도 없으면 ○. 아래 칸은 비워 둡니다.')
    marks_dv(lists, ws, f'{DL}{R_ITEM}:{DR}{R_LAST}', MARKS, '○ 양호 · △ 주의 · × 불량 · − 우리 사업장엔 없음')
    # 색: 없는 날 → 회색, 기호, 남은 기록, 주말 글자
    grid = f'{DL}{R_DAY}:{DR}{R_WHO}'
    ws.conditional_formatting.add(grid, FormulaRule(formula=[f'{DL}${R_WK}="−"'], fill=fill('C9CCD9'), font=Font(name=X.FONT, color='8A8FA3'), stopIfTrue=True))
    mark_colors(ws, f'{DL}{R_ALL}:{DR}{R_LAST}', f'{DL}{R_ALL}')
    ws.conditional_formatting.add(f'{DL}{R_MISS}:{SUM}{R_MISS}', FormulaRule(formula=[f'{DL}{R_MISS}>0'], fill=fill('E03024'), font=Font(name=X.FONT, color='FFFFFF', bold=True)))
    for d in range(DAYS):                               # 그날 날짜(조건부 서식은 다른 시트를 못 보므로 4번 줄에 숨겨 둔다)
        c = L(D1 + d)
        ws[f'{c}4'] = f'=IF({mo}="","",IF({c}${R_WK}="−","",DATE(YEAR({mo}),MONTH({mo}),{c}${R_DAY})))'
        ws[f'{c}4'].number_format = ';;;'
    past = lambda c0: f'AND(ISNUMBER({DL}$4),{DL}$4<=TODAY(),{c0})'      # 오늘까지인데 안 적은 날은 노랗게
    ws.conditional_formatting.add(f'{DL}{R_ATT}:{DR}{R_TBM}', FormulaRule(formula=[past(f'{DL}{R_ATT}=""')], fill=fill(X.MUST)))
    ws.conditional_formatting.add(f'{DL}{R_ALL}:{DR}{R_ALL}', FormulaRule(formula=[past(f'COUNTA({DL}${R_ALL}:{DL}${R_LAST})=0')], fill=fill(X.MUST)))
    for w, fg, bg in (('일', 'C8281D', 'FBE3E1'), ('토', '2350B8', 'E2E9FA')):
        ws.conditional_formatting.add(f'{DL}{R_WK}:{DR}{R_WK}', FormulaRule(formula=[f'{DL}{R_WK}="{w}"'], font=Font(name=X.FONT, color=fg, bold=True), fill=fill(bg)))
    r = R_WHO + 1
    box(ws, r, 1, r, last, '○ 양호    △ 주의    × 불량    − 우리 사업장에 없음          고친 뒤에도 △·×는 지우지 않습니다.          사고나 급한 위험은 바로 전화합니다. 아픈 사람은 이름·병명을 적지 않습니다.',
        f=font(9, color=MUTED), border=False, al=Alignment(vertical='center'))
    ws.row_dimensions[r].height = 16
    ws.print_area = f'A1:{SUM}{r}'
    ws.freeze_panes = f'{DL}{R_ATT}'
    return ws


def cells(shift, r, own=True):
    p = f"'{MONTH[shift]}'!" if own else ''
    return f'{p}${DL}${r}:${DR}${r}'


def checked(shift, own=True):
    """점검한 날 수: 출근·TBM·전부 양호·항목 가운데 하나라도 적은 날(그 달에 없는 날은 뺀다)."""
    p = f"'{MONTH[shift]}'!" if own else ''
    return '(' + '+'.join(f'(COUNTA({p}{c}${R_ATT}:{c}${R_LAST})>0)*({p}{c}${R_WK}<>"−")' for c in (f'${L(D1 + d)}' for d in range(DAYS))) + ')'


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
    box(ws, 3, 1, 3, n, f'=IF({left}=0,"앞의 네 칸(날짜 · 무슨 문제였나 · 어떻게 했나 · 고친 날)만 적습니다. 나머지는 저절로 채워집니다.",'
        f'"아직 안 적은 문제가 "&({left})&"건 있습니다. "&({first})&"일 것부터 적으세요. 날짜와 무슨 문제였는지만 적으면 됩니다. 고치면 어떻게 했는지와 고친 날을 적습니다.")',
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
            state=f'=IF(AND({b}="",{x["kind"]}="",{x["text"]}=""),"",IF({x["done"]}<>"","완료",IF({x["due"]}="","",IF(TODAY()>{x["due"]},"기한 지남","진행중"))))')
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
    must('date', f'AND({b0}="",OR({t0}<>"",AND(LEFT($A$3,2)="아직",COUNT(${C["date"]}${top}:{b0})=ROW()-{top})))')
    must('text', f'AND({t0}="",{b0}<>"")')
    must('item', f'AND(${C["item"]}{top}="",{t0}<>"",${HD}{top}+${HN}{top}>0)')
    must('shift', f'AND(${C["shift"]}{top}="",${HD}{top}*${HN}{top}>0)')
    must('kind', f'AND(${C["kind"]}{top}="",{t0}<>"",{b0}<>"")')
    must('done', f'AND(${C["done"]}{top}="",${C["action"]}{top}<>"")')
    col = lambda key: f'{C[key]}{top}:{C[key]}{bot}'
    X.date_validation(ws, col('date'))
    X.date_validation(ws, col('done'))
    lists.apply(ws, col('shift'), SHIFTS)
    lists.apply(ws, col('kind'), [k for k, _ in KINDS], "일일점검에서 나온 것은 저절로 채워집니다. 고객 요청·인수인계 같은 것을 적을 때만 고릅니다.")
    lists.apply(ws, col('item'), [f'{no}. {short}' for no, _, _, _, short in items], '그날 문제가 하나면 저절로 채워집니다. 둘이 넘으면 어느 것인지 고릅니다.')
    lists.apply(ws, col('judge'), ['주의', '불량'], '저절로 채워집니다. 불량 = 다음 날까지, 주의 = 7일 안에 고칩니다.')
    X.judge_colors(ws, col('judge'))
    st = col('state')
    s0 = f'{C["state"]}{top}'
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="기한 지남"'], fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="진행중"'], fill=fill('FFF1D6'), font=Font(name=X.FONT, color='8A5A00', bold=True)))
    ws.conditional_formatting.add(st, FormulaRule(formula=[f'{s0}="완료"'], fill=fill('EAF4EE'), font=Font(name=X.FONT, color='1E6B3A')))
    d0 = f'{C["date"]}{top}'
    ws.conditional_formatting.add(col('date'), FormulaRule(
        formula=[f'AND(ISNUMBER({d0}),ISNUMBER({month_local}),TEXT({d0},"yyyymm")<>TEXT({month_local},"yyyymm"))'],
        fill=fill('FDE3E1'), font=Font(name=X.FONT, color='C8281D', bold=True)))
    ws.cell(hr, log_col('date')).comment = tip('점검에서 △나 ×를 고른 날짜(예: 2026-11-05). 다른 달 날짜면 빨갛게 표시됩니다.')
    ws.cell(hr, log_col('due')).comment = tip('불량은 다음 날, 주의는 7일 뒤까지입니다. 저절로 채워집니다.')
    ws.cell(hr, log_col('state')).comment = tip('고친 날을 적으면 완료로 바뀝니다.')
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
            has = f'AND(COUNTA({t}{c}{R_ATT}:{c}{R_LAST})>0,{t}{c}{R_WK}<>"−")'
            col.add('일별', f'd{d:02d}', '점검한 날', f'=IF({has},IF({t}{c}{R_BAD}>0,100,1),"")', note=f'=IF({has},"{shift}","")', seq=d)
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
