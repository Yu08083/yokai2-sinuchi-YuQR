#!/usr/bin/env python3
"""yw2gui.py — 妖怪ウォッチ2 真打 v3.4.0 ビューア／QRビルダー (Tkinter)

  python yw2gui.py

妖怪とアイテムは別々のQRとして生成する（妖怪QR / アイテムQR）。
QRは元の PoC と同じ寸法（scale 8 / 1280px / border 4）。
ファイル名は選択した名前から自動で決まる（王国の鈴.png など）。
"""
from __future__ import annotations

import importlib.util
import os
import queue
import re
import sys
import threading

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk
import unicodedata

import qrcode
import qrcode.base
import qrcode.util
from PIL import Image
from qrcode.util import BitBuffer, create_bytes

import yw2tool as T

# ---------------------------------------------------------------------------
# 見た目
# ---------------------------------------------------------------------------
BG = "#12141a"
PANEL = "#181b22"
CARD = "#15181f"
FIELD = "#0e1015"
FG = "#e6e8ee"
DIM = "#8a91a3"
ACCENT = "#6fa8dc"
SEL = "#25304a"
LINE = "#2a2f3d"
WARN = "#e6a05c"

STAT_COLORS = ("#7fd18b", "#e6a05c", "#8a91a3", "#6fa8dc", "#c58bd8")

DEFAULT_B = "0x1657AFF4"
# 偽ヒープブロック N の +0x10（owner）。New 3DS で動作確認済みの値を既定にする。
DEFAULT_OWNER = "0x166351C4"
OWNER_PRESETS = ("0x166351C4", "0x08C53AB8")

# 対象ごとの一式（フラグは 特典有効 / 初回会話済み / 当日対戦済み のハッシュ）
BOSS_PRESETS = {
    "ワンダーニャン": dict(yokai=0x4467E328, dex=347, item="王国の鈴",
                       flags=(0xC4269CF7, 0xEEF1180D, 0x057387C8)),
    "ロボニャンF型": dict(yokai=0x4ED93AAA, dex=348, item="F型の鈴",
                      flags=(0xCE984575, 0xC9560C89, 0x0FCD5E4A)),
    "セーラーニャン": dict(yokai=0x5C6C9544, dex=349, item="ハートの鈴",
                     flags=(0xDC2DEA9B, 0x2261B78A, 0x1D78F1A4)),
    "マスクドニャーン": dict(yokai=0xE4D0F221, dex=350, item="トラの鈴",
                        flags=(0x64918DFE, 0xCDA3DCB4, 0xA5C496C1)),
}
FLAG_LEGEND = "特典有効 / 初回会話済み / 当日対戦済み（ハッシュをカンマ区切り）"

# 一括出力: 可逆WebP（メタ情報なし）
WEBP_OPTS = dict(format="WEBP", lossless=True, quality=100, method=4)

QR_SCALE = 8
QR_CANVAS = 1280
QR_BORDER = 4

OUT_DIR = os.path.dirname(T.DEFAULT_GENERATOR) or "."


def pick_font(root) -> str:
    fams = set(tkfont.families(root))
    for f in ("Yu Gothic UI", "Meiryo UI", "Meiryo", "MS UI Gothic", "Segoe UI"):
        if f in fams:
            return f
    return "TkDefaultFont"


