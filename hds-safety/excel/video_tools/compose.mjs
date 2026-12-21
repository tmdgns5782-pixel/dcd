// 장면 → 1920x1080 프레임 PNG. 사용: node compose.mjs site|hq
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const V = '/tmp/claude-0/s/903079325239/scratchpad/video';
const FONT = '/home/user/dcd/fonts/PretendardVariable.woff2';
const shots = JSON.parse(fs.readFileSync(path.join(V, 'shots.json'), 'utf8'));
const which = process.argv[2] || 'site';
const OUT = path.join(V, 'frames', which);
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });

const b64 = (p) => 'data:image/png;base64,' + fs.readFileSync(p).toString('base64');
const imgSize = (p) => { const b = fs.readFileSync(p); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; };

// ---------- 장면 정의
const SITE = {
  label: '사업장 담당자용',
  scenes: [
    { t: 'title', title: '엑셀 안전 양식, 이렇게 씁니다', sub: '사업장 담당자용 · 약 2분' },
    { t: 'files', cap: '본사에서 받은 빈 양식은 그대로 두고, 복사해서 씁니다.' },
    { t: 'shot', tag: 'f06_guide', page: 0, crop: { y: 40, h: 520 }, cap: "파일을 열면 맨 앞에 '작성 안내'가 있습니다. 한 번 읽고 다음 탭으로 넘어갑니다." },
    { t: 'shot', tag: 'f06_blank', hl: ['hdr'], cap: '맨 위에 사업장코드, 사업장명, 날짜, 작성자를 적습니다. 사업장코드는 본사가 정해 준 코드입니다(예: S001).' },
    { t: 'shot', tag: 'f06_head', hl: ['fname'], cap: "그러면 '저장할 이름'이 저절로 만들어집니다. 마지막에 저장할 때 이 이름을 씁니다." },
    { t: 'shot', tag: 'f06_fill', hl: ['basic'], cap: '아래로 내려가며 흰 칸을 채웁니다. 회색 칸은 자동으로 계산되니 비워 둡니다.' },
    { t: 'shot', tag: 'f06_check', hl: ['judge'], dropdown: 'judge', cap: '판정 칸을 누르면 오른쪽에 ▼ 단추가 나옵니다. 양호·주의·불량·해당없음 중에서 고릅니다.' },
    { t: 'shot', tag: 'f06_check', hl: ['warn', 'bad'], cap: '주의나 불량을 고르면 색이 바뀝니다. 비고에 이유를, 조치 내용에 한 일을 꼭 적습니다.' },
    { t: 'shot', tag: 'f06_submit', hl: ['status'], cap: "다 썼으면 맨 위 '상태'를 '제출'로 바꿉니다." },
    { t: 'saveas', cap: '파일 → 다른 이름으로 저장을 누르고, 위에 나온 이름 그대로 저장합니다.' },
    { t: 'send', cap: '저장한 파일을 메일이나 메신저로 본사에 보냅니다. 고쳐서 다시 보낼 때도 같은 이름으로 보내면 됩니다.' },
    { t: 'shot', tag: 'f07_grid', hl: ['day'], crop: { x: 20, y: 110, w: 760, h: 320 }, cap: '일일점검은 한 달에 파일 하나입니다. 날마다 그날 칸을 위에서 아래로 채웁니다.' },
    { t: 'shot', tag: 'f07_grid', hl: ['warn', 'bad'], crop: { x: 20, y: 110, w: 760, h: 300 }, cap: '○ 양호 · △ 주의 · × 불량 · − 해당없음. △나 ×가 나오면…' },
    { t: 'shot', tag: 'f07_log', hl: ['rows'], crop: { x: 60, y: 120, w: 1420, h: 260 }, cap: "'이상·조치 기록' 시트에 한 줄 적습니다. 기한과 상태는 저절로 계산됩니다. 한 달 치는 다음 달 3일까지 보냅니다." },
    { t: 'rules', cap: '본사가 여러 사업장 파일을 자동으로 모을 때 칸의 위치를 보고 읽기 때문입니다.' },
    { t: 'end', title: '궁금한 점은 본사 안전경영지원실로 연락 주세요.', sub: 'HDS(주) 안전경영지원실' },
  ],
};
const HQ = {
  label: '본사 담당자용',
  scenes: [
    { t: 'title', title: '받은 파일, 이렇게 모읍니다', sub: '본사 담당자용 · 약 3분' },
    { t: 'flow', cap: '사업장 파일을 폴더 하나에 모으고, 본사 파일에서 새로 고침만 누르면 현황이 채워집니다.' },
    { t: 'folder', cap: '받은 파일은 이름을 바꾸지 말고 폴더 하나에 저장합니다. 같은 이름이면 덮어씁니다(수정본).' },
    { t: 'shot', tag: 'hq_set', hl: ['folder', 'month'], crop: { x: 40, y: 60, w: 900, h: 220 }, cap: "처음 한 번, '설정' 시트에 그 폴더 경로와 볼 달(기준 연월)을 적습니다." },
    { t: 'shot', tag: 'hq_site', hl: ['rows', 'req'], crop: { x: 40, y: 150, w: 1230, h: 170 }, cap: "'사업장' 시트에 사업장 코드와 이름을 적고, 꼭 내야 하는 양식을 예/아니오로 고릅니다." },
    { t: 'shot', tag: 'hq_usage', hl: ['first'], crop: { x: 40, y: 150, w: 520, h: 290 }, cap: "파워 쿼리 연결은 처음 한 번만 합니다. '사용법' 시트에 적힌 순서대로 따라 하면 됩니다." },
    { t: 'pq', cap: '어렵다면 이 단계만 담당자와 함께 하세요. 한 번 해 두면 다시 할 일이 없습니다.' },
    { t: 'refresh', cap: '그다음부터는 파일을 폴더에 넣고, 데이터 → 모두 새로 고침만 누르면 됩니다.' },
    { t: 'shot', tag: 'hq_status', hl: ['miss'], crop: { x: 30, y: 230, w: 820, h: 150 }, cap: "'제출현황'에서 누가 안 냈는지 봅니다. 빨강은 미제출, 노랑은 작성중, 초록은 제출, 회색은 아직 마감 전입니다." },
    { t: 'shot', tag: 'hq_status', hl: ['days', 'rate'], crop: { y: 20, h: 430 }, cap: '일일점검은 입력한 날 수가 나오고, 오른쪽 끝에는 사업장별 제출률이 나옵니다.' },
    { t: 'shot', tag: 'hq_status', hl: ['check'], crop: { x: 700, y: 40, w: 780, h: 160 }, cap: "오른쪽 위 '자료 점검' 칸이 못 읽은 파일이나 목록에 없는 사업장 코드를 알려 줍니다." },
    { t: 'shot', tag: 'hq_acts', hl: ['overdue', 'counts'], crop: { x: 40, y: 80, w: 1200, h: 230 }, cap: "'조치현황'에는 모든 사업장의 주의·불량 항목이 모입니다. 기한을 넘긴 것이 맨 위에 옵니다." },
    { t: 'shot', tag: 'hq_sum', hl: ['month'], cap: "'요약'에서 월별·사업장별 사고, 아차, 교육·훈련 건수를 봅니다." },
    { t: 'routine', cap: '매주 한 번이면 충분합니다.' },
    { t: 'end', title: '처음 설정이 막히면 언제든 연락 주세요.', sub: 'HDS 안전장부 · 엑셀 양식' },
  ],
};
const VIDEO = which === 'hq' ? HQ : SITE;

