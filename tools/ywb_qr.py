#!/usr/bin/env python3
"""妖怪ウォッチバスターズ 赤猫団 v2.3（月兎組）QRペイロード生成。

ルート（場面）ごとに B とヒープの形が変わる。

  normal : B=0x32648924（従来の手順）。本体を P にそのまま置く。
  tekki  : B=0x326D4924（鉄鬼ルート＋マムシ操作）。
           LZ10 で圧縮し、B+0x400 に展開してから実行する。
"""
from __future__ import annotations

import argparse
import os
import struct
from dataclasses import dataclass

import qrcode
import qrcode.base
import qrcode.util
from PIL import Image
from qrcode.constants import ERROR_CORRECT_L
from qrcode.util import BitBuffer, create_bytes

# ---------------------------------------------------------------------------
# ルート（場面）ごとの配置
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Route:
    key: str
    label: str
    b: int
    n_cap: int
    compressed: bool


ROUTES = {
    "normal": Route("normal", "通常", 0x32648924, 0x458, False),
    "tekki": Route("tekki", "鉄鬼軍", 0x326D4924, 0x1058, True),
}

B = P = N = H0 = 0
N_CAP = 0
NEXT_BLOCK_ADDR = 0
DST = OUT_SIZE = 0
ROUTE = ROUTES["tekki"]
N_FLAGS = 0x04070000


def apply_route(route) -> "Route":
    """ルートを切り替えて、その配置の定数をモジュール変数へ反映する。"""
    global ROUTE, B, P, N, H0, N_CAP, NEXT_BLOCK_ADDR, DST, OUT_SIZE
    r = ROUTES[route] if isinstance(route, str) else route
    ROUTE = r
    B = r.b
    P = B + 0x40
    N = B + 0x997B4
    H0 = B - 0x1C0628
    N_CAP = r.n_cap
    NEXT_BLOCK_ADDR = N + 0x28 + N_CAP
    DST = B + 0x400
    OUT_SIZE = B + 0x3FC
    return r


apply_route("tekki")


@dataclass(frozen=True)
class Layout:
    key: str
    label: str
    route: str
    field_entry: int
    exit_r8: int
    output: str

    @property
    def target_ref(self) -> int:
        return self.field_entry + 0x14


def layouts_for(route: str) -> dict:
    return {
        "old3ds": Layout("old3ds", "Old 3DS", route,
                         field_entry=0x08E42A9C,
                         exit_r8=0x08E42A88,
                         output="ywb_qr_poc.png"),
        "new3ds": Layout("new3ds", "New 3DS", route,
                         field_entry=0x0CA42A9C,
                         exit_r8=0x0CA42A88,
                         output="ywb_qr_poc_new3ds.png"),
    }


LAYOUTS = layouts_for("tekki")
ROUTE_LAYOUTS = {key: layouts_for(key) for key in ROUTES}


def custom_layout(field_entry: int, route: str = "tekki") -> Layout:
    return Layout("custom", "カスタム", route, field_entry, field_entry - 0x14,
                  "ywb_custom.png")


DEFAULT_ITEM_ID = 0xC96C4451
DEFAULT_ITEM_QTY = 1
DEFAULT_YOKAI_ID = 0xA3A68AA8

ITEM_ID = DEFAULT_ITEM_ID
ITEM_QTY = DEFAULT_ITEM_QTY
YOKAI_PARAM_ID = DEFAULT_YOKAI_ID

DEV = 0x006B8A60

PIVOT = 0x0011E5A8
POP_R0_TO_R3_R10_PC = 0x0019F1C0
POP_LR_PC = 0x0011E5C0
STR_R0_R1 = 0x0010AF40
LDR_R0_R1_PLUS4 = 0x0055CEB8
ADD18 = 0x0013B724
POP_R1_PC = 0x003005EC
POP_R0_PC = 0x00112234
FREE_BLOCK_FUNC = 0x0013F9E4
DECOMPRESS_FUNC = 0x0016734C
CREATE_YOKAI_FUNC = 0x003747E8
RET_LR = 0x0056FE20
ADD_ITEM_FUNC = 0x003C7144

DEX_MET_FUNC = 0x00371D00
DEX_COMP_FUNC = 0x00371FE8
DEX_THIRD_FUNC = 0x00371D90
FLAG_SET_FUNC = 0x00371730
FLAG_BYTE_FUNC = 0x0037189C
TROPHY_SET_FUNC = 0x00372534

EXIT_SP = 0x0FFFFEB8
EXIT_PC = 0x0012AD08
EXIT_R10 = 0x006B9028
EXIT_R11 = 0x006B8B5C

