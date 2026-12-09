#!/usr/bin/env python3
"""YW2 真打 v3.4.0 QR exploit payload: Wonder Nyank + Kingdom Bell.

The QR container is fixed at version 18 / ECC L, which gives 721 bytes and the
known-good payload already uses 703.  So the item call has to be added without
growing the object.  Two edits buy exactly the space it needs:

  * drop the [SCRATCH_ADDR+4] frame.  STORE_RESULT_RET is
        STR R0,[R4]; MOV R0,R5; POP {R4-R6,PC}
    and `MOV R0,R5` runs *before* the pop, so the popped R5 is dead.  That frame
    wrote only the popped R5, i.e. nothing observable.
  * spend the freed 6 words on the item call at the end of the ROP chain.

Net object size is unchanged: OBJ_LEN stays 0x244 and the bitstream stays 703
bytes, so the heap geometry around B should match the known-good payload.

Resulting stage order:

    restore pointers
      -> [optional] create yokai  (PIVOT YOKAI_CTX -> CREATE_YOKAI_FUNC)
      -> heap alloc for the view  (PIVOT ALLOC_CTX -> HEAP_ALLOC_FUNC)
      -> field restore + exit     (VIEW_CTX -> ROP chain)
      -> [optional] acquire item  (-> ACQUIRE_ITEM_FUNC)
      -> PIVOT EXIT_CTX

STORE_RESULT_RET selects the next PIVOT context via the callee's R5:
    YOKAI_CTX.r5 = ALLOC_CTX   -> create yokai, then heap alloc
    ALLOC_CTX.r5 = VIEW_CTX    -> heap alloc, then field restore

acquire_item is 0x00419DF0:
    r0 = item type id, r1 = quantity, returns handle in r0
It pushes {r0,r1,r4-r8,sb,sl,fp,lr} and subs sp, so it needs a real stack.  By
the time it runs, the view context, the alloc context, the frame list and the
P+0x00..0x5F pivot context are all spent, so it stacks down through them.
"""
import os
import struct
import sys

import qrcode
import qrcode.base
import qrcode.util
from PIL import Image
from qrcode.constants import ERROR_CORRECT_L
from qrcode.util import BitBuffer, create_bytes

# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------
BASE_B = 0x1657AFF4
HEAP_SHIFT = 0

if "--b" in sys.argv:
    HEAP_SHIFT = int(sys.argv[sys.argv.index("--b") + 1], 0) - BASE_B
    print(f"B override: {BASE_B + HEAP_SHIFT:#010x} (shift {HEAP_SHIFT:+#x})")

# Drop the item call to regenerate the byte-identical known-good payload.
INSERT_ITEM = "--no-item" not in sys.argv
# Drop the yokai call (the bell still runs, through the normal exit path).
INSERT_YOKAI = "--no-yokai" not in sys.argv
# アドレス測定用プローブ: 何も作らず、戻り先を 0 にして意図的に落とす。
# 落ちた瞬間の sp が「偽オブジェクト＋チェーン」の中を指すので、
#   B = sp - 0x40 - ROP_CHAIN_OFF - 4 * CHAIN_WORDS
# で作業バッファの実アドレスが分かる。
CRASH_PROBE = "--crash-probe" in sys.argv
# 圧縮モード: 本体を LZ10 で包んで QR を小さくする（v16 で読み取りやすくする）。
COMPRESS = "--compress" in sys.argv
if not INSERT_ITEM and not INSERT_YOKAI and not (
        "--flag-bit" in sys.argv or "--dex" in sys.argv or CRASH_PROBE):
    sys.exit("--no-item と --no-yokai だけでは何もしません（--flag-bit / --dex / --crash-probe が必要）")

KINGDOM_BELL_ID = 0x7C9F8822  # 王国の鈴 (key item pool I2)
BELL_QTY = 1
if "--item-id" in sys.argv:
    KINGDOM_BELL_ID = int(sys.argv[sys.argv.index("--item-id") + 1], 0)
if "--qty" in sys.argv:
    BELL_QTY = int(sys.argv[sys.argv.index("--qty") + 1], 0)

# 対戦フラグ（グローバルビット）:  --flag-bit 0x9AD:1  （複数指定可）
# 0x41083C のハッシュ解決は QR 文脈で辞書が壊れて落ちるので、ビット番号を直接書く。
FLAG_BITS: list[tuple[int, int]] = []
for _i, _a in enumerate(sys.argv):
    if _a == "--flag-bit" and _i + 1 < len(sys.argv):
        _k, _v = sys.argv[_i + 1].split(":")
        FLAG_BITS.append((int(_k, 0), int(_v, 0)))
    elif _a == "--flag":
        sys.exit("--flag は廃止しました。ビット番号で --flag-bit <bit>:<値> を渡してください")

# 大辞典の取得ビット:  --dex 347:1
DEX_WRITES: list[tuple[int, int]] = []
for _i, _a in enumerate(sys.argv):
    if _a == "--dex" and _i + 1 < len(sys.argv):
        _k, _v = sys.argv[_i + 1].split(":")
        DEX_WRITES.append((int(_k, 0), int(_v, 0)))

