// 견본 파일 3개를 실제로 등록한 대시보드 화면을 뽑는다 → shots.json 에 더하고, 요청 문구는 letter.txt 로 둔다.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
const V = '/tmp/claude-0/s/903079325239/scratchpad/video2', D = path.join(V, 'render', 'viewer'), X = '/home/user/dcd/hds-safety/excel';
fs.mkdirSync(D, { recursive: true });
const shots = JSON.parse(fs.readFileSync(path.join(V, 'shots.json'), 'utf8'));
for (const k of Object.keys(shots)) if (k.startsWith('v_')) delete shots[k];
const br = await chromium.launch(), S = 2;
const pg = await (await br.newContext({ viewport: { width: 1400, height: 760 }, deviceScaleFactor: S })).newPage();
await pg.goto('file://' + encodeURI(X + '/배포/본사용_대시보드.html') + '?today=2026-12-08');
await pg.addStyleTag({ content: `@font-face{font-family:Pretendard;src:url('file:///home/user/dcd/fonts/PretendardVariable.woff2') format('woff2-variations');font-weight:45 920}` });
await pg.evaluate(() => document.fonts.load('600 16px Pretendard'));
const box = async (sel) => { let r = null; for (const s of [].concat(sel)) for (const e of await pg.$$(s)) { const b = await e.boundingBox(); if (!b) continue; r = r ? [Math.min(r[0], b.x), Math.min(r[1], b.y), Math.max(r[2], b.x + b.width), Math.max(r[3], b.y + b.height)] : [b.x, b.y, b.x + b.width, b.y + b.height]; } if (!r) throw new Error(String(sel)); return [0, ...r.map((x) => Math.round(x * S))]; };
async function shot(tag, view, marks, full = true) {
  const f = path.join(D, tag + '.png');
  if (full) await pg.evaluate(() => scrollTo(0, 0));
  await pg.screenshot({ path: f, fullPage: full });
  const boxes = { view: view ? await box(view) : [0, 0, 0, 1400 * S, 760 * S] };
  for (const [k, s] of Object.entries(marks)) boxes[k] = await box(s);
  shots[tag] = { pages: [f], boxes };
}
await shot('v_start', null, { btn: '.big' });
await pg.evaluate(() => store.set('list', [['강남 오피스타워', '김안전', 1], ['여의도 금융센터', '이보건', 2], ['잠실 물류센터', '최점검', 3], ['판교 연구소', '박현장', 4]].map(([name, who, n]) => ({ name, who, tel: '010-0000-000' + n }))));
await pg.setInputFiles('#fFiles', fs.readdirSync(X + '/견본').filter((f) => f.endsWith('.xlsx')).map((f) => path.join(X, '견본', f)));
await pg.waitForSelector('#view:not([hidden])');
await shot('v_todo', ['header', '#s0'], { todo: '#todo', say: '.card:nth-child(2) [data-say]' });
fs.writeFileSync(path.join(V, 'letter.txt'), await pg.evaluate(() => letter(OUT.todo.find((x) => x.s.name.startsWith('잠실')))));
await shot('v_board', ['#s0', '#s1'], { red: '#t1' });
await shot('v_more', ['#s1', '#s4'], { more: ['#s5', '#s4'] });
await shot('v_again', ['header', '#s0'], { btn: '#bAgain' });
await pg.click('[data-news]'); await shot('v_doc', null, { dlg: '#dDoc' }, false); await pg.click('#oNo');
await pg.click('#bSet'); await pg.click('#bSites'); await shot('v_sites', null, { dlg: '#dSites' }, false);
await br.close();
fs.writeFileSync(path.join(V, 'shots.json'), JSON.stringify(shots, null, 1));
console.log('viewer', Object.keys(shots).filter((k) => k.startsWith('v_')).join(' '));