PREFIX_LEN = 0x1B
BASE_OBJ_LEN = 0x1D0
CALL_SIZE = 0x58
STAGE1_OBJ_LEN = 0x60
STAGE1_BLOB_OFF = 0x60
DST = B + 0x400
OUT_SIZE = B + 0x3FC

INITIAL_STACK_OFF = 0x078
EXIT_CTX_OFF = 0x120
YOKAI_CTX_OFF = 0x160
FREE_CTX_OFF = 0x178
FREE_STACK_OFF = 0x1B8

DEFAULT_QR_VERSION = 16
QR_ECC = ERROR_CORRECT_L
QR_MASK = 1

SCALE = 8
CANVAS = 1280
BORDER = 4

WEBP_OPTS = dict(format="WEBP", lossless=True, quality=100, method=4)


def p32(buf, off, val):
    struct.pack_into("<I", buf, off, val)


def build_fake_object(layout: Layout, base: int, item_id, item_qty, yokai_id,
                      calls=(), crash_probe: bool = False):
    calls = list(calls)
    obj_len = BASE_OBJ_LEN + CALL_SIZE * len(calls)
    b = bytearray(obj_len)
    object_addr = base
    exit_r9_slot_addr = object_addr + EXIT_CTX_OFF + 0x24

    p32(b, 0x00, object_addr + 0x20)
    p32(b, 0x14, 1)
    for off in range(0x20, 0x78, 4):
        p32(b, off, RET_LR)
    p32(b, 0x34, object_addr + INITIAL_STACK_OFF)
    p32(b, 0x3C, POP_R0_TO_R3_R10_PC)
    p32(b, 0x40, PIVOT)

    p32(b, INITIAL_STACK_OFF + 0x14, POP_LR_PC)
    p32(b, INITIAL_STACK_OFF + 0x18, POP_R1_PC)
    p32(b, INITIAL_STACK_OFF + 0x1C, POP_R1_PC)

    p32(b, INITIAL_STACK_OFF + 0x20, layout.field_entry)
    p32(b, INITIAL_STACK_OFF + 0x24, LDR_R0_R1_PLUS4)
    p32(b, INITIAL_STACK_OFF + 0x28, ADD18)
    p32(b, INITIAL_STACK_OFF + 0x2C, ADD18)
    p32(b, INITIAL_STACK_OFF + 0x30, layout.target_ref)
    p32(b, INITIAL_STACK_OFF + 0x34, STR_R0_R1)
    p32(b, INITIAL_STACK_OFF + 0x38, exit_r9_slot_addr)
    p32(b, INITIAL_STACK_OFF + 0x3C, STR_R0_R1)
    p32(b, INITIAL_STACK_OFF + 0x44, POP_R0_TO_R3_R10_PC)

    p32(b, INITIAL_STACK_OFF + 0x48, DEV)
    p32(b, INITIAL_STACK_OFF + 0x4C, N)
    p32(b, INITIAL_STACK_OFF + 0x5C, POP_LR_PC)
    p32(b, INITIAL_STACK_OFF + 0x60, POP_R1_PC)
    p32(b, INITIAL_STACK_OFF + 0x64, STR_R0_R1)

    p32(b, INITIAL_STACK_OFF + 0x68, 0)
    p32(b, INITIAL_STACK_OFF + 0x6C, POP_R0_PC)
    p32(b, INITIAL_STACK_OFF + 0x70, object_addr + FREE_CTX_OFF)
    p32(b, INITIAL_STACK_OFF + 0x74, PIVOT)

    first_extra = object_addr + (BASE_OBJ_LEN if calls else EXIT_CTX_OFF)
    p32(b, 0x100, first_extra)
    p32(b, 0x114, PIVOT)

    p32(b, EXIT_CTX_OFF + 0x00, item_id or 0)
    p32(b, EXIT_CTX_OFF + 0x04, item_qty)
    p32(b, EXIT_CTX_OFF + 0x20, layout.exit_r8)
    p32(b, EXIT_CTX_OFF + 0x28, EXIT_R10)
    p32(b, EXIT_CTX_OFF + 0x2C, EXIT_R11)
    p32(b, EXIT_CTX_OFF + 0x34, object_addr + 0x1D0 if crash_probe else EXIT_SP)
    p32(b, EXIT_CTX_OFF + 0x38, EXIT_PC)
    p32(b, EXIT_CTX_OFF + 0x3C, 0 if crash_probe else
        (ADD_ITEM_FUNC if item_id is not None else EXIT_PC))

    if yokai_id is not None:
        p32(b, YOKAI_CTX_OFF + 0x08, yokai_id)
        p32(b, YOKAI_CTX_OFF + 0x34, object_addr + 0x100)
        p32(b, YOKAI_CTX_OFF + 0x38, POP_R0_TO_R3_R10_PC)
        p32(b, YOKAI_CTX_OFF + 0x3C, CREATE_YOKAI_FUNC)

    p32(b, FREE_CTX_OFF + 0x00, DEV)
    p32(b, FREE_CTX_OFF + 0x04, N)
    p32(b, FREE_CTX_OFF + 0x34, object_addr + FREE_STACK_OFF)
    p32(b, FREE_CTX_OFF + 0x38, POP_R0_TO_R3_R10_PC)
    p32(b, FREE_CTX_OFF + 0x3C, FREE_BLOCK_FUNC)

    p32(b, FREE_STACK_OFF + 0x00,
        object_addr + (YOKAI_CTX_OFF if yokai_id is not None else BASE_OBJ_LEN)
        if calls else object_addr + (YOKAI_CTX_OFF if yokai_id is not None else EXIT_CTX_OFF))
    p32(b, FREE_STACK_OFF + 0x14, PIVOT)

    for index, (func, args) in enumerate(calls):
        ctx = BASE_OBJ_LEN + CALL_SIZE * index
        frame = ctx + 0x40
        next_ctx = (object_addr + BASE_OBJ_LEN + CALL_SIZE * (index + 1)
                    if index + 1 < len(calls) else object_addr + EXIT_CTX_OFF)
        for k, value in enumerate(args):
            p32(b, ctx + 0x04 * k, value)
        p32(b, ctx + 0x34, object_addr + frame)
        p32(b, ctx + 0x38, POP_R0_TO_R3_R10_PC)
        p32(b, ctx + 0x3C, func)
        p32(b, frame + 0x00, next_ctx)
        p32(b, frame + 0x14, PIVOT)

    return b