# 性格の後半を確定する乱数シード:  --nature-seed 0x...
# 0x0011E738(seed) が (x,y,z,w) を書き換える。固定個体値モードでは性格の抽選が
# 第1回なので、生成直前にこれを呼べば候補表の狙った性格になる。
NATURE_SEED = None
if "--nature-seed" in sys.argv:
    NATURE_SEED = int(sys.argv[sys.argv.index("--nature-seed") + 1], 0)

# ---------------------------------------------------------------------------
# Buffer geometry
# ---------------------------------------------------------------------------
B = BASE_B + HEAP_SHIFT
P = B + 0x40
N = B + 0x997B4
H0 = B - 0x1C0628
# ヒープが平行移動していない場合の上書き（同じ場面で測った実値）
if "--h0" in sys.argv:
    H0 = int(sys.argv[sys.argv.index("--h0") + 1], 0)
N_SIZE = 0x28
NEXT_BLOCK_ADDR = N + 0x28 + N_SIZE
# 偽ヒープブロック N の +0x10（owner）。
# 既定は New 3DS で動作確認済みの 0x166351C4。リポジトリ本家の値は 0x08C53AB8。
# --b でヒープが丸ごとずれる場合、owner も同じだけずらす（--n-owner で上書き可）。
N_OWNER_ADDR = 0x166351C4
if "--n-owner" in sys.argv:
    N_OWNER_ADDR = int(sys.argv[sys.argv.index("--n-owner") + 1], 0)
elif HEAP_SHIFT:
    N_OWNER_ADDR += HEAP_SHIFT

# Game objects
D = 0x166351C4 + HEAP_SHIFT
if "--d" in sys.argv:
    D = int(sys.argv[sys.argv.index("--d") + 1], 0)

# 圧縮時の展開先。QR 読み取り中は使われない顔ランドマーク作業領域を使う。
DEST = 0x00903838
if "--dest" in sys.argv:
    DEST = int(sys.argv[sys.argv.index("--dest") + 1], 0)
# 本体を置くアドレス。圧縮時は展開先、通常時は QR バッファ先頭（従来どおり）。
OBJ_BASE = DEST if COMPRESS else P
STAGE1_BLOB_OFF = 0xA0
STAGE1_CTX_OFF = 0x60

# 圧縮用の関数とガジェット
DECOMPRESS_FUNC = 0x001664A8   # sub_1664A8(dst, &out_size, capacity, src) LZ10
MOV_R0_R3 = 0x001AACE0         # MOV R0,R3; BX LR
MOV_R0_R8 = 0x0010B3CC         # MOV R0,R8; POP {R4-R8,PC}
DEV = 0x00857CC8
WF = 0x08D87378
FIELD = 0x08A0B310
BK = 0x08D87360
RPG_T = 0x08D87380
FIELD_REF_SLOT_ADDR = 0x008594AC

# Functions and ROP gadgets for this game version.
PIVOT = 0x0011E678                 # LDM context, stash LR/PC, mov sp, pop
POP_R0_TO_R3_R10_PC = 0x0019A7C0   # POP {R0-R3,R10,PC}
STR_R1_R2 = 0x00361290             # STR R1,[R2]; BX LR
MEMMOVE_FUNC = 0x0018A2E0          # PUSH {R0,LR}; BL memmove; POP {R0,PC}
STORE_RESULT_RET = 0x00135608      # STR R0,[R4]; MOV R0,R5; POP {R4-R6,PC}
RET_TRUE = 0x00151E54              # MOV R0,#1; BX LR
POP_R4_TO_R8_PC = 0x001145A0       # POP {R4-R8,PC}
HEAP_ALLOC_FUNC = 0x0014AA4C       # Heap allocation wrapper.
CREATE_YOKAI_FUNC = 0x003AC730     # acquire_yokai(unused, pool, param_id, options)
ACQUIRE_ITEM_FUNC = 0x00419DF0     # acquire_item(item_id, quantity)
SET_BIT_FUNC = 0x0041083C          # set_global_bit(hash, unused, value) ※辞書が壊れるので未使用
DEX_BIT_FUNC = 0x00412CB8          # +0x40C 遭遇済み (dex_number, unused, value)
DEX_CAPTURE_FUNC = 0x00413FC4      # +0x44C 捕獲済み (dex_number, unused, value)
RNG_RESEED_FUNC = 0x0011E738       # reseed(seed): (x,y,z,w) を決める