def safe_filename(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", name).strip().rstrip(".")
    return s or "payload"


def norm(s: str) -> str:
    """全角/半角の揺れを吸収して比較する。"""
    return unicodedata.normalize("NFKC", s or "").strip().lower()


# ---------------------------------------------------------------------------
# ペイロード
# ---------------------------------------------------------------------------
def load_generator(b: int, no_item: bool, no_yokai: bool,
                   n_owner: int | None = None, qr_version: int | None = None,
                   flags=(), dex=(), fixed_iv: bool = False,
                   nature_seed: int | None = None, compress: bool = False):
    argv = ["yw2gen", "--b", hex(b)]
    if compress:
        argv.append("--compress")
    if no_item:
        argv.append("--no-item")
    if no_yokai:
        argv.append("--no-yokai")
    if n_owner is not None:
        argv += ["--n-owner", hex(n_owner)]
    for idx, val in flags:
        argv += ["--flag-bit", f"{idx:#x}:{val}"]
    for idx, val in dex:
        argv += ["--dex", f"{idx}:{val}"]
    if fixed_iv:
        argv.append("--fixed-iv")
    if nature_seed is not None:
        argv += ["--nature-seed", hex(nature_seed), "--fixed-iv"]
    if qr_version:
        argv += ["--qr-version", str(qr_version)]
    saved = sys.argv
    sys.argv = argv
    try:
        spec = importlib.util.spec_from_file_location("yw2gen_gui", T.DEFAULT_GENERATOR)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.argv = saved
    return mod


def resolve_version(b, no_item, no_yokai, n_owner, flags, dex, wanted,
                    fixed_iv: bool = False, nature_seed: int | None = None,
                    compress: bool = False) -> int:
    """書き込み込みの OBJ_LEN（圧縮時はビット列長）から最小バージョンを出す。"""
    probe = load_generator(b, no_item, no_yokai, n_owner, None, flags, dex,
                           fixed_iv, nature_seed, compress)
    need = probe.required_version(probe.OBJ_LEN)
    return max(need, wanted or 0)


def parse_flags(text: str):
    """'0x9AD:1, 0x99D:1' → [(0x9AD,1), (0x99D,1)]"""
    out = []
    for part in re.split(r"[,;\s]+", (text or "").strip()):
        if not part:
            continue
        k, _, v = part.partition(":")
        out.append((int(k, 0), int(v or 1, 0)))
    return out


def render_qr(mod, scale: int = QR_SCALE, canvas: int = QR_CANVAS,
              border: int = QR_BORDER) -> Image.Image:
    rs = qrcode.base.rs_blocks(mod.QR_VERSION, mod.QR_ECC)
    cap = sum(blk.data_count for blk in rs)
    data = mod.build_bitstream()
    if len(data) > cap:
        raise ValueError(f"payload {len(data)}B は容量 {cap}B を超えています")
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
    qr = qrcode.QRCode(version=mod.QR_VERSION, error_correction=mod.QR_ECC,
                       box_size=1, border=0, mask_pattern=mod.QR_MASK)
    qr.make(fit=False)
    modules = qr.modules

    n = len(modules)
    small = Image.new("L", (n + 2 * border, n + 2 * border), 255)
    px = small.load()
    for y, row in enumerate(modules):
        for x, dark in enumerate(row):
            if dark:
                px[x + border, y + border] = 0
    dim = (n + 2 * border) * scale
    big = small.resize((dim, dim), Image.NEAREST)
    img = Image.new("L", (canvas, canvas), 255)
    img.paste(big, ((canvas - dim) // 2, (canvas - dim) // 2))
    return img


def generate(b: int, yokai_id: int | None, item_id: int | None, qty: int,
             out: str, n_owner: int | None = None, flags=(), dex=(),
             qr_version: int | None = None, save_opts: dict | None = None,
             fixed_iv: bool = False, nature_seed: int | None = None,
             compress: bool = False) -> str:
    no_item = item_id is None
    no_yokai = yokai_id is None
    if no_item and no_yokai and not (flags or dex):
        raise ValueError("妖怪もアイテムも無く、フラグ／図鑑も空です")
    ver = qr_version or resolve_version(b, no_item, no_yokai, n_owner, flags, dex,
                                        None, fixed_iv, nature_seed, compress)
    mod = load_generator(b, no_item, no_yokai, n_owner, ver, flags, dex,
                         fixed_iv, nature_seed, compress)
    if not no_item:
        mod.KINGDOM_BELL_ID = item_id
        mod.BELL_QTY = qty
    if not no_yokai:
        mod.YOKAI_PARAM_ID = yokai_id
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    size = len(mod.build_bitstream())
    img = render_qr(mod)
    if save_opts:
        img.save(out, **save_opts)
    else:
        img.save(out)
    cap = mod.qr_capacity(mod.QR_VERSION)
    bits = []
    if flags:
        bits.append(f"{len(flags)}flag")
    if dex:
        bits.append(f"{len(dex)}dex")
    if nature_seed is not None:
        bits.append("性格指定")
    extra = (", " + "+".join(bits)) if bits else ""
    return (f"生成: {out}  (B={b:#010x}, QR v{mod.QR_VERSION}, "
            f"{size}/{cap}B{extra})")


# ---------------------------------------------------------------------------
# 部品
# ---------------------------------------------------------------------------
class SearchCombo(ttk.Combobox):
    """打鍵で候補を絞り込むコンボボックス。"""

    def __init__(self, master, values, on_change=None, **kw):
        super().__init__(master, values=list(values), **kw)
        self._all = list(values)
        self._on_change = on_change
        self.bind("<KeyRelease>", self._on_key)
        self.bind("<<ComboboxSelected>>", lambda _e: self._changed())

    def _on_key(self, e):
        if e.keysym in ("Up", "Down", "Left", "Right", "Return", "Escape",
                        "Tab", "BackSpace", "Delete", "Home", "End"):
            if e.keysym == "BackSpace":
                self._refilter()
            return
        self._refilter()

    def _refilter(self):
        s = self.get()
        if s in self._all:
            return
        hits = [v for v in self._all if s.lower() in v.lower()] if s else self._all
        self["values"] = hits[:100]

    def _changed(self):
        if self._on_change:
            self._on_change(self.get())


class DetailPanel(ttk.Frame):
    """妖怪の詳細。Lv1 の値はその場で書き換えてプレビューできる。"""

    def __init__(self, master, font_family):
        super().__init__(master, style="Panel.TFrame", padding=14)
        self.font = font_family
        self.row_ref = None
        self.edited = False

        self.title = tk.Label(self, text="妖怪を選択", bg=PANEL, fg=FG,
                              font=(font_family, 13, "bold"), anchor="w")
        self.title.pack(fill="x")
        self.sub = tk.Label(self, text="", bg=PANEL, fg=DIM,
                            font=(font_family, 9), anchor="w", justify="left")
        self.sub.pack(fill="x", pady=(4, 10))

        head = tk.Frame(self, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text="能力", bg=PANEL, fg=DIM, font=(font_family, 9),
                 anchor="w", width=7).pack(side="left")
        tk.Label(head, text="Lv1", bg=PANEL, fg=DIM, font=(font_family, 9),
                 width=5).pack(side="left")
        tk.Label(head, text="最大", bg=PANEL, fg=DIM, font=(font_family, 9),
                 anchor="e", width=6).pack(side="right")

        self.vars: list[tk.StringVar] = []
        self.spins: list[ttk.Spinbox] = []
        self.bars: list[tk.Canvas] = []
        self.maxlabs: list[tk.Label] = []

        for i, nm in enumerate(T.STAT_NAMES):
            row = tk.Frame(self, bg=PANEL)
            row.pack(fill="x", pady=(5, 0))
            tk.Label(row, text=nm, bg=PANEL, fg=STAT_COLORS[i],
                     font=(font_family, 9), width=7, anchor="w").pack(side="left")
            var = tk.StringVar(value="0")
            sp = ttk.Spinbox(row, from_=0, to=999, width=5, textvariable=var,
                             justify="right", command=self._on_spin)
            sp.pack(side="left")
            sp.bind("<KeyRelease>", lambda _e: self._on_spin())
            cv = tk.Canvas(row, width=88, height=8, bg=PANEL,
                           highlightthickness=0, bd=0)
            cv.pack(side="left", padx=(8, 0))
            lab = tk.Label(row, text="", bg=PANEL, fg=DIM, font=(font_family, 8),
                           width=6, anchor="e")
            lab.pack(side="right")
            self.vars.append(var)
            self.spins.append(sp)
            self.bars.append(cv)
            self.maxlabs.append(lab)

        foot = tk.Frame(self, bg=PANEL)
        foot.pack(fill="x", pady=(12, 0))
        ttk.Button(foot, text="元に戻す", command=self.reset).pack(side="left")
        self.note = tk.Label(self, text="", bg=PANEL, fg=DIM,
                             font=(font_family, 8), anchor="w", justify="left",
                             wraplength=290)
        self.note.pack(fill="x", pady=(10, 0))

        self.colmax_lv1 = [1] * 5
        self.colmax = [1] * 5

    def show(self, r, name, colmax_lv1, colmax):
        self.row_ref = r
        self.colmax_lv1 = colmax_lv1
        self.colmax = colmax
        self.edited = False
        self.title.configure(text=name or f"{r['id']:#010x}")
        self.sub.configure(
            text=f"ID {r['id']:#010x}    BASE {r['base']:#010x}    図鑑 {r['dex']}")
        for i in range(5):
            self.vars[i].set(str(r["lv1"][i]))
            self.maxlabs[i].configure(text=f"/ {r['max'][i]}")
        self._redraw()
        if not T.is_playable(r):
            self.note.configure(
                text="※ 通常妖怪ではない行（部品・一般キャラ・敵専用など）",
                fg=DIM)
        else:
            self.note.configure(
                text="Lv1 の数値は直接打ち替えられます（表示のみ）。"
                     "QR が作るのは ROM の値です。", fg=DIM)

    def value(self, i: int) -> int:
        try:
            return max(0, min(999, int(self.vars[i].get() or 0)))
        except ValueError:
            return 0

    def reset(self):
        if not self.row_ref:
            return
        for i in range(5):
            self.vars[i].set(str(self.row_ref["lv1"][i]))
        self.edited = False
        self._redraw()

    def _on_spin(self):
        if not self.row_ref:
            return
        self.edited = any(self.value(i) != self.row_ref["lv1"][i] for i in range(5))
        self._redraw()
        self.note.configure(
            fg=WARN if self.edited else DIM,
            text=("編集中（表示のみ・QR には反映されません）" if self.edited
                  else "Lv1 の数値は直接打ち替えられます（表示のみ）。"
                       "QR が作るのは ROM の値です。"))

    def _redraw(self):
        for i in range(5):
            v1 = self.value(i)
            vm = self.row_ref["max"][i] if self.row_ref else 0
            cv = self.bars[i]
            cv.delete("all")
            w, m = 88, max(self.colmax[i], 1)
            cv.create_rectangle(0, 0, w, 8, fill="#232833", width=0)
            cv.create_rectangle(0, 0, max(1, int(w * vm / m)), 8,
                                outline=STAT_COLORS[i], width=1)
            cv.create_rectangle(0, 0, max(1, int(w * v1 / m)), 8,
                                fill=STAT_COLORS[i], width=0)


# ---------------------------------------------------------------------------
# アプリ
# ---------------------------------------------------------------------------
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.font = pick_font(root)

        self.rom = T.Rom(T.DEFAULT_ROM)
        self.rows = self.rom.params()
        if not self.rows:
            raise SystemExit("CHARA_PARAM_INFO を読めませんでした")
        T.PLAYABLE.update(T.load_playable(T.DEFAULT_YOKAI_DOC))
        self.names = T.load_yokai_names(T.DEFAULT_YOKAI_DOC)
        self.items = T.load_items(T.DEFAULT_ITEM_DOC)
        self.bosses = T.load_bosses(T.DEFAULT_YOKAI_DOC)
        self.playable = T.select(self.rows)

        self.colmax = [max((r["max"][i] for r in self.playable), default=1)
                       for i in range(5)]
        self.colmax_lv1 = [max((r["lv1"][i] for r in self.playable), default=1)
                           for i in range(5)]

        self.yokai_choices = sorted({self.names.get(r["id"], f"{r['id']:#010x}")
                                     for r in self.playable})
        self.item_choices = sorted(v["name"] for v in self.items.values())

        self.sort_key = "dex"
        self.sort_desc = False
        self.selected: dict | None = None
        self._resolved_yokai: dict | None = None
        self._resolved_item: int | None = None
        self._q: queue.Queue = queue.Queue()
        self._batch_stop = False

        self._build_style()
        self._build_ui()
        self._refresh_yokai()
        self._refresh_items()
        self._refresh_bosses()
        self.v_yokai.set("ワンダーニャン")
        self.v_item.set("王国の鈴")
        self._pick_yokai("ワンダーニャン")
        self._pick_item("王国の鈴")
        self.root.after(80, self._poll)

    def _poll(self):
        """ワーカースレッドの結果をメインスレッドで処理する。"""
        try:
            while True:
                self._q.get_nowait()()
        except queue.Empty:
            pass
        except tk.TclError:
            return
        self.root.after(80, self._poll)

    # -- スタイル ---------------------------------------------------------
    def _build_style(self):
        st = ttk.Style(self.root)
        st.theme_use("clam")
        self.root.configure(bg=BG)
        f = self.font

        st.configure(".", background=BG, foreground=FG, font=(f, 9),
                     fieldbackground=FIELD, bordercolor=LINE, lightcolor=LINE,
                     darkcolor=LINE, troughcolor=FIELD, focuscolor=ACCENT)
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD)
        st.configure("Panel.TFrame", background=PANEL)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("Dim.TLabel", background=BG, foreground=DIM)
        st.configure("H.TLabel", background=BG, foreground=FG, font=(f, 12, "bold"))
        st.configure("Sec.TLabel", background=BG, foreground=ACCENT, font=(f, 10, "bold"))
        st.configure("Card.TLabel", background=CARD, foreground=FG)
        st.configure("CardDim.TLabel", background=CARD, foreground=DIM)

        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", background=PANEL, foreground=DIM,
                     padding=(18, 7), borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected", BG)],
               foreground=[("selected", FG)])

        st.configure("TEntry", fieldbackground=FIELD, foreground=FG,
                     insertcolor=FG, padding=5, borderwidth=1, relief="flat")
        st.map("TEntry", bordercolor=[("focus", ACCENT)])
        st.configure("TCombobox", fieldbackground=FIELD, background=FIELD,
                     foreground=FG, arrowcolor=DIM, padding=4, borderwidth=1)
        st.map("TCombobox", fieldbackground=[("readonly", FIELD)],
               foreground=[("readonly", FG)])
        st.configure("TSpinbox", fieldbackground=FIELD, background="#232833",
                     foreground=FG, arrowcolor=DIM, padding=3, borderwidth=1)

        st.configure("TButton", background="#232833", foreground=FG,
                     borderwidth=0, padding=(12, 6), relief="flat")
        st.map("TButton", background=[("active", "#2e3542"), ("disabled", "#1b1f28")],
               foreground=[("disabled", "#5b6273")])
        st.configure("Accent.TButton", background=ACCENT, foreground="#0b1017",
                     font=(f, 9, "bold"))
        st.map("Accent.TButton",
               background=[("active", "#8ec1ee"), ("disabled", "#2c3b4d")])

        st.configure("TCheckbutton", background=BG, foreground=FG)
        st.map("TCheckbutton", background=[("active", BG)])

        st.configure("Treeview", background=FIELD, fieldbackground=FIELD,
                     foreground=FG, borderwidth=0, rowheight=23)
        st.map("Treeview", background=[("selected", SEL)],
               foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background=PANEL, foreground=DIM,
                     relief="flat", padding=(6, 6), font=(f, 9, "bold"))
        st.map("Treeview.Heading", background=[("active", "#232833")])

        st.configure("TScrollbar", background=PANEL, troughcolor=FIELD,
                     borderwidth=0, arrowsize=12)
        st.map("TScrollbar", background=[("active", "#2e3542")])

        st.configure("TLabelframe", background=BG, bordercolor=LINE)
        st.configure("TLabelframe.Label", background=BG, foreground=ACCENT,
                     font=(f, 9, "bold"))

    # -- UI ---------------------------------------------------------------
    def _build_ui(self):
        root = self.root
        root.title("YW2 真打 v3.4.0 — パラメータ / QR ビルダー")
        root.geometry("1180x760")
        root.minsize(980, 620)

        head = ttk.Frame(root, padding=(16, 12, 16, 4))
        head.pack(fill="x")
        ttk.Label(head, text="妖怪ウォッチ2 真打", style="H.TLabel").pack(side="left")
        ttk.Label(head, text=f"  CHARA_PARAM_INFO {len(self.rows)}件 / "
                             f"通常妖怪 {len(self.playable)}件",
                  style="Dim.TLabel").pack(side="left", padx=(8, 0))

        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self._tab_yokai()
        self._tab_items()
        self._tab_boss()
        self._tab_qr()

        self.status = ttk.Label(root, text="", style="Dim.TLabel", padding=(16, 0, 16, 8))
        self.status.pack(fill="x")

    def set_status(self, text: str):
        self.status.configure(text=text)

    # -- 妖怪タブ ---------------------------------------------------------
    def _tab_yokai(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="妖怪")

        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)

        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="絞り込み", style="Dim.TLabel").pack(side="left", padx=(0, 8))
        self.q_yokai = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.q_yokai)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<KeyRelease>", lambda _e: self._refresh_yokai())
        self.yokai_count = ttk.Label(bar, text="", style="Dim.TLabel", width=10, anchor="e")
        self.yokai_count.pack(side="left", padx=(8, 0))

        cols = ("dex", "name", "hp1", "pw1", "fx1", "gd1", "sp1", "total")
        heads = {"dex": "図鑑", "name": "名前", "hp1": "HP", "pw1": "ちから",
                 "fx1": "第5", "gd1": "まもり", "sp1": "すばやさ", "total": "最大合計"}
        widths = {"dex": 58, "name": 185, "hp1": 58, "pw1": 66, "fx1": 54,
                  "gd1": 64, "sp1": 72, "total": 76}
        self.tv = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for c in cols:
            self.tv.heading(c, text=heads[c], command=lambda k=c: self._sort_by(k))
            self.tv.column(c, width=widths[c],
                           anchor="w" if c == "name" else "e",
                           stretch=(c == "name"))
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        self.tv.bind("<Double-1>", lambda _e: self._send_yokai_to_qr())

        right = ttk.Frame(tab, width=336)
        right.pack(side="left", fill="y", padx=(14, 0))
        right.pack_propagate(False)
        self.detail = DetailPanel(right, self.font)
        self.detail.pack(fill="both", expand=True)
        ttk.Button(right, text="この妖怪で 妖怪QR を作る",
                   style="Accent.TButton",
                   command=self._send_yokai_to_qr).pack(fill="x", pady=(10, 0))
        ttk.Button(right, text="この妖怪を図鑑に登録",
                   command=self._send_yokai_dex).pack(fill="x", pady=(6, 0))

    # -- アイテムタブ -----------------------------------------------------
    def _tab_items(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="アイテム")

        bar = ttk.Frame(tab)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="絞り込み", style="Dim.TLabel").pack(side="left", padx=(0, 8))
        self.q_item = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.q_item)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<KeyRelease>", lambda _e: self._refresh_items())
        self.item_count = ttk.Label(bar, text="", style="Dim.TLabel", width=10, anchor="e")
        self.item_count.pack(side="left", padx=(8, 0))

        cols = ("name", "id", "stack", "index")
        heads = {"name": "名前", "id": "ID", "stack": "個数", "index": "index"}
        widths = {"name": 320, "id": 120, "stack": 70, "index": 80}
        self.tvi = ttk.Treeview(tab, columns=cols, show="headings", selectmode="browse")
        for c in cols:
            self.tvi.heading(c, text=heads[c])
            self.tvi.column(c, width=widths[c],
                            anchor="w" if c == "name" else "e", stretch=(c == "name"))
        sb = ttk.Scrollbar(tab, orient="vertical", command=self.tvi.yview)
        self.tvi.configure(yscrollcommand=sb.set)
        self.tvi.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tvi.bind("<Double-1>", lambda _e: self._send_item_to_qr())

    # -- ボスタブ ---------------------------------------------------------
    def _tab_boss(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="ボス")

        ttk.Label(tab, text="ボス妖怪（分類Z・50件）", style="Sec.TLabel").pack(
            anchor="w")
        ttk.Label(tab,
                  text="通常の生成判定を通らない行です。図鑑は番号を書くだけ（遭遇+捕獲の2bit）で、"
                       "名前と説明文まで出ます。ボス専用フラグは不要。個体生成は保留。",
                  style="Dim.TLabel").pack(anchor="w", pady=(2, 8))

        bar = ttk.Frame(tab)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="絞り込み", style="Dim.TLabel").pack(side="left", padx=(0, 8))
        self.q_boss = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.q_boss)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<KeyRelease>", lambda _e: self._refresh_bosses())
        self.boss_count = ttk.Label(bar, text="", style="Dim.TLabel", width=10, anchor="e")
        self.boss_count.pack(side="left", padx=(8, 0))

        cols = ("dex", "name", "id", "base")
        heads = {"dex": "図鑑", "name": "名前", "id": "パラメータID", "base": "BASE"}
        widths = {"dex": 60, "name": 240, "id": 120, "base": 120}
        self.tvb = ttk.Treeview(tab, columns=cols, show="headings", selectmode="browse")
        for c in cols:
            self.tvb.heading(c, text=heads[c])
            self.tvb.column(c, width=widths[c],
                            anchor="w" if c == "name" else "e", stretch=(c == "name"))
        sb = ttk.Scrollbar(tab, orient="vertical", command=self.tvb.yview)
        self.tvb.configure(yscrollcommand=sb.set)
        self.tvb.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tvb.bind("<Double-1>", lambda _e: self._boss_to_dex())

        foot = ttk.Frame(tab)
        foot.pack(fill="x", pady=(10, 0))
        ttk.Button(foot, text="図鑑に登録（QRタブへ）",
                   command=self._boss_to_dex).pack(side="left")
        self.btn_boss_dex = ttk.Button(foot, text="このボスの図鑑QRを生成",
                                       style="Accent.TButton",
                                       command=self._gen_boss_dex)
        self.btn_boss_dex.pack(side="left", padx=(8, 0))
        ttk.Button(foot, text="50件まとめて → boss_dex/",
                   command=lambda: self._export("boss")).pack(side="left", padx=(8, 0))
        self.st_boss = ttk.Label(foot, text="", style="Dim.TLabel")
        self.st_boss.pack(side="left", padx=(12, 0))

    def _refresh_bosses(self):
        q = self.q_boss.get().strip().lower()
        self.tvb.delete(*self.tvb.get_children())
        shown = 0
        for b in self.bosses:
            if q and q not in b["name"].lower() and q not in f"{b['id']:#010x}" \
                    and q not in str(b["dex"]):
                continue
            self.tvb.insert("", "end", iid=str(b["dex"]), values=(
                b["dex"], b["name"], f"{b['id']:#010x}", f"{b['base']:#010x}"))
            shown += 1
        self.boss_count.configure(text=f"{shown} 件")

    def _selected_boss(self):
        sel = self.tvb.selection()
        if not sel:
            return None
        dex = int(sel[0])
        return next((b for b in self.bosses if b["dex"] == dex), None)

    def _boss_to_dex(self):
        b = self._selected_boss()
        if not b:
            self.set_status("ボスを選んでください")
            return
        self.v_dex.set(f"{b['dex']}:1")
        self.nb.select(self.tab_qr)
        self.set_status(f"図鑑: {b['name']} = {b['dex']}（遭遇+捕獲）")

    def _gen_boss_dex(self):
        b = self._selected_boss()
        if not b:
            messagebox.showerror("設定エラー", "ボスを選んでください", parent=self.root)
            return
        try:
            bb, d, owner, _flags, _dex, qrver = self._common()
        except ValueError as e:
            messagebox.showerror("設定エラー", f"B / N owner の書式: {e}",
                                 parent=self.root)
            return
        out = os.path.join(d, f"ボス_{safe_filename(b['name'])}.png")
        self._run(self.btn_boss_dex, self.st_boss,
                  dict(b=bb, yokai_id=None, item_id=None, qty=1, out=out,
                       n_owner=owner, flags=(), dex=((b["dex"], 1),),
                       qr_version=qrver, compress=self.v_small.get()),
                  f"図鑑のみ {b['name']} = {b['dex']}")

    # -- QRタブ -----------------------------------------------------------
    def _tab_qr(self):
        tab = ttk.Frame(self.nb, padding=14)
        self.nb.add(tab, text="QR 生成")
        self.tab_qr = tab

        common = ttk.Frame(tab)
        common.pack(fill="x")
        ttk.Label(common, text="B", style="Dim.TLabel").pack(side="left")
        self.v_b = tk.StringVar(value=DEFAULT_B)
        ttk.Entry(common, textvariable=self.v_b, width=13).pack(side="left", padx=(6, 14))

        ttk.Label(common, text="N owner", style="Dim.TLabel").pack(side="left")
        self.v_owner = tk.StringVar(value=DEFAULT_OWNER)
        self.cb_owner = ttk.Combobox(common, textvariable=self.v_owner, width=12,
                                     values=OWNER_PRESETS)
        self.cb_owner.pack(side="left", padx=(6, 14))

        ttk.Label(common, text="保存先", style="Dim.TLabel").pack(side="left")
        self.v_dir = tk.StringVar(value=OUT_DIR)
        ttk.Entry(common, textvariable=self.v_dir).pack(
            side="left", fill="x", expand=True, padx=(6, 6))
        ttk.Button(common, text="参照", command=self._pick_dir).pack(side="left")

        # フラグ書き込み（任意）
        frow = ttk.Frame(tab)
        frow.pack(fill="x", pady=(8, 0))
        ttk.Label(frow, text="フラグ", style="Dim.TLabel", width=8,
                  anchor="e").pack(side="left")
        self.v_flags = tk.StringVar()
        ttk.Entry(frow, textvariable=self.v_flags).pack(
            side="left", fill="x", expand=True, padx=(6, 8))
        ttk.Label(frow, text="図鑑", style="Dim.TLabel").pack(side="left")
        self.v_dex = tk.StringVar()
        ttk.Entry(frow, textvariable=self.v_dex, width=14).pack(side="left", padx=(6, 8))
        ttk.Label(frow, text="QR版", style="Dim.TLabel").pack(side="left")
        self.v_qrver = tk.StringVar(value="自動")
        ttk.Combobox(frow, textvariable=self.v_qrver, width=6, state="readonly",
                     values=("自動", "16", "17", "18", "19", "20", "21", "22")).pack(
            side="left", padx=(6, 8))
        self.v_small = tk.BooleanVar(value=True)
        ttk.Checkbutton(frow, text="小さいQR", variable=self.v_small).pack(
            side="left", padx=(0, 6))

        trow = ttk.Frame(tab)
        trow.pack(fill="x", pady=(6, 0))
        ttk.Label(trow, text="対象", style="Dim.TLabel", width=8,
                  anchor="e").pack(side="left")
        self.v_target = tk.StringVar(value="ワンダーニャン")
        ttk.Combobox(trow, textvariable=self.v_target, width=18, state="readonly",
                     values=tuple(BOSS_PRESETS)).pack(side="left", padx=(6, 8))
        ttk.Button(trow, text="適用", command=self._apply_preset).pack(side="left")
        ttk.Button(trow, text="クリア", command=self._clear_writes).pack(
            side="left", padx=(6, 0))
        ttk.Label(trow, text=f"  {FLAG_LEGEND}", style="Dim.TLabel").pack(
            side="left", padx=(10, 0))

        # 妖怪QR
        yf = ttk.Labelframe(tab, text=" 妖怪QR ", padding=12)
        yf.pack(fill="x", pady=(12, 0))
        row = ttk.Frame(yf)
        row.pack(fill="x")
        ttk.Label(row, text="妖怪", style="CardDim.TLabel" if False else "Dim.TLabel",
                  width=8, anchor="e").pack(side="left")
        self.v_yokai = tk.StringVar()
        self.cb_yokai = SearchCombo(row, self.yokai_choices, on_change=self._pick_yokai)
        self.cb_yokai.configure(textvariable=self.v_yokai, width=32)
        self.cb_yokai.pack(side="left", padx=(6, 12))
        self.lb_yokai = ttk.Label(row, text="", style="Dim.TLabel")
        self.lb_yokai.pack(side="left")

        row2 = ttk.Frame(yf)
        row2.pack(fill="x", pady=(8, 0))
        ttk.Label(row2, text="ファイル名", style="Dim.TLabel", width=8,
                  anchor="e").pack(side="left")
        self.v_yokai_file = tk.StringVar()
        ttk.Entry(row2, textvariable=self.v_yokai_file, width=36).pack(
            side="left", padx=(6, 12))
        self.btn_yokai = ttk.Button(row2, text="妖怪QRを生成", style="Accent.TButton",
                                    command=self._gen_yokai)
        self.btn_yokai.pack(side="left")
        self.v_fixed = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="個体値固定(16/8/8/8/8)", variable=self.v_fixed).pack(
            side="left", padx=(10, 0))
        self.st_yokai = ttk.Label(row2, text="", style="Dim.TLabel")
        self.st_yokai.pack(side="left", padx=(12, 0))

        # 性格（気質は種族固定、性格は抽選なので乱数シードで指定する）
        row2b = ttk.Frame(yf)
        row2b.pack(fill="x", pady=(8, 0))
        ttk.Label(row2b, text="気質", style="Dim.TLabel", width=8,
                  anchor="e").pack(side="left")
        self.lb_front = ttk.Label(row2b, text="-", style="Dim.TLabel", width=16,
                                  anchor="w")
        self.lb_front.pack(side="left", padx=(6, 12))
        ttk.Label(row2b, text="性格", style="Dim.TLabel").pack(side="left")
        self.v_nature = tk.StringVar(value="指定しない")
        self.cb_nature = ttk.Combobox(row2b, textvariable=self.v_nature, width=24,
                                      state="readonly", values=("指定しない",))
        self.cb_nature.pack(side="left", padx=(6, 10))
        self.cb_nature.bind("<<ComboboxSelected>>", lambda _e: self._nature_changed())
        self.lb_nature = ttk.Label(row2b, text="", style="Dim.TLabel")
        self.lb_nature.pack(side="left")
        self._nature_cands: list[tuple[int, str, int]] = []
        self._nature_map: dict[str, int] = {}

        # アイテムQR
        itf = ttk.Labelframe(tab, text=" アイテムQR ", padding=12)
        itf.pack(fill="x", pady=(12, 0))
        row3 = ttk.Frame(itf)
        row3.pack(fill="x")
        ttk.Label(row3, text="アイテム", style="Dim.TLabel", width=8,
                  anchor="e").pack(side="left")
        self.v_item = tk.StringVar()
        self.cb_item = SearchCombo(row3, self.item_choices, on_change=self._pick_item)
        self.cb_item.configure(textvariable=self.v_item, width=32)
        self.cb_item.pack(side="left", padx=(6, 12))
        ttk.Label(row3, text="個数", style="Dim.TLabel").pack(side="left")
        self.v_qty = tk.StringVar(value="1")
        ttk.Spinbox(row3, from_=1, to=99, width=4, textvariable=self.v_qty,
                    justify="right").pack(side="left", padx=(6, 12))
        self.lb_item = ttk.Label(row3, text="", style="Dim.TLabel")
        self.lb_item.pack(side="left")

        row4 = ttk.Frame(itf)
        row4.pack(fill="x", pady=(8, 0))
        ttk.Label(row4, text="ファイル名", style="Dim.TLabel", width=8,
                  anchor="e").pack(side="left")
        self.v_item_file = tk.StringVar()
        ttk.Entry(row4, textvariable=self.v_item_file, width=36).pack(
            side="left", padx=(6, 12))
        self.btn_item = ttk.Button(row4, text="アイテムQRを生成", style="Accent.TButton",
                                   command=self._gen_item)
        self.btn_item.pack(side="left")
        self.st_item = ttk.Label(row4, text="", style="Dim.TLabel")
        self.st_item.pack(side="left", padx=(12, 0))

        # 書き込みのみ（アイテムも妖怪も入れない）
        wf = ttk.Labelframe(tab, text=" 書き込みのみ ", padding=12)
        wf.pack(fill="x", pady=(12, 0))
        wrow = ttk.Frame(wf)
        wrow.pack(fill="x")
        ttk.Label(wrow,
                  text="アイテムも妖怪も入れず、上のフラグ／図鑑だけを書く",
                  style="Dim.TLabel").pack(side="left")
        self.btn_flagonly = ttk.Button(wrow, text="フラグのみ",
                                       command=self._gen_flags_only)
        self.btn_flagonly.pack(side="left", padx=(14, 6))
        self.btn_dexonly = ttk.Button(wrow, text="図鑑のみ",
                                      command=self._gen_dex_only)
        self.btn_dexonly.pack(side="left")
        self.st_write = ttk.Label(wrow, text="", style="Dim.TLabel")
        self.st_write.pack(side="left", padx=(12, 0))

        # 一括出力
        bf = ttk.Labelframe(tab, text=" 一括出力 ", padding=12)
        bf.pack(fill="x", pady=(12, 0))
        brow = ttk.Frame(bf)
        brow.pack(fill="x")
        ttk.Button(brow, text="妖怪QR(図鑑込) → yokai/",
                   command=lambda: self._export("yokai")).pack(side="left")
        ttk.Button(brow, text="アイテムQR → item/",
                   command=lambda: self._export("item")).pack(side="left", padx=(8, 0))
        self.btn_batch_stop = ttk.Button(brow, text="中止", state="disabled",
                                         command=lambda: setattr(self, "_batch_stop", True))
        self.btn_batch_stop.pack(side="left", padx=(8, 0))
        self.batch_label = ttk.Label(brow, text="可逆WebP / メタ情報なし",
                                     style="Dim.TLabel")
        self.batch_label.pack(side="left", padx=(12, 0))
        self.pbar = ttk.Progressbar(bf, orient="horizontal", mode="determinate")
        self.pbar.pack(fill="x", pady=(8, 0))

        hint = ttk.Label(tab,
                         text=f"QR {QR_CANVAS}×{QR_CANVAS} / scale {QR_SCALE}（元の形式）  ─  "
                              f"フラグは「ハッシュ:値」、図鑑は「番号:値」（名前も可）。"
                              f"図鑑は遭遇+捕獲を同時に書きます。"
                              f"性格は種族ごとの候補から選べます（乱数シード指定・個体値固定とセット）。"
                              f"入りきらない場合はQR版が自動で上がります",
                         style="Dim.TLabel")
        hint.pack(fill="x", pady=(10, 0))

        self.log = tk.Text(tab, height=8, bg=FIELD, fg=FG, insertbackground=FG,
                           relief="flat", borderwidth=0, font=(self.font, 9),
                           padx=12, pady=8, wrap="word")
        self.log.pack(fill="both", expand=True, pady=(8, 0))
        self.log.configure(state="disabled")

    # -- データ操作 -------------------------------------------------------
    def _matches(self, r, q):
        return (not q or q in self.names.get(r["id"], "").lower()
                or q in f"{r['id']:#010x}" or q in str(r["dex"]))

    def _refresh_yokai(self):
        q = self.q_yokai.get().strip().lower()
        rows = [r for r in self.playable if self._matches(r, q)]
        key = self.sort_key

        def sort_val(r):
            if key == "name":
                return self.names.get(r["id"], "")
            if key == "dex":
                return r["dex"]
            if key == "total":
                return r["total_max"]
            return r["lv1"][("hp1", "pw1", "fx1", "gd1", "sp1").index(key)]

        rows.sort(key=sort_val, reverse=self.sort_desc)
        self.tv.delete(*self.tv.get_children())
        for r in rows:
            self.tv.insert("", "end", iid=str(r["index"]), values=(
                r["dex"], self.names.get(r["id"], f"{r['id']:#010x}"),
                r["lv1"][0], r["lv1"][1], r["lv1"][2], r["lv1"][3],
                r["lv1"][4], r["total_max"]))
        self.yokai_count.configure(text=f"{len(rows)} 件")

    def _sort_by(self, key):
        if self.sort_key == key:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_key = key
            self.sort_desc = key not in ("name",)
        self._refresh_yokai()

    def _on_select(self):
        sel = self.tv.selection()
        if not sel:
            return
        r = next((x for x in self.rows if x["index"] == int(sel[0])), None)
        if r:
            self.selected = r
            self.detail.show(r, self.names.get(r["id"]),
                             self.colmax_lv1, self.colmax)

    def _refresh_items(self):
        q = self.q_item.get().strip().lower()
        self.tvi.delete(*self.tvi.get_children())
        n = 0
        for iid, v in self.items.items():
            if q and q not in v["name"].lower() and q not in f"{iid:#010x}":
                continue
            self.tvi.insert("", "end", iid=str(iid),
                            values=(v["name"], f"{iid:#010x}", v["stack"], v["index"]))
            n += 1
        self.item_count.configure(text=f"{n} 件")

    # -- QR への受け渡し --------------------------------------------------
    def _send_yokai_to_qr(self):
        if not self.selected:
            return
        nm = self.names.get(self.selected["id"], f"{self.selected['id']:#010x}")
        self.v_yokai.set(nm)
        self._pick_yokai(nm)
        self.nb.select(self.tab_qr)
        self.set_status(f"妖怪QR: {nm}")

    def _send_yokai_dex(self):
        """選択中の妖怪の図鑑番号を図鑑欄へ。"""
        if not self.selected:
            return
        r = self.selected
        nm = self.names.get(r["id"], f"{r['id']:#010x}")
        self.v_yokai.set(nm)
        self._pick_yokai(nm)
        self.v_dex.set(f"{r['dex']}:1")
        self.nb.select(self.tab_qr)
        self.set_status(f"図鑑: {nm} = {r['dex']}")

    def _find_yokai(self, text: str):
        t = (text or "").strip()
        if not t:
            return []
        hits = T.resolve_yokai(self.rows, self.names, t)
        if not hits:
            q = norm(t)
            hits = [r for r in self.rows if q in norm(self.names.get(r["id"], ""))]
        return hits

    def _parse_dex(self, text: str):
        """'347:1' でも 'ワンダーニャン' でも受ける。"""
        out = []
        for part in re.split(r"[,;]+", (text or "").strip()):
            part = part.strip()
            if not part:
                continue
            if re.fullmatch(r"(0x[0-9A-Fa-f]+|\d+)(:[+-]?\d+)?", part):
                k, _, v = part.partition(":")
                out.append((int(k, 0), int(v or 1, 0)))
                continue
            hits = self._find_yokai(part)
            if not hits:
                raise ValueError(f"図鑑: {part} が見つかりません")
            out.append((hits[0]["dex"], 1))
        return out

    def _send_item_to_qr(self):
        sel = self.tvi.selection()
        if not sel:
            return
        nm = self.items[int(sel[0])]["name"]
        self.v_item.set(nm)
        self._pick_item(nm)
        self.nb.select(self.tab_qr)
        self.set_status(f"アイテムQR: {nm}")

    # -- 解決 -------------------------------------------------------------
    def _pick_yokai(self, text: str):
        t = text.strip()
        hits = T.resolve_yokai(self.rows, self.names, t)
        if not hits:
            q = norm(t)
            hits = [r for r in self.rows if q and q in norm(self.names.get(r["id"], ""))]
        hits = [r for r in hits if T.is_playable(r)] or hits
        if not hits:
            self._resolved_yokai = None
            self.lb_yokai.configure(text="見つかりません")
            self._refresh_nature(None)
            return
        r = hits[0]
        self._resolved_yokai = r
        nm = self.names.get(r["id"], f"{r['id']:#010x}")
        self.lb_yokai.configure(
            text=f"ID {r['id']:#010x}  図鑑 {r['dex']}  "
                 f"Lv1 {r['lv1'][0]}/{r['lv1'][1]}/{r['lv1'][2]}/{r['lv1'][3]}/{r['lv1'][4]}")
        self.v_yokai_file.set(safe_filename(nm) + ".png")
        self._refresh_nature(r)

    def _refresh_nature(self, r):
        """選択中の妖怪の気質と、性格の候補（種族ごとの表）を出す。"""
        self._nature_cands = []
        self._nature_map = {}
        self.v_nature.set("指定しない")
        self.lb_nature.configure(text="")
        if not r:
            self.lb_front.configure(text="-")
            self.cb_nature.configure(values=("指定しない",))
            return
        front, cands = self.rom.nature_of(r)
        self.lb_front.configure(text=front or "-")
        self._nature_cands = cands
        vals = ["指定しない"]
        for pid, nm, w in cands:
            label = f"{nm}（{w}%）"
            if label in self._nature_map:
                label = f"{nm}（{w}%・{pid}）"
            self._nature_map[label] = pid
            vals.append(label)
        self.cb_nature.configure(values=tuple(vals))

    def _nature_changed(self):
        label = self.v_nature.get()
        pid = self._nature_map.get(label)
        if pid is None:
            self.lb_nature.configure(text="")
            return
        seed = T.nature_seed_for(self._nature_cands, pid)
        if seed is None:
            self.lb_nature.configure(text="この性格は指定できません", foreground=WARN)
            return
        # 性格の抽選は固定個体値モードの第1回なので、固定とセットにする
        self.v_fixed.set(True)
        self.lb_nature.configure(
            text=f"seed {seed:#010x} ／ 個体値は 16/8/8/8/8 固定", foreground=DIM)

    def _pick_item(self, text: str):
        q = text.strip()
        if re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", q) or q.isdigit():
            iid = int(q, 0)
            if iid not in self.items:
                self._resolved_item = None
                self.lb_item.configure(text="見つかりません")
                return
        else:
            cand = [i for i, v in self.items.items() if norm(v["name"]) == norm(q)] or \
                   [i for i, v in self.items.items() if norm(q) in norm(v["name"])]
            if not cand:
                self._resolved_item = None
                self.lb_item.configure(text="見つかりません")
                return
            iid = cand[0]
        self._resolved_item = iid
        self.lb_item.configure(text=f"ID {iid:#010x}")
        self.v_item_file.set(safe_filename(self.items[iid]["name"]) + ".png")

    def _pick_dir(self):
        p = filedialog.askdirectory(title="保存先を選ぶ", initialdir=self.v_dir.get())
        if p:
            self.v_dir.set(p)

    # -- 生成 -------------------------------------------------------------
    def _common(self):
        b = int(self.v_b.get(), 0)
        d = self.v_dir.get().strip() or OUT_DIR
        o = self.v_owner.get().strip()
        owner = int(o, 0) if o else None
        if owner is not None and not (0 <= owner <= 0xFFFFFFFF):
            raise ValueError("N owner が 32bit 範囲外です")
        entries = parse_flags(self.v_flags.get())
        table = self.rom.flag_bits()
        flags = []
        for h, v in entries:
            bit = table.get(h)
            if bit is None:
                raise ValueError(f"フラグ {h:#010x} は ROM の表にありません")
            flags.append((bit, v))
        dex = self._parse_dex(self.v_dex.get())
        if dex and any(not (0 <= i <= 511) for i, _ in dex):
            raise ValueError("図鑑番号は 0〜511")
        ver = self.v_qrver.get().strip()
        qrver = None if ver in ("", "自動", "auto") else int(ver, 0)
        return b, d, owner, flags, dex, qrver

    def _apply_preset(self):
        p = BOSS_PRESETS.get(self.v_target.get())
        if not p:
            return
        f1, f2, f3 = p["flags"]
        self.v_flags.set(f"{f1:#010x}:1, {f2:#010x}:1, {f3:#010x}:0")
        self.v_dex.set(f"{p['dex']}:1")
        self.v_item.set(p["item"])
        self._pick_item(p["item"])
        nm = self.v_target.get()
        self.v_yokai.set(nm)
        self._pick_yokai(nm)
        self.set_status(
            f"{nm}: フラグ3種（特典有効/初回会話済み/当日対戦済み=0）"
            f"＋図鑑{p['dex']}＋{p['item']} を入れました")

    def _clear_writes(self):
        self.v_flags.set("")
        self.v_dex.set("")
        self.set_status("フラグ・図鑑をクリア（従来のQRに戻ります）")

    def _gen_yokai(self):
        if not self._resolved_yokai:
            messagebox.showerror("設定エラー", "妖怪が見つかりません", parent=self.root)
            return
        try:
            b, d, owner, flags, dex, qrver = self._common()
        except ValueError as e:
            messagebox.showerror("設定エラー", f"B / N owner / フラグ / 図鑑 の書式: {e}",
                                 parent=self.root)
            return
        seed = None
        fixed = self.v_fixed.get()
        pid = self._nature_map.get(self.v_nature.get())
        if pid is not None:
            seed = T.nature_seed_for(self._nature_cands, pid)
            if seed is None:
                messagebox.showerror("設定エラー", "この性格は指定できません",
                                     parent=self.root)
                return
            fixed = True
        out = os.path.join(d, self.v_yokai_file.get().strip() or
                           safe_filename(self.names.get(self._resolved_yokai["id"], "yokai")) + ".png")
        self._run(self.btn_yokai, self.st_yokai,
                  dict(b=b, yokai_id=self._resolved_yokai["id"], item_id=None,
                       qty=1, out=out, n_owner=owner, flags=flags, dex=dex,
                       qr_version=qrver, fixed_iv=fixed, nature_seed=seed,
                       compress=self.v_small.get()),
                  f"妖怪 {self.names.get(self._resolved_yokai['id'], '')}"
                  + (f" / 性格 {self.v_nature.get()}" if seed is not None else ""))

    def _gen_item(self):
        if self._resolved_item is None:
            messagebox.showerror("設定エラー", "アイテムが見つかりません", parent=self.root)
            return
        try:
            b, d, owner, flags, dex, qrver = self._common()
            qty = int(self.v_qty.get() or 1)
        except ValueError as e:
            messagebox.showerror("設定エラー",
                                 f"B / 個数 / N owner / フラグ / 図鑑 の書式: {e}",
                                 parent=self.root)
            return
        out = os.path.join(d, self.v_item_file.get().strip() or
                           safe_filename(self.items[self._resolved_item]["name"]) + ".png")
        self._run(self.btn_item, self.st_item,
                  dict(b=b, yokai_id=None, item_id=self._resolved_item,
                       qty=qty, out=out, n_owner=owner, flags=flags, dex=dex,
                       qr_version=qrver, compress=self.v_small.get()),
                  f"アイテム {self.items[self._resolved_item]['name']}")

    # -- 一括出力 ---------------------------------------------------------
    def _yokai_jobs(self, b, owner, base, fixed_iv=False, compress=False):
        outdir = os.path.join(base, "yokai")
        used = set()
        for r in self.playable:
            nm = self.names.get(r["id"], f"{r['id']:08x}")
            fn = safe_filename(nm)
            if fn in used:
                fn = f"{fn}_{r['id']:08x}"
            used.add(fn)
            dex = r["dex"]
            dx = ((dex, 1),) if 1 <= dex <= 511 else ()
            yield dict(b=b, yokai_id=r["id"], item_id=None, qty=1,
                       out=os.path.join(outdir, fn + ".webp"),
                       n_owner=owner, dex=dx,
                       qr_version=None, save_opts=WEBP_OPTS,
                       fixed_iv=fixed_iv, compress=compress)

    def _item_jobs(self, b, owner, base, compress=False):
        outdir = os.path.join(base, "item")
        used = set()
        for iid in sorted(self.items):
            fn = safe_filename(self.items[iid]["name"])
            if fn in used:
                fn = f"{fn}_{iid:08x}"
            used.add(fn)
            yield dict(b=b, yokai_id=None, item_id=iid, qty=1,
                       out=os.path.join(outdir, fn + ".webp"),
                       n_owner=owner, qr_version=None, save_opts=WEBP_OPTS, compress=compress)

    def _boss_jobs(self, b, owner, base, compress=False):
        """ボスは図鑑だけ。遭遇+捕獲の2bitを書くQRを1体1枚で出す。"""
        outdir = os.path.join(base, "boss_dex")
        used = set()
        for bz in self.bosses:
            fn = safe_filename(bz["name"])
            if fn in used:
                fn = f"{fn}_{bz['dex']}"
            used.add(fn)
            yield dict(b=b, yokai_id=None, item_id=None, qty=1,
                       out=os.path.join(outdir, fn + ".png"),
                       n_owner=owner, dex=((bz["dex"], 1),))

    def _export(self, kind):
        try:
            b = int(self.v_b.get(), 0)
            o = self.v_owner.get().strip()
            owner = int(o, 0) if o else None
        except ValueError as e:
            messagebox.showerror("設定エラー", f"B / N owner の書式: {e}",
                                 parent=self.root)
            return
        base = self.v_dir.get().strip() or OUT_DIR
        if kind == "yokai":
            jobs = self._yokai_jobs(b, owner, base, self.v_fixed.get(),
                                     self.v_small.get())
            total, sub = len(self.playable), "yokai"
        elif kind == "boss":
            jobs = self._boss_jobs(b, owner, base, self.v_small.get())
            total, sub = len(self.bosses), "boss"
        else:
            jobs, total, sub = (self._item_jobs(b, owner, base, self.v_small.get()),
                                len(self.items), "item")
        self._batch_stop = False
        self.pbar.configure(maximum=max(1, total), value=0)
        self.btn_batch_stop.configure(state="normal")
        self.batch_label.configure(text=f"{sub}\\ へ出力中… 0/{total}")
        self._log(f"--- 一括出力 ({sub})  {total} 件  B={b:#010x}")

        def worker():
            done = errs = 0
            try:
                for kwargs in jobs:
                    if self._batch_stop:
                        break
                    try:
                        generate(**kwargs)
                    except Exception:
                        errs += 1
                    done += 1
                    if done % 5 == 0 or done == total:
                        self._q.put(lambda d=done: self._batch_progress(d, total))
            finally:
                self._q.put(lambda: self._batch_done(sub, done, total, errs))

        threading.Thread(target=worker, daemon=True).start()

    def _batch_progress(self, done, total):
        self.pbar.configure(value=done)
        self.batch_label.configure(text=f"出力中… {done}/{total}")

    def _batch_done(self, sub, done, total, errs):
        self.btn_batch_stop.configure(state="disabled")
        self.pbar.configure(value=done)
        msg = f"{sub}/ 完了 {done}/{total}" + (f"（失敗 {errs}）" if errs else "")
        self.batch_label.configure(text=msg)
        self._log(msg)
        self.set_status(msg)

    def _gen_flags_only(self):
        try:
            b, d, owner, flags, dex, qrver = self._common()
        except ValueError as e:
            messagebox.showerror("設定エラー", f"B / N owner / フラグ の書式: {e}",
                                 parent=self.root)
            return
        if not flags:
            messagebox.showerror("設定エラー", "フラグ欄が空です", parent=self.root)
            return
        out = os.path.join(d, "flags.png")
        self._run(self.btn_flagonly, self.st_write,
                  dict(b=b, yokai_id=None, item_id=None, qty=1, out=out,
                       n_owner=owner, flags=flags, dex=(), qr_version=qrver, compress=self.v_small.get()),
                  f"フラグのみ {len(flags)}件")

    def _gen_dex_only(self):
        try:
            b, d, owner, flags, dex, qrver = self._common()
        except ValueError as e:
            messagebox.showerror("設定エラー", f"B / N owner / 図鑑 の書式: {e}",
                                 parent=self.root)
            return
        if not dex:
            messagebox.showerror("設定エラー", "図鑑欄が空です", parent=self.root)
            return
        out = os.path.join(d, "dex.png")
        self._run(self.btn_dexonly, self.st_write,
                  dict(b=b, yokai_id=None, item_id=None, qty=1, out=out,
                       n_owner=owner, flags=(), dex=dex, qr_version=qrver, compress=self.v_small.get()),
                  f"図鑑のみ {len(dex)}件")

    def _run(self, btn, state, kwargs, label):
        btn.configure(state="disabled")
        state.configure(text="生成中…")
        self._log(f"--- {label}  B={kwargs['b']:#010x}")

        def worker():
            try:
                msg, err = generate(**kwargs), None
            except Exception as e:  # noqa: BLE001
                msg, err = None, e
            self._q.put(lambda: self._done(btn, state, msg, err))

        threading.Thread(target=worker, daemon=True).start()

    def _done(self, btn, state, msg, err):
        btn.configure(state="normal")
        if err is not None:
            state.configure(text="失敗")
            self._log(f"エラー: {err!r}")
            messagebox.showerror("生成失敗", repr(err), parent=self.root)
            return
        state.configure(text="完了")
        self._log(msg)
        self.set_status(msg)

    def _log(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")


def main():
    if not os.path.exists(T.DEFAULT_ROM):
        print(f"ROM が見つかりません: {T.DEFAULT_ROM}")
        return 1
    root = tk.Tk()
    try:
        App(root)
    except Exception as e:  # noqa: BLE001
        messagebox.showerror("起動失敗", repr(e))
        raise
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