def build_fake_heap_header(layout: Layout):
    b = bytearray(40)
    p32(b, 0x00, 0)
    p32(b, 0x04, H0)
    p32(b, 0x08, NEXT_BLOCK_ADDR)
    p32(b, 0x18, N_CAP)
    p32(b, 0x1C, N_FLAGS)
    p32(b, 0x20, P)
    p32(b, 0x24, layout.target_ref - 0x20)
    return b


def lz10_compress(data: bytes) -> bytes:
    out = bytearray()
    flags = 0
    flag_count = 0
    tokens = bytearray()
    i = 0
    n = len(data)
    while i < n:
        best_len = 0
        best_disp = 0
        start = max(0, i - 4096)
        for j in range(i - 1, start - 1, -1):
            if data[j] != data[i]:
                continue
            length = 0
            while (length < 18 and i + length < n
                   and data[j + length] == data[i + length]):
                length += 1
            if length > best_len:
                best_len = length
                best_disp = i - j
                if length == 18:
                    break
        if best_len >= 3:
            flags |= 0x80 >> flag_count
            disp = best_disp - 1
            tokens.append(((best_len - 3) << 4) | (disp >> 8))
            tokens.append(disp & 0xFF)
            i += best_len
        else:
            tokens.append(data[i])
            i += 1
        flag_count += 1
        if flag_count == 8:
            out.append(flags)
            out.extend(tokens)
            flags = 0
            flag_count = 0
            tokens.clear()
    if flag_count:
        out.append(flags)
        out.extend(tokens)
    return bytes(out)


def build_compressed_blob(stage2: bytes) -> bytes:
    return struct.pack("<I", (len(stage2) << 3) | 1) + lz10_compress(stage2)


def build_stage1(stack_addr: int) -> bytes:
    b = bytearray(STAGE1_OBJ_LEN)
    p32(b, 0x00, P + 0x20)
    p32(b, 0x14, 1)
    for off in range(0x20, STAGE1_OBJ_LEN, 4):
        p32(b, off, RET_LR)
    p32(b, 0x34, stack_addr)
    p32(b, 0x38, POP_R0_TO_R3_R10_PC)
    p32(b, 0x3C, POP_R0_TO_R3_R10_PC)
    p32(b, 0x40, PIVOT)
    return b