# グローバルビット（対戦フラグ）を直接書く。
#   S = [[0x0080D1F8] + 0x10] がビット配列の入れ物で、+0x04 から 0xA00 bit。
#   ハッシュ→ビットの辞書は QR 文脈で壊れているので使わず、ビット番号を直接受ける。
GLOBAL_SLOT = 0x0080D1F8           # ビット配列の管理スロット
GADGET_LDR_R0_R1 = 0x0063D63C      # LDR R0,[R1]; BX LR
GADGET_DEREF_0x10 = 0x001476AC     # LDR R0,[R0,#0x10]; BX LR
SET_BIT_BY_INDEX = 0x003D0718      # set_bit(base, index, value): base+0x50+(index>>5)*4
# ADD R0,R0,#imm; BX LR ガジェット（到達用）
ADD_GADGETS = {
    0x008: 0x0033FE5C,
    0x020: 0x00137280,
    0x03C: 0x0063F700,
    0x044: 0x004AE51C,
    0x050: 0x0012B000,
    0x05C: 0x0014D8F4,
    0x060: 0x00651D6C,
    0x080: 0x00651D80,
    0x088: 0x005FDA28,
    0x098: 0x002581A0,
    0x114: 0x003881F4,
    0x118: 0x00641FD8,
    0x120: 0x0038F650,
    0x124: 0x00388C5C,
    0x144: 0x004F2654,
    0x158: 0x0057F774,
    0x180: 0x00276730,
}


def add_path(offset: int):
    """offset を ADD R0,R0,#imm の列で作る（最小本数）。無理なら None。"""
    if offset == 0:
        return []
    prev = {0: None}
    queue = [0]
    while queue:
        cur = queue.pop(0)
        if cur == offset:
            break
        for imm, addr in ADD_GADGETS.items():
            nxt = cur + imm
            if nxt > offset or nxt in prev:
                continue
            prev[nxt] = (cur, addr)
            queue.append(nxt)
    if offset not in prev:
        return None
    out = []
    cur = offset
    while prev[cur]:
        p, addr = prev[cur]
        out.append(addr)
        cur = p
    return list(reversed(out))


def flag_words(bit: int, value: int):
    """1つのグローバルビットを書く ROP 語列。bit=0x9AD なら S+0x138 の 0xD ビット。"""
    word = bit >> 5
    base_off = 4 + word * 4 - 0x50
    if base_off < 0:
        raise SystemExit(f"flag bit {bit:#x} はこの経路では書けません")
    adds = add_path(base_off)
    if adds is None:
        raise SystemExit(f"flag bit {bit:#x} のアドレスを作れません (+{base_off:#x})")
    return (
        [POP_R1_PC, GLOBAL_SLOT, GADGET_LDR_R0_R1, GADGET_DEREF_0x10]
        + adds
        + [POP_R1_PC, bit & 0x1F, POP_R2_TO_R4_PC, 1 if value else 0, 0, 0,
           SET_BIT_BY_INDEX]
    )

# チェーンに差し込む書き込み（どれも r0=番号, r2=値 の同じ形）
CALLS: list[tuple[int, int, int]] = [
    (fn, i, v)
    for i, v in DEX_WRITES
    for fn in (DEX_BIT_FUNC, DEX_CAPTURE_FUNC)
]
YOKAI_PARAM_ID = 0x4467E328        # ワンダーニャン parameter ID
VIEW_POP_FUNC = 0x00252398         # Pop allocation checkpoints for the view entries.
POP_PC = 0x001047D0                # POP {PC}
POP_LR_PC = 0x0011E690             # POP {LR,PC}
POP_R0_PC = 0x0018A2E8             # POP {R0,PC}
POP_R1_PC = 0x002FFFD0             # POP {R1,PC}
POP_R2_TO_R4_PC = 0x00106700       # POP {R2-R4,PC}
LDR_R0_R1 = 0x0063D63C             # LDR R0,[R1]; BX LR
STR_R0_R1 = 0x0010B940             # STR R0,[R1]; BX LR
ADD8 = 0x0033FE5C                  # ADD R0,R0,#8; BX LR

# 対戦フラグの書き込み列（定数がそろってから組み立てる）
FLAG_CHAIN = [w for bit, val in FLAG_BITS for w in flag_words(bit, val)]

# Return stack and scratch area.
EXIT_SP = 0x0FFFFEE8
# Facial landmark detection workspace [0x00903838, 0x00906868), unused during
# QR scanning.  SCRATCH_ADDR is its end; +4 and +0xC hold the routing words.
SCRATCH_ADDR = 0x00906868
YOKAI_RESULT_OFF = 0x10

# Data restored before returning to the field.
MATERIAL = (
    0x11123000, 0x11123000, 0xFFFFFFFF, 0x00000000,
    0x11121000, 0x11121000, 0xFFFFFFFF, 0x00000000,
    0xB8DE009C, 0x21D75126,
)

# ---------------------------------------------------------------------------
# Payload object layout (derived, so the frame list can shrink without gaps)
# ---------------------------------------------------------------------------
PREFIX_LEN = 27
INITIAL_STACK_OFF = 0x060
FRAME_SIZE = 0x18
# The [SCRATCH_ADDR+4] write is dead when the item call is present; its frame
# pays for the six extra ROP words.
N_FRAMES = (4 if INSERT_ITEM else 5) + (
    1 if (NATURE_SEED is not None and INSERT_YOKAI) else 0)
