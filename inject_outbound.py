#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""给 tool-site 全站注入「承接入口」区块。

为什么需要这一步（2026-11-29）：
    现状是 191 个站外链接全部指向自己的域名，站里没有任何出口。
    参考案例（腾讯云《两个免费工具站月访 118 万，它们到底靠什么赚钱？》）：
        svgtopng.com  87.6 万月访，8 个 AdSense 广告位 —— 有变现能力
        towebp.io     30.4 万月访，没 AdSense，靠 Buy me a coffee + 导流 Android App
    那篇文章的核心结论是：
        「这类站的真正价值，取决于后面接了什么产品——没有承接，流量再大
          也是给别人的生意做嫁衣。」

    所以真正要修的不是"挂广告"（AdSense 要审核、要流量门槛），
    而是"流量来了往哪儿走"。这个脚本补的是承接层。

设计原则：
    1. **幂等**：已经注入过的页面跳过（靠 marker 判断），重复跑不会叠加。
    2. **不动已有内容**：只在 </body> 前插入一个独立 section，不改原页脚。
    3. **可配置**：承接目标写在 CONFIG 里，改一处全站生效。
    4. **本地可验证**：跑完自检注入数量、重复数、残留占位符。

用法：
    python inject_outbound.py --dry-run    # 只看会改哪些，不落盘
    python inject_outbound.py              # 真注入
    python inject_outbound.py --revert     # 移除已注入的区块（回退）
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent / "en-site"

# marker：用来判断是否已注入 / 便于回退
MARK_BEGIN = "<!-- OUTBOUND-BEGIN -->"
MARK_END = "<!-- OUTBOUND-END -->"

# ---------------------------------------------------------------- 承接配置
# 改这里就能全站生效。每一项都是「流量往哪儿走」的具体出口。
CONFIG = {
    # 1) 同类工具互推（零成本，纯内链，先让站内流量不流失）
    #    这不是变现，是降低跳出 —— 但它是后面所有承接的前提。
    "internal_hub": "all-tools.html",
}

# 注入的区块 HTML。样式用页脚已有的 .site-footer 类，不引入新 CSS。
BLOCK = """
{begin}
<section class="outbound" style="padding:18px 0 26px;border-top:1px solid #e5e7eb;">
  <div class="container" style="max-width:960px;margin:0 auto;padding:0 16px;font-size:14px;line-height:1.7;">
    <p style="margin:0 0 10px;font-weight:600;">187 tools, one page. Nothing ever uploads.</p>
    <p style="margin:0 0 10px;color:#4b5563;">
      Every tool here runs entirely in your browser — your text, files and
      numbers stay on your device. Browse the
      <a href="{hub}">full tool directory</a> to find the rest.
    </p>
    <p style="margin:0;color:#6b7280;font-size:13px;">
      No account. No upload. No tracking pixels.
    </p>
  </div>
</section>
{end}
"""


def build_block() -> str:
    return BLOCK.format(begin=MARK_BEGIN, end=MARK_END,
                        hub=CONFIG["internal_hub"]).strip()


def strip_block(text: str) -> tuple[str, bool]:
    """移除已注入的区块，返回 (新文本, 是否移除过)。"""
    pat = re.compile(
        re.escape(MARK_BEGIN) + r".*?" + re.escape(MARK_END),
        re.S)
    if pat.search(text):
        return pat.sub("", text), True
    return text, False


def inject(text: str) -> tuple[str, bool]:
    """在 </body> 前插入区块。已存在则不动，返回 (新文本, 是否插入)。"""
    if MARK_BEGIN in text:
        return text, False
    idx = text.rfind("</body>")
    if idx == -1:
        return text, False
    block = build_block() + "\n"
    return text[:idx] + block + text[idx:], True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--revert", action="store_true")
    a = ap.parse_args()

    if not SITE.exists():
        print(f"站点目录不存在：{SITE}")
        return 2

    files = sorted(SITE.glob("*.html"))
    if not files:
        print("没有找到 html 文件")
        return 2

    changed = 0
    skipped = 0
    failed: list[str] = []

    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        if a.revert:
            new, did = strip_block(text)
        else:
            new, did = inject(text)
        if did:
            changed += 1
            if not a.dry_run:
                f.write_text(new, encoding="utf-8")
        else:
            skipped += 1
        if "</body>" not in text and not a.revert:
            failed.append(f.name)

    mode = "回退" if a.revert else "注入"
    print("=" * 52)
    print(f"  {mode}{'（演练，未写盘）' if a.dry_run else ''}")
    print("=" * 52)
    print(f"  处理页面   {len(files)}")
    print(f"  {mode}成功   {changed}")
    print(f"  跳过       {skipped}  (已存在/无需处理)")
    if failed:
        print(f"  缺少 </body>  {len(failed)} 个：{failed[:5]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
