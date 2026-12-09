"""バスターズ版のカタログ読み込み。

`busters_catalog.json` があればそれを読み、無ければ PoC で確認済みの2件だけ返す。
Busters.md から全件を作る処理は別途 `ywb_import.py`（今後）で行う。
"""
from __future__ import annotations

import json
import os
import re
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(BASE, "busters", "busters_catalog.json")
TROPHIES = os.path.join(BASE, "busters", "trophies.json")

RANKS = {0: "ブロンズ", 1: "シルバー", 2: "ゴールド"}

DEFAULT_ITEM_ID = 0xC96C4451
DEFAULT_YOKAI_ID = 0xA3A68AA8

SAMPLES = {
    "game": "妖怪ウォッチバスターズ 赤猫団 v2.3（月兎組）",
    "items": [{
        "id": "0xC96C4451", "name": "チョコボー", "stack": 99,
        "kind": "I0", "category": "food", "qty99": True,
    }],
    "yokai": [{
        "id": "0xA3A68AA8", "name": "ジバニャン", "dex": 135,
        "base": "", "category": "A", "stats": None,
    }],
    "bosses": [],
    "flags": [],
}


def flag_label(name: str) -> str:
    """内部名（ev01_0100 など）を画面用の名前にする。"""
    name = str(name or "")
    m = re.match(r"ev(\d+)_(\d+)$", name)
    if m:
        return f"第{int(m.group(1))}話 イベント {m.group(2)}"
    m = re.match(r"hlp_(\d+)$", name)
    if m:
        return f"ヘルプ {int(m.group(1))}"
    m = re.match(r"notebook_bonus_coop_(\d+)$", name)
    if m:
        return f"手帳ボーナス（協力）{int(m.group(1))}"
    m = re.match(r"notebook_bonus_pass_(\d+)$", name)
    if m:
        return f"手帳ボーナス（すれちがい）{int(m.group(1))}"
    if name == "get_y133800":
        return "ふぶきちゃん入手"
    if name == "souvenir_10":
        return "おみやげ 10"
    m = re.match(r"(tmp_[a-z0-9_]+)$", name)
    if m:
        return f"一時フラグ {name}"
    return name


def norm(text: str) -> str:
    return unicodedata.normalize("NFKC", str(text or "")).strip().lower()


def as_int(value, default: int | None = None):
    if value is None or value == "":
        return default
    if isinstance(value, int):
        return value
    try:
        return int(str(value), 0)
    except ValueError:
        return default


def load(path: str | None = None) -> dict:
    path = path or CATALOG
    data = json.loads(open(path, encoding="utf-8").read()) if os.path.exists(path) else json.loads(json.dumps(SAMPLES))
    data.setdefault("items", [])
    data.setdefault("yokai", [])
    data.setdefault("bosses", [])
    data.setdefault("flags", [])
    data.setdefault("flag_refs", [])
    for item in data["items"]:
        item["id_int"] = as_int(item.get("id"))
    for row in data["yokai"]:
        row["id_int"] = as_int(row.get("id"))
    for row in data["bosses"]:
        row["dex_int"] = as_int(row.get("dex"))
    for flag in data["flags"]:
        flag["hash_int"] = as_int(flag.get("hash"))
        flag["label"] = flag_label(flag.get("name"))
    for ref in data["flag_refs"]:
        ref["hash_int"] = as_int(ref.get("hash"))
        ref["label"] = ref.get("mission_name", "")

    data["trophies"] = []
    if os.path.exists(TROPHIES):
        rows = json.loads(open(TROPHIES, encoding="utf-8").read()).get("trophies", [])
        for row in rows:
            row["hash_int"] = as_int(row.get("hash"))
            row["rank_label"] = RANKS.get(row.get("rank"), "")
            data["trophies"].append(row)
    return data


def item_qty(item: dict) -> int:
    if item.get("qty99"):
        return 99
    stack = as_int(item.get("stack"), 1) or 1
    return min(stack, 99)


def item_matches(item: dict, query: str) -> bool:
    q = norm(query)
    if not q:
        return True
    return q in norm(item.get("name")) or q.lstrip("0x") in f"{item['id_int']:08x}"


def yokai_matches(row: dict, query: str) -> bool:
    q = norm(query)
    if not q:
        return True
    if q in norm(row.get("name")):
        return True
    if q.isdigit() and row.get("dex") is not None and int(q) == int(row["dex"]):
        return True
    return q.lstrip("0x") in f"{row['id_int']:08x}"