CHAIN_WORDS = (26 + (6 if INSERT_ITEM else 0)
               + (3 if (not INSERT_ITEM and (CALLS or FLAG_CHAIN)) else 0)
               + 7 * len(CALLS)
               + (1 if (CALLS or FLAG_CHAIN) else 0)
               + len(FLAG_CHAIN)
               + 2)

ALLOC_CTX_OFF = INITIAL_STACK_OFF + FRAME_SIZE * N_FRAMES
VIEW_CTX_OFF = ALLOC_CTX_OFF + 0x40
ROP_CHAIN_OFF = VIEW_CTX_OFF + 0x40
DEV_SLOT_OFF = ROP_CHAIN_OFF + 4 * CHAIN_WORDS
WF_SLOT_OFF = DEV_SLOT_OFF + 4
RESTORE_TEMPLATE_OFF = WF_SLOT_OFF + 4
# The creation context and the exit context overlap by 0x0C so the creation
# arguments r0..r2 sit directly in front of the exit registers.
YOKAI_CTX_OFF = RESTORE_TEMPLATE_OFF + 4 * len(MATERIAL)
EXIT_CTX_OFF = YOKAI_CTX_OFF + 0x0C
# options+8 を立てると固定モード (個体値 16/8/8/8/8、乱数は進めない)
FIXED_IV = "--fixed-iv" in sys.argv
YOKAI_OPTIONS_OFF = EXIT_CTX_OFF + 0x40
OBJ_LEN = EXIT_CTX_OFF + 0x40 + (0x10 if FIXED_IV else 0)

if NATURE_SEED is not None and not FIXED_IV:
    sys.exit("--nature-seed は --fixed-iv とセットで使ってください"
             "（固定個体値のとき性格の抽選が第1回になります）")

FIRST_SEGMENT_LEN = PREFIX_LEN + OBJ_LEN
TARGET_HEADER_DATA_OFF = N - (B + 37)

# QR image configuration.
QR_VERSION = 18
QR_ECC = ERROR_CORRECT_L
QR_MASK = 1
if "--qr-version" in sys.argv:
    QR_VERSION = int(sys.argv[sys.argv.index("--qr-version") + 1], 0)


def qr_capacity(version: int) -> int:
    rs = qrcode.base.rs_blocks(version, QR_ECC)
    return sum(block.data_count for block in rs)


def max_obj_len(version: int) -> int:
    """固定オーバーヘッド（20 + 10*40 + 20 + 320 + 4 bit）を引いた最大 OBJ_LEN。"""
    return (qr_capacity(version) * 8 - 764) // 8 - PREFIX_LEN


def required_version(obj_len: int | None = None) -> int:
    """必要な最小の QR バージョン。圧縮時は実際のビット列長から出す。"""
    if COMPRESS:
        need = len(_build_bits())
        for v in range(1, 41):
            if qr_capacity(v) >= need:
                return v
        return 99
    if obj_len is None:
        obj_len = OBJ_LEN
    for v in range(1, 41):
        if max_obj_len(v) >= obj_len:
            return v
    return 99


def p32(buf, off, val):
    struct.pack_into("<I", buf, off, val)


def p32s(buf, off, values):
    for i, word in enumerate(values):
        p32(buf, off + 4 * i, word)


def frame(b, off, r0, r1, r2, r3, pc):
    """One POP {R0-R3,R10,PC} slot.  R10 is unused padding."""
    p32(b, off + 0x00, r0)
    p32(b, off + 0x04, r1)
    p32(b, off + 0x08, r2)
    p32(b, off + 0x0C, r3)
    p32(b, off + 0x10, 0)
    p32(b, off + 0x14, pc)


