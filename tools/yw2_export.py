#!/usr/bin/env python3
"""一括出力: 妖怪QR(図鑑込) → <out>/yokai/、アイテムQR → <out>/item/

画像は可逆WebP（メタ情報なし）。

  python yw2_export.py --kind both
  python yw2_export.py --kind yokai --out D:\\qr
"""
import argparse
import os
import sys
from pathlib import Path
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import yw2gui as G   # noqa: E402
import yw2tool as T  # noqa: E402


def names_dedup(items, key_name):
    """同名は ID を足して一意にする。"""
    used, out = set(), []
    for r, nm, suffix in items:
        fn = G.safe_filename(nm)
        if fn in used:
            fn = f"{fn}_{suffix:08x}"
        used.add(fn)
        out.append((r, fn))
    return out


def export_yokai(rom_rows, names, playable, b, owner, out, fixed_iv=False,
                 compress=False, log=print):
    d = os.path.join(out, "yokai")
    os.makedirs(d, exist_ok=True)
    used = set()
    total, ok, err = len(playable), 0, 0
    for i, r in enumerate(playable, 1):
        dex = r["dex"]
        dx = ((dex, 1),) if 1 <= dex <= 511 else ()
        nm = names.get(r["id"], f"{r['id']:08x}")
        fn = G.safe_filename(nm)
        if fn in used:
            fn = f"{fn}_{r['id']:08x}"
        used.add(fn)
        try:
            G.generate(b, r["id"], None, 1, os.path.join(d, fn + ".webp"),
                       n_owner=owner, dex=dx,
                       qr_version=None if compress else (19 if dx else 18),
                       save_opts=G.WEBP_OPTS,
                       fixed_iv=fixed_iv, compress=compress)
            ok += 1
        except Exception as e:  # noqa: BLE001
            err += 1
            log(f"  NG {fn}: {e!r}")
        if i % 25 == 0 or i == total:
            log(f"  yokai {i}/{total}")
    return ok, err


def export_bosses(bosses, b, owner, out, compress=False, log=print):
    """ボスは図鑑登録のみ。1体1枚を boss_dex/ に可逆WebPで出す。"""
    d = os.path.join(out, "boss_dex")
    os.makedirs(d, exist_ok=True)
    for old in (*Path(d).glob("*.png"), *Path(d).glob("*.webp")):
        old.unlink()
    used = set()
    total, ok, err = len(bosses), 0, 0
    for i, bz in enumerate(bosses, 1):
        fn = G.safe_filename(bz["name"])
        if fn in used:
            fn = f"{fn}_{bz['dex']}"
        used.add(fn)
        try:
            G.generate(b, None, None, 1, os.path.join(d, fn + ".webp"),
                       n_owner=owner, dex=((bz["dex"], 1),),
                       save_opts=G.WEBP_OPTS, compress=compress)
            ok += 1
        except Exception as e:  # noqa: BLE001
            err += 1
            log(f"  NG {fn}: {e!r}")
        if i % 10 == 0 or i == total:
            log(f"  boss {i}/{total}")
    return ok, err


def export_items(items, b, owner, out, compress=False, log=print):
    d = os.path.join(out, "item")
    os.makedirs(d, exist_ok=True)
    jobs = names_dedup([(iid, v["name"], iid) for iid, v in sorted(items.items())], None)
    total, ok, err = len(jobs), 0, 0
    for i, (iid, fn) in enumerate(jobs, 1):
        try:
            G.generate(b, None, iid, 1, os.path.join(d, fn + ".webp"),
                       n_owner=owner, qr_version=None if compress else 18,
                       save_opts=G.WEBP_OPTS, compress=compress)
            ok += 1
        except Exception as e:  # noqa: BLE001
            err += 1
            log(f"  NG {fn}: {e!r}")
        if i % 50 == 0 or i == total:
            log(f"  item {i}/{total}")
    return ok, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="both", choices=["yokai", "item", "boss", "both"])
    ap.add_argument("--out", default=os.path.dirname(T.DEFAULT_GENERATOR))
    ap.add_argument("--b", default="0x1657AFF4")
    ap.add_argument("--owner", default=None, help="省略時は B のずれに追従")
    ap.add_argument("--fixed-iv", action="store_true",
                    help="個体値を固定 (16/8/8/8/8、乱数は進めない)")
    ap.add_argument("--compress", action="store_true",
                    help="LZ10圧縮で小さいQR（v16中心）を出す")
    a = ap.parse_args()

    b = int(a.b, 0)
    owner = int(a.owner, 0) if a.owner else None
    rom = T.Rom(T.DEFAULT_ROM)
    rows = rom.params()
    names = T.load_yokai_names(T.DEFAULT_YOKAI_DOC)
    T.PLAYABLE.update(T.load_playable(T.DEFAULT_YOKAI_DOC))
    playable = T.select(rows)
    items = T.load_items(T.DEFAULT_ITEM_DOC)
    bosses = T.load_bosses(T.DEFAULT_YOKAI_DOC)

    owner_label = f"{owner:#x}" if owner is not None else "auto"
    print(f"out={a.out}  b={b:#x}  owner={owner_label}  "
          f"yokai={len(playable)}  item={len(items)}  boss={len(bosses)}")
    t0 = time.time()
    if a.kind in ("yokai", "both"):
        ok, err = export_yokai(rows, names, playable, b, owner, a.out, a.fixed_iv,
                               a.compress)
        print(f"yokai: {ok} ok / {err} err" + ("  (fixed IV)" if a.fixed_iv else ""))
    if a.kind in ("item", "both"):
        ok, err = export_items(items, b, owner, a.out, a.compress)
        print(f"item : {ok} ok / {err} err")
    if a.kind in ("boss", "both"):
        ok, err = export_bosses(bosses, b, owner, a.out, a.compress)
        print(f"boss : {ok} ok / {err} err  (boss_dex/)")
    print(f"done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
