#!/usr/bin/env python3
"""妖怪ウォッチバスターズ 赤猫団 v2.3（月兎組）QRビルダー。

真打版（yw2gui.py）と同じ見た目・操作で、妖怪 / アイテム / ボス / フラグ / QR のタブを持つ。
Old 3DS と New 3DS で配置が違うため、上部で切り替える。
"""
from __future__ import annotations

import os
import re
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

import ywb_data as D
import ywb_qr as Q

# ---------------------------------------------------------------------------
# 見た目（真打版と同じ）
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

QR_SCALE = 8
QR_CANVAS = 1280
QR_BORDER = 4

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "busters", "qr")
WEBP_OPTS = dict(format="WEBP", lossless=True, quality=100, method=4)


def pick_font(root) -> str:
    fams = set(tkfont.families(root))
    for f in ("Yu Gothic UI", "Meiryo UI", "Meiryo", "MS UI Gothic", "Segoe UI"):
        if f in fams:
            return f
    return "TkDefaultFont"


def safe_filename(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", name).strip().rstrip(".")
    return s or "payload"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.font = pick_font(root)
        self.data = D.load()
        self.layout_key = tk.StringVar(value="old3ds")
        self.current: dict | None = None
        self.preview_img: Image.Image | None = None
        self._preview_photo = None
        self._fullscreen: tk.Toplevel | None = None

        self._build_style()
        self._build_ui()
        self._refresh_yokai()
        self._refresh_items()
        self._refresh_boss()
        self._refresh_trophy()
        self._refresh_flags()

        first_yokai = next((r for r in self.data["yokai"]
                            if str(r.get("category", "")).startswith("通常図鑑")), None)
        if first_yokai is not None:
            self._select_yokai(first_yokai)
        elif self.data["items"]:
            self._select_item(self.data["items"][0])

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
        st.configure("Panel.TFrame", background=PANEL)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("Dim.TLabel", background=BG, foreground=DIM)
        st.configure("H.TLabel", background=BG, foreground=FG, font=(f, 13, "bold"))
        st.configure("Sec.TLabel", background=BG, foreground=ACCENT, font=(f, 10, "bold"))
        st.configure("Warn.TLabel", background=BG, foreground=WARN)

        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", background=PANEL, foreground=DIM,
                     padding=(18, 7), borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected", BG)],
               foreground=[("selected", FG)])

        st.configure("TEntry", fieldbackground=FIELD, foreground=FG,
                     insertcolor=FG, padding=5, borderwidth=1, relief="flat")
        st.map("TEntry", bordercolor=[("focus", ACCENT)])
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

        st.configure("TRadiobutton", background=BG, foreground=FG)
        st.map("TRadiobutton", background=[("active", BG)])

        st.configure("Treeview", background=FIELD, fieldbackground=FIELD,
                     foreground=FG, borderwidth=0, rowheight=23)
        st.map("Treeview", background=[("selected", SEL)],
               foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background=PANEL, foreground=DIM,
                     relief="flat", padding=(6, 6), font=(f, 9, "bold"))
        st.configure("TScrollbar", background=PANEL, troughcolor=FIELD,
                     borderwidth=0, arrowsize=12)
        st.map("TScrollbar", background=[("active", "#2e3542")])

    # -- UI ---------------------------------------------------------------
    def _build_ui(self):
        root = self.root
        root.title("YWB 赤猫団 v2.3（月兎組） — QR ビルダー")
        root.geometry("1180x760")
        root.minsize(980, 620)

        head = ttk.Frame(root, padding=(16, 12, 16, 4))
        head.pack(fill="x")
        ttk.Label(head, text="妖怪ウォッチバスターズ 赤猫団", style="H.TLabel").pack(side="left")
        ttk.Label(head, text=f"  {self.data.get('game', 'v2.3（月兎組）')}",
                  style="Dim.TLabel").pack(side="left", padx=(8, 0))

        layout_box = ttk.Frame(head)
        layout_box.pack(side="right")
        ttk.Label(layout_box, text="機種", style="Dim.TLabel").pack(side="left", padx=(0, 6))
        for key, label in (("old3ds", "Old 3DS"), ("new3ds", "New 3DS")):
            ttk.Radiobutton(layout_box, text=label, value=key, variable=self.layout_key,
                            command=self._layout_changed).pack(side="left", padx=(0, 4))

        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self._tab_yokai()
        self._tab_items()
        self._tab_boss()
        self._tab_trophy()
        self._tab_flags()
        self._tab_qr()
        self.qr_tab = 5

        self.status = ttk.Label(root, text="", style="Dim.TLabel", padding=(16, 0, 16, 8))
        self.status.pack(fill="x")

    def set_status(self, text: str):
        self.status.configure(text=text)

    # -- 共通リスト -------------------------------------------------------
    def _make_list(self, parent, columns):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        keys = [f"c{i}" for i in range(len(columns))]
        tree = ttk.Treeview(frame, columns=keys, show="headings", selectmode="browse")
        for key, (label, width, anchor) in zip(keys, columns):
            tree.heading(key, text=label)
            tree.column(key, width=width, anchor=anchor, stretch=(label == "名前"))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return tree

    # -- 妖怪タブ ---------------------------------------------------------
    def _tab_yokai(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="妖怪")

        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Label(bar, text="検索", style="Dim.TLabel").pack(side="left")
        self.v_yokai_query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.v_yokai_query, width=32)
        entry.pack(side="left", padx=(6, 8))
        entry.bind("<KeyRelease>", lambda _e: self._refresh_yokai())
        ttk.Button(bar, text="IDを直接入力", command=self._ask_yokai_id).pack(side="left")
        ttk.Button(bar, text="QRにする", style="Accent.TButton",
                   command=self._yokai_to_qr).pack(side="right")

        self.y_tree = self._make_list(tab, (("名前", 320, "w"), ("図鑑", 70, "center"),
                                            ("分類", 60, "center"), ("ID", 110, "center")))
        self.y_tree.bind("<<TreeviewSelect>>", lambda _e: self._yokai_selected())

        self.y_info = ttk.Label(tab, text="", style="Dim.TLabel", justify="left",
                                anchor="w", padding=(2, 8, 2, 0))
        self.y_info.pack(fill="x")

    def _refresh_yokai(self):
        q = self.v_yokai_query.get() if hasattr(self, "v_yokai_query") else ""
        self.y_tree.delete(*self.y_tree.get_children())
        rows = [r for r in self.data["yokai"]
                if str(r.get("category", "")).startswith("通常図鑑")]
        for row in rows:
            if not D.yokai_matches(row, q):
                continue
            self.y_tree.insert("", "end", iid=str(row["id_int"]),
                               values=(row.get("name", ""), row.get("dex") or "-",
                                       row.get("category", ""), f"{row['id_int']:#010x}"))

    def _yokai_selected(self):
        sel = self.y_tree.selection()
        if not sel:
            return
        ident = int(sel[0])
        row = next((r for r in self.data["yokai"] if r["id_int"] == ident), None)
        if row:
            self._select_yokai(row)

    def _select_yokai(self, row: dict):
        self.current = {"kind": "yokai", "id": row["id_int"],
                        "name": row.get("name", "妖怪"), "qty": 1, "row": row}
        stats = row.get("stats") or {}
        parts = [f"パラメータID {row['id_int']:#010x}",
                 f"BASE {row.get('base', '')}",
                 f"図鑑 {row.get('dex') if row.get('dex') is not None else '不明'}",
                 str(row.get("category", ""))]
        lv1 = [f"{k} {stats[k]}" for k in ("HP", "ちから", "ようりょく", "まもり") if stats.get(k)]
        lv99 = [f"{k} {stats[k]}" for k in ("HP99", "ちから99", "ようりょく99", "まもり99") if stats.get(k)]
        if lv1:
            parts.append("Lv1 " + " / ".join(lv1))
        if lv99:
            parts.append("Lv99 " + " / ".join(lv99))
        if row.get("note"):
            parts.append(row["note"])
        self.y_info.configure(text="  /  ".join(parts))
        self._render_current()

    def _ask_yokai_id(self):
        text = simpledialog.askstring("妖怪ID", "パラメータID（例: 0xA3A68AA8）", parent=self.root)
        if not text:
            return
        try:
            ident = int(text.strip(), 0)
        except ValueError:
            messagebox.showerror("妖怪ID", "16進数で入力してください", parent=self.root)
            return
        row = next((r for r in self.data["yokai"] if r["id_int"] == ident), None)
        if row is None:
            row = {"id": hex(ident), "id_int": ident, "name": f"ID {ident:#010x}",
                   "dex": None, "category": "", "stats": None}
        self._select_yokai(row)

    def _yokai_to_qr(self):
        self.nb.select(self.qr_tab)

    # -- アイテムタブ -----------------------------------------------------
    def _tab_items(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="アイテム")

        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Label(bar, text="検索", style="Dim.TLabel").pack(side="left")
        self.v_item_query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.v_item_query, width=32)
        entry.pack(side="left", padx=(6, 8))
        entry.bind("<KeyRelease>", lambda _e: self._refresh_items())
        ttk.Button(bar, text="IDを直接入力", command=self._ask_item_id).pack(side="left")

        ttk.Label(bar, text="分類", style="Dim.TLabel").pack(side="left", padx=(16, 4))
        categories = ["すべて"] + sorted({str(i.get("category", "")) for i in self.data["items"]})
        self.v_item_cat = tk.StringVar(value="すべて")
        combo = ttk.Combobox(bar, textvariable=self.v_item_cat, values=categories,
                             state="readonly", width=18)
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_items())

        ttk.Label(bar, text="数量", style="Dim.TLabel").pack(side="left", padx=(16, 4))
        self.v_qty = tk.StringVar(value="99")
        ttk.Spinbox(bar, from_=1, to=99, textvariable=self.v_qty, width=5).pack(side="left")
        ttk.Button(bar, text="QRにする", style="Accent.TButton",
                   command=self._item_to_qr).pack(side="right")

        self.i_tree = self._make_list(tab, (("名前", 360, "w"), ("上限", 70, "center"),
                                            ("99", 60, "center"), ("区分", 60, "center"),
                                            ("ID", 110, "center")))
        self.i_tree.bind("<<TreeviewSelect>>", lambda _e: self._item_selected())

        self.i_info = ttk.Label(tab, text="", style="Dim.TLabel", justify="left",
                                anchor="w", padding=(2, 8, 2, 0))
        self.i_info.pack(fill="x")

    def _refresh_items(self):
        q = self.v_item_query.get() if hasattr(self, "v_item_query") else ""
        cat = self.v_item_cat.get() if hasattr(self, "v_item_cat") else "すべて"
        self.i_tree.delete(*self.i_tree.get_children())
        for item in self.data["items"]:
            if cat != "すべて" and str(item.get("category", "")) != cat:
                continue
            if not D.item_matches(item, q):
                continue
            self.i_tree.insert("", "end", iid=str(item["id_int"]),
                               values=(item.get("name", ""), item.get("stack", ""),
                                       "可" if item.get("qty99") else "1",
                                       item.get("kind", ""), f"{item['id_int']:#010x}"))

    def _item_selected(self):
        sel = self.i_tree.selection()
        if not sel:
            return
        ident = int(sel[0])
        item = next((r for r in self.data["items"] if r["id_int"] == ident), None)
        if item:
            self._select_item(item)

    def _select_item(self, item: dict):
        qty = D.item_qty(item)
        self.v_qty.set(str(qty))
        self.current = {"kind": "item", "id": item["id_int"],
                        "name": item.get("name", "アイテム"), "qty": qty, "row": item}
        note = item.get("note") or ("99個まで可" if item.get("qty99") else "数量1推奨")
        self.i_info.configure(text=f"種類ID {item['id_int']:#010x}  /  上限 {item.get('stack')}  /  {note}")
        self._render_current()

    def _ask_item_id(self):
        text = simpledialog.askstring("アイテムID", "種類ID（例: 0xC96C4451）", parent=self.root)
        if not text:
            return
        try:
            ident = int(text.strip(), 0)
        except ValueError:
            messagebox.showerror("アイテムID", "16進数で入力してください", parent=self.root)
            return
        item = next((r for r in self.data["items"] if r["id_int"] == ident), None)
        if item is None:
            item = {"id": hex(ident), "id_int": ident, "name": f"ID {ident:#010x}",
                    "stack": 99, "kind": "", "qty99": True}
        self._select_item(item)

    def _item_to_qr(self):
        if not self.current or self.current["kind"] != "item":
            return
        try:
            qty = max(1, min(99, int(self.v_qty.get())))
        except ValueError:
            qty = 1
        self.current["qty"] = qty
        self.nb.select(self.qr_tab)
        self._render_current()

    # -- ボス / フラグ -----------------------------------------------------
    def _tab_boss(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="ボス")
        ttk.Label(tab, text="ボス図鑑", style="Sec.TLabel").pack(anchor="w")
        self.boss_note = ttk.Label(tab, text="", style="Dim.TLabel", justify="left")
        self.boss_note.pack(anchor="w", pady=(6, 0))
        self.b_tree = self._make_list(tab, (("図鑑", 70, "center"), ("名前", 360, "w"),
                                            ("分類", 140, "w")))
        self.b_tree.bind("<<TreeviewSelect>>", lambda _e: self._boss_selected())
        row = ttk.Frame(tab)
        row.pack(anchor="w", pady=(8, 0))
        ttk.Button(row, text="QRにする", style="Accent.TButton",
                   command=lambda: self.nb.select(self.qr_tab)).pack(side="left")

    def _refresh_boss(self):
        rows = [r for r in self.data.get("bosses", [])
                if "ボス" in str(r.get("category", ""))]
        self.b_tree.delete(*self.b_tree.get_children())
        for row in rows:
            dex = row.get("dex")
            self.b_tree.insert("", "end", iid=str(dex),
                               values=(dex if dex is not None else "",
                                       row.get("name", ""), row.get("category", "")))
        if rows:
            self.boss_note.configure(text=f"{len(rows)}件（遭遇＋捕獲を書き込み）")
        else:
            self.boss_note.configure(text="Busters.md の図鑑一覧を読み込むと表示されます。")

    def _boss_selected(self):
        sel = self.b_tree.selection()
        if not sel:
            return
        dex = int(sel[0])
        row = next((r for r in self.data["bosses"]
                    if r.get("dex") == dex and "ボス" in str(r.get("category", ""))), None)
        if row:
            self._select_boss(row)

    def _select_boss(self, row: dict):
        self.current = {"kind": "dex", "id": int(row["dex"]),
                        "name": row.get("name", "ボス"), "row": row}
        self._render_current()

    def _tab_trophy(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="トロフィー")

        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Label(bar, text="検索", style="Dim.TLabel").pack(side="left")
        self.v_trophy_query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.v_trophy_query, width=30)
        entry.pack(side="left", padx=(6, 8))
        entry.bind("<KeyRelease>", lambda _e: self._refresh_trophy())
        ttk.Button(bar, text="QRにする", style="Accent.TButton",
                   command=lambda: self.nb.select(self.qr_tab)).pack(side="right")

        self.t_tree = self._make_list(tab, (("No", 60, "center"), ("名前", 360, "w"),
                                            ("ランク", 100, "center"), ("pt", 60, "center")))
        self.t_tree.bind("<<TreeviewSelect>>", lambda _e: self._trophy_selected())
        self.t_note = ttk.Label(tab, text="", style="Dim.TLabel", justify="left",
                                anchor="w", padding=(2, 8, 2, 0))
        self.t_note.pack(fill="x")

    def _refresh_trophy(self):
        q = self.v_trophy_query.get() if hasattr(self, "v_trophy_query") else ""
        self.t_tree.delete(*self.t_tree.get_children())
        rows = self.data.get("trophies", [])
        for row in rows:
            text = D.norm(f"{row.get('name','')} {row.get('no','')}")
            if q and D.norm(q) not in text:
                continue
            self.t_tree.insert("", "end", iid=str(row["hash_int"]),
                               values=(row.get("no", ""), row.get("name", ""),
                                       row.get("rank_label", ""), row.get("points", "")))
        if rows:
            self.t_note.configure(text=f"{len(rows)}件（トロフィー取得を書き込み）")
        else:
            self.t_note.configure(text="trophies.json がありません。")

    def _trophy_selected(self):
        sel = self.t_tree.selection()
        if not sel:
            return
        h = int(sel[0])
        row = next((r for r in self.data["trophies"] if r["hash_int"] == h), None)
        if row:
            self.current = {"kind": "trophy", "id": h, "name": row.get("name", "トロフィー"),
                            "row": row}
            self._render_current()

    def _tab_flags(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="フラグ")
        ttk.Label(tab, text="DLC / ボス戦フラグ", style="Sec.TLabel").pack(anchor="w")
        self.flag_note = ttk.Label(tab, text="", style="Dim.TLabel", justify="left")
        self.flag_note.pack(anchor="w", pady=(6, 0))
        self.f_tree = self._make_list(tab, (("名前", 380, "w"), ("種別", 80, "center"),
                                            ("hash", 110, "center")))
        self.f_tree.bind("<<TreeviewSelect>>", lambda _e: self._flag_selected())
        row = ttk.Frame(tab)
        row.pack(anchor="w", pady=(8, 0))
        ttk.Button(row, text="QRにする", style="Accent.TButton",
                   command=lambda: self.nb.select(self.qr_tab)).pack(side="left")

    def _flag_refs(self):
        seen = {}
        for flag in self.data.get("flags", []):
            if flag.get("group") == "0" and flag.get("name") not in (None, "", "不明"):
                seen.setdefault(flag.get("hash_int"), dict(flag, category="イベント",
                                                         name=flag.get("label") or flag.get("name")))
        for ref in self.data.get("flag_refs", []):
            if ref.get("group") != "0":
                continue
            seen.setdefault(ref.get("hash_int"), dict(ref, category="ミッション",
                                                        name=ref.get("label") or ref.get("mission_name")))
        return seen

    def _refresh_flags(self):
        refs = self._flag_refs()
        self.f_tree.delete(*self.f_tree.get_children())
        for h, ref in refs.items():
            if h is None:
                continue
            self.f_tree.insert("", "end", iid=str(h),
                               values=(ref.get("name") or ref.get("mission_name", ""),
                                       ref.get("category", ""), ref.get("hash", "")))
        if refs:
            self.flag_note.configure(text=f"{len(refs)}件（イベント＋ミッション・グループ0）")
        else:
            self.flag_note.configure(text="Busters.md のフラグ一覧を読み込むと表示されます。")

    def _flag_selected(self):
        sel = self.f_tree.selection()
        if not sel:
            return
        h = int(sel[0])
        ref = self._flag_refs().get(h)
        if ref:
            self._select_flag(ref)

    def _select_flag(self, ref: dict):
        self.current = {"kind": "flag", "id": int(ref["hash_int"]),
                        "name": ref.get("name") or ref.get("mission_name", "フラグ"),
                        "row": ref}
        self._render_current()

    # -- QRタブ -----------------------------------------------------------
    def _tab_qr(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text="QR")

        left = ttk.Frame(tab)
        left.pack(side="left", fill="both", expand=True)
        self.qr_label = tk.Label(left, bg="#ffffff", text="プレビュー", fg="#666666")
        self.qr_label.pack(fill="both", expand=True)

        right = ttk.Frame(tab, width=320)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)

        ttk.Label(right, text="出力", style="Sec.TLabel").pack(anchor="w")
        self.qr_info = ttk.Label(right, text="", style="Dim.TLabel", justify="left",
                                 anchor="w", wraplength=300)
        self.qr_info.pack(anchor="w", fill="x", pady=(6, 12))

        ttk.Button(right, text="PNGで保存", style="Accent.TButton",
                   command=lambda: self._save(False)).pack(fill="x", pady=(0, 6))
        ttk.Button(right, text="可逆WebPで保存",
                   command=lambda: self._save(True)).pack(fill="x", pady=(0, 6))
        ttk.Button(right, text="読み込みやすくする",
                   command=self._open_fullscreen).pack(fill="x", pady=(0, 6))
        ttk.Button(right, text="一括出力", command=self._batch).pack(fill="x", pady=(18, 6))
        ttk.Label(right,
                  text="※ Old / New は上部で切り替え。\n※ 機種を間違えると読み取り後に落ちます。",
                  style="Warn.TLabel", justify="left", wraplength=300).pack(anchor="w", pady=(10, 0))

    def _layout_changed(self):
        self._render_current()
        self.set_status(f"機種: {Q.LAYOUTS[self.layout_key.get()].label}")

    def _render_current(self):
        if not self.current:
            return
        layout = Q.LAYOUTS[self.layout_key.get()]
        kind = self.current["kind"]
        calls = ()
        if kind == "yokai":
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=self.current["id"])
        elif kind == "item":
            img = Q.render(layout, item_id=self.current["id"],
                           item_qty=self.current.get("qty", 1), yokai_id=None)
        elif kind == "dex":
            calls = Q.dex_calls(self.current["id"])
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None, calls=calls)
        elif kind == "trophy":
            calls = Q.trophy_calls([self.current["id"]])
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None, calls=calls)
        else:
            calls = Q.flag_calls([(self.current["id"], 1)])
            img = Q.render(layout, item_id=None, item_qty=0, yokai_id=None, calls=calls)
        self.preview_img = img
        self._preview_photo = ImageTk.PhotoImage(img.resize((520, 520), Image.NEAREST))
        self.qr_label.configure(image=self._preview_photo, text="", bg="#ffffff")

        item = "-" if kind != "item" else f"{self.current['id']:#010x} × {self.current.get('qty', 1)}"
        yokai = "-" if kind != "yokai" else f"{self.current['id']:#010x}"
        extra = "-"
        if kind == "dex":
            extra = f"図鑑 {self.current['id']}（遭遇＋捕獲）"
        elif kind == "flag":
            extra = f"hash {self.current['id']:#010x}"
        elif kind == "trophy":
            extra = f"トロフィー {self.current['row'].get('rank_label', '')} " \
                    f"{self.current['row'].get('points', 0)}pt"
        bits = len(Q.build_bitstream(layout, self.current["id"] if kind == "item" else None,
                                     self.current.get("qty", 1) if kind == "item" else 0,
                                     self.current["id"] if kind == "yokai" else None,
                                     calls))
        version = Q.required_version(bits)
        self.qr_info.configure(
            text=f"{self.current['name']}\n\n"
                 f"機種: {layout.label}\n"
                 f"QR: v{version} / {bits}B\n"
                 f"アイテム: {item}\n"
                 f"妖怪: {yokai}\n"
                 f"追加: {extra}\n"
                 f"B: {Q.B:#010x}")
        self.set_status(f"{self.current['name']}  ({layout.label})  v{version} {bits}B")

    def _default_name(self, ext: str) -> str:
        if not self.current:
            return f"ywb.{ext}"
        suffix = self.layout_key.get()
        row = self.current.get("row") or {}
        if self.current["kind"] == "dex":
            base = f"{self.current['id']:03d}_{safe_filename(self.current['name'])}"
        elif self.current["kind"] == "flag":
            base = f"{self.current['id']:08X}"
        elif self.current["kind"] == "trophy":
            base = f"{self.current['row'].get('no', 0):02d}_{safe_filename(self.current['name'])}"
        else:
            base = safe_filename(row.get("file") or self.current["name"])
        if self.current["kind"] == "item":
            base += f"_{self.current.get('qty', 1)}"
        return f"{base}_{suffix}.{ext}"

    def _save(self, webp: bool):
        if self.preview_img is None:
            return
        ext = "webp" if webp else "png"
        os.makedirs(OUT_DIR, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self.root, initialdir=OUT_DIR, initialfile=self._default_name(ext),
            defaultextension="." + ext,
            filetypes=[("WebP", "*.webp")] if webp else [("PNG", "*.png")])
        if not path:
            return
        (self.preview_img.save(path, **WEBP_OPTS) if webp else self.preview_img.save(path))
        self.set_status(f"保存: {path}")

    def _open_fullscreen(self):
        if self.preview_img is None:
            return
        if self._fullscreen is not None and self._fullscreen.winfo_exists():
            self._fullscreen.destroy()
        top = tk.Toplevel(self.root)
        self._fullscreen = top
        top.configure(bg="#ffffff")
        top.attributes("-fullscreen", True)
        top.bind("<Escape>", lambda _e: top.destroy())
        top.bind("<Button-1>", lambda _e: top.destroy())

        img = self.preview_img.convert("L")
        bbox = img.point(lambda v: 255 if v < 128 else 0).getbbox()
        if bbox:
            pad = 4 * QR_SCALE
            img = img.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                            min(img.width, bbox[2] + pad), min(img.height, bbox[3] + pad)))
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        factor = max(1, int(min(sw, sh) * 0.94 / max(img.size)))
        img = img.resize((img.width * factor, img.height * factor), Image.NEAREST)
        photo = ImageTk.PhotoImage(img)
        label = tk.Label(top, image=photo, bg="#ffffff", bd=0)
        label.image = photo
        label.pack(expand=True)

    def _batch(self):
        try:
            import ywb_export
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("一括出力", f"ywb_export.py を読み込めません: {exc}", parent=self.root)
            return
        out = filedialog.askdirectory(parent=self.root, initialdir=os.path.join(BASE_DIR, "busters"),
                                      title="一括出力の保存先")
        if not out:
            return
        try:
            counts = ywb_export.export_all(out, self.data)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("一括出力", str(exc), parent=self.root)
            return
        self.set_status("一括出力: " + ", ".join(f"{k}={v}" for k, v in counts.items()))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
