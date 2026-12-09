#!/usr/bin/env python3
"""バスターズ版の一括出力。

`busters_catalog.json` の内容を、Old 3DS / New 3DS ぶんまとめてWebPにする。

    python ywb_export.py --out busters/qr
    python ywb_export.py --out busters/qr --layout old3ds
"""
from __future__ import annotations

import argparse
import os
import re

import ywb_data as D
import ywb_qr as Q

WEBP = Q.WEBP_OPTS


def safe_filename(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", name).strip().rstrip(".")
    return s or "payload"


def is_normal_yokai(row: dict) -> bool:
    return str(row.get("category", "")).startswith("通常図鑑")


def is_boss(row: dict) -> bool:
    return "ボス" in str(row.get("category", ""))


def boss_file(row: dict) -> str:
    return f"{int(row['dex']):03d}_{safe_filename(row.get('name', ''))}"


def unique_flag_refs(data: dict):
    seen = {}
    for flag in data.get("flags", []):
        if flag.get("group") == "0" and flag.get("name") not in (None, "", "不明"):
            seen.setdefault(int(flag["hash"], 16), flag)
    for ref in data.get("flag_refs", []):
        if ref.get("group") != "0":
            continue
        seen.setdefault(int(ref["hash"], 16), ref)
    return seen


def export_all(out_dir: str, data: dict | None = None,
               routes=("normal", "tekki"), layouts=("old3ds", "new3ds"),
               progress=None) -> dict:
    data = data or D.load()
    counts = {}
    for route in routes:
      for layout_key in layouts:
        layout = Q.ROUTE_LAYOUTS[route][layout_key]
        tag = f"{route}/{layout_key}"
        for group in ("item", "yokai", "boss_dex", "flags", "trophy"):
            os.makedirs(os.path.join(out_dir, route, layout_key, group), exist_ok=True)

        for item in data["items"]:
            qty = 99 if item.get("qty99") else 1
            name = item.get("file") or safe_filename(item.get("name", f"{item['id_int']:#010x}"))
            img = Q.render(layout, item_id=item["id_int"], item_qty=qty, yokai_id=None)
            img.save(os.path.join(out_dir, route, layout_key, "item", name + ".webp"), **WEBP)
            counts[f"{tag}/item"] = counts.get(f"{tag}/item", 0) + 1

        normal = [row for row in data["yokai"] if is_normal_yokai(row)]
        for row in normal:
            name = row.get("file") or safe_filename(row.get("name", f"{row['id_int']:#010x}"))
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=row["id_int"])
            img.save(os.path.join(out_dir, route, layout_key, "yokai", name + ".webp"), **WEBP)
            counts[f"{tag}/yokai"] = counts.get(f"{tag}/yokai", 0) + 1

        bosses = [row for row in data.get("bosses", []) if is_boss(row)]
        for row in bosses:
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None,
                           calls=Q.dex_calls(int(row["dex"])))
            img.save(os.path.join(out_dir, route, layout_key, "boss_dex", boss_file(row) + ".webp"),
                     **WEBP)
            counts[f"{tag}/boss_dex"] = counts.get(f"{tag}/boss_dex", 0) + 1

        refs = unique_flag_refs(data)
        for h in refs:
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None,
                           calls=Q.flag_calls([(h, 1)]))
            img.save(os.path.join(out_dir, route, layout_key, "flags", f"{h:08X}.webp"), **WEBP)
            counts[f"{tag}/flags"] = counts.get(f"{tag}/flags", 0) + 1

        trophies = data.get("trophies", [])
        for t in trophies:
            name = f"{t['no']:02d}_{safe_filename(t['name'])}"
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None,
                           calls=Q.trophy_calls([t["hash_int"]]))
            img.save(os.path.join(out_dir, route, layout_key, "trophy", name + ".webp"), **WEBP)
            counts[f"{tag}/trophy"] = counts.get(f"{tag}/trophy", 0) + 1
        for index in range(0, len(trophies), 6):
            chunk = trophies[index:index + 6]
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None,
                           calls=Q.trophy_calls([t["hash_int"] for t in chunk]))
            name = f"まとめて_{index // 6 + 1:02d}"
            img.save(os.path.join(out_dir, route, layout_key, "trophy", name + ".webp"), **WEBP)
            counts[f"{tag}/trophy_all"] = counts.get(f"{tag}/trophy_all", 0) + 1
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description="バスターズ版 一括出力")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "busters", "qr"))
    ap.add_argument("--layout", choices=("old3ds", "new3ds", "both"), default="both")
    ap.add_argument("--route", choices=("normal", "tekki", "both"), default="both")
    a = ap.parse_args(argv)
    layouts = ("old3ds", "new3ds") if a.layout == "both" else (a.layout,)
    routes = ("normal", "tekki") if a.route == "both" else (a.route,)
    counts = export_all(a.out, D.load(), routes, layouts)
    print(f"out={a.out}")
    for key in sorted(counts):
        print(f"  {key}: {counts[key]}")
    return counts


if __name__ == "__main__":
    main()
