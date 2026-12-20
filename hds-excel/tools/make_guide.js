// guide/사용안내.html → dist/사용 안내.pdf (Chromium 인쇄)
// 실행: NODE_PATH=$(npm root -g) node tools/make_guide.js [출력.pdf]
// 글꼴은 시스템의 Noto Sans KR 또는 맑은 고딕을 쓴다.
const path = require('path');
const { pathToFileURL } = require('url');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '..');
const src = path.join(root, 'guide', '사용안내.html');
const out = process.argv[2] || path.join(root, 'dist', '사용 안내.pdf');

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(pathToFileURL(src).href, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: out, format: 'A4', printBackground: true, preferCSSPageSize: true });
  await browser.close();
  console.log(out);
})();