// ---------- 화면 구성
const VIEW = { x: 80, y: 118, w: 1760, h: 690 };
function shotHtml(s) {
  const sh = shots[s.tag];
  const boxes = sh.boxes || {};
  const hl = (s.hl || []).filter((k) => boxes[k]);
  const page = s.page != null ? s.page : (hl.length ? boxes[hl[0]][0] : 0);
  const file = sh.pages[page];
  const { w: iw, h: ih } = imgSize(file);
  // 자를 영역: crop {x,y,w,h} 를 주면 그 영역(화면비에 맞춰 넓힘), 아니면 내용 폭 × 표시 상자 둘레
  const asp = VIEW.w / VIEW.h;
  let left, top, cw, chH;
  if (s.crop && s.crop.w) {
    cw = s.crop.w; chH = s.crop.h;
    if (cw / chH < asp) { const nw = chH * asp; left = s.crop.x - (nw - cw) / 2; cw = nw; } else { left = s.crop.x; }
    if (cw / chH > asp) { const nh = cw / asp; top = s.crop.y - (nh - chH) / 2; chH = nh; } else { top = s.crop.y; }
  } else {
    const x0 = 30, x1 = iw - 30;
    let cy;
    if (s.crop) { cy = s.crop.y + s.crop.h / 2; chH = s.crop.h; }
    else if (hl.length) {
      const ys = hl.flatMap((k) => [boxes[k][2], boxes[k][4]]);
      const t0 = Math.min(...ys), b0 = Math.max(...ys);
      cy = (t0 + b0) / 2;
      chH = Math.max((x1 - x0) / asp, b0 - t0 + 140);
    } else { cy = 300; chH = (x1 - x0) / asp; }
    cw = chH * asp;
    if (cw < x1 - x0) { cw = x1 - x0; chH = cw / asp; }
    left = (x0 + x1) / 2 - cw / 2; top = cy - chH / 2;
  }
  if (top + chH > ih) top = ih - chH;
  if (top < 0) top = 0;
  if (left + cw > iw) left = iw - cw;
  if (left < 0) left = 0;
  const sc = Math.min(VIEW.w / cw, VIEW.h / chH);
  const ox = VIEW.x + (VIEW.w - cw * sc) / 2, oy = VIEW.y + (VIEW.h - chH * sc) / 2;
  const T = (bx) => ({ x: ox + (bx[1] - left) * sc, y: oy + (bx[2] - top) * sc, w: (bx[3] - bx[1]) * sc, h: (bx[4] - bx[2]) * sc });
  let h = `<div class="clip" style="left:${ox}px;top:${oy}px;width:${cw * sc}px;height:${chH * sc}px"><img src="${b64(file)}" style="position:absolute;left:${-left * sc}px;top:${-top * sc}px;width:${iw * sc}px"></div>`;
  const cl = { x: ox, y: oy, w: cw * sc, h: chH * sc };
  const clamp = (r) => { const x0 = Math.max(r.x, cl.x + 10), y0 = Math.max(r.y, cl.y + 10), x1 = Math.min(r.x + r.w, cl.x + cl.w - 10), y1 = Math.min(r.y + r.h, cl.y + cl.h - 10); return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }; };
  hl.forEach((k, i) => {
    const r = clamp(T(boxes[k]));
    h += `<div class="hl" style="left:${r.x - 8}px;top:${r.y - 8}px;width:${r.w + 16}px;height:${r.h + 16}px"></div>`;
    if (hl.length > 1) h += `<div class="badge" style="left:${r.x - 24}px;top:${r.y - 26}px">${i + 1}</div>`;
  });
  if (s.dropdown && boxes[s.dropdown]) {
    const r = T(boxes[s.dropdown]);
    const bw = 34;
    h += `<div class="ddbtn" style="left:${r.x + r.w + 4}px;top:${r.y + r.h / 2 - bw / 2}px;width:${bw}px;height:${bw}px">▼</div>`;
    h += `<div class="ddlist" style="left:${r.x}px;top:${r.y + r.h + 6}px">` + ['양호', '주의', '불량', '해당없음'].map((v, i) => `<div class="${i === 2 ? 'on' : ''}">${v}</div>`).join('') + '</div>';
  }
  return h;
}

