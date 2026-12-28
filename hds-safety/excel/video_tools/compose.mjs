// 장면 → 1920x1080 프레임 PNG. 사용: node compose.mjs site|day|hq
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const V = '/tmp/claude-0/s/903079325239/scratchpad/video2';
const FONT = '/home/user/dcd/fonts/PretendardVariable.woff2';
const shots = JSON.parse(fs.readFileSync(path.join(V, 'shots.json'), 'utf8'));
const which = process.argv[2] || 'site';
const OUT = path.join(V, 'frames', which);
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });

const b64 = (p) => 'data:image/png;base64,' + fs.readFileSync(p).toString('base64');
const imgSize = (p) => { const b = fs.readFileSync(p); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; };

// ---------- 장면: scenes.json (화면·자막 cap·해설 say)
const VIDEO = JSON.parse(fs.readFileSync(path.join(V, 'scenes.json'), 'utf8'))[which];

const LETTER = fs.existsSync(path.join(V, 'letter.txt')) ? fs.readFileSync(path.join(V, 'letter.txt'), 'utf8') : '';
// ---------- 화면 구성
const VIEW = { x: 80, y: 118, w: 1760, h: 690 };
function shotHtml(s) {
  const sh = shots[s.tag];
  const boxes = sh.boxes || {};
  const hl = (s.hl || []).filter((k) => boxes[k]);
  const page = s.page != null ? s.page : (hl.length ? boxes[hl[0]][0] : (boxes.view || [0])[0]);
  const file = sh.pages[page];
  const { w: iw, h: ih } = imgSize(file);
  // 자를 영역: crop {x,y,w,h} 를 주면 그 영역(화면비에 맞춰 넓힘), 아니면 내용 폭 × 표시 상자 둘레
  const asp = VIEW.w / VIEW.h;
  let left, top, cw, chH;
  if (s.crop && s.crop.w) {
    cw = s.crop.w; chH = s.crop.h;
    if (cw / chH < asp) { const nw = chH * asp; left = s.crop.x - (nw - cw) / 2; cw = nw; } else { left = s.crop.x; }
    if (cw / chH > asp) { const nh = cw / asp; top = s.crop.y - (nh - chH) / 2; chH = nh; } else { top = s.crop.y; }
  } else if (s.fit) {                                         // 종이 한 장을 통째로
    left = boxes.view[1] - 40; top = boxes.view[2] - 40; cw = boxes.view[3] - left + 40; chH = boxes.view[4] - top + 40;
  } else if (boxes.view) {
    const [, vx0, vy0, vxr, vy1] = boxes.view, vx1 = vx0 + (vxr - vx0) * (s.vw || 1);   // vw: 왼쪽 일부만 크게
    cw = vx1 - vx0 + 60; chH = vy1 - vy0 + 40; left = vx0 - 30; top = vy0 - 20;
    if (cw / chH > asp) chH = cw / asp;                       // 가로로 긴 화면: 아래를 더 보여 준다
    else {                                                    // 세로로 길면 표시 상자가 들어오는 만큼만
      const want = cw / asp, ys = hl.flatMap((k) => [boxes[k][2], boxes[k][4]]);
      const t0 = Math.min(...ys), b0 = Math.max(...ys);
      const h2 = Math.min(chH, Math.max(want, b0 - t0 + 120));
      top = Math.max(top, Math.min((t0 + b0) / 2 - h2 / 2, vy1 + 20 - h2)); chH = h2;
    }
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
  if (s.drag) { const r = T(boxes[s.drag]); h += `<div class="dragf" style="left:${r.x + r.w / 2 - 40}px;top:${r.y + r.h + 24}px"><span class="fold">📁</span><b>안전장부 받은 파일</b>${CUR}</div>`; }
  if (s.dropdown && boxes[s.dropdown]) {
    const r = T(boxes[s.dropdown]);
    const bw = 34;
    h += `<div class="ddbtn" style="left:${r.x + r.w + 4}px;top:${r.y + r.h / 2 - bw / 2}px;width:${bw}px;height:${bw}px">▼</div>`;
    h += `<div class="ddlist" style="left:${r.x}px;top:${r.y + r.h + 6}px">` + ['양호', '주의', '불량', '해당없음'].map((v, i) => `<div class="${i === 2 ? 'on' : ''}">${v}</div>`).join('') + '</div>';
  }
  return h;
}

const XL = '<span class="xl">X</span>';
const CUR = '<svg class="cur" viewBox="0 0 24 24" width="84" height="84"><path d="M4 2l15 12h-7l4 8-3.4 1.6-4-8L4 20z" fill="#fff" stroke="#14183c" stroke-width="1.6" stroke-linejoin="round"/></svg>';
const FILES = ['강남 11월', '여의도 금융센터 2026-11', '판교 11월', '안전장부 분당', '사업장용_안전장부 (1)', '잠실 안전장부 최종', '사업장용_안전장부', '11월 보고 (수정)'];
const flist = (l) => `<div class="flist">${l.map((f) => `<div>${XL}${f}.xlsx</div>`).join('')}</div>`;
function cardHtml(s) {
  switch (s.t) {
    case 'getmail':
      return `<div class="mail"><div class="mail-hd">본사 안전경영지원실에서 온 메일</div><div class="mail-sub">11월부터 이 파일로 써 주세요.</div><div class="att">${XL}${s.file}<span class="b pri">저장</span></div></div>`;
    case 'protect':
      return `<div class="win wide"><div class="xlbar">${s.file || '사업장용_안전장부.xlsx'}  —  Excel</div><div class="xltabs"><span>파일</span><span>홈</span><span>삽입</span><span>수식</span><span>데이터</span><span>보기</span></div><div class="pv"><b>제한된 보기</b><span>인터넷에서 받은 파일에는 바이러스가 있을 수 있습니다. 편집할 필요가 없으면…</span><i class="pvb">편집 사용(E)</i></div><div class="xlgrid"></div></div>`;
    case 'savefile':
      return `<div class="win"><div class="win-hd">다른 이름으로 저장 — 아래 이름 모두 괜찮습니다</div><div class="flist one">${['강남 오피스타워 2026-11', '11월', '안전장부 최종 (2)'].map((f) => `<div>${XL}${f}.xlsx<em>○</em></div>`).join('')}</div></div>`;
    case 'send':
      return `<div class="mail"><div class="mail-hd">받는 사람: 본사 안전경영지원실</div><div class="mail-sub">제목: 강남 오피스타워 11월 안전장부</div><div class="att">${XL}강남 오피스타워 2026-11.xlsx</div></div>`;
    case 'daysend':
      return `<div class="mail"><div class="mail-hd">받는 사람: 본사 안전경영지원실</div><div class="mail-sub">제목: 강남 오피스타워 11월 5일 일일점검</div><div class="att">${XL}일일점검.xlsx</div></div>`;
    case 'copy':
      return `<div class="copy"><div class="paper"><span class="xl">X</span><b>빈 파일</b><small>원본 보관</small></div><div class="arr">→</div>${['11월', '12월', '1월'].map((m) => `<div class="paper on"><span class="xl">X</span><b>${m}</b><small>복사하여 작성</small></div>`).join('')}</div>`;
    case 'folder':
      return `<div class="win"><div class="win-hd">📁 안전장부 받은 파일</div>${flist(FILES)}</div>`;
    case 'openhtml':
      return `<div class="desk"><div class="ico"><span class="fold">📁</span><b>안전장부 받은 파일</b></div><div class="ico pick"><span class="web">e</span><b>본사용_대시보드</b>${CUR}</div></div>`;
    case 'msg':
      return `<div class="mail"><div class="mail-hd">잠실 물류센터 담당자</div><div style="margin-top:26px;background:#fff4c2;border-radius:18px;padding:30px 36px;font-size:32px;line-height:1.55;white-space:pre-wrap">${LETTER}</div></div>`;
    case 'allow':
      return `<div class="win dlg"><div class="dlg-bd"><b>파일을 보도록 허용할까요?</b><p style="margin:18px 0 0;color:#5b6078">'안전장부 받은 파일' 폴더에 있는 파일을 봅니다.</p><div class="btns"><span class="b">허용 안함</span><span class="b pri" style="outline:6px solid #e03024;outline-offset:5px">허용</span></div></div></div>`;
  }
  throw new Error(s.t);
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
.onef{background:#fff;border-radius:22px;padding:56px 70px;box-shadow:0 10px 40px rgba(20,24,60,.12);text-align:center}.onef .big{display:flex;align-items:center;justify-content:center;gap:26px;font-size:74px;letter-spacing:-.02em}.onef .big .xl{width:92px;height:92px;font-size:54px;border-radius:16px}.in3{display:flex;gap:12px;margin-top:44px}.in3 span{background:#edeff6;border-radius:0 0 12px 12px;border-top:6px solid #223189;padding:16px 24px;font-size:30px;font-weight:600}
.flist{padding:18px 28px;columns:2;column-gap:40px;font-size:36px}.flist div{padding:12px 10px;border-radius:8px;break-inside:avoid;display:flex;align-items:center;gap:12px}
.flist div.pick{background:#fde3e1;outline:4px solid #e03024}
.xl{display:inline-flex;width:40px;height:40px;border-radius:7px;background:#1d6f42;color:#fff;font-size:18px;font-weight:800;align-items:center;justify-content:center;flex:none}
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
.top .b{border:0;padding:0;background:none}.wide{width:1560px}.xlbar{background:#1d6f42;color:#fff;font-size:28px;font-weight:700;padding:16px 28px;text-align:center}.xltabs{display:flex;gap:34px;padding:16px 30px;font-size:26px;color:#33384f}
.pv{display:flex;align-items:center;gap:22px;background:#fff4c2;border-top:2px solid #e8d88a;border-bottom:2px solid #e8d88a;padding:22px 30px;font-size:25px}.pv span{flex:1;color:#4a4a3a}.pvb{font-style:normal;font-weight:700;background:#fff;border:2px solid #8a8fa3;padding:12px 26px;font-size:30px;outline:6px solid #e03024;outline-offset:4px;border-radius:4px}
.xlgrid{height:300px;background:linear-gradient(#e3e5ee 2px,transparent 2px) 0 0/100% 50px,linear-gradient(90deg,#e3e5ee 2px,transparent 2px) 0 0/170px 100%}
.flist.one{columns:1;font-size:42px}.flist em{margin-left:auto;font-style:normal;color:#1e6b3a;font-weight:800}
.att .b{margin-left:20px;font-size:32px}
.copy{display:flex;align-items:center;gap:34px}.paper{background:#fff;border:3px solid #c9ccd9;border-radius:18px;width:320px;height:340px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;text-align:center}.paper.on{border-color:#223189}.paper b{font-size:40px}.paper small{font-size:29px;color:#5b6078}.paper .xl,.web{width:96px;height:96px;font-size:54px;border-radius:16px}
.web{display:inline-flex;align-items:center;justify-content:center;background:#223189;color:#fff;font-weight:800;flex:none}.fold{font-size:96px;line-height:1}
.desk{display:flex;gap:120px;background:#cfd8ee;border-radius:18px;padding:90px 140px}.ico{position:relative;display:flex;flex-direction:column;align-items:center;gap:20px;font-size:34px;padding:30px;border-radius:14px;width:380px}.ico.pick{background:rgba(255,255,255,.6);outline:6px solid #e03024}.ico .cur{position:absolute;right:60px;bottom:70px}
.dragf{position:absolute;display:flex;flex-direction:column;align-items:center;gap:6px;font-size:30px;background:rgba(255,255,255,.9);border:3px solid #223189;border-radius:14px;padding:14px 26px}.dragf .cur{position:absolute;right:-20px;bottom:-34px}
</style></head><body>
<div class="top"><div class="b"><i></i>HDS 안전장부</div><div class="r">${VIDEO.label}${!isTitle && idx ? ` · ${idx} / ${total}` : ''}</div></div>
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
  list.push({ png, dur, cap: s.cap || s.title || '', say: s.say });
}
await browser.close();
fs.writeFileSync(path.join(OUT, 'list.json'), JSON.stringify(list, null, 1));
console.log(which, list.length, 'frames', list.reduce((a, b) => a + b.dur, 0).toFixed(1), 's');
