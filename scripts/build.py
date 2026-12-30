#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TVBox 接口构建脚本
读取 sources.json -> 并发探活 -> 按分类排序 -> 输出 dist/tvbox.json 与 dist/report.md
无第三方依赖，可直接在 GitHub Actions / 本地运行。
"""

import concurrent.futures
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "sources.json")
DIST = os.path.join(ROOT, "dist")

TIMEOUT = int(os.getenv("TIMEOUT", "10"))
WORKERS = int(os.getenv("WORKERS", "16"))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"

# 分类：顺序即 TVBox 列表展示顺序
CATS = [
    ("影视", "🎬"),
    ("短剧", "🎭"),
    ("动漫", "🎨"),
    ("音乐", "🎵"),
    ("直播", "📺"),
    ("网盘", "💾"),
    ("其他", "🔧"),
]
CAT_ORDER = {c: i for i, (c, _) in enumerate(CATS)}
CAT_EMOJI = dict(CATS)

KW = {
    "短剧": ["短剧"],
    "动漫": ["动漫", "粤漫", "漫国", "漫闪", "mifun", "樱花｜动漫"],
    "音乐": ["音乐", "mp3", "酷我", "咪咕", "爱听", "洛雪", "kuwo"],
    "直播": ["直播", "央视", "cctv", "球赛", "yangshipin"],
    "网盘": ["网盘", "uc盘", "盘库", "夸克", "磁力"],
}


def classify(site):
    text = (site.get("name", "") + " " + site.get("key", "") + " " + site.get("api", "")).lower()
    for cat, words in KW.items():
        for w in words:
            if w.lower() in text:
                return cat
    return "影视"


def _fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.status, resp.read(300000)


def probe(site):
    """返回 (key, ok, note, cost_ms)；失败自动重试一次，降低抖动误判"""
    api = site["api"]
    is_py = api.lower().endswith(".py")
    url = api if is_py else (api + ("&ac=list" if "?" in api else "?ac=list"))
    t0 = time.time()
    note = "unknown"
    for attempt in range(2):
        try:
            code, body = _fetch(url)
            if code != 200 or len(body) < 200:
                note = "empty/short"
            elif is_py:
                ok = b"def " in body or b"class " in body
                note = "py" if ok else "not python"
                if ok:
                    return site["key"], True, note, int((time.time() - t0) * 1000)
            else:
                ok = b"list" in body[:3000] or b"<rss" in body[:3000] or b"<?xml" in body[:3000]
                note = "cms" if ok else "not cms payload"
                if ok:
                    return site["key"], True, note, int((time.time() - t0) * 1000)
        except Exception as e:  # noqa: BLE001
            note = type(e).__name__
        if attempt == 0:
            time.sleep(0.6)
    return site["key"], False, note, int((time.time() - t0) * 1000)


def load_sources():
    with open(SRC, "r", encoding="utf-8") as f:
        data = json.load(f)
    sites = data["sites"] if isinstance(data, dict) else data
    out, seen_api, seen_key = [], set(), set()
    for s in sites:
        if s.get("disabled"):
            continue
        api = (s.get("api") or "").strip()
        if not api or api in seen_api:
            continue
        key = s.get("key") or api
        base, n = key, 1
        while key in seen_key:
            n += 1
            key = f"{base}_{n}"
        seen_key.add(key)
        seen_api.add(api)
        item = dict(s)
        item["key"] = key
        item["api"] = api
        item["type"] = int(s.get("type", 1))
        item.setdefault("name", key)
        out.append(item)
    return out


def main():
    sites = load_sources()
    print(f"载入 {len(sites)} 个源，开始探活（{WORKERS} 并发，超时 {TIMEOUT}s）")

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for key, ok, note, cost in pool.map(probe, sites):
            results[key] = (ok, note, cost)

    alive = [s for s in sites if results[s["key"]][0]]
    dead = [s for s in sites if not results[s["key"]][0]]

    order = {s["key"]: i for i, s in enumerate(sites)}

    def sort_key(s):
        cat = classify(s)
        return (CAT_ORDER.get(cat, 99), order.get(s["key"], 9999))

    alive.sort(key=sort_key)

    cfg_sites = []
    for s in alive:
        cat = classify(s)
        cfg_sites.append({
            "key": s["key"],
            "name": f"{CAT_EMOJI[cat]}{cat}｜{s['name']}",
            "type": s["type"],
            "api": s["api"],
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 1 if s["type"] in (0, 1) else 0,
        })

    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    config = {
        "name": "自用聚合接口",
        "version": now,
        "notice": "自动构建：仅收录本次探活通过的源；仅供个人学习测试，内容版权归各站方所有",
        "sites": cfg_sites,
    }

    os.makedirs(DIST, exist_ok=True)
    with open(os.path.join(DIST, "tvbox.json"), "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    # 单行版，便于部分客户端/短链使用
    with open(os.path.join(DIST, "tvbox.min.json"), "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, separators=(",", ":"))

    total = len(sites)
    lines = [
        f"# 构建报告 {now}",
        "",
        f"- 源总数：{total}",
        f"- 存活：{len(alive)}",
        f"- 失效：{len(dead)}",
        "",
        "## 失效清单",
        "",
    ]
    for s in dead:
        lines.append(f"- `{s['key']}` {s['name']}（{results[s['key']][1]}）")
    with open(os.path.join(DIST, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"存活 {len(alive)} / {total}，已写出 dist/tvbox.json")
    if not alive:
        print("全部失效，判定为网络异常，退出码 1")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