const FILES = ['01-1_위험성평가서', '01-2_위험성평가 근로자 참여 회의록', '02_열린안전소통센터 보고서', '03_위험성평가 요청서', '04_재해사고 보고서', '05_안전수칙 위반 보고서', '06_하절기 폭염 대응 점검', '07_일일 안전보건 점검(월간)', '08_보호구·장비 관리대장', '09_월간 안전보건현황 보고', '10-1_작업중지권 행사 보고서', '10-2_작업중지권 반기 이행점검표', 'N1_안전보건교육 계획·실시 기록', 'N2_비상대응훈련 계획·결과 보고서', 'N3_사전작업 허가서', 'N4_분기 사업장 점검표(HEC 대비)'];
const XL = '<span class="xl">X</span>';
function cardHtml(s) {
  switch (s.t) {
    case 'files':
      return `<div class="win"><div class="win-hd">📁 사업장용 양식</div><div class="flist">${FILES.map((f) => `<div class="${/^0[67]_/.test(f) ? 'pick' : ''}">${XL}${f}.xlsx</div>`).join('')}</div></div>`;
    case 'saveas':
      return `<div class="win dlg"><div class="win-hd">다른 이름으로 저장</div><div class="dlg-bd"><div class="row"><span>파일 이름(N):</span><div class="in on">S001_F06_2026-07.xlsx</div></div><div class="row"><span>파일 형식(T):</span><div class="in">Excel 통합 문서 (*.xlsx)</div></div><div class="btns"><div class="b pri">저장(S)</div><div class="b">취소</div></div></div></div>`;
    case 'send':
      return `<div class="mail"><div class="mail-hd">받는 사람: 본사 안전경영지원실</div><div class="mail-sub">제목: 강남 오피스타워 7월 폭염 점검 제출</div><div class="att">${XL}S001_F06_2026-07.xlsx</div></div>`;
    case 'rules':
      return `<div class="rules"><h2>이것만 지켜 주세요</h2>${['시트 이름을 바꾸지 않습니다', '줄이나 칸을 끼워 넣거나 지우지 않습니다', "맨 뒤 회색 '취합' 시트는 손대지 않습니다", "사진은 '사진' 시트에 붙입니다"].map((t, i) => `<div class="rule"><b>${i + 1}</b>${t}</div>`).join('')}</div>`;
    case 'flow':
      return `<div class="flow">${[['사업장', '양식을 채워\n이름대로 저장'], ['메일·메신저', '본사로 보냄'], ['폴더 하나', '받은 파일을\n그대로 저장'], ['본사 파일', '모두 새로 고침'], ['현황 완성', '제출·조치·요약']].map(([a, b], i) => `<div class="fb ${i === 4 ? 'acc' : ''}"><b>${a}</b><span>${b.replace('\n', '<br>')}</span></div>${i < 4 ? '<div class="arr">→</div>' : ''}`).join('')}</div>`;
    case 'folder':
      return `<div class="win"><div class="win-hd">📁 C:\\HDS취합\\2026</div><div class="flist two">${['S001_F07_2026-11', 'S001_F09_2026-10', 'S001_N4_2026-Q4', 'S001_F08_2026', 'S002_F07_2026-11', 'S002_F09_2026-10', 'S002_N1_2026-11-05', 'S003_F04_2026-11-10', 'S003_F07_2026-11', 'S003_F09_2026-10', '본사_취합관리'].map((f) => `<div class="${f.startsWith('본사') ? 'pick' : ''}">${XL}${f}.xlsx</div>`).join('')}</div></div>`;
    case 'pq':
      return `<div class="rules pq"><h2>처음 한 번: 파워 쿼리 붙이기</h2>${['데이터 → 데이터 가져오기 → 기타 원본에서 → 빈 쿼리', "고급 편집기를 열고 '사용법' 시트의 코드를 붙여 넣기", "쿼리 이름을 '원본'으로 바꾸기", "닫기 및 다음으로 로드 → 표 → 기존 워크시트 '원본'!A1", "같은 방법으로 '조치' 쿼리도 만들기 → 저장"].map((t, i) => `<div class="rule"><b>${i + 1}</b>${t}</div>`).join('')}</div>`;
    case 'refresh':
      return `<div class="ribbon"><div class="tabs"><span>파일</span><span>홈</span><span>삽입</span><span>페이지 레이아웃</span><span>수식</span><span class="on">데이터</span><span>검토</span><span>보기</span></div><div class="grp"><div class="rb">데이터<br>가져오기</div><div class="rb big on">⟳<br>모두 새로<br>고침</div><div class="rb">쿼리 및<br>연결</div><div class="sep"></div><div class="rb">정렬</div><div class="rb">필터</div></div></div>`;
    case 'routine':
      return `<div class="rules"><h2>매번 할 일은 세 가지</h2>${['받은 파일을 이름 그대로 폴더에 저장', '본사 파일에서 데이터 → 모두 새로 고침', "'제출현황'의 빨간 칸, '조치현황'의 기한경과 확인"].map((t, i) => `<div class="rule"><b>${i + 1}</b>${t}</div>`).join('')}</div>`;
  }
  return '';
}