def build_first_segment(layout: Layout, item_id, item_qty, yokai_id, calls=(),
                        crash_probe=False):
    if not ROUTE.compressed:
        # 従来の手順: PREFIX の後ろに本体をそのまま置く。
        obj = build_fake_object(layout, P, item_id, item_qty, yokai_id, calls, crash_probe)
        return bytearray(b"\xEC" * PREFIX_LEN) + obj
    stage2 = build_fake_object(layout, DST, item_id, item_qty, yokai_id, calls, crash_probe)
    blob = build_compressed_blob(stage2)

    stage1_off = PREFIX_LEN
    blob_off = stage1_off + STAGE1_OBJ_LEN
    blob_end = blob_off + len(blob)
    stack_off = blob_end + 0x24
    while (B + 37 + stack_off) & 3:
        stack_off += 1
    stack_addr = B + 37 + stack_off

    stage1 = build_stage1(stack_addr)
    first = bytearray(stack_off + 0x30)
    first[0:PREFIX_LEN] = b"\xEC" * PREFIX_LEN
    first[stage1_off:stage1_off + len(stage1)] = stage1
    first[blob_off:blob_off + len(blob)] = blob

    p32(first, stack_off + 0x00, DST)
    p32(first, stack_off + 0x04, OUT_SIZE)
    p32(first, stack_off + 0x08, (len(stage2) + 3) & ~3)
    p32(first, stack_off + 0x0C, P + STAGE1_BLOB_OFF)
    p32(first, stack_off + 0x10, 0)
    p32(first, stack_off + 0x14, DECOMPRESS_FUNC)
    p32(first, stack_off + 0x18, DST)
    p32(first, stack_off + 0x1C, 0)
    p32(first, stack_off + 0x20, 0)
    p32(first, stack_off + 0x24, 0)
    p32(first, stack_off + 0x28, 0)
    p32(first, stack_off + 0x2C, PIVOT)
    return first


def build_declared_lengths(total: int):
    remaining = total
    out = []
    while remaining > 65535:
        out.append(65535)
        remaining -= 65535
    out.append(remaining)
    return out


def build_bitstream(layout: Layout, item_id=DEFAULT_ITEM_ID, item_qty=DEFAULT_ITEM_QTY,
                    yokai_id=DEFAULT_YOKAI_ID, calls=(), crash_probe=False):
    if item_id is None and yokai_id is None and not calls and not crash_probe:
        raise ValueError("何も指定されていません")
    apply_route(layout.route)
    segment = build_first_segment(layout, item_id, item_qty, yokai_id, calls, crash_probe)
    bits = []

    def put(val, n):
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)

    put(0b0100, 4)
    put(len(segment), 16)
    for by in segment:
        put(by, 8)
    for count in build_declared_lengths(N - (B + 37) - len(segment)):
        put(0b0011, 4)
        put(0, 4)
        put(0, 4)
        put(0, 8)
        put(0b0100, 4)
        put(count, 16)
    put(0b0100, 4)
    put(40, 16)
    for by in build_fake_heap_header(layout):
        put(by, 8)
    put(0b0000, 4)
    while len(bits) % 8:
        bits.append(0)
    out = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8):
            v = (v << 1) | bits[i + j]
        out.append(v)
    return out


def capacity(version: int) -> int:
    return sum(block.data_count for block in qrcode.base.rs_blocks(version, QR_ECC))


def required_version(size: int) -> int:
    for version in range(DEFAULT_QR_VERSION, 41):
        if capacity(version) >= size:
            return version
    raise ValueError(f"{size}B は QR v40 にも収まりません")


def dex_calls(dex: int, met=True, comp=True, third=False):
    calls = []
    if met:
        calls.append((DEX_MET_FUNC, (dex, 0, 1)))
    if comp:
        calls.append((DEX_COMP_FUNC, (dex, 0, 1)))
    if third:
        calls.append((DEX_THIRD_FUNC, (dex, 0, 1)))
    return calls


def flag_calls(flags):
    return [(FLAG_SET_FUNC, (int(h), 0, int(v))) for h, v in flags]


def byte_flag_calls(flags):
    return [(FLAG_BYTE_FUNC, (int(h), 0, int(v) & 0xFF)) for h, v in flags]


def trophy_calls(ids):
    return [(TROPHY_SET_FUNC, (int(i), 0, 1)) for i in ids]


