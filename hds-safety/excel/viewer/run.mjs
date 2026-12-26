// 모아보기 화면을 실제 브라우저로 열어 폴더를 넣고 결과를 JSON 으로 낸다(test_e2e.py 가 부른다).
// node run.mjs <html> <폴더> <작업 폴더> <오늘> <사업장 JSON> <안 내는 양식 JSON>
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
const { chromium } = createRequire(import.meta.url)('playwright');
const [html, dir, work, today, sites, skip] = process.argv.slice(2);
const br = await chromium.launch(), ctx = await br.newContext({ viewport: { width: 1500, height: 950 }, acceptDownloads: true }), pg = await ctx.newPage();
const errors = [];
pg.on('pageerror', (e) => errors.push(String(e)));
pg.on('request', (r) => { if (!/^(file|blob|data):/.test(r.url())) errors.push('외부 요청 ' + r.url()); });
await pg.goto('file://' + encodeURI(html) + '?today=' + today);
await pg.screenshot({ path: path.join(work, 'viewer-start.png') });
await pg.evaluate(([a, b]) => { localStorage.setItem('hds.sites', JSON.stringify(JSON.parse(a).map((name) => ({ name })))); localStorage.setItem('hds.skip', b); }, [sites, skip]);
// 진짜 끌어다 놓기(폴더째 / 파일 여러 개)와 '폴더 고르기' 단추가 모두 같은 결과를 내야 한다
const cdp = await ctx.newCDPSession(pg), seen = {};
const drop = async (files) => { for (const type of ['dragEnter', 'dragOver', 'drop']) await cdp.send('Input.dispatchDragEvent', { type, x: 700, y: 250, data: { items: [], files, dragOperationsMask: 1 } }); };
const ways = { 단추: () => pg.setInputFiles('#fDir', dir), 파일: () => drop(fs.readdirSync(dir).map((f) => path.join(dir, f))), 폴더: () => drop([dir]) };
for (const [k, go] of Object.entries(ways)) {
  await pg.evaluate(() => { RAW = []; $('view').hidden = true; $('start').hidden = false; });
  await go();
  await pg.waitForSelector('#view:not([hidden])', { timeout: 60000 });
  seen[k] = await pg.evaluate(() => JSON.stringify([RAW.length, BAD, calc('2026-11').board]));
}
const out = await pg.evaluate(() => {
  const o = {};
  for (const m of ['2026-11', '2026-07', '2026-12']) { const c = calc(m); o[m] = { board: c.board.map((r) => r.map((x) => x[0])) }; if (m === '2026-11') Object.assign(o, { acts: c.acts.map((a) => [a.site, a.item, a.judge, ymd(a.due), a.st, a.late]), year: c.year, cal: c.cal, strange: c.strange, empty: c.empty, bad: BAD }); }
  MON = '2026-11'; draw(); return o;
});
await pg.screenshot({ path: path.join(work, 'viewer.png'), fullPage: true });
const [dl] = await Promise.all([pg.waitForEvent('download'), pg.click('#bXls')]);
await dl.saveAs(path.join(work, 'viewer.xlsx'));
await br.close();
console.log(JSON.stringify({ ...out, errors, seen }));
