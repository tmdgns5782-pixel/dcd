// test_mistakes.py 가 만든 파일들을 대시보드에 넣고 화면에 나온 것을 돌려준다. node mistakes.mjs <html> <파일 폴더>
import { createRequire } from 'node:module';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const { chromium } = createRequire(import.meta.url)('playwright');
const [html, dir] = process.argv.slice(2).map((p) => path.resolve(p)), url = pathToFileURL(html).href + '?today=2026-12-08', errors = [], out = { errors };
const CASES = { '두 사람이 반씩': ['2026-11', '앞반', '뒷반'], '낮과 밤을 따로': ['2026-11', '낮', '밤'], '옛 메일을 나중에 내려받음': ['2026-11', '완성', '월중'], '달을 안 바꿈': ['2026-11', '완성', '달안바꿈'], '달만 바꿈': ['2026-12', '달만바꿈'], '연도 오타': ['2026-12', '연도오타'],
  '다른 달을 보는 중 사고': ['2026-11', '완성', '12월사고'], '휴무일 0': ['2026-11', '휴무'], '표 이름이 사라짐': ['2026-11', '표없음'], '수식 손상': ['2026-11', '수식손상'], '압축 파일': ['2026-11', '메일 첨부.zip'], '옛 형식': ['2026-11', '완성', '옛형식.xls'] };
const br = await chromium.launch();
const look = (p) => p.evaluate(() => { const s = OUT.sites[0], c = OUT.cal[s.key] || {}; return { days: OUT.worked(c), rest: Object.values(c).filter((v) => v === 0).length, holes: OUT.holes[0].length, board: OUT.board[0][1][0], acts: OUT.acts.map((a) => String(a.note).replace(/^\[[^\]]+\] /, '') + '/' + a.st), warn: $('warn').hidden ? '' : $('warn').innerText, todo: $('todo').innerText }; });
await Promise.all(Object.entries(CASES).map(async ([name, [mon, ...files]]) => {
  const p = await (await br.newContext()).newPage(); p.on('pageerror', (e) => errors.push(name + ' ' + e));
  await p.goto(url); await p.setInputFiles('#fFiles', files.map((f) => path.join(dir, /\.\w+$/.test(f) ? f : f + '.xlsx')));
  await p.waitForSelector('#view:not([hidden])', { timeout: 20000 }); await p.evaluate((m) => { MON = m; draw(); }, mon);
  out[name] = await look(p);
  if (name === '두 사람이 반씩') { await p.click('[data-split]'); out['반씩, 확인 완료'] = await look(p); }
}));
await br.close(); console.log(JSON.stringify(out));
