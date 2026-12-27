// 대시보드가 '계속' 보이는지: 폴더 한 번 연결 → 새 파일 저절로 → 창을 닫았다 다시 열어도 그대로.
// node remember.mjs <html> <견본 폴더> <작업 폴더>
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
const { chromium } = createRequire(import.meta.url)('playwright');
const [html, samples, work] = process.argv.slice(2);
const prof = path.join(work, 'prof'), dir = path.join(work, '안전장부 받은 파일'), moved = path.join(work, '옮긴 대시보드.html');
for (const d of [prof, dir]) fs.rmSync(d, { recursive: true, force: true });
fs.mkdirSync(dir, { recursive: true }); fs.copyFileSync(html, moved);
const src = fs.readdirSync(samples).filter((f) => f.endsWith('.xlsx')).sort(), put = (i, name) => fs.copyFileSync(path.join(samples, src[i]), path.join(dir, name || src[i]));
let bad = 0; const ok = (c, m) => { console.log(c ? '  ok  ' : '  FAIL', m); if (!c) bad++; };
let ctx, pg;
const open = async (f) => { ctx = await chromium.launchPersistentContext(prof, { headless: true, viewport: { width: 1400, height: 900 } }); pg = ctx.pages()[0] || await ctx.newPage(); pg.on('pageerror', (e) => ok(false, '화면 오류 ' + e)); pg.on('dialog', (d) => d.accept()); await pg.goto('file://' + encodeURI(f)); await pg.evaluate(() => READY); };
const drop = async (l) => { const c = await ctx.newCDPSession(pg); for (const type of ['dragEnter', 'dragOver', 'drop']) await c.send('Input.dispatchDragEvent', { type, x: 700, y: 250, data: { items: [], files: l, dragOperationsMask: 1 } }); };
const st = () => pg.evaluate(() => ({ view: !$('view').hidden, n: [...FILES.values()].filter((f) => !f.off).length, sites: OUT.sites?.map((s) => s.name), month: $('mName').textContent, tiles: $('tiles').innerText.replace(/\n+/g, ' '), stat: $('stat').innerText, toast: $('toast').hidden ? '' : $('toast').textContent }));
const until = async (f, ms = 20000) => { const t = Date.now(); for (;;) { const x = await st(); if (f(x) || Date.now() - t > ms) return x; await pg.waitForTimeout(200); } };

put(0); put(1);
await open(html); let x = await st(); ok(!x.view, '처음에는 폴더를 놓는 화면');
await drop([dir]); x = await until((x) => x.n === 2 && /저절로/.test(x.stat)); ok(x.view && x.n === 2, `폴더를 한 번 놓음 → ${x.n}개 · ${x.stat}`);
put(2); x = await until((x) => x.n === 3 && x.toast); ok(x.n === 3 && x.sites.length === 3 && /들어왔습니다/.test(x.toast), `폴더에 새 파일 → 아무것도 안 눌러도 들어옴: ${x.toast}`);
await pg.screenshot({ path: path.join(work, 'dash.png'), fullPage: true });
await ctx.close();
await open(html); x = await st(); ok(x.view && x.n === 3 && x.month === '2026년 11월', `창을 닫았다 다시 엶 → 바로 ${x.n}개 · ${x.month}`); console.log('       ', x.tiles); console.log('       ', x.stat);
await pg.screenshot({ path: path.join(work, 'dash-reopen.png') });
await drop([dir]); await until((x) => /저절로/.test(x.stat)); x = await st(); ok(x.n === 3, '같은 폴더를 또 놓아도 두 번 세지 않음');
const t = new Date(Date.now() + 5000); fs.utimesSync(path.join(dir, src[2]), t, t);
await until((x) => x.toast, 17000); x = await until((x) => x.n === 3); const same = await pg.evaluate(() => [...FILES.values()].map((f) => f.name)); ok(x.n === 3 && new Set(same).size === 3, '폴더 안에서 고쳐 저장한 파일은 새것으로 바뀜');
await pg.click('#bFiles'); await pg.click('#lFiles [data-f="0"]'); await pg.click('#fNo'); x = await st(); ok(x.n === 2 && x.sites.length === 2, '받은 파일에서 하나 뺌');
await ctx.close(); await open(moved); x = await st(); ok(x.view && x.n === 2, 'html 을 다른 자리로 옮겨 열어도 그대로, 뺀 것도 그대로');
await pg.click('#bAgain'); await pg.click('#bBack'); x = await st(); ok(x.view, "'파일 더 넣기'에서 돌아오기");
await pg.click('#bFiles'); await pg.click('#fClear'); await pg.waitForTimeout(500); x = await st(); ok(!x.view && x.n === 0, '모두 비우기');
await ctx.close(); await open(html); x = await st(); ok(!x.view, '비운 뒤 다시 열면 처음 화면');
await ctx.close();
console.log(bad ? `실패 ${bad}개` : '모두 통과'); process.exit(bad ? 1 : 0);
