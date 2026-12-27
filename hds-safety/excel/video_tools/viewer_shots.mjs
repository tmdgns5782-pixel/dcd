// 대시보드 화면을 보기 좋은 견본 자료로 띄워 장면 그림을 뽑는다 → shots.json 에 더한다.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
const V = '/tmp/claude-0/s/903079325239/scratchpad/video2', D = path.join(V, 'render', 'viewer');
fs.mkdirSync(D, { recursive: true });
const shots = JSON.parse(fs.readFileSync(path.join(V, 'shots.json'), 'utf8'));
const br = await chromium.launch(), S = 2;
const pg = await (await br.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: S })).newPage();
await pg.goto('file://' + encodeURI('/home/user/dcd/hds-safety/excel/배포/본사용_대시보드.html') + '?today=2026-12-08');
await pg.addStyleTag({ content: `@font-face{font-family:Pretendard;src:url('file:///home/user/dcd/fonts/PretendardVariable.woff2') format('woff2-variations');font-weight:45 920}` });
await pg.evaluate(() => document.fonts.load('600 16px Pretendard'));
async function shot(tag, view, marks = {}) {
  const f = path.join(D, tag + '.png');
  await pg.evaluate(() => scrollTo(0, 0));
  await pg.screenshot({ path: f, fullPage: true });
  const box = async (sel) => { const l = [].concat(sel); let r = null; for (const s of l) for (const e of await pg.$$(s)) { const b = await e.boundingBox(); if (!b) continue; r = r ? [Math.min(r[0], b.x), Math.min(r[1], b.y), Math.max(r[2], b.x + b.width), Math.max(r[3], b.y + b.height)] : [b.x, b.y, b.x + b.width, b.y + b.height]; } if (!r) throw new Error(tag + ' ' + sel); return [0, ...r.map((x) => Math.round(x * S))]; };
  const boxes = { view: await box(view) };
  for (const [k, s] of Object.entries(marks)) boxes[k] = await box(s);
  shots[tag] = { pages: [f], boxes };
}
await shot('v_start', ['header', '.how'], { drop: '#drop' });
await pg.evaluate(() => document.querySelector('#drop').classList.add('on'));
await shot('v_drag', ['header', '.how'], { drop: '#drop h2' });
await pg.evaluate(() => {
  document.querySelector('#drop').classList.remove('on');
  const names = ['강남 오피스타워', '여의도 금융센터', '판교 R&D센터', '잠실 물류센터'], who = ['김안전', '이보건', '박현장', '최점검'];
  sync = async () => null; store.set('list', names.map((name, i) => ({ name, who: who[i], tel: `010-0000-000${i + 1}` })));
  const R = [], add = (n, form, per, day, kind = 'META', x = {}) => R.push({ 양식: form, 양식명: x.t || form, 사업장코드: keyOf(names[n]), 사업장명: names[n], 기간: per, 기준일: day, 구분: kind, 문서키: [n, form, per, day].join('_'), 파일명: '견본.xlsx', ...x });
  const M = '2026-11', d1 = M + '-01';
  for (const n of [0, 1, 3]) { add(n, '표지', M, d1); add(n, 'F07', M, d1); }
  for (const n of [0, 1]) add(n, 'F09', M, d1);
  add(0, 'F08B', '2026-Q4', '2026-12-03'); add(1, 'N4', '2026-Q4', '2026-12-04'); add(0, 'N1', '2026-H2', '2026-11-12'); add(1, 'N1', '2026-H2', '2026-10-20'); add(0, 'F01', '2026', '2026-03-10');
  for (const [n, skip, bad] of [[0, [], [5, 9]], [1, [], [17]], [3, [7, 8, 14, 15, 21], [3]]]) for (let d = 1; d <= 30; d++) if (!skip.includes(d)) add(n, 'F07', M, d1, '일별', { 항목코드: 'd' + p2(d), 값: bad.includes(d) ? 100 : 1 });
  const act = (n, t, day, item, j, note, done) => add(n, 'F07', M, day, '점검', { t, 항목명: item, 판정: j, 비고: note, 조치완료일: done });
  act(3, '일일점검', '2026-11-03', '10. 소화기', '불량', '1층 소화기 1대 압력 부족'); act(1, '일일점검', '2026-11-17', '3. 순찰로·주차장 조명', '주의', '지하 2층 조명 1개 꺼짐'); act(1, '분기점검', '2026-12-04', '비상연락망 게시', '주의', '연락망이 작년 것임');
  act(0, '일일점검', '2026-11-05', '11. 비상구·피난통로', '주의', '박스 쌓임', '2026-11-05'); act(0, '일일점검', '2026-11-09', '10. 소화기', '불량', '압력 부족', '2026-11-10');
  for (const [n, f, day] of [[0, 'F02', '2026-11-08'], [1, 'F02', '2026-10-14'], [3, 'F04', '2026-09-22'], [0, 'N3', '2026-11-19'], [1, 'N3', '2026-10-07'], [1, 'F05', '2026-08-11']]) add(n, f, day.slice(0, 7), day);
  add(0, 'N1', '2026-H2', '2026-11-12', '기본', { 항목코드: 'eduDate', 값: '2026-11-12' }); add(1, 'N1', '2026-H2', '2026-10-20', '기본', { 항목코드: 'eduDate', 값: '2026-10-20' });
  // 이번 달에 온 양식의 내용
  const names2 = { F04: '재해·사고 보고서', F02: '열린안전소통센터 보고서', N3: '사전작업 허가서', N1: '안전보건교육 계획·실시', F09: '월간 안전보건현황 보고', F05: '안전수칙 위반 보고서', F08B: '보호구·장비 분기 보유 실사', N4: '분기 사업장 점검표', F01: '위험성평가서' };
  for (const r of R) { if (names2[r.양식] && r.구분 === 'META') r.양식명 = names2[r.양식]; r.작성자 = who[names.indexOf(r.사업장명)]; }
  const put = (n, form, per, day, l) => { for (const [id, k, v] of l) add(n, form, per, day, '기본', { t: names2[form], 항목코드: id, 항목명: k, 값: v, 작성자: who[n] }); };
  add(1, 'F04', M, '2026-11-20', 'META', { t: names2.F04, 작성자: who[1] });
  put(1, 'F04', M, '2026-11-20', [['kind', '구분', '재해'], ['occurredAt', '발생 일시', '2026-11-20 07:40'], ['reportedAt', '본사 최초 보고 일시', '2026-11-20 08:05'], ['place', '장소', '지하 1층 주차장 경사로'], ['accType', '재해형태', '넘어짐'], ['injuredCount', '부상자 수', 1], ['injurySeverity', '부상 정도(가장 심한 사람 기준)', '손목 염좌, 통원 치료'], ['firstAid', '즉시 조치', '냉찜질 뒤 병원 이송, 경사로 물기 제거'], ['client', '고객사 통보', '통보함'], ['overview', '사고 개요', '아침 순찰 중 경사로 물기에 미끄러져 손을 짚음'], ['causeNote', '원인 분석 요약', '새벽 물청소 뒤 물기를 닦지 않음'], ['futurePlan', '앞으로 계획', '물청소 뒤 미끄럼 주의 표지 세우기, 미끄럼 방지 테이프 붙이기']]);
  put(0, 'F02', M, '2026-11-08', [['kind', '구분', '아차사고'], ['place', '장소', '3층 계단'], ['content', '내용', '계단 난간이 흔들려 넘어질 뻔함']]);
  put(0, 'N3', M, '2026-11-19', [['workTypes', '작업유형', '고소작업'], ['location', '작업 장소', '옥상'], ['content', '작업 내용', '배수구 청소']]);
  put(0, 'N1', '2026-H2', '2026-11-12', [['course', '교육 과정', '정기교육'], ['eduTitle', '교육명', '겨울철 미끄럼·화재 예방'], ['attendCount', '참석 인원', 12]]);
  for (const [n, h] of [[0, 12], [1, 27]]) put(n, 'F09', M, d1, [['headcount', '월말 재적인원', h], ['incidents', '재해 발생 건수', n], ['nearMiss', '아차사고 건수', n ? 0 : 1]]);
  names.forEach((n, i) => { const rows = R.filter((r) => r.사업장명 === n); if (rows.length) FILES.set('f' + i, { id: 'f' + i, name: n + ' 11월.xlsx', mtime: Date.parse('2026-12-0' + (i + 1)), rows, bad: false, off: false }); }); DIR = { id: '1', name: '안전장부 받은 파일', state: 'ok', at: new Date('2026-12-08T09:10') }; rebuild(); MON = M; show();
});
const top = ['header', '#tiles'];
await shot('v_tiles', ['header', '#s1'], { tiles: '#tiles' });
await shot('v_board', ['#s1', '#s2'], { red: '#t1 td.no' });
await pg.click('#t1 td.no >> nth=1');
{ // 창이 떠 있는 화면은 보이는 만큼만
  const f = path.join(D, 'v_cell.png'); await pg.screenshot({ path: f }); const b = await pg.locator('#dCell').boundingBox();
  shots.v_cell = { pages: [f], boxes: { view: [0, 0, 0, 1400 * S, 780 * S], dlg: [0, b.x * S, b.y * S, (b.x + b.width) * S, (b.y + b.height) * S].map(Math.round) } };
}
await pg.click('#cNo');
await shot('v_cal', '#s2', { cal: '#t2 tr:nth-child(5)' });
await shot('v_acts', '#s3', { late: '#t3 td:last-child' });
await shot('v_docs', '#s5', { hot: '#t5 tr.hot' });
await pg.click('#t5 tr.hot');
{ const f = path.join(D, 'v_doc.png'); await pg.screenshot({ path: f }); const b = await pg.locator('#dDoc').boundingBox();
  shots.v_doc = { pages: [f], boxes: { view: [0, 0, 0, 1400 * S, 860 * S], dlg: [0, b.x * S, b.y * S, (b.x + b.width) * S, (b.y + b.height) * S].map(Math.round) } }; }
