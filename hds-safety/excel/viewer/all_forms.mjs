// 파일 하나를 대시보드에 넣고, 목록의 모든 줄을 눌러 화면에 나온 글을 모아 낸다(test_all_forms.py 가 부른다).
import { createRequire } from 'node:module';
import path from 'node:path';
const { chromium } = createRequire(import.meta.url)('playwright');
const [html, file, work] = process.argv.slice(2);
const br = await chromium.launch(), pg = await br.newPage({ viewport: { width: 1500, height: 950 } }), errors = [];
pg.on('pageerror', (e) => errors.push(String(e)));
await pg.goto('file://' + encodeURI(html) + '?today=2026-12-20');
await pg.setInputFiles('#fFiles', file);
await pg.waitForSelector('#view:not([hidden])', { timeout: 60000 });
let text = await pg.evaluate(() => { MON = '2026-11'; draw(); document.querySelectorAll('details').forEach((d) => { d.open = true; }); return document.querySelector('#view').innerText; });
await pg.screenshot({ path: path.join(work, 'all.png'), fullPage: true });
const listed = [];
for (const tr of await pg.$$('[data-doc]')) {
  listed.push(await tr.getAttribute('data-form'));
  await tr.click();
  text += '\n' + await pg.evaluate(() => document.querySelector('#dDoc').innerText);
  if (listed.at(-1) === 'F04') await pg.screenshot({ path: path.join(work, 'all-doc.png') });
  await pg.click('#oNo');
}
const raw = await pg.evaluate(() => JSON.stringify(RAW));
await br.close();
console.log(JSON.stringify({ text, listed, raw, errors }));
