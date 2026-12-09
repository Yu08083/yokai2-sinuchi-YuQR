#!/usr/bin/env python3
"""Busters.md を読み、busters_catalog.json を作る。

    python ywb_import.py
"""
from __future__ import annotations

import json
import os
import re
import unicodedata

DOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Busters.md")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "busters", "busters_catalog.json")


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def md_rows(lines, start):
    """`| ... |` の表を (header, rows) で返す。start はヘッダ行の位置。"""
    header = cells(lines[start])
    rows = []
    i = start + 2
    while i < len(lines) and lines[i].lstrip().startswith("|"):
        rows.append(cells(lines[i]))
        i += 1
    return header, rows


def main():
    text = open(DOC, encoding="utf-8").read()
    lines = text.splitlines()

    items, yokai, bosses, flags = [], [], [], []
    seen_items, seen_yokai = set(), set()
    category = ""
    i = 0
    section = ""

    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            section = line[3:].strip()
        elif line.startswith("### "):
            category = line[4:].strip()

        # アイテム: TSVブロック
        if section.startswith("1.") and line.strip() == "```tsv":
            j = i + 1
            header = lines[j].split("\t")
            j += 1
            while j < len(lines) and not lines[j].startswith("```"):
                parts = lines[j].split("\t")
                if len(parts) >= 5 and parts[0].startswith("0x"):
                    ident = int(parts[0], 16)
                    if ident not in seen_items:
                        seen_items.add(ident)
                        qty99 = parts[4].startswith("可")
                        items.append({
                            "id": f"0x{ident:08X}",
                            "name": parts[1],
                            "stack": parts[2],
                            "kind": parts[3],
                            "qty99": qty99,
                            "category": re.sub(r"\s*\d+件$", "", category),
                            "note": parts[5] if len(parts) > 5 else "",
                        })
                j += 1
            i = j
            continue

        # 妖怪: パラメータID の表
        if section.startswith("2.") and line.startswith("| パラメータID |"):
            header, rows = md_rows(lines, i)
            for r in rows:
                if len(r) < 16 or not r[0].startswith("0x"):
                    continue
                ident = int(r[0], 16)
                if ident in seen_yokai:
                    continue
                seen_yokai.add(ident)
                yokai.append({
                    "id": f"0x{ident:08X}",
                    "name": r[1],
                    "base": r[2],
                    "dex": int(r[3]) if r[3].isdigit() else None,
                    "category": r[4],
                    "stats": {
                        "HP": r[5], "ちから": r[6], "ようりょく": r[7], "まもり": r[8],
                        "HP99": r[9], "ちから99": r[10], "ようりょく99": r[11],
                        "まもり99": r[12], "すばやさ": r[13], "気質": r[14], "性格表": r[15],
                    },
                    "row": r[16] if len(r) > 16 else "",
                })
            i += 1
            continue

        # 図鑑
        if section.startswith("3.") and line.startswith("| 図鑑番号 |"):
            header, rows = md_rows(lines, i)
            for r in rows:
                if len(r) < 6 or not r[0].isdigit():
                    continue
                bosses.append({
                    "dex": int(r[0]), "name": r[1], "category": r[2],
                    "param": r[3], "base": r[4], "row": r[5],
                })
            i += 1
            continue

        # フラグ
        if section.startswith("4.") and line.startswith("| 名前候補 |"):
            header, rows = md_rows(lines, i)
            for r in rows:
                if len(r) < 7 or not r[1].startswith("0x"):
                    continue
                flags.append({
                    "name": r[0], "hash": r[1], "group": r[2], "bit": r[3],
                    "compare": r[4], "row": r[5], "name_source": r[6],
                })
            i += 1
            continue

        i += 1

    # ミッションが参照するフラグ（月兎組・ボス戦・解放関連）
    flag_refs = []
    for i, line in enumerate(lines):
        if line.startswith("| ミッション番号 |"):
            header, rows = md_rows(lines, i)
            for r in rows:
                if len(r) < 8 or not r[0].isdigit() or not r[4].startswith("0x"):
                    continue
                flag_refs.append({
                    "mission": int(r[0]), "mission_name": r[1], "mission_id": r[2],
                    "field": r[3], "hash": r[4], "group": r[5],
                    "index": r[6], "row": r[7],
                })
            break

    # 名前の重複に備えてファイル名を一意にする
    def unique_files(rows, key):
        used = {}
        for row in rows:
            base = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", row[key]).strip().rstrip(".") or "payload"
            used[base] = used.get(base, 0) + 1
            row["file"] = base if used[base] == 1 else f"{base}_{row['id'][2:]}"

    unique_files(items, "name")
    unique_files(yokai, "name")

    data = {
        "game": "妖怪ウォッチバスターズ 赤猫団 Ver.2.3（月兎組）",
        "source": "Busters.md",
        "items": items,
        "yokai": yokai,
        "bosses": bosses,
        "flags": flags,
        "flag_refs": flag_refs,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"items={len(items)} yokai={len(yokai)} bosses={len(bosses)} flags={len(flags)}")
    print("qty99:", sum(1 for x in items if x["qty99"]), "qty1:", sum(1 for x in items if not x["qty99"]))
    print("yokai normal:", sum(1 for x in yokai if str(x["category"]).startswith("通常図鑑")),
          "boss-cat:", sum(1 for x in yokai if "ボス" in str(x["category"])))
    print("flags named:", sum(1 for x in flags if x["name"] != "不明"))
    print("flag refs:", len(flag_refs), "group0:", sum(1 for x in flag_refs if x["group"] == "0"))


if __name__ == "__main__":
    main()