def build_fake_object():
    b = bytearray(OBJ_LEN)

    # Initial fake screen object / PIVOT context at P.
    p32(b, 0x00, OBJ_BASE + 0x40)
    p32(b, 0x04, FIELD)
    p32(b, 0x08, RPG_T)
    p32(b, 0x0C, 0)
    p32(b, 0x14, 1)
    p32(b, 0x34, OBJ_BASE + INITIAL_STACK_OFF)   # SP
    p32(b, 0x38, POP_R0_TO_R3_R10_PC)            # LR -> frame dispatcher
    p32(b, 0x3C, STR_R1_R2)                      # PC: [RPG_T] = FIELD
    for off in range(0x40, 0x58, 4):
        p32(b, off, PIVOT)

    # Stage frames, executed by POP_R0_TO_R3_R10_PC from P+INITIAL_STACK_OFF.
    off = INITIAL_STACK_OFF
    frame(b, off, 0, 0, D + 4, 0, STR_R1_R2)          # D.ref = 0
    off += FRAME_SIZE
    # RET_TRUE also occupies fake-vtable slot P+0x84.
    frame(b, off, 0, FIELD, FIELD_REF_SLOT_ADDR, RET_TRUE, STR_R1_R2)
    off += FRAME_SIZE
    if not INSERT_ITEM:
        # Only feeds the popped R5 of STORE_RESULT_RET, which is dead.
        frame(b, off, 0, OBJ_BASE + VIEW_CTX_OFF, SCRATCH_ADDR + 4, 0, STR_R1_R2)
        off += FRAME_SIZE
    frame(b, off, 0, PIVOT, SCRATCH_ADDR + 0xC, 0, STR_R1_R2)  # [SCRATCH+0xC] = PIVOT
    off += FRAME_SIZE
    if NATURE_SEED is not None and INSERT_YOKAI:
        # 乱数状態を先に確定させる（この直後の CREATE_YOKAI が性格を引く）
        frame(b, off, NATURE_SEED, 0, 0, 0, RNG_RESEED_FUNC)
        off += FRAME_SIZE
    if INSERT_YOKAI:
        frame(b, off, OBJ_BASE + YOKAI_CTX_OFF, 0, 0, 0, PIVOT)
    else:
        frame(b, off, OBJ_BASE + ALLOC_CTX_OFF, 0, 0, 0, PIVOT)

    # Allocation context. Also doubles as the "view" object: the view-pop call
    # later receives P+ALLOC_CTX_OFF in r0 and reads +0x40/+0x48 from it.
    p32(b, ALLOC_CTX_OFF + 0x00, OBJ_BASE + DEV_SLOT_OFF)  # r0 = word containing DEV
    p32(b, ALLOC_CTX_OFF + 0x04, D)                 # r1 = owner
    p32(b, ALLOC_CTX_OFF + 0x08, 40)                # r2 = size
    p32(b, ALLOC_CTX_OFF + 0x0C, 2)                 # r3 = align shift
    p32(b, ALLOC_CTX_OFF + 0x10, D + 0x14C)         # r4 = result slot for STORE_RESULT_RET
    p32(b, ALLOC_CTX_OFF + 0x14, OBJ_BASE + VIEW_CTX_OFF)  # r5 -> r0 after STORE_RESULT_RET
    for o in range(0x18, 0x34, 4):
        p32(b, ALLOC_CTX_OFF + o, 0)
    p32(b, ALLOC_CTX_OFF + 0x34, SCRATCH_ADDR)      # SP for the allocator
    p32(b, ALLOC_CTX_OFF + 0x38, STORE_RESULT_RET)  # LR
    p32(b, ALLOC_CTX_OFF + 0x3C, HEAP_ALLOC_FUNC)   # PC

    # View-pop context. The same memory backs view+0x40/+0x48:
    #   view = P+ALLOC_CTX_OFF, view+0x40 = P+VIEW_CTX_OFF+0, view+0x48 = P+VIEW_CTX_OFF+8.
    p32(b, VIEW_CTX_OFF + 0x00, OBJ_BASE + WF_SLOT_OFF)  # entries pointer
    p32(b, VIEW_CTX_OFF + 0x04, 0)
    p32(b, VIEW_CTX_OFF + 0x08, 0x00010001)         # entry count = 1
    for o in range(0x0C, 0x34, 4):
        p32(b, VIEW_CTX_OFF + o, 0)
    p32(b, VIEW_CTX_OFF + 0x34, OBJ_BASE + ROP_CHAIN_OFF)
    p32(b, VIEW_CTX_OFF + 0x38, POP_PC)
    p32(b, VIEW_CTX_OFF + 0x3C, POP_R1_PC)

    # ROP chain.  Everything after VIEW_POP_FUNC is the item call, which is why
    # it can safely stack down through this object.
    chain = [
        D + 0x14C,  # POP R1; LDR R0 -> r0 = p
        LDR_R0_R1,
        POP_R2_TO_R4_PC,  # r2 = 40
        40,
        0,
        0,
        POP_R1_PC,  # r1 = template
        OBJ_BASE + RESTORE_TEMPLATE_OFF,
        MEMMOVE_FUNC,  # memmove(p, template, 40); r0=p, LR=0x18A2E8
        POP_LR_PC,  # restore LR=POP_PC (MEMMOVE_FUNC's internal BL clobbers LR)
        POP_PC,
        POP_R1_PC,  # r1 = D+0x80
        D + 0x80,
        ADD8,  # p+8
        ADD8,  # p+16
        STR_R0_R1,  # [D+0x80] = p+16
        POP_R1_PC,  # r1 = D+0x218
        D + 0x218,
        ADD8,  # p+24
        ADD8,  # p+32
        STR_R0_R1,  # [D+0x218] = p+32
        POP_R0_PC,  # r0 = view; PC = POP_LR_PC
        OBJ_BASE + ALLOC_CTX_OFF,
        POP_LR_PC,  # LR = POP_R0_PC; PC = VIEW_POP_FUNC
        POP_R0_PC,
        VIEW_POP_FUNC,
    ]
    tail = [
        OBJ_BASE + EXIT_CTX_OFF,  # POP_R0_PC return record
        PIVOT,
    ]
    if CRASH_PROBE:
        # POP_R0_PC に [0,0] を食わせて PC=0 へ。sp はチェーン末尾の直後を指す。
        tail = [0, 0]
    has_writes = bool(CALLS or FLAG_CHAIN)
    if INSERT_ITEM:
        # VIEW_POP_FUNC returns to POP_R0_PC, which is reused here to load the
        # bell id before routing into acquire_item.
        chain += [
            KINGDOM_BELL_ID,   # POP_R0_PC -> r0
            POP_R1_PC,
            BELL_QTY,          # r1
            POP_LR_PC,
            POP_PC if has_writes else POP_R0_PC,  # acquire_item returns here
            ACQUIRE_ITEM_FUNC,
        ]

    if has_writes and not INSERT_ITEM:
        # VIEW_POP_FUNC の戻り先 POP_R0_PC が (r0, pc) を食うので、
        # pc を POP_LR_PC に向けてから lr を張る
        chain += [0, POP_LR_PC, POP_PC]

    if CALLS:
        for func, index, value in CALLS:
            # POP {R0-R3,R10,PC} で r0/r2 を一度に置く
            chain += [POP_R0_TO_R3_R10_PC, index, 0, value, 0, 0, func]

    # 対戦フラグ（グローバルビット）の直接書き込み
    chain += FLAG_CHAIN

    if has_writes:
        chain += [POP_R0_PC]

    chain += tail
    assert len(chain) == CHAIN_WORDS, len(chain)
    p32s(b, ROP_CHAIN_OFF, chain)

    p32(b, DEV_SLOT_OFF, DEV)
    p32(b, WF_SLOT_OFF, WF)
    p32s(b, RESTORE_TEMPLATE_OFF, MATERIAL)

    # Yokai-creation context prefix at YOKAI_CTX_OFF.
    p32(b, YOKAI_CTX_OFF + 0x00, 0)               # r0 is unused
    p32(b, YOKAI_CTX_OFF + 0x04, 0)               # r1 = 0
    p32(b, YOKAI_CTX_OFF + 0x08, YOKAI_PARAM_ID)  # r2 = parameter id

    # Exit and yokai-creation contexts share these words:
    #   exit R0-R12 = creation R3-R12 plus creation SP/LR/PC
    #   exit SP/LR/PC follow at EXIT_CTX_OFF+0x34
    for o in range(0x00, 0x34, 4):
        p32(b, EXIT_CTX_OFF + o, 0)
    p32(b, EXIT_CTX_OFF + 0x04, SCRATCH_ADDR + YOKAI_RESULT_OFF)  # creation R4
    # creation R5 selects the next PIVOT target after STORE_RESULT_RET.
    # With the item call in the chain, the yokai still goes straight to the
    # allocator; without it this word is the only producer of the item call.
    p32(b, EXIT_CTX_OFF + 0x08, P + ALLOC_CTX_OFF)
    # Exit R9 points to the fake object.
    # This shared word is not an input to CREATE_YOKAI_FUNC.
    p32(b, EXIT_CTX_OFF + 0x24, OBJ_BASE)
    p32(b, EXIT_CTX_OFF + 0x28, SCRATCH_ADDR)       # creation SP
    p32(b, EXIT_CTX_OFF + 0x2C, STORE_RESULT_RET)   # creation LR
    p32(b, EXIT_CTX_OFF + 0x30, CREATE_YOKAI_FUNC)  # creation PC
    p32(b, EXIT_CTX_OFF + 0x34, EXIT_SP)            # exit SP
    p32(b, EXIT_CTX_OFF + 0x38, 0)
    p32(b, EXIT_CTX_OFF + 0x3C, POP_R4_TO_R8_PC)

    if FIXED_IV:
        # acquire_yokai の options: 既定値 + "+8 = 1"（固定方式）
        #   +0 u8 登録先=2 / +2 s16 所属=-1 / +6 s8 上限406 / +8 u8 固定=1
        opts = bytes([2, 0, 0xFF, 0xFF,
                      0, 0, 1, 0,
                      1, 0, 0, 0,
                      0, 0, 0, 0])
        b[YOKAI_OPTIONS_OFF:YOKAI_OPTIONS_OFF + len(opts)] = opts
        # 生成コンテキストの r3 を options へ
        p32(b, EXIT_CTX_OFF + 0x00, OBJ_BASE + YOKAI_OPTIONS_OFF)
    return b


