#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""向 IndexNow 提交 tools-en 的全部 URL，让 Bing / Yandex / Seznam 立即抓取。

为什么做这一步（2026-11-29）：
    Google 用 `site:maniu2475-glitch.github.io` 搜索返回 No results found，
    说明 190 个页面一个都没被索引。robots/sitemap/meta 都是对的，
    问题只是「从来没人告诉搜索引擎这个站存在」。
    IndexNow 是 Bing/Yandex/Seznam 的公开免费协议，不需要账号，
    只要站点根目录有 <key>.txt 且内容等于 key，就能提交。

协议要点：
    POST https://api.indexnow.org/indexnow
    Content-Type: application/json; charset=utf-8
    body: {
      "host": "maniu2475-glitch.github.io",
      "key": "<32位hex>",
      "keyLocation": "https://.../<key>.txt",
      "urlList": [ ... 最多 10000 条 ... ]
    }
    返回 200/202 = 接受；422 = URL 不属于该 host 或 key 无效；
    403 = key 校验失败；429 = 请求过频。

注意：
    - 提交前必须验 keyLocation 返回 200 且内容等于 key，否则一定 403。
    - urlList 里的每条都必须在 host 下；GitHub Pages 的 host 是
      maniu2475-glitch.github.io，路径前缀 /tools-en/ 是站点根。
    - 这是对外请求，脚本只发一次，不重试，避免被限频。

用法：
    python submit_indexnow.py --dry-run    # 只生成本地清单，不发送
    python submit_indexnow.py              # 真发送
    python submit_indexnow.py --key <key>  # 指定用哪个 key
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent / "en-site"
# 若脚本放在仓库根而不是 tool-site 根，回退找同目录下的 html
if not SITE_DIR.exists():
    SITE_DIR = Path(__file__).resolve().parent

HOST = "maniu2475-glitch.github.io"
BASE = f"https://{HOST}/tools-en"
ENDPOINT = "https://api.indexnow.org/indexnow"
KEY_RE = re.compile(r"^[a-f0-9]{32}$")


def find_keys() -> list[str]:
    keys = []
    for p in SITE_DIR.iterdir():
        if p.is_file() and p.suffix == ".txt" and KEY_RE.match(p.stem):
            keys.append(p.stem)
    return sorted(keys)


def collect_urls() -> list[str]:
    """从 sitemap 取 URL，比扫文件更准（sitemap 就是给爬虫看的清单）。"""
    sm = SITE_DIR / "sitemap.xml"
    urls: list[str] = []
    if sm.exists():
        text = sm.read_text(encoding="utf-8", errors="replace")
        urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)
    if not urls:  # 回退：扫 html
        urls = [f"{BASE}/{p.name}" for p in sorted(SITE_DIR.glob("*.html"))]
    # 去重 + 过滤非法 host
    seen = set()
    out = []
    for u in urls:
        u = u.strip()
        if not u or u in seen:
            continue
        if not u.startswith(f"https://{HOST}/"):
            continue
        seen.add(u)
        out.append(u)
    return out


def verify_key(key: str) -> bool:
    """确认 keyLocation 在线返回 200 且内容等于 key。失败就直接退出，不白提交。"""
    url = f"{BASE}/{key}.txt"
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            body = r.read().decode("utf-8", "replace").strip()
            return r.status == 200 and body == key
    except Exception as e:
        print(f"  keyLocation 校验失败：{e}")
        return False


def submit(key: str, urls: list[str]) -> tuple[bool, str]:
    payload = {
        "host": HOST,
        "key": key,
        "keyLocation": f"{BASE}/{key}.txt",
        "urlList": urls,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=data, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        return False, f"HTTP {e.code} {e.reason} {detail}"
    except Exception as e:
        return False, str(e)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--key", default=None)
    a = ap.parse_args()

    keys = find_keys()
    if not keys:
        print(f"在 {SITE_DIR} 下没找到 32 位 hex 的 key 文件")
        return 2

    key = a.key or keys[0]
    if key not in keys:
        print(f"指定的 key {key} 不在本地 key 文件里")
        return 2

    urls = collect_urls()
    print("=" * 56)
    print("  IndexNow 提交")
    print("=" * 56)
    print(f"  host       {HOST}")
    print(f"  key        {key}")
    print(f"  keyLocation {BASE}/{key}.txt")
    print(f"  URL 数量   {len(urls)}")
    print(f"  前 3 条    {urls[:3]}")
    print()

    if not urls:
        print("  URL 列表为空，退出")
        return 2

    # 写清单落盘，方便事后核对
    out = Path(__file__).resolve().parent / "indexnow-urls.json"
    out.write_text(json.dumps({"key": key, "urls": urls}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"  清单已落盘 {out}")

    if a.dry_run:
        print("  演练模式，未发送")
        return 0

    print("  校验 keyLocation ...")
    if not verify_key(key):
        print("  keyLocation 不可用，终止（提交必然 403）")
        return 1
    print("  keyLocation OK")

    print("  发送中 ...")
    ok, msg = submit(key, urls)
    print(f"  结果：{'成功' if ok else '失败'}  {msg}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