function page(s, idx, total) {
  const isTitle = s.t === 'title' || s.t === 'end';
  const body = isTitle
    ? `<div class="title"><div class="who"><i></i>HDS(주) 안전경영지원실</div><h1>${s.title}</h1><p>${s.sub}</p></div>`
    : (s.t === 'shot' ? shotHtml(s) : `<div class="card">${cardHtml(s)}</div>`);
  const cap = s.cap ? `<div class="cap"><div class="num">${idx}</div><div class="txt">${s.cap}</div></div>` : '';
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
@font-face{font-family:'P';src:url('file://${FONT}') format('woff2-variations');font-weight:45 920}
*{box-sizing:border-box}html,body{margin:0;width:1920px;height:1080px;overflow:hidden}
body{background:#eef0f6;font-family:'P',sans-serif;color:#14183c;position:relative;word-break:keep-all}
.top{position:absolute;left:0;top:0;right:0;height:84px;display:flex;align-items:center;justify-content:space-between;padding:0 80px;font-size:26px;font-weight:700}
.top .b{display:flex;align-items:center;gap:14px;color:#223189}.top .b i{width:12px;height:30px;background:#e03024;transform:skewX(-14deg);border-radius:3px}
.top .r{color:#5b6078;font-weight:600}
.clip{position:absolute;overflow:hidden;background:#fff;border-radius:14px;box-shadow:0 2px 0 rgba(20,24,60,.06)}
.hl{position:absolute;border:6px solid #e03024;border-radius:12px;box-shadow:0 0 0 4px rgba(255,255,255,.85),0 0 24px rgba(224,48,36,.35)}
.badge{position:absolute;width:48px;height:48px;border-radius:50%;background:#e03024;color:#fff;font-size:28px;font-weight:800;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 4px #fff}
.ddbtn{position:absolute;background:#fff;border:2px solid #8a8fa3;border-radius:4px;font-size:18px;display:flex;align-items:center;justify-content:center;color:#14183c}
.ddlist{position:absolute;background:#fff;border:2px solid #8a8fa3;box-shadow:0 8px 24px rgba(0,0,0,.18);font-size:30px;min-width:220px}
.ddlist div{padding:8px 18px}.ddlist div.on{background:#223189;color:#fff}
.cap{position:absolute;left:80px;right:80px;bottom:44px;min-height:200px;background:#fff;border-radius:18px;display:flex;align-items:center;gap:30px;padding:26px 44px;border-left:14px solid #223189}
.cap .num{flex:none;width:64px;height:64px;border-radius:50%;background:#223189;color:#fff;font-size:32px;font-weight:800;display:flex;align-items:center;justify-content:center}
.cap .txt{font-size:46px;line-height:1.38;font-weight:600;letter-spacing:-0.01em}
.title{position:absolute;left:160px;right:160px;top:300px}
.title .who{display:flex;align-items:center;gap:16px;color:#223189;font-weight:700;font-size:32px}.title .who i{width:14px;height:36px;background:#e03024;transform:skewX(-14deg);border-radius:3px}
.title h1{font-size:96px;letter-spacing:-0.035em;margin:30px 0 18px;line-height:1.15}.title p{font-size:40px;color:#5b6078;margin:0}
.card{position:absolute;left:${VIEW.x}px;top:${VIEW.y}px;width:${VIEW.w}px;height:${VIEW.h}px;display:flex;align-items:center;justify-content:center}
.win{background:#fff;border-radius:16px;width:1300px;box-shadow:0 10px 40px rgba(20,24,60,.12);overflow:hidden}
.win-hd{background:#223189;color:#fff;font-size:30px;font-weight:700;padding:16px 28px}
.flist{padding:18px 28px;columns:2;column-gap:40px;font-size:25px}.flist div{padding:6px 10px;border-radius:8px;break-inside:avoid;display:flex;align-items:center;gap:12px}
.flist div.pick{background:#fde3e1;outline:4px solid #e03024}
.xl{display:inline-flex;width:30px;height:30px;border-radius:6px;background:#1d6f42;color:#fff;font-size:18px;font-weight:800;align-items:center;justify-content:center;flex:none}
.dlg{width:1100px}.dlg-bd{padding:40px 44px;font-size:34px}.dlg .row{display:flex;align-items:center;gap:24px;margin:18px 0}.dlg .row span{width:260px;color:#5b6078}
.dlg .in{flex:1;border:2px solid #c9ccd9;border-radius:8px;padding:12px 18px}.dlg .in.on{border:5px solid #e03024;font-weight:700}
.btns{display:flex;justify-content:flex-end;gap:18px;margin-top:30px}.b{border:2px solid #c9ccd9;border-radius:8px;padding:12px 34px}.b.pri{background:#223189;color:#fff;border-color:#223189}
.mail{background:#fff;border-radius:16px;width:1200px;padding:44px 52px;box-shadow:0 10px 40px rgba(20,24,60,.12);font-size:36px}
.mail-hd{font-weight:700}.mail-sub{color:#5b6078;margin:14px 0 30px}.att{display:inline-flex;align-items:center;gap:16px;border:4px solid #e03024;border-radius:12px;padding:16px 24px;font-weight:700}
.rules{background:#fff;border-radius:18px;padding:44px 60px;width:1400px;box-shadow:0 10px 40px rgba(20,24,60,.10)}
.rules h2{font-size:52px;margin:0 0 26px;letter-spacing:-0.02em}.rule{display:flex;align-items:center;gap:26px;font-size:40px;padding:14px 0;border-top:2px solid #e3e5ee}
.rule b{flex:none;width:58px;height:58px;border-radius:50%;background:#e03024;color:#fff;display:flex;align-items:center;justify-content:center;font-size:30px}
.pq .rule{font-size:34px}
.flow{display:flex;align-items:center;gap:14px}.fb{background:#fff;border:3px solid #c9ccd9;border-radius:16px;width:270px;height:210px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:12px}
.fb b{font-size:36px}.fb span{font-size:26px;color:#5b6078;line-height:1.35}.fb.acc{border:6px solid #e03024}.arr{font-size:56px;color:#8a8fa3}
.ribbon{background:#fff;border-radius:14px;width:1500px;box-shadow:0 10px 40px rgba(20,24,60,.12);overflow:hidden}
.ribbon .tabs{background:#1d6f42;color:#e8f3ec;display:flex;gap:6px;padding:12px 20px 0;font-size:27px}.ribbon .tabs span{padding:10px 22px}.ribbon .tabs span.on{background:#fff;color:#1d6f42;border-radius:8px 8px 0 0;font-weight:700}
.grp{display:flex;align-items:flex-end;gap:16px;padding:30px 30px;font-size:25px}.rb{border-radius:8px;padding:12px 18px;text-align:center;color:#33384f}.rb.big{font-size:30px}
.rb.on{outline:6px solid #e03024;background:#fde3e1;font-weight:700}.sep{width:2px;height:120px;background:#e3e5ee}
</style></head><body>
<div class="top"><div class="b"><i></i>HDS 안전장부 · 엑셀 양식</div><div class="r">${VIDEO.label}${!isTitle && idx ? ` · ${idx} / ${total}` : ''}</div></div>
${body}
${cap}
</body></html>`;
}

const browser = await chromium.launch();
const pg = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
const list = [];
const total = VIDEO.scenes.filter((s) => s.t !== 'title' && s.t !== 'end').length;
let n = 0;
for (let i = 0; i < VIDEO.scenes.length; i++) {
  const s = VIDEO.scenes[i];
  const idx = (s.t === 'title' || s.t === 'end') ? 0 : ++n;
  const html = page(s, idx, total);
  const f = path.join(OUT, `s${String(i).padStart(2, '0')}.html`);
  fs.writeFileSync(f, html);
  await pg.goto('file://' + f);
  await pg.evaluate(() => document.fonts.ready);
  await pg.waitForTimeout(120);
  const png = f.replace('.html', '.png');
  await pg.screenshot({ path: png });
  const chars = (s.cap || s.title || '').length;
  const dur = s.t === 'title' ? 4 : s.t === 'end' ? 4 : Math.max(5.5, Math.round((chars / 7.5 + 2.2) * 10) / 10);
  list.push({ png, dur, cap: s.cap || s.title || '' });
}
await browser.close();
fs.writeFileSync(path.join(OUT, 'list.json'), JSON.stringify(list, null, 1));
console.log(which, list.length, 'frames', list.reduce((a, b) => a + b.dur, 0).toFixed(1), 's');