def render(layout: Layout, item_id=DEFAULT_ITEM_ID, item_qty=DEFAULT_ITEM_QTY,
           yokai_id=DEFAULT_YOKAI_ID, calls=(), scale=SCALE, canvas=CANVAS,
           border=BORDER, crash_probe=False):
    data = build_bitstream(layout, item_id, item_qty, yokai_id, calls, crash_probe)
    version = required_version(len(data))
    cap = capacity(version)
    i = 0
    while len(data) < cap:
        data.append(0xEC if i % 2 == 0 else 0x11)
        i += 1

    def custom_create_data(version_, error_correction, data_list):
        buf = BitBuffer()
        for by in data:
            buf.put(by, 8)
        return create_bytes(buf, qrcode.base.rs_blocks(version_, error_correction))

    qrcode.util.create_data = custom_create_data
    qr = qrcode.QRCode(version=version, error_correction=QR_ECC, box_size=1,
                       border=0, mask_pattern=QR_MASK)
    qr.make(fit=False)
    modules = qr.modules

    dim = (len(modules) + 2 * border) * scale
    small = Image.new("L", (len(modules) + 2 * border, len(modules) + 2 * border), 255)
    px = small.load()
    for y, row in enumerate(modules):
        for x, dark in enumerate(row):
            if dark:
                px[x + border, y + border] = 0
    img = Image.new("L", (canvas, canvas), 255)
    ox = (canvas - dim) // 2
    oy = (canvas - dim) // 2
    img.paste(small.resize((dim, dim), Image.NEAREST), (ox, oy))
    return img


def save(img: Image.Image, out: str, webp: bool = False):
    ext = os.path.splitext(out)[1].lower()
    if webp or ext == ".webp":
        img.save(out, **WEBP_OPTS)
    else:
        img.save(out)


def generate(out: str, layout: str = "old3ds", item_id=DEFAULT_ITEM_ID,
             item_qty=DEFAULT_ITEM_QTY, yokai_id=DEFAULT_YOKAI_ID,
             calls=(), webp: bool = False) -> str:
    lay = LAYOUTS[layout]
    img = render(lay, item_id, item_qty, yokai_id, calls)
    save(img, out, webp)
    return out


def parse_id(text: str):
    if text is None:
        return None, DEFAULT_ITEM_QTY
    text = text.strip()
    if text.lower() in ("none", "-", "0"):
        return None, 0
    ident, _, qty = text.partition(":")
    return int(ident, 0), int(qty, 0) if qty else DEFAULT_ITEM_QTY


def main(argv=None):
    ap = argparse.ArgumentParser(description="妖怪ウォッチバスターズ 赤猫団 v2.3 QR生成")
    ap.add_argument("--route", choices=tuple(ROUTES), default="tekki")
    ap.add_argument("--layout", choices=tuple(LAYOUTS), default="old3ds")
    ap.add_argument("--field-entry", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--item", default=hex(DEFAULT_ITEM_ID), help="ID[:数量] / none")
    ap.add_argument("--yokai", default=hex(DEFAULT_YOKAI_ID), help="パラメータID / none")
    ap.add_argument("--dex", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--dex-met", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--dex-comp", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--dex-third", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--flag", action="append", default=[])
    ap.add_argument("--flag-byte", action="append", default=[])
    ap.add_argument("--trophy", action="append", default=[])
    ap.add_argument("--crash-probe", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--webp", action="store_true")
    a = ap.parse_args(argv)

    item_id, qty = parse_id(a.item)
    yokai_id = None if a.yokai.strip().lower() in ("none", "-", "0") else int(a.yokai, 0)
    calls = []
    if a.dex is not None:
        calls += dex_calls(a.dex)
    if a.dex_met is not None:
        calls += dex_calls(a.dex_met, met=True, comp=False)
    if a.dex_comp is not None:
        calls += dex_calls(a.dex_comp, met=False, comp=True)
    if a.dex_third is not None:
        calls += dex_calls(a.dex_third, third=True)
    flags = []
    for text in a.flag:
        h, _, v = text.partition(":")
        flags.append((int(h, 0), int(v, 0) if v else 1))
    calls += flag_calls(flags)
    byte_flags = []
    for text in a.flag_byte:
        h, _, v = text.partition(":")
        byte_flags.append((int(h, 0), int(v, 0) if v else 1))
    calls += byte_flag_calls(byte_flags)
    calls += trophy_calls(int(x, 0) for x in a.trophy)

    route_layouts = ROUTE_LAYOUTS[a.route]
    out = a.out or f"ywb_{a.route}_{a.layout}.png"
    lay = (custom_layout(a.field_entry, a.route)
           if a.field_entry is not None else route_layouts[a.layout])
    img = render(lay, item_id, qty, yokai_id, calls, crash_probe=a.crash_probe)
    save(img, out, a.webp)
    bits = len(build_bitstream(lay, item_id, qty, yokai_id, calls, a.crash_probe))
    version = required_version(bits)
    print(f"{out}  {lay.key}  v{version}  {bits}/{capacity(version)}B  "
          f"item={item_id if item_id is None else f'{item_id:#010x}'}x{qty}  "
          f"yokai={yokai_id if yokai_id is None else f'{yokai_id:#010x}'}  "
          f"calls={len(calls)}  B={B:#010x}")
    return out


if __name__ == "__main__":
    main()
