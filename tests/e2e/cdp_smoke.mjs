#!/usr/bin/env node
/**
 * 学习系统端到端冒烟（Chrome DevTools Protocol，零 npm 依赖，Node 22+）。
 *
 * 用法：
 *   先启动一个测试实例：python server.py --port 8790 --data-dir /tmp/ge-demo
 *   GE_URL=http://127.0.0.1:8790 node tests/e2e/cdp_smoke.mjs
 *   带访问口令：GE_URL=http://127.0.0.1:8791 GE_PASSWORD='test-pass-1234' node tests/e2e/cdp_smoke.mjs
 *
 * 环境变量：
 *   GE_URL      默认 http://127.0.0.1:8787
 *   GE_PASSWORD 若服务端启用了访问口令则填写
 *   CHROME_PATH 可选，手动指定 Chrome/Chromium 可执行文件
 */
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BASE = (process.env.GE_URL || 'http://127.0.0.1:8787').replace(/\/$/, '');
const PASSWORD = process.env.GE_PASSWORD || '';
const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean);
const chromePath = CHROME_CANDIDATES.find((p) => existsSync(p));
if (!chromePath) throw new Error('找不到 Chrome，可通过 CHROME_PATH 指定可执行文件');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const debugPort = 9300 + Math.floor(Math.random() * 500);
const profileDir = mkdtempSync(join(tmpdir(), 'ge-cdp-'));
const chrome = spawn(chromePath, [
  '--headless=new',
  '--disable-gpu',
  '--no-first-run',
  '--no-default-browser-check',
  '--disable-dev-shm-usage',
  `--remote-debugging-port=${debugPort}`,
  `--user-data-dir=${profileDir}`,
  '--window-size=1440,1000',
  'about:blank',
], { stdio: 'ignore' });

let ws;
async function cleanup() {
  try { if (ws) ws.close(); } catch {}
  try { chrome.kill(); } catch {}
  await sleep(300);
  try { rmSync(profileDir, { recursive: true, force: true }); } catch {}
}

async function waitForDebugger() {
  for (let i = 0; i < 80; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${debugPort}/json/version`);
      if (res.ok) return;
    } catch {}
    await sleep(150);
  }
  throw new Error('Chrome 调试端口未就绪');
}

let nextId = 1;
const pending = new Map();
const errors = [];
function cdp(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function evaluate(expression) {
  const res = await cdp('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (res.exceptionDetails) {
    throw new Error('页面脚本异常：' + (res.exceptionDetails.exception?.description || res.exceptionDetails.text));
  }
  return res.result?.value;
}

async function waitUntil(expression, label, timeout = 15000) {
  const deadline = Date.now() + timeout;
  let lastErr = '';
  while (Date.now() < deadline) {
    try {
      if (await evaluate(expression)) return;
    } catch (e) { lastErr = String(e.message || e); }
    await sleep(120);
  }
  throw new Error(`等待超时：${label}${lastErr ? '（' + lastErr + '）' : ''}`);
}

function check(cond, message) {
  if (!cond) throw new Error('检查失败：' + message);
  console.log('  ✓ ' + message);
}

try {
  await waitForDebugger();
  const targetRes = await fetch(`http://127.0.0.1:${debugPort}/json/new?about:blank`, { method: 'PUT' });
  const target = await targetRes.json();
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', () => reject(new Error('WebSocket 连接 Chrome 失败')), { once: true });
  });
  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      errors.push('exception: ' + (msg.params?.exceptionDetails?.exception?.description || msg.params?.exceptionDetails?.text));
    } else if (msg.method === 'Log.entryAdded' && msg.params?.entry?.level === 'error') {
      errors.push('console: ' + msg.params.entry.text);
    } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params?.type === 'error') {
      errors.push('console.error: ' + msg.params.args.map((a) => a.value || a.description || '').join(' '));
    }
  });

  await cdp('Page.enable');
  await cdp('Runtime.enable');
  await cdp('Log.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 1440, height: 950, deviceScaleFactor: 1, mobile: false });

  console.log('打开', BASE);
  await cdp('Page.navigate', { url: BASE });
  await waitUntil("document.readyState === 'complete'", '首页加载');

  if (PASSWORD) {
    console.log('检查口令登录门禁');
    await waitUntil("!!document.querySelector('#loginPassword')", '登录页');
    check(await evaluate("document.body.innerText.includes('需要访问口令')"), '未登录时显示口令登录页');
    await evaluate(`(() => {
      const input = document.querySelector('#loginPassword');
      input.value = ${JSON.stringify(PASSWORD)};
      document.querySelector('[data-action="login"]').click();
    })()`);
    await waitUntil("!!document.querySelector('.view-switch')", '登录后进入主界面');
    check(await evaluate("!!document.querySelector('[data-action=\"logout\"]')"), '登录后顶栏显示退出按钮');
  } else {
    await waitUntil("!!document.querySelector('.view-switch')", '主界面');
  }

  await waitUntil("!!document.querySelector('.level-banner') || !!document.querySelector('.empty-state')", '学习视角渲染');
  check(await evaluate("!document.body.innerText.includes('出了点问题')"), '首屏无加载错误');
  check(await evaluate("!!document.querySelector('[data-action=\"open-settings\"]')"), '学习视角工具栏存在「学习数据」入口');

  // 设置弹窗：JSON 导入 / 导出入口
  await evaluate(`document.querySelector('[data-action="open-settings"]').click()`);
  await waitUntil("!!document.querySelector('.settings-modal')", '设置弹窗');
  check(await evaluate("!!document.querySelector('[data-action=\"export-data\"]')"), '设置弹窗有导出 JSON');
  check(await evaluate("!!document.querySelector('#importFile') && !!document.querySelector('[data-action=\"import-data\"]')"), '设置弹窗有导入 JSON');
  await evaluate(`document.querySelector('.settings-modal [data-action="close-modal"]').click()`);
  await waitUntil("!document.querySelector('.settings-modal')", '关闭设置弹窗');

  // 切换到教学视角
  await evaluate(`document.querySelector('[data-view="teacher"]').click()`);
  await waitUntil("document.querySelector('#main').innerText.includes('新建班级') || document.querySelector('#main').innerText.includes('学情') || document.querySelector('#main').innerText.includes('薄弱')", '教学视角渲染');
  check(await evaluate("!document.querySelector('#main').innerText.includes('出了点问题')"), '教学视角无加载错误');

  // 390px 移动端不横向溢出
  await cdp('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await sleep(350);
  const overflow = await evaluate('Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth');
  check(overflow <= 2, `390px 移动端无横向溢出（overflow=${overflow}px）`);

  check(errors.length === 0, '全程无 JS 异常 / console.error' + (errors.length ? '：' + errors.join(' | ') : ''));
  console.log('\nCDP 冒烟通过 ✓');
} catch (err) {
  console.error('\nCDP 冒烟失败 ✗');
  console.error(err && err.stack ? err.stack : err);
  if (errors.length) console.error('页面错误：\n' + errors.join('\n'));
  process.exitCode = 1;
} finally {
  await cleanup();
}