def build_fake_heap_header():
    b = bytearray(40)
    p32(b, 0x00, DEV)
    p32(b, 0x04, H0)
    p32(b, 0x08, NEXT_BLOCK_ADDR)
    p32(b, 0x0C, 0)
    p32(b, 0x10, N_OWNER_ADDR)
    p32(b, 0x14, N_SIZE)
    p32(b, 0x18, N_SIZE)
    p32(b, 0x1C, 0x00020000)
    p32(b, 0x20, P)
    p32(b, 0x24, BK)
    return b


def lz10_compress(data):
    # Lazy-matching LZ10: 3..18-byte matches, 12-bit displacement.
    out = bytearray()
    state = {"flags": 0, "count": 0, "tokens": bytearray()}

    def best(i):
        bl = 0
        bd = 0
        start = max(0, i - 4096)
        for j in range(i - 1, start - 1, -1):
            if data[j] != data[i]:
                continue
            ln = 0
            while ln < 18 and i + ln < n and data[j + ln] == data[i + ln]:
                ln += 1
            if ln > bl:
                bl = ln
                bd = i - j
                if ln == 18:
                    break
        return bl, bd

    def emit():
        state["count"] += 1
        if state["count"] == 8:
            out.append(state["flags"])
            out.extend(state["tokens"])
            state["flags"] = 0
            state["count"] = 0
            state["tokens"] = bytearray()

    i = 0
    n = len(data)
    while i < n:
        bl, bd = best(i)
        # One-byte lazy step: prefer a strictly longer match starting at i+1.
        if bl >= 3 and bl < 18 and i + 1 < n:
            bl2, _ = best(i + 1)
            if bl2 > bl:
                state["tokens"].append(data[i])
                emit()
                i += 1
                continue
        if bl >= 3:
            state["flags"] |= 0x80 >> state["count"]
            disp = bd - 1
            state["tokens"].append(((bl - 3) << 4) | (disp >> 8))
            state["tokens"].append(disp & 0xFF)
            i += bl
        else:
            state["tokens"].append(data[i])
            i += 1
        emit()
    if state["count"]:
        out.append(state["flags"])
        out.extend(state["tokens"])
    return bytes(out)


