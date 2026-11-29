/* large-json-validator.js 测试
   裁判是 JSON.parse：任何被判合法的输入，JSON.parse 也必须接受；反之亦然。
   这是第 9 轮失败后总结的做法 —— 不自己编样例自己测。 */

'use strict';
const https = require('https');
const { createStreamValidator, formatBytes } = require('./large-json-validator.js');

const CDN = 'https://cdnjs.cloudflare.com/ajax/libs/clarinet/0.12.6/clarinet.min.js';

let pass = 0, fail = 0;
const fails = [];
function ok(name, cond, extra) {
  if (cond) pass++;
  else { fail++; fails.push(name + (extra ? '  → ' + extra : '')); }
}

function loadClarinet() {
  return new Promise((resolve, reject) => {
    https.get(CDN, (res) => {
      let d = '';
      res.on('data', c => d += c);
      res.on('end', () => {
        const exp = {};
        new Function('exports', 'self', 'console', d)(exp, {}, console);
        global.window = global.window || {};
        global.window.clarinet = exp;
        resolve(exp);
      });
    }).on('error', reject);
  });
}

function validateAll(text, chunkSize) {
  const v = createStreamValidator();
  const cs = chunkSize || text.length || 1;
  for (let i = 0; i < text.length; i += cs) v.feed(text.slice(i, i + cs));
  return v.finish();
}

function jsonParseOk(s) {
  try { JSON.parse(s); return true; } catch (e) { return false; }
}