await pg.click('#oNo');
await shot('v_year', '#s4', { nov: '#t4 td:nth-child(12)' });
await shot('v_month', top, { mon: '.month' });
await shot('v_xls', top, { xls: '#bXls' });
await pg.evaluate(() => toast('새 파일 1개가 들어왔습니다: 판교 11월.xlsx')); await pg.evaluate(() => { document.querySelector('#toast').style.cssText = 'position:absolute;top:330px;bottom:auto'; });
await shot('v_new', ['header', '#s1'], { toast: '#toast' });
await pg.evaluate(() => { document.querySelector('#toast').hidden = true; DIR.state = 'ask'; status(); });
await shot('v_ask', ['header', '#tiles'], { btn: '#bSync' });
await pg.evaluate(() => { DIR.state = 'ok'; status(); });
await pg.evaluate(() => { BAD = ['잠실 11월 (암호).xlsx']; const r = { ...RAW[0], 사업장코드: '강남타워', 사업장명: '강남 타워', 문서키: 'x' }; RAW.push(r); draw(); });
await shot('v_warn', ['header', '#warn'], { warn: '#warn' });
await pg.click('#bSites');
{ const f = path.join(D, 'v_sites.png'); await pg.screenshot({ path: f }); const b = await pg.locator('#dSites').boundingBox();
  shots.v_sites = { pages: [f], boxes: { view: [0, 0, 0, 1400 * S, 860 * S], dlg: [0, b.x * S, b.y * S, (b.x + b.width) * S, (b.y + b.height) * S].map(Math.round) } }; }
await br.close();
fs.writeFileSync(path.join(V, 'shots.json'), JSON.stringify(shots, null, 1));
console.log('viewer', Object.keys(shots).filter((k) => k.startsWith('v_')).length);