def build_compressed_blob(stage2):
    # Level-5 block header: (decompressed size << 3) | method (1 = LZ10).
    return struct.pack("<I", (len(stage2) << 3) | 1) + lz10_compress(stage2)


def build_stage1(stage2_size):
    """P に置く第1段。LZ10 を DEST へ展開して本体へ PIVOT する。"""
    b = bytearray(STAGE1_BLOB_OFF)
    p32(b, 0x00, P + 0x40)
    p32(b, 0x04, FIELD)
    p32(b, 0x08, RPG_T)
    p32(b, 0x0C, P + STAGE1_CTX_OFF)
    p32(b, 0x14, 1)
    p32(b, 0x34, SCRATCH_ADDR + 0x1C)
    p32(b, 0x38, PIVOT)
    p32(b, 0x3C, MOV_R0_R3)
    for off in range(0x40, 0x60, 4):
        p32(b, off, PIVOT)
    ctx = STAGE1_CTX_OFF
    capacity = (stage2_size + 3) & ~3
    p32(b, ctx + 0x00, DEST)
    p32(b, ctx + 0x04, SCRATCH_ADDR)
    p32(b, ctx + 0x08, capacity)
    p32(b, ctx + 0x0C, P + STAGE1_BLOB_OFF)
    p32(b, ctx + 0x20, DEST)
    p32(b, ctx + 0x24, RET_TRUE)
    p32(b, ctx + 0x34, SCRATCH_ADDR)
    p32(b, ctx + 0x38, MOV_R0_R8)
    p32(b, ctx + 0x3C, DECOMPRESS_FUNC)
    return b


def build_first_segment():
    """PREFIX + 本体。圧縮時は PREFIX + 第1段 + LZ10 ブロック。"""
    stage2 = build_fake_object()
    if not COMPRESS:
        b = bytearray(PREFIX_LEN + len(stage2))
        b[PREFIX_LEN:] = stage2
        return b
    blob = build_compressed_blob(stage2)
    stage1 = build_stage1(len(stage2))
    b = bytearray(PREFIX_LEN + len(stage1) + len(blob))
    b[PREFIX_LEN:PREFIX_LEN + len(stage1)] = stage1
    b[PREFIX_LEN + len(stage1):] = blob
    return b


def build_declared_lengths(segment_len):
    remaining = TARGET_HEADER_DATA_OFF - segment_len
    out = []
    while remaining > 65535:
        out.append(65535)
        remaining -= 65535
    out.append(remaining)
    return out


def _build_bits():
    bits = []
    segment = build_first_segment()

    def put(val, n):
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)

    put(0b0100, 4)
    put(len(segment), 16)
    for by in segment:
        put(by, 8)
    for count in build_declared_lengths(len(segment)):
        put(0b0011, 4)
        put(0, 4)
        put(0, 4)
        put(0, 8)
        put(0b0100, 4)
        put(count, 16)
    put(0b0100, 4)
    put(40, 16)
    for by in build_fake_heap_header():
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


def build_bitstream():
    if not COMPRESS and OBJ_LEN > max_obj_len(QR_VERSION):
        raise ValueError(
            f"OBJ_LEN {OBJ_LEN:#x} は QR v{QR_VERSION} の上限 "
            f"{max_obj_len(QR_VERSION):#x} を超えています "
            f"(--qr-version {required_version(OBJ_LEN)} 以降が必要)")
    return _build_bits()