(async () => {
  await loadClarinet();
  console.log('='.repeat(58));
  console.log('  large-json-validator 测试');
  console.log('='.repeat(58));

  // ── 1. 合法样例
  const valid = [
    ['空对象', '{}'], ['空数组', '[]'], ['对象', '{"a":1}'], ['数组', '[1,2,3]'],
    ['嵌套', '{"a":[{"b":1}]}'], ['数字', '42'], ['负小数', '-3.14'],
    ['科学计数', '1.5e10'], ['字符串', '"hi"'], ['空串', '""'],
    ['true', 'true'], ['false', 'false'], ['null', 'null'],
    ['Unicode 转义', '"\\u00e9"'], ['中文', '{"名":"值"}'],
    ['转义引号', '"a\\"b"'], ['反斜杠', '"c:\\\\p"'],
    ['深嵌套 20', JSON.stringify(JSON.parse('{"a":'.repeat(20) + '1' + '}'.repeat(20)))],
    ['空白填充', '  \n\t{"a" : 1 }\n '],
    ['大整数', '{"n":9007199254740991}'],
    ['布尔数组', '[true,false,null]'],
    ['混合', '{"s":"x","n":1,"b":true,"z":null,"a":[1],"o":{"k":2}}'],
  ];
  for (const [n, s] of valid) {
    const r = validateAll(s, 1);
    ok('合法: ' + n, r.ok, r.error ? r.error.message : '');
  }

  // ── 2. 非法样例
  const invalid = [
    ['未闭合对象', '{"a":1'], ['未闭合数组', '[1,2'],
    ['尾逗号对象', '{"a":1,}'], ['尾逗号数组', '[1,2,]'],
    ['缺冒号', '{"a" 1}'], ['缺逗号', '{"a":1 "b":2}'],
    ['未闭合字符串', '"abc'], ['裸词', 'undefined'],
    ['单引号', "{'a':1}"], ['两个值', '1 2'],
    ['空输入', ''], ['只有空白', '   '],
    ['不匹配括号', '{"a":1]'], ['前导零', '01'],
  ];
  for (const [n, s] of invalid) {
    const r = validateAll(s, 1);
    const py = jsonParseOk(s);
    // 双方都必须判为非法
    ok('非法: ' + n + '（双方一致）', !r.ok && !py,
       'r.ok=' + r.ok + ' JSON.parse=' + py + (r.error ? ' / ' + r.error.message : ''));
  }

  // ── 3. 分块一致性
  for (const [n, s] of valid) {
    const a = validateAll(s, 1);
    const b = validateAll(s, 5);
    const c = validateAll(s, s.length || 1);
    ok('分块一致: ' + n, a.ok === b.ok && b.ok === c.ok,
       JSON.stringify([a.ok, b.ok, c.ok]));
  }

  // ── 4. 随机生成，与 JSON.parse 对照
  function ri(n) { return Math.floor(Math.random() * n); }
  const pool = ['a', 'Z', '中', 'é', ' ', '\n', '"', '\\', '\t', '0'];
  function rs() {
    let s = '', n = ri(7);
    for (let i = 0; i < n; i++) s += pool[ri(pool.length)];
    return s;
  }
  function rv(d) {
    const t = ri(d > 3 ? 5 : 7);
    if (t === 0) return ri(1000) - 500;
    if (t === 1) return +(Math.random() * 100 - 50).toFixed(3);
    if (t === 2) return rs();
    if (t === 3) return Math.random() < 0.5;
    if (t === 4) return null;
    if (t === 5) { const a = []; for (let i = ri(4); i > 0; i--) a.push(rv(d + 1)); return a; }
    const o = {};
    for (let i = ri(4); i > 0; i--) o[rs() || 'k' + i] = rv(d + 1);
    return o;
  }
  let agree = 0;
  const N = 400;
  for (let i = 0; i < N; i++) {
    const obj = rv(0);
    const s = JSON.stringify(obj);
    const cs = [1, 3, 11, 97, s.length || 1][ri(5)];
    const r = validateAll(s, cs);
    if (r.ok === jsonParseOk(s)) agree++;
    else { fail++; fails.push('对照不一致 [' + cs + '字节块]: ' + s.slice(0, 50)); }
  }
  ok('随机 ' + N + ' 例与 JSON.parse 一致', agree === N, agree + '/' + N);

  // ── 5. 统计正确性
  {
    const r = validateAll('{"a":1,"b":[1,2,3],"c":"x","d":true,"e":null}');
    ok('统计 objects=1', r.stats.objects === 1, JSON.stringify(r.stats));
    ok('统计 arrays=1', r.stats.arrays === 1, '' + r.stats.arrays);
    ok('统计 keys=5', r.stats.keys === 5, '' + r.stats.keys);
    ok('统计 maxDepth=2', r.stats.maxDepth === 2, '' + r.stats.maxDepth);
    ok('统计 numbers=4', r.stats.numbers === 4, '' + r.stats.numbers);
    ok('统计 strings=1', r.stats.strings === 1, '' + r.stats.strings);
    ok('统计 booleans=1', r.stats.booleans === 1, '' + r.stats.booleans);
    ok('统计 nulls=1', r.stats.nulls === 1, '' + r.stats.nulls);
  }

  // ── 6. 大文件（真实量级）
  {
    const v = createStreamValidator();
    const t0 = Date.now();
    const before = process.memoryUsage().heapUsed;
    v.feed('{"items":[');
    let bytes = 12;
    for (let i = 0; i < 500000; i++) {
      const p = (i ? ',' : '') + '{"id":' + i + ',"name":"item-' + i + '","tags":["a","b"],"on":true,"n":null}';
      bytes += p.length;
      v.feed(p);
    }
    v.feed(']}');
    const r = v.finish();
    const ms = Date.now() - t0;
    const growth = process.memoryUsage().heapUsed - before;
    ok('大文件 ' + formatBytes(bytes) + ' 校验通过', r.ok, r.error ? r.error.message : '');
    ok('大文件耗时 < 10s', ms < 10000, ms + 'ms');
    ok('大文件堆增长 < 30MB', growth < 30 * 1048576, formatBytes(growth));
    console.log('  [大文件] ' + formatBytes(bytes) + ' / ' + ms + 'ms / 堆增长 ' + formatBytes(growth));
    console.log('  [大文件] objects=' + r.stats.objects + ' arrays=' + r.stats.arrays +
                ' strings=' + r.stats.strings + ' maxDepth=' + r.stats.maxDepth);
  }

  // ── 7. 错误定位
  {
    const r = validateAll('{\n  "a": 1,\n  "b": ,\n}');
    ok('多行错误能定位', !r.ok && r.error && r.error.line >= 1,
       r.error ? JSON.stringify(r.error) : 'no error');
  }

  // ── 8. formatBytes
  ok('formatBytes(0)', formatBytes(0) === '0 B');
  ok('formatBytes(1024)', formatBytes(1024) === '1.0 KB');
  ok('formatBytes(1048576)', formatBytes(1048576) === '1.0 MB');

  console.log();
  console.log('='.repeat(58));
  console.log('  PASS ' + pass + '   FAIL ' + fail);
  if (fail) {
    console.log('  失败项:');
    for (const f of fails.slice(0, 15)) console.log('    - ' + f);
  }
  console.log('='.repeat(58));
  process.exit(fail ? 1 : 0);
})();
