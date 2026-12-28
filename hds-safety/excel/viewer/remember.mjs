// 대시보드가 '계속' 보이는지: 폴더 한 번 연결 → 새 파일 저절로 → 창을 닫았다 다시 열어도 그대로.
// node remember.mjs <html> <견본 폴더> <작업 폴더>
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
const { chromium } = createRequire(import.meta.url)('playwright');
const [html, samples, work] = process.argv.slice(2).map((p) => path.resolve(p));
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
await open(html); let x = await st(); ok(!x.view, '처음에는 받은 파일을 넣는 화면');
const txt = (q) => pg.innerText(q), clip = () => pg.evaluate(() => navigator.clipboard.readText());
await ctx.grantPermissions(['clipboard-read', 'clipboard-write']);
await pg.click('#bDemo'); x = await st(); ok(x.view && x.sites.length === 4 && await txt('#head') === '조치 필요 사업장 3개소', `파일 없이 견본 보기 → ${await txt('#head')}`);
await pg.click('.card:has-text("잠실") [data-say]'); let c = await clip(); ok(/11월 안전보건 서류 보완 요청/.test(c) && /사업장: 잠실 물류센터/.test(c) && /1\. 월간보고 미제출/.test(c) && /7일, 8일, 14일, 15일, 21일/.test(c) && /미완료 조치: 1층 소화기 1대 압력 부족 \(11\/3 발생/.test(c), '보낼 말 복사 → ' + c.replace(/\n+/g, ' / '));
await pg.click('[data-news]'); await pg.click('#oNo'); await pg.waitForFunction(() => !document.querySelector('[data-news]'), null, { timeout: 5000 }).catch(() => 0); ok(!/재해·사고 보고 접수/.test(await txt('#todo')) && await pg.isVisible('.card:has-text("여의도")'), '사고 내용을 보면 할 일에서 빠지고, 남은 일은 그대로');
await pg.click('#bDemoX'); x = await st(); ok(!x.view && x.n === 0 && await pg.evaluate(() => localStorage.length) === 0, '견본을 닫으면 아무것도 남지 않음');
await pg.click('#bDemo');
await drop([dir]); x = await until((x) => x.n === 2 && /연결됨/.test(x.stat)); ok(x.view && x.n === 2 && x.sites.length === 2 && !await pg.isVisible('#demo'), `견본을 보다가 폴더를 놓아도 진짜 자료로 바뀜 → ${x.n}개 · ${x.stat}`);
put(2); x = await until((x) => x.n === 3 && x.toast); ok(x.n === 3 && x.sites.length === 3 && /등록되었습니다/.test(x.toast), `폴더에 새 파일 → 아무것도 안 눌러도 들어옴: ${x.toast}`);
await pg.screenshot({ path: path.join(work, 'dash.png'), fullPage: true });
await ctx.close();
await open(html); x = await st(); ok(x.view && x.n === 3 && x.month === '2026년 11월', `창을 닫았다 다시 엶 → 바로 ${x.n}개 · ${x.month}`); console.log('       ', x.tiles); console.log('       ', x.stat);
await pg.screenshot({ path: path.join(work, 'dash-reopen.png') });
await drop([dir]); await until((x) => /연결됨/.test(x.stat)); x = await st(); ok(x.n === 3, '같은 폴더를 또 놓아도 두 번 세지 않음');
const t = new Date(Date.now() + 5000); fs.utimesSync(path.join(dir, src[2]), t, t);
await until((x) => x.toast, 17000); x = await until((x) => x.n === 3); const same = await pg.evaluate(() => [...FILES.values()].map((f) => f.name)); ok(x.n === 3 && new Set(same).size === 3, '폴더 안에서 고쳐 저장한 파일은 새것으로 바뀜');
await pg.click('#bSet'); await pg.click('#bSites');                   // 사업장 목록: 엑셀에서 복사해 붙여 넣기
await pg.evaluate(() => { const d = new DataTransfer(); d.setData('text', '강남 오피스타워\t김안전\t010-0000-0001\r\n여의도 금융센터\t이보건\t\r\n잠실 물류센터\t\t\r\n판교 연구소\t박현장\t010-0000-0004\r\n'); $('lSites').querySelector('input').dispatchEvent(new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true })); });
await pg.click('#sOk'); x = await st(); ok(x.sites.length === 4 && /박현장 010-0000-0004/.test(await txt('#todo')) && /11월 안전장부 미제출/.test(await txt('.card:has-text("판교")')), '사업장 목록 붙여 넣기 → 한 번도 안 낸 곳이 할 일에 나옴');
await pg.click('#bSet'); await pg.click('#bSites'); await pg.click('#lSites tr:nth-child(5) .del'); await pg.click('#sAdd'); await pg.fill('#lSites tr:last-child input', '새 사업장'); await pg.click('#sOk'); x = await st(); ok(x.sites.join() === '강남 오피스타워,여의도 금융센터,잠실 물류센터,새 사업장', '한 곳 지우고 한 곳 더하기 ' + x.sites);
await pg.click('#bSet'); await pg.click('#bFiles'); await pg.click('#lFiles [data-f="0"]'); await pg.click('#fNo'); x = await st(); ok(x.n === 2 && x.sites.length === 4, '받은 파일에서 하나 뺌');
await ctx.close(); await open(moved); x = await st(); ok(x.view && x.n === 2, 'html 을 다른 자리로 옮겨 열어도 그대로, 뺀 것도 그대로');
const [fc] = await Promise.all([pg.waitForEvent('filechooser'), pg.click('#bAgain')]); await fc.setFiles(path.join(samples, src[0])); x = await until((x) => x.toast); ok(x.view && x.n >= 2, `'받은 파일 넣기' 단추 → ${x.toast}`);
// 사고 시각을 고쳐 다시 보낸 파일: 2건 → 확인 → 1건, 다시 열어도 1건, 복원하면 2건, 별개 건이면 더 묻지 않음
const acc = () => pg.evaluate(() => OUT.docs.filter((d) => d.form === 'F04').length), at = () => pg.evaluate(() => OUT.docs.find((d) => d.form === 'F04').rows.find((r) => r.항목코드 === 'occurredAt').값);
await pg.evaluate(async () => {
  for (const f of FILES.values()) f.off = false;
  const f = [...FILES.values()].find((f) => f.rows.some((r) => r.양식 === 'F04')), g = structuredClone(f); g.id += '|고침'; g.name = '여의도 월말.xlsx'; g.path = null; g.at = (f.at || f.mtime) + 9e8;
  for (const r of g.rows) { r.파일명 = g.name; if (r.양식 === 'F04') { r.문서키 += '-고침'; if (r.항목코드 === 'occurredAt') r.값 = '2026-11-20 07:30'; } }
  FILES.set(g.id, g); await db('files', 'readwrite', (t) => t.put(g)); rebuild(); draw();
});
ok(await acc() === 2 && /재해·사고 보고 2건 — 중복 여부 확인 필요/.test(await txt('.card:has-text("여의도")')), '사고 시각을 고쳐 다시 보내면 중복 여부를 물음');
await pg.click('[data-twin]'); await pg.screenshot({ path: path.join(work, 'twin.png') }); ok(/가장 최근 제출/.test(await txt('#wB tr:first-child td:nth-child(2)')) && /07:30/.test(await txt('#wB tr:nth-child(2) td:nth-child(2)')), '나중에 보낸 것이 왼쪽');
await pg.click('#wB [data-drop="1"]'); ok(await acc() === 1 && await at() === '2026-11-20 07:30' && !await pg.isVisible('[data-twin]'), '먼저 보낸 것을 제외 → 1건, 고친 시각이 남음');
await ctx.close(); await open(moved); await until((x) => x.view); ok(await acc() === 1, '창을 닫았다 열어도 제외한 그대로');
await pg.click('#bSet'); await pg.click('#bFiles'); await pg.click('#lFiles [data-back="0"]'); await pg.click('#fNo'); ok(await acc() === 2, '등록 파일 관리에서 복원 → 2건');
await pg.click('[data-twin]'); await pg.click('#wOk'); ok(await acc() === 2 && !await pg.isVisible('[data-twin]'), '별개 건으로 처리 → 2건 그대로, 더 묻지 않음');
await pg.click('#bSet'); await pg.click('#bFiles'); await pg.click('#fClear'); await pg.waitForTimeout(500); x = await st(); ok(!x.view && x.n === 0, '모두 비우기');
await ctx.close(); await open(html); x = await st(); ok(!x.view, '비운 뒤 다시 열면 처음 화면');
await ctx.close();
console.log(bad ? `실패 ${bad}개` : '모두 통과'); process.exit(bad ? 1 : 0);