def build_image(scale=8, canvas=1280, out_name="yw2_qr_poc_new3ds_fixed.png", border=4):
    rs = qrcode.base.rs_blocks(QR_VERSION, QR_ECC)
    cap = sum(block.data_count for block in rs)
    data = build_bitstream()
    if len(data) > cap:
        raise SystemExit(f"payload {len(data)} bytes exceeds QR v{QR_VERSION}-L capacity {cap}")
    i = 0
    while len(data) < cap:
        data.append(0xEC if i % 2 == 0 else 0x11)
        i += 1

    def custom_create_data(version, error_correction, data_list):
        buf = BitBuffer()
        for by in data:
            buf.put(by, 8)
        return create_bytes(buf, qrcode.base.rs_blocks(version, error_correction))

    qrcode.util.create_data = custom_create_data
    qr = qrcode.QRCode(version=QR_VERSION, error_correction=QR_ECC, box_size=1,
                       border=0, mask_pattern=QR_MASK)
    qr.make(fit=False)
    modules = qr.modules

    # 指定した scale で canvas に入らないときは縮める（はみ出すと端が切れる）
    dim = (len(modules) + 2 * border) * scale
    if dim > canvas:
        fitted = max(1, canvas // (len(modules) + 2 * border))
        print(f"  scale {scale} は {canvas}px に収まらないので {fitted} に下げます")
        scale = fitted
        dim = (len(modules) + 2 * border) * scale
    W, H = canvas, canvas
    img = Image.new("L", (W, H), 255)
    ox = (W - dim) // 2
    oy = (H - dim) // 2
    for y, row in enumerate(modules):
        for x, dark in enumerate(row):
            if dark:
                x0 = ox + (x + border) * scale
                y0 = oy + (y + border) * scale
                for dy in range(scale):
                    for dx in range(scale):
                        img.putpixel((x0 + dx, y0 + dy), 0)
    here = os.path.dirname(os.path.abspath(__file__))
    img.save(os.path.join(here, out_name))


def describe():
    print(f"B            = {B:#010x}")
    print(f"  P/N/H0     = {P:#010x} / {N:#010x} / {H0:#010x}")
    print(f"  owner/D    = {N_OWNER_ADDR:#010x} / {D:#010x}")
    print(f"insert item  = {INSERT_ITEM} (id {KINGDOM_BELL_ID:#010x}, qty {BELL_QTY})")
    print(f"insert yokai = {INSERT_YOKAI} (param {YOKAI_PARAM_ID:#010x})")
    if FIXED_IV:
        print(f"fixed IV     = on (options @ P+{YOKAI_OPTIONS_OFF:#x}, +8=1)")
    if NATURE_SEED is not None:
        print(f"nature seed  = {NATURE_SEED:#010x} "
              f"(frame @ {INITIAL_STACK_OFF + FRAME_SIZE * (N_FRAMES - 2):#x}, "
              f"-> 0x{RNG_RESEED_FUNC:08x})")
    print(f"frames       = {N_FRAMES} @ {INITIAL_STACK_OFF:#x}")
    print(f"ALLOC_CTX    = {ALLOC_CTX_OFF:#05x}")
    print(f"VIEW_CTX     = {VIEW_CTX_OFF:#05x}")
    print(f"ROP_CHAIN    = {ROP_CHAIN_OFF:#05x} ({CHAIN_WORDS} words)")
    print(f"DEV/WF slot  = {DEV_SLOT_OFF:#05x} / {WF_SLOT_OFF:#05x}")
    print(f"YOKAI_CTX    = {YOKAI_CTX_OFF:#05x}   (regs {YOKAI_CTX_OFF:#x}-{YOKAI_CTX_OFF + 0x33:#x})")
    print(f"EXIT_CTX     = {EXIT_CTX_OFF:#05x}   (regs {EXIT_CTX_OFF:#x}-{EXIT_CTX_OFF + 0x33:#x})")
    print(f"OBJ_LEN      = {OBJ_LEN:#05x}")
    if CRASH_PROBE:
        off = 0x40 + ROP_CHAIN_OFF + 4 * CHAIN_WORDS
        print(f"crash probe  = PC=0 で落とす。B = sp - {off:#x}")
    if FLAG_BITS:
        print("flag bits    = " + ", ".join(
            f"bit {b:#05x} (S+{4 + (b >> 5) * 4:#x}) = {v}" for b, v in FLAG_BITS))
    if DEX_WRITES:
        print("dex bits     = " + ", ".join(
            f"{i}={v}(遭遇+捕獲)" for i, v in DEX_WRITES))
    cap = qr_capacity(QR_VERSION)
    segment = build_first_segment()
    bits = len(build_bitstream())
    print(f"compress     = {COMPRESS} (dest {DEST:#010x}, obj base {OBJ_BASE:#010x})")
    print(f"QR version   = v{QR_VERSION} (cap {cap}B, max OBJ_LEN {max_obj_len(QR_VERSION):#x})")
    print(f"first segment= {len(segment)} bytes, "
          f"{len(build_declared_lengths(len(segment)))} filler segments, "
          f"bitstream {bits} bytes (QR v{QR_VERSION}-L capacity {cap}, {cap - bits} spare)")


if __name__ == "__main__":
    describe()
    if INSERT_ITEM:
        base = "yw2_qr_poc_nyan_bell"
    else:
        base = "yw2_qr_poc_new3ds_fixed_check"
    build_image(out_name=base + ".png")
    build_image(scale=20, canvas=2000, out_name=base + "_print.png")
