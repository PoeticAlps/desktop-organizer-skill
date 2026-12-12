// 验证归档作品能不能打开。
//
// 两档：
//   基础档 —— 只用 Node 自带模块，任何机器都能跑。检查入口可达、资源无 404、
//             HTML 里有 file:// 防白屏提示（若传了 file:// 地址）。
//   完整档 —— 机器上恰好有 playwright + Chrome 时，额外做截图、console error、
//             交互按钮检查。没有也不报错，自动降级到基础档。
//
// 用法:
//   node verify.cjs <url> [截图路径]
//
// 例:
//   node verify.cjs http://127.0.0.1:8099/index.html
//   node verify.cjs file:///Users/me/Desktop/demo.html

const url = process.argv[2] || 'http://127.0.0.1:8099/';
const shot = process.argv[3] || '/tmp/verify.png';

const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');

function fetchText(target) {
  return new Promise((resolve, reject) => {
    const mod = target.startsWith('https:') ? https : http;
    const req = mod.get(target, { timeout: 15000 }, res => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', chunk => { body += chunk; });
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body }));
    });
    req.on('timeout', () => req.destroy(new Error('请求超时')));
    req.on('error', reject);
  });
}

function extractRefs(html, base) {
  const refs = [];
  const patterns = [
    /<script\b[^>]*\bsrc\s*=\s*["']([^"']+)["']/gi,
    /<link\b[^>]*\bhref\s*=\s*["']([^"']+)["']/gi,
    /<img\b[^>]*\bsrc\s*=\s*["']([^"']+)["']/gi,
    /<source\b[^>]*\bsrc\s*=\s*["']([^"']+)["']/gi,
  ];
  for (const re of patterns) {
    let m;
    while ((m = re.exec(html)) !== null) {
      const raw = m[1].trim();
      if (!raw || /^(data:|blob:|javascript:|#)/i.test(raw)) continue;
      try {
        refs.push(new URL(raw, base).href);
      } catch (_) { /* 跳过无法解析的引用 */ }
    }
  }
  return [...new Set(refs)];
}

async function basicCheck() {
  const result = {
    mode: 'basic',
    url,
    ok: false,
    entry: null,
    refs: [],
    failed: [],
    notes: [],
  };

  if (url.startsWith('file:')) {
    const filePath = decodeURIComponent(url.replace(/^file:\/\//, ''));
    try {
      const text = fs.readFileSync(filePath, 'utf8');
      const guard = /这个页面需要通过本地服务打开/.test(text);
      result.entry = { path: filePath, bytes: Buffer.byteLength(text), guard };
      result.ok = guard || !/type\s*=\s*["']module["']/i.test(text);
      result.notes.push(guard
        ? 'file:// 防白屏提示已注入'
        : '未检测到防白屏提示，若页面用了 ES Module 双击会白屏');
    } catch (e) {
      result.failed.push('读取本地文件失败: ' + e.message);
    }
    return result;
  }

  let entry;
  try {
    entry = await fetchText(url);
  } catch (e) {
    result.failed.push('入口不可达: ' + e.message);
    result.notes.push('先启动本地服务: python3 -m http.server 8099 --directory "<作品文件夹>"');
    return result;
  }
  result.entry = { status: entry.status, bytes: Buffer.byteLength(entry.body) };
  if (entry.status >= 400) {
    result.failed.push(`入口 HTTP ${entry.status}`);
    return result;
  }

  const refs = extractRefs(entry.body, url);
  const local = refs.filter(u => {
    try { return new URL(u).host === new URL(url).host; } catch (_) { return false; }
  });
  for (const ref of local) {
    try {
      const res = await fetchText(ref);
      result.refs.push({ url: ref, status: res.status });
      if (res.status >= 400) result.failed.push(`HTTP ${res.status} ${path.basename(new URL(ref).pathname)}`);
    } catch (e) {
      result.failed.push(`请求失败 ${path.basename(new URL(ref).pathname)}: ${e.message}`);
    }
  }
  result.ok = result.failed.length === 0;
  result.notes.push(`检查了 ${local.length} 个本地资源引用`);
  return result;
}

function loadPlaywright() {
  const candidates = [
    process.env.PLAYWRIGHT_PATH,
    'playwright',
    'playwright-core',
    '@playwright/test',
  ].filter(Boolean);
  for (const c of candidates) {
    try { return require(c); } catch (_) { /* 试下一个 */ }
  }
  return null;
}

async function fullCheck(pw) {
  const browser = await pw.chromium.launch({
    channel: 'chrome',
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const errors = [], failed = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push('PAGEERROR: ' + e.message));
  page.on('requestfailed', r => failed.push(`${r.url().split('/').slice(-1)[0]} :: ${r.failure()?.errorText}`));
  page.on('response', r => { if (r.status() >= 400) failed.push(`HTTP ${r.status()} ${r.url()}`); });

  await page.goto(url, { waitUntil: 'load', timeout: 60000 }).catch(e => errors.push('GOTO: ' + e.message));
  await page.waitForTimeout(6000);
  const before = await page.evaluate(() => ({
    title: document.title,
    canvas: !!document.querySelector('canvas'),
    buttons: [...document.querySelectorAll('button')].map(b => b.textContent.trim()).filter(Boolean).slice(0, 10),
  }));
  await page.screenshot({ path: shot });

  const cam = page.locator('button:has-text("手势控制")').first();
  if (await cam.count()) {
    await cam.click().catch(e => errors.push('CLICK: ' + e.message.split('\n')[0]));
    await page.waitForTimeout(15000);
  }
  const camState = await page.evaluate(() => ({
    camOk: window.__camOk,
    camError: window.__camError || null,
    videoPreview: !!document.querySelector('video'),
  }));
  await browser.close();

  return {
    mode: 'full',
    url,
    screenshot: shot,
    ok: errors.length === 0 && failed.length === 0,
    before,
    camState,
    errors: errors.slice(0, 12),
    failed: [...new Set(failed)].slice(0, 12),
  };
}

(async () => {
  const basic = await basicCheck();
  if (!url.startsWith('http')) {
    console.log(JSON.stringify(basic, null, 2));
    process.exit(basic.ok ? 0 : 1);
  }

  const pw = loadPlaywright();
  if (!pw || !pw.chromium) {
    basic.notes.push('未检测到 playwright，已跑基础档。完整档需安装 playwright + Chrome');
    console.log(JSON.stringify(basic, null, 2));
    process.exit(basic.ok ? 0 : 1);
  }

  try {
    const full = await fullCheck(pw);
    full.basic = basic;
    console.log(JSON.stringify(full, null, 2));
    process.exit(full.ok ? 0 : 1);
  } catch (e) {
    basic.notes.push('完整档启动失败，已降级到基础档: ' + e.message.split('\n')[0]);
    console.log(JSON.stringify(basic, null, 2));
    process.exit(basic.ok ? 0 : 1);
  }
})();
