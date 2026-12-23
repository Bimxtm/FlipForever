"""FlipForever desktop app (tkinter, no extra installs needed)."""
from __future__ import annotations

import dataclasses
import datetime as dt
import math
import os
import re
import subprocess
import threading
import time
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox, simpledialog, ttk

import sys
import webbrowser

from . import blizzard_prices, demo, engine, i18n, store, updater
from .i18n import tr
from .engine import money
from .version import GITHUB_REPO, VERSION


def _read_doc(name):
    try:
        return (store.APP_DIR / name).read_text(encoding="utf-8")
    except OSError:
        return f"({name} not found)"

BG = "#14171c"
PANEL = "#1c2027"
CARD = "#232833"
FG = "#e6e8eb"
MUTED = "#8b93a1"
ACCENT = "#3ddc97"
GOLD = "#f2c14e"
RED = "#ff6b6b"
STRIPE = "#20252d"
BLUE = "#6aa9ff"
LINE = "#39404d"
FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI Semibold", 10)

SCALE = 1.0         # screen pixels per pixel written in this file: 2.0 on a screen set to 200%


def px(n):
    """A size in screen pixels. Padding and frame sizes are scaled by themselves (see _scaled_options)."""
    return round(n * SCALE)


_PIXEL_OPTIONS = {"padx", "pady", "ipadx", "ipady", "padding", "spacing1", "spacing2", "spacing3", "lmargin1", "lmargin2"}
_plain_options = tk.Misc._options


def _scaled_options(self, cnf, kw=None):
    """Every tkinter widget and pack/grid call hands its options through here: scale the ones given in pixels."""
    opts = {**(cnf or {}), **(kw or {})} if not isinstance(cnf, (tuple, list)) else tk._cnfmerge((cnf, kw or {}))
    for k, v in opts.items():
        if k in _PIXEL_OPTIONS or (k in ("width", "height") and isinstance(self, (tk.Frame, ttk.Frame))):
            if isinstance(v, (tuple, list)):
                opts[k] = tuple(px(x) for x in v)
            elif isinstance(v, (int, float)):
                opts[k] = px(v)
    return _plain_options(self, opts)


tk.Misc._options = _scaled_options


def _sharp_text():
    """Tell Windows this app scales itself; otherwise it stretches the window and the text gets blurry.
    shortcut: uses the main screen's scale, on a second screen with another one Windows still stretches."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


class Chart(tk.Canvas):
    """A canvas drawn in unscaled pixels; everything put on it is scaled to the screen."""
    def winfo_width(self):
        return super().winfo_width() / SCALE

    def winfo_height(self):
        return super().winfo_height() / SCALE

    def _create(self, kind, args, kw):
        item = super()._create(kind, args, kw)
        self.scale(item, 0, 0, SCALE, SCALE)
        if kw.get("width"):
            self.itemconfigure(item, width=kw["width"] * SCALE)
        return item


def ago(t):
    if not t:
        return "never"
    s = int(time.time() - t)
    if s < 90:
        return "just now"
    if s < 5400:
        return f"{s // 60} min ago"
    if s < 172800:
        return f"{s // 3600} h ago"
    return f"{s // 86400} days ago"


def read_percent(text: str) -> float:
    """"20%", "20" and the older way of writing it, "0.20", all mean 0.2."""
    n = float(text.replace("%", "").replace(",", "."))
    if not 0 <= n < 1000:       # also refuses "nan"
        raise ValueError(text)
    return n if n < 1 and "%" not in text else round(n / 100, 6)


def tr_padded(text: str) -> str:
    """tr() for labels with spacing around them ("   search:")."""
    core = text.strip()
    if not core:
        return text
    start = text.index(core)
    return text[:start] + tr(core) + text[start + len(core):]


def translate_widgets(widget) -> int:
    """Translate the fixed texts of every widget below `widget`: labels, buttons, checkboxes and
    table headings. Texts set later from code (status lines, numbers) are not touched."""
    n = 0
    try:
        text = widget.cget("text")
    except (tk.TclError, AttributeError):
        text = None
    if isinstance(text, str) and text:
        new = tr_padded(text)
        if new != text:
            widget.configure(text=new)
            n += 1
    if isinstance(widget, ttk.Treeview):
        for col in widget["columns"]:
            head = widget.heading(col, "text")
            if head and tr(head) != head:
                widget.heading(col, text=tr(head))
                n += 1
    for child in widget.winfo_children():
        n += translate_widgets(child)
    return n


class App(tk.Tk):
    def __init__(self):
        global SCALE
        _sharp_text()
        super().__init__()
        SCALE = max(1.0, self.winfo_fpixels("1i") / 96)
        self.title(f"FlipForever {VERSION} - by Alix")
        self.geometry(f"{px(1180)}x{px(760)}")
        self.minsize(px(980), px(620))
        self.configure(bg=BG)
        try:
            self.iconbitmap(str(store.APP_DIR / "flipforever.ico"))
        except (tk.TclError, OSError):
            pass
        self.settings = store.Settings.load()
        i18n.set_language(self.settings.language)
        self._restore_window()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.con = store.connect()
        self.realm = None
        self.model, self.ledger, self.learned, self.deals = {}, None, None, []
        self.trends = {}
        self.last_mtime = 0
        self._style()
        self._build()
        self._first_run()
        self.refresh()
        self.after(3000, self._watch)
        self.after(1500, self._startup_updates)
        self.prices_busy, self.prices_job = False, self.after(5000, self._update_prices)

    # ------------------------------------------------------------- window size/position
    def _restore_window(self):
        """Open where you left it - unless that spot is off-screen now (monitor unplugged). Saved unscaled."""
        m = re.fullmatch(r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", self.settings.window or "")
        if m:
            w, h, x, y = (px(int(v)) for v in m.groups())
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            if w >= px(600) and h >= px(400) and -w // 2 < x < sw - px(100) and 0 <= y < sh - px(100):
                self.geometry(f"{w}x{h}+{x}+{y}")
        if self.settings.window_zoomed:
            try:
                self.state("zoomed")
            except tk.TclError:
                pass

    def _on_close(self):
        try:
            zoomed = self.state() == "zoomed"
            self.settings.window_zoomed = zoomed
            if not zoomed and self.state() == "normal":
                self.settings.window = re.sub(r"\d+", lambda n: str(round(int(n[0]) / SCALE)), self.geometry())
            self.settings.save()
        except (tk.TclError, OSError):
            pass
        self.destroy()

    def _language_changed(self):
        name = self.lang_var.get()
        code = next((c for c, n in i18n.LANGUAGES.items() if n == name), "enUS")
        self.settings.language = code
        self.settings.save()
        self.status(f"{name}: " + i18n.TRANSLATIONS.get(code, {}).get(
            "Language changes apply after restarting the app.", "Language changes apply after restarting the app."))

    # ------------------------------------------------------------- styling
    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, font=FONT, bordercolor=PANEL)
        for name in ("Treeview", "TEntry", "TScrollbar", "TCheckbutton"):      # clam draws these in white otherwise
            st.configure(name, bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL)
        st.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", PANEL)])
        st.configure("TScrollbar", background=LINE, troughcolor=PANEL, arrowcolor=MUTED, gripcount=0, arrowsize=px(12))
        st.map("TScrollbar", background=[("disabled", PANEL), ("active", MUTED)])
        st.configure("TCheckbutton", indicatorsize=px(14), indicatorbackground=PANEL, indicatorforeground="#08140f",
                     upperbordercolor=MUTED, lowerbordercolor=MUTED)
        st.map("TCheckbutton", indicatorbackground=[("selected", ACCENT)], background=[("active", BG)])
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("Muted.TLabel", foreground=MUTED)
        st.configure("Card.TLabel", background=CARD, foreground=MUTED)
        st.configure("CardValue.TLabel", background=CARD, foreground=FG, font=("Segoe UI Semibold", 17))
        st.configure("Title.TLabel", font=("Segoe UI Semibold", 16))
        st.configure("H.TLabel", font=("Segoe UI Semibold", 12))
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(px(9), px(7)), font=FONT_B)
        st.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", FG)])
        st.configure("TButton", background=CARD, foreground=FG, padding=(px(12), px(6)), borderwidth=0)
        st.map("TButton", background=[("active", "#2d3441")])
        st.configure("Accent.TButton", background=ACCENT, foreground="#08140f", font=FONT_B)
        st.map("Accent.TButton", background=[("active", "#5fe8ac")])
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=px(26), borderwidth=0)
        st.configure("Treeview.Heading", background=CARD, foreground=MUTED, font=FONT_B, borderwidth=0)
        st.map("Treeview", background=[("selected", "#2f4a3f")])
        for part in ("Treeview.Cell", "Treeview.Heading"):      # room between a right and a left aligned column
            st.configure(part, padding=(px(4), 0))
        st.configure("TCheckbutton", background=BG, foreground=FG)
        st.configure("TCombobox", fieldbackground=PANEL, background=CARD, foreground=FG, arrowcolor=FG, arrowsize=px(12),
                     bordercolor=CARD, lightcolor=PANEL, darkcolor=PANEL)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)],
               selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", FG)])
        st.configure("TNotebook", bordercolor=CARD, lightcolor=BG, darkcolor=BG)
        st.configure("TNotebook.Tab", bordercolor=CARD, lightcolor=PANEL, darkcolor=PANEL)
        st.map("TNotebook.Tab", lightcolor=[("selected", CARD), ("", PANEL)], padding=[("selected", (px(9), px(7)))])
        st.layout("TNotebook", [("Notebook.client", {"sticky": "nswe"})])
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        st.configure("TEntry", fieldbackground=PANEL, foreground=FG, insertcolor=FG)
        st.configure("TSpinbox", fieldbackground=PANEL, foreground=FG, arrowcolor=FG)
        # 2.4: sidebar navigation instead of a long tab row (the notebook keeps the pages, its tabs are hidden)
        st.configure("Pages.TNotebook", background=BG, borderwidth=0)
        st.layout("Pages.TNotebook.Tab", [])
        st.configure("Side.TFrame", background=PANEL)
        st.configure("Side.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI Semibold", 8))
        st.configure("Nav.TButton", background=PANEL, foreground=MUTED, anchor="w", padding=(px(14), px(7)), font=FONT,
                     borderwidth=0, focusthickness=0)
        st.map("Nav.TButton", background=[("active", CARD)], foreground=[("active", FG)])
        st.configure("NavOn.TButton", background=CARD, foreground=FG, anchor="w", padding=(px(14), px(7)), font=FONT_B,
                     borderwidth=0, focusthickness=0)
        st.map("NavOn.TButton", background=[("active", CARD)])
        st.configure("Page.TLabel", font=("Segoe UI Semibold", 15), foreground=FG)
        st.configure("PageSub.TLabel", foreground=MUTED)

    # ------------------------------------------------------------- layout
    def _build(self):
        top = ttk.Frame(self, padding=(16, 12))
        top.pack(fill="x")
        ttk.Label(top, text="FlipForever", style="Title.TLabel", foreground=ACCENT).pack(side="left")
        ttk.Label(top, text="  " + tr("realm:"), style="Muted.TLabel").pack(side="left", padx=(18, 4))
        self.realm_var = tk.StringVar()
        self.realm_box = ttk.Combobox(top, textvariable=self.realm_var, state="readonly", width=22)
        self.realm_box.pack(side="left")
        self.realm_box.bind("<<ComboboxSelected>>", lambda e: self._realm_changed())
        ttk.Label(top, text="  " + tr("character:"), style="Muted.TLabel").pack(side="left", padx=(14, 4))
        self.char_var = tk.StringVar()
        self.char_box = ttk.Combobox(top, textvariable=self.char_var, state="readonly", width=13)
        self.char_box.pack(side="left")
        self.char_box.bind("<<ComboboxSelected>>", lambda e: self._char_changed())
        ttk.Label(top, text="  " + tr("budget:"), style="Muted.TLabel").pack(side="left", padx=(14, 4))
        self.budget_var = tk.StringVar()
        self.budget_entry = ttk.Entry(top, textvariable=self.budget_var, width=7)
        self.budget_entry.pack(side="left")
        self.budget_entry.bind("<Return>", lambda e: self._budget_changed())
        self.budget_entry.bind("<FocusOut>", lambda e: self._budget_changed())
        self.char_gold = tk.StringVar()
        ttk.Label(top, textvariable=self.char_gold, style="Muted.TLabel").pack(side="left", padx=(4, 0))
        ttk.Button(top, text=tr("Build shopping list"), style="Accent.TButton", command=self.build_plan).pack(side="right")
        ttk.Button(top, text=tr("Import"), command=self.import_now).pack(side="right", padx=8)

        self.status_var = tk.StringVar(value="Ready.")
        bar = ttk.Frame(self, padding=(16, 4))
        bar.pack(side="bottom", fill="x")
        ttk.Label(bar, textvariable=self.status_var, style="Muted.TLabel").pack(side="left")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.sidebar = ttk.Frame(body, style="Side.TFrame", width=200, padding=(0, 8))
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        content = ttk.Frame(body, padding=(16, 6, 12, 0))
        content.pack(side="left", fill="both", expand=True)
        head = ttk.Frame(content)
        head.pack(fill="x", pady=(0, 6))
        self.page_title = tk.StringVar()
        self.page_sub = tk.StringVar()
        ttk.Label(head, textvariable=self.page_title, style="Page.TLabel").pack(side="left")
        ttk.Label(head, textvariable=self.page_sub, style="PageSub.TLabel").pack(side="left", padx=(12, 0), pady=(5, 0))
        self.nb = ttk.Notebook(content, style="Pages.TNotebook")
        self.nb.pack(fill="both", expand=True, pady=(0, 4))
        self.tab_dash = ttk.Frame(self.nb, padding=14)
        self.tab_deals = ttk.Frame(self.nb, padding=10)
        self.tab_sell = ttk.Frame(self.nb, padding=10)
        self.tab_hist = ttk.Frame(self.nb, padding=10)
        self.tab_learn = ttk.Frame(self.nb, padding=10)
        self.tab_set = ttk.Frame(self.nb, padding=14)
        self.tab_adv = ttk.Frame(self.nb, padding=10)
        self.tab_gather = ttk.Frame(self.nb, padding=10)
        self.tab_about = ttk.Frame(self.nb, padding=14)
        self.tab_comm = ttk.Frame(self.nb, padding=10)
        self.nb.add(self.tab_comm, text="Community")
        for tab, name in ((self.tab_dash, "Dashboard"), (self.tab_deals, "Deals"), (self.tab_sell, "Inventory & selling"),
                          (self.tab_hist, "Trade history"), (self.tab_learn, "What it learned"),
                          (self.tab_adv, "Advisor"), (self.tab_gather, "Gathering"),
                          (self.tab_set, "Settings"), (self.tab_about, "About & updates")):
            self.nb.add(tab, text=name)
        self.bind_all("<MouseWheel>", self._wheel)
        self.unbind_class("TCombobox", "<MouseWheel>")      # scrolling past a list must not change its value
        self._build_nav()
        self._build_about()
        self._build_dash()
        self._build_deals()
        self._build_sell()
        self._build_hist()
        self._build_learn()
        self._build_advisor()
        self._build_gather()
        self._build_settings()
        self._build_help()
        self._build_community()
        if i18n.language() != "enUS":
            translate_widgets(self)

    # sidebar: pages grouped by what you're doing, with a one-line explanation on top of each page
    NAV = (
        ("TRADING", (
            ("tab_dash", "Dashboard", "profit, stock and what to do next"),
            ("tab_deals", "Deals", "everything worth buying, best first"),
            ("tab_sell", "Inventory & selling", "what you hold and the prices the addon posts at"),
            ("tab_hist", "Trade history", "every buy, post, sale and expiry"),
            ("tab_learn", "What it learned", "sell chances, price accuracy and margin tuning"),
        )),
        ("CHARACTER", (
            ("tab_adv", "Advisor", "your build, gear and next steps"),
            ("tab_gather", "Gathering", "gold per hour by zone and resource"),
        )),
        ("APP", (
            ("tab_comm", "Community", "updates, roadmap, bug reports and suggestions"),
            ("tab_set", "Settings", "budget, speed rules and your WoW folder"),
            ("tab_about", "About & updates", "how to use, news, changelog and updates"),
        )),
    )

    def _build_nav(self):
        self.nav_buttons = {}
        self.nav_bars = {}
        self.nav_info = {}
        for section, pages in self.NAV:
            ttk.Label(self.sidebar, text=tr(section), style="Side.TLabel").pack(anchor="w", padx=16, pady=(12, 4))
            for attr, label, sub in pages:
                tab = getattr(self, attr)
                row = tk.Frame(self.sidebar, bg=PANEL)
                row.pack(fill="x", padx=(0, 6), pady=1)
                bar = tk.Frame(row, bg=PANEL, width=3)          # accent marker for the open page
                bar.pack(side="left", fill="y")
                b = ttk.Button(row, text=tr(label), style="Nav.TButton", command=lambda t=tab: self.nb.select(t))
                b.pack(side="left", fill="x", expand=True, padx=(3, 0))
                self.nav_buttons[str(tab)] = b
                self.nav_bars[str(tab)] = bar
                self.nav_info[str(tab)] = (tr(label), tr(sub))
        ttk.Label(self.sidebar, text=f"v{VERSION}", style="Side.TLabel").pack(side="bottom", anchor="w", padx=16, pady=8)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._nav_changed())
        self._nav_changed()

    def _nav_changed(self):
        cur = self.nb.select()
        for key, b in self.nav_buttons.items():
            b.configure(style="NavOn.TButton" if key == cur else "Nav.TButton")
            self.nav_bars[key].configure(bg=ACCENT if key == cur else PANEL)
        title, sub = self.nav_info.get(cur, ("", ""))
        self.page_title.set(title)
        self.page_sub.set(sub)

    # about & updates
    def add_shortcuts(self, quiet=False):
        try:
            updater.make_shortcuts()
            self.upd_status.set("FlipForever is on your desktop and in the Start menu.")
        except (updater.UpdateError, OSError, subprocess.SubprocessError) as e:
            if not quiet:
                self.upd_status.set(str(e))

    def copy_bug_report(self):
        text = engine.bug_report_text(self.settings, VERSION)
        self.clipboard_clear()
        self.clipboard_append(text)
        self.upd_status.set("Bug report info copied: versions, setup and the addon's last errors. "
                            "Paste it into your report and add what you did and what happened.")

    def _build_about(self):
        f = self.tab_about
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text=f"FlipForever {VERSION}", style="Title.TLabel", foreground=ACCENT).pack(side="left")
        ttk.Label(top, text=f"   by Alix  ·  updates from github.com/{GITHUB_REPO}", style="Muted.TLabel").pack(side="left")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(10, 0))
        self.upd_check_btn = ttk.Button(row, text="Check for updates", style="Accent.TButton", command=self.check_updates)
        self.upd_check_btn.pack(side="left")
        self.upd_install_btn = ttk.Button(row, text="Install update", command=self.install_update, state="disabled")
        self.upd_install_btn.pack(side="left", padx=8)
        ttk.Button(row, text="Open on GitHub", command=lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}/releases")).pack(side="left")
        ttk.Button(row, text="Copy bug report info", command=self.copy_bug_report).pack(side="left", padx=8)
        ttk.Button(row, text="Add to desktop and Start menu", command=self.add_shortcuts).pack(side="left")
        self.upd_status = tk.StringVar(value="")
        self._text(f, "Muted.TLabel", textvariable=self.upd_status).pack(fill="x", pady=(8, 0))
        opts = ttk.Frame(f)
        opts.pack(fill="x", pady=(10, 0))
        self.auto_upd_var = tk.BooleanVar(value=self.settings.auto_check_updates)
        ttk.Checkbutton(opts, text="Check for updates when the app starts", variable=self.auto_upd_var,
                        command=self._save_update_opts).pack(side="left")
        self.beta_var = tk.BooleanVar(value=self.settings.beta_updates)
        ttk.Checkbutton(opts, text="Get beta versions (for testing)", variable=self.beta_var,
                        command=self._save_update_opts).pack(side="left", padx=(12, 0))
        self.token_var = tk.StringVar(value=self.settings.github_token)
        if self.settings.github_token:      # from when the repository was private; clear it here
            ttk.Label(opts, text="GitHub token:", style="Muted.TLabel").pack(side="left", padx=(16, 0))
            e = ttk.Entry(opts, textvariable=self.token_var, width=24, show="•")
            e.pack(side="left", padx=6)
            e.bind("<FocusOut>", lambda _e: self._save_update_opts())
        # going back to an older version (switch: Settings, version_picker)
        self._old_releases = []
        if self.settings.version_picker:
            pick = ttk.Frame(f)
            pick.pack(fill="x", pady=(10, 0))
            ttk.Label(pick, text="Use another version:", style="Muted.TLabel").pack(side="left")
            self.ver_var = tk.StringVar(value="")
            self.ver_box = ttk.Combobox(pick, textvariable=self.ver_var, values=[], state="readonly", width=22)
            self.ver_box.pack(side="left", padx=6)
            ttk.Button(pick, text="Load versions", command=self.load_versions).pack(side="left")
            ttk.Button(pick, text="Install this version", command=self.install_version).pack(side="left", padx=8)
        # How to use, Update news and Changelog share one notebook (fewer pages in the sidebar)
        panes = ttk.Notebook(f)
        panes.pack(fill="both", expand=True, pady=(12, 0))
        self.tab_help = ttk.Frame(panes, padding=4)
        panes.add(self.tab_help, text="How to use")
        pages = []
        for title in ("Update news", "Changelog"):
            page = ttk.Frame(panes, padding=4)
            panes.add(page, text=title)
            t = tk.Text(page, bg=PANEL, fg=FG, relief="flat", wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
            t.pack(fill="both", expand=True)
            pages.append(t)
        self.news_text, self.log_text = pages
        for t in (self.news_text, self.log_text):
            t.tag_configure("h1", font=("Segoe UI Semibold", 13), foreground=ACCENT, spacing3=4)
            t.tag_configure("h2", font=("Segoe UI Semibold", 11), foreground=GOLD, spacing1=8)
            t.tag_configure("h3", font=FONT_B, foreground=FG, spacing1=4)
        self._show_markdown(self.news_text, _read_doc("NEWS.md"))
        self._show_markdown(self.log_text, _read_doc("CHANGELOG.md"))
        self._release = None

    # community: updates, roadmap, bug tickets, suggestions, top reporters (community.py)
    def _build_community(self):
        from . import community
        self.comm = community
        f = self.tab_comm
        top = ttk.Frame(f)
        top.pack(fill="x")
        self.comm_info = tk.StringVar()
        ttk.Label(top, textvariable=self.comm_info, style="Muted.TLabel").pack(side="left")
        ttk.Button(top, text="Refresh", command=self._comm_refresh).pack(side="right")
        nb = ttk.Notebook(f)
        nb.pack(fill="both", expand=True, pady=(8, 0))

        def text_page(title):
            page = ttk.Frame(nb, padding=8)
            nb.add(page, text=title)
            t = tk.Text(page, bg=PANEL, fg=FG, relief="flat", wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
            t.pack(fill="both", expand=True)
            t.tag_configure("h1", font=("Segoe UI Semibold", 13), foreground=ACCENT, spacing3=4)
            t.tag_configure("h2", font=("Segoe UI Semibold", 11), foreground=GOLD, spacing1=8)
            t.tag_configure("h3", font=FONT_B, foreground=FG, spacing1=4)
            return t

        def tree_page(page, cols, widths):
            tv = ttk.Treeview(page, columns=cols, show="headings", height=12)
            for c, w in zip(cols, widths):
                tv.heading(c, text=c)
                tv.column(c, width=px(w), anchor="w", stretch=(w >= 300))
            tv.pack(fill="both", expand=True, pady=(8, 0))
            return tv

        def form(page, label, kind):
            box = ttk.Frame(page)
            box.pack(fill="x")
            ttk.Label(box, text=label, style="H.TLabel").pack(anchor="w")
            t = tk.Text(box, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", wrap="word", height=4,
                        font=("Segoe UI", 10), padx=8, pady=6)
            t.pack(fill="x", pady=(4, 4))
            row = ttk.Frame(box)
            row.pack(fill="x")
            msg = tk.StringVar()
            ttk.Button(row, text="Send", style="Accent.TButton",
                       command=lambda: self._comm_send(kind, t, msg)).pack(side="left")
            ttk.Label(row, textvariable=msg, style="Muted.TLabel").pack(side="left", padx=10)

        self.comm_updates = text_page("Updates")
        self.comm_road = text_page("Roadmap")
        bugs = ttk.Frame(nb, padding=8)
        nb.add(bugs, text="Bug reports")
        form(bugs, "Report a bug: what happened, and what you did right before", "bug")
        self.comm_bugs = tree_page(bugs, ("Ticket", "Status", "Report", "Yours"), (80, 150, 560, 60))
        sugg = ttk.Frame(nb, padding=8)
        nb.add(sugg, text="Suggestions")
        form(sugg, "Suggest an idea (the developer reviews each suggestion first)", "suggestion")
        self.comm_sugg = tree_page(sugg, ("Status", "Suggestion", "Yours"), (150, 620, 60))
        board = ttk.Frame(nb, padding=8)
        nb.add(board, text="Top reporters")
        ttk.Label(board, text="Confirmed bugs count double, shipped suggestions once. Set a nickname in Settings "
                  "to be listed.", style="Muted.TLabel").pack(anchor="w")
        self.comm_board = tree_page(board, ("#", "Nickname", "Confirmed bugs", "Shipped suggestions"), (40, 220, 140, 160))
        gold = ttk.Frame(nb, padding=8)
        nb.add(gold, text="Gold scoreboard")
        ttk.Label(gold, text="Total profit from flipping, for players who turned on Gold scoreboard in Settings "
                  "(with a nickname). Updated once a day.", style="Muted.TLabel").pack(anchor="w")
        self.comm_gold = tree_page(gold, ("#", "Nickname", "Earned gold"), (40, 260, 160))
        if self.settings.rules_page:
            self._show_markdown(text_page("Rules"), _read_doc("docs/RULES.md"))
        # this week's plan and the in-game test checklist (was its own page in the sidebar)
        self.tab_dev = ttk.Frame(nb, padding=8)
        nb.add(self.tab_dev, text="Development")
        self._build_dev()
        self.comm_owner = None
        if community.is_owner():
            own = ttk.Frame(nb, padding=8)
            nb.add(own, text="Developer")
            row = ttk.Frame(own)
            row.pack(fill="x")
            ttk.Label(row, text="Add a suggestion to the work list:").pack(side="left")
            ev = tk.StringVar()
            ttk.Entry(row, textvariable=ev, width=80).pack(side="left", padx=6)
            src = tk.StringVar(value="own")
            ttk.Combobox(row, textvariable=src, values=["own", "Discord"], width=9, state="readonly").pack(side="left")
            ttk.Button(row, text="Add", style="Accent.TButton",
                       command=lambda: (ev.get().strip() and community.owner_add(ev.get(), src.get()),
                                        ev.set(""), self._comm_fill_owner())).pack(side="left", padx=6)
            # players' reports come in here (no Discord reading needed)
            r0 = ttk.Frame(own)
            r0.pack(fill="x", pady=(10, 0))
            ttk.Label(r0, text="Waiting for approval", style="H.TLabel").pack(side="left")
            ttk.Button(r0, text="Get new reports", command=self._comm_get_reports).pack(side="left", padx=(12, 4))
            ttk.Button(r0, text="Paste reports...", command=self._comm_paste_reports).pack(side="left")
            self.comm_reader_msg = tk.StringVar(value="" if community.reader_ready() else
                                                "Report reader not set up: use Paste, or see docs/DISCORD_BOT.md.")
            ttk.Label(r0, textvariable=self.comm_reader_msg, style="Muted.TLabel").pack(side="left", padx=10)
            self.comm_inbox = tree_page(own, ("id", "Kind", "From", "Text"), (80, 90, 120, 640))
            self.comm_inbox.configure(height=6)
            r2 = ttk.Frame(own)
            r2.pack(fill="x", pady=4)
            ttk.Button(r2, text="Approve idea / Confirm bug", command=lambda: self._comm_decide(True)).pack(side="left")
            ttk.Button(r2, text="Decline idea / Not reproducible",
                       command=lambda: self._comm_decide(False)).pack(side="left", padx=6)
            ttk.Label(own, text="Suggestion list (worked from in this order)", style="H.TLabel").pack(anchor="w", pady=(8, 0))
            self.comm_owner = tree_page(own, ("id", "Status", "Source", "Date", "Suggestion"), (80, 130, 80, 90, 560))
            r4 = ttk.Frame(own)
            r4.pack(fill="x", pady=4)
            ttk.Button(r4, text="Focus first", command=lambda: self._comm_owner_sel(self.comm.owner_focus)).pack(side="left")
            ttk.Button(r4, text="Move up", command=lambda: self._comm_owner_sel(lambda i: self.comm.owner_move(i, -1))).pack(side="left", padx=6)
            ttk.Button(r4, text="Move down", command=lambda: self._comm_owner_sel(lambda i: self.comm.owner_move(i, 1))).pack(side="left")
            ttk.Button(r4, text="Remove selected", command=self._comm_owner_remove).pack(side="left", padx=6)
            ttk.Label(r4, text="Worked on from the top; without a focus the order is judged by importance.",
                      style="Muted.TLabel").pack(side="left", padx=6)
            # ticket statuses: published on the Bug reports page with the next status update
            r3 = ttk.Frame(own)
            r3.pack(fill="x", pady=(8, 0))
            ttk.Label(r3, text="Bug tickets: set the selected one to", style="H.TLabel").pack(side="left")
            self.comm_tstatus = tk.StringVar(value="In progress")
            ttk.Combobox(r3, textvariable=self.comm_tstatus, values=list(community.STATUS.values()), width=16,
                         state="readonly").pack(side="left", padx=6)
            ttk.Label(r3, text="fixed in version:").pack(side="left")
            self.comm_tversion = tk.StringVar()
            ttk.Entry(r3, textvariable=self.comm_tversion, width=14).pack(side="left", padx=6)
            ttk.Button(r3, text="Set", command=self._comm_set_ticket).pack(side="left")
            ttk.Button(r3, text="Focus first", command=self._comm_bug_focus).pack(side="left", padx=6)
            self.comm_tickets = tree_page(own, ("Ticket", "Status", "From", "Version", "Date", "Report", "r"),
                                          (70, 150, 100, 90, 85, 520, 0))
            self.comm_tickets.configure(height=8)
            self.comm_tickets.bind("<Double-1>", lambda _e: self._comm_ticket_details())
            self._comm_fill_owner()
        self._comm_refresh()

    def _comm_refresh(self):
        if not self.settings.community:
            self.comm_info.set("The Community page is off (Settings).")
            return
        self.comm_info.set("Loading...")
        box = []
        threading.Thread(target=lambda: box.append(self.comm.fetch()), daemon=True).start()

        def wait(n=0):          # the feed is filled in from the main thread once it arrived
            if box:
                self._comm_fill(box[0])
            elif n < 100:
                self.after(150, lambda: wait(n + 1))
        self.after(150, wait)

    def _comm_fill(self, feed):
        c = self.comm
        mine = {m.get("r") for m in c.my_reports()}
        self.comm_info.set(f"Updated {feed.get('updated', '-')}" if feed else "No connection to GitHub yet.")
        news = feed.get("updates_md") or _read_doc("NEWS.md")
        self._show_markdown(self.comm_updates, news)
        lines = ["# Roadmap"]
        for title, key in (("In progress", "in_progress"), ("Planned", "planned"), ("Done", "done")):
            items = [r for r in feed.get("roadmap", []) if r.get("status") == key]
            if items:
                lines.append(f"## {title}")
                lines += [f"- {r.get('text', '')}" + (f" ({r['version']})" if r.get("version") else "") for r in items]
        self._show_markdown(self.comm_road, "\n".join(lines) if len(lines) > 1 else _read_doc("ROADMAP.md"))
        for tv in (self.comm_bugs, self.comm_sugg, self.comm_board, self.comm_gold):
            tv.delete(*tv.get_children())
        for t in reversed(feed.get("tickets", [])):
            self.comm_bugs.insert("", "end", values=(t.get("id", ""), c.status_label(t), t.get("title", ""),
                                                     "yes" if t.get("r") in mine else ""))
        for s in reversed(feed.get("suggestions", [])):
            st = {"planned": "Planned", "in_progress": "In progress", "shipped": "Shipped"}.get(s.get("status"), "Planned")
            if s.get("status") == "shipped" and s.get("version"):
                st += " in " + s["version"]
            self.comm_sugg.insert("", "end", values=(st, s.get("text", ""), "yes" if s.get("r") in mine else ""))
        for i, (nick, bugs, sugg) in enumerate(c.leaderboard(feed), 1):
            self.comm_board.insert("", "end", values=(i, nick, bugs, sugg))
        for i, (nick, g) in enumerate(c.gold_board(feed), 1):
            self.comm_gold.insert("", "end", values=(i, nick, f"{g:,}g"))
        if self.comm_owner is not None:
            set_to = {d.get("r"): d for d in c._load(c.OWNER_DECISIONS, []) if d.get("status")}
            self.comm_tickets.delete(*self.comm_tickets.get_children())
            self._comm_feed = feed
            arch = c.owner_archive()
            # every bug report read so far: not ticketed yet on top, then the public tickets, newest first
            ticketed = {t.get("r") for t in feed.get("tickets", [])}
            for r, a in sorted(arch.items(), key=lambda kv: kv[1].get("date", ""), reverse=True):
                if a.get("kind") == "bug" and r not in ticketed:
                    self.comm_tickets.insert("", "end", values=("-", "New (no ticket yet)", a.get("nick") or "anonymous",
                                                                a.get("version", ""), a.get("date", ""), a.get("text", ""), r))
            for t in reversed(feed.get("tickets", [])):
                d = set_to.get(t.get("r"))
                label = c.status_label(dict(t, **d)) + " (not published yet)" if d and (
                    d["status"], d.get("version", "")) != (t.get("status"), t.get("version", "")) else c.status_label(t)
                a = arch.get(t.get("r"), {})
                self.comm_tickets.insert("", "end", values=(
                    t.get("id", ""), label, t.get("nick") or a.get("nick") or "anonymous",
                    t.get("from_version") or a.get("version", ""), t.get("reported", ""),
                    a.get("text") or t.get("title", ""), t.get("r", "")))
            # focused bugs first, in the order they were focused
            focus = c.owner_bug_focus()
            rows = list(self.comm_tickets.get_children())
            for n, r in enumerate(focus):
                for iid in rows:
                    v = self.comm_tickets.item(iid, "values")
                    if str(v[6]) == r:
                        self.comm_tickets.item(iid, values=(v[0], "FOCUS - " + v[1]) + tuple(v[2:]))
                        self.comm_tickets.move(iid, "", n)
        waiting = [m for m in c.my_reports() if m.get("r") not in {t.get("r") for t in feed.get("tickets", [])}
                   and m.get("r") not in {s.get("r") for s in feed.get("suggestions", [])}]
        for m in reversed(waiting[-10:]):
            if m.get("k") == "bug":
                self.comm_bugs.insert("", 0, values=("-", "Sent, not reviewed yet", m.get("t", "")[:120], "yes"))
            else:
                self.comm_sugg.insert("", 0, values=("Waiting for review", m.get("t", "")[:120], "yes"))

    def _comm_send(self, kind, box, msg):
        text = box.get("1.0", "end").strip()
        if len(text) < 10:
            msg.set("Please write a bit more (at least a sentence).")
            return
        msg.set("Sending...")

        res = []
        threading.Thread(target=lambda: res.append(self.comm.submit(kind, text, self.settings.nickname)),
                         daemon=True).start()

        def wait(n=0):
            if not res:
                if n < 100:
                    self.after(150, lambda: wait(n + 1))
                return
            msg.set("Thanks, it was sent." if res[0] else "Could not send it. Check your connection.")
            if res[0]:
                box.delete("1.0", "end")
                self._comm_refresh()
        self.after(150, wait)

    def _comm_fill_owner(self):
        inbox, items = self.comm.owner_lists()
        self.comm_inbox.delete(*self.comm_inbox.get_children())
        for it in inbox:
            self.comm_inbox.insert("", "end", values=(it.get("id", ""), it.get("kind", "suggestion"),
                                                      it.get("nick", "") or "anonymous", it.get("text", "")))
        self.comm_owner.delete(*self.comm_owner.get_children())
        for it in items:
            self.comm_owner.insert("", "end", values=(it.get("id", ""), ("FOCUS - " if it.get("focus") else "") + it.get("status", "open"), it.get("source", ""),
                                                      it.get("date", ""), it.get("text", "")))

    def _comm_decide(self, approve):
        for sel in self.comm_inbox.selection():
            self.comm.owner_decide(str(self.comm_inbox.item(sel, "values")[0]), approve)
        self._comm_fill_owner()

    def _comm_get_reports(self):
        self.comm_reader_msg.set("Reading...")
        res = []
        threading.Thread(target=lambda: res.append(self.comm.owner_fetch_reports()), daemon=True).start()

        def wait(n=0):
            if not res:
                if n < 100:
                    self.after(150, lambda: wait(n + 1))
                return
            r = res[0]
            self.comm_reader_msg.set(
                f"{r[0]} new bug reports, {r[1]} new suggestions." if r is not None else
                "Could not read the reports (reader not set up, or offline). Paste them instead.")
            self._comm_fill_owner()
        self.after(150, wait)

    def _comm_paste_reports(self):
        win = tk.Toplevel(self)
        win.title("Paste reports")
        win.configure(bg=BG)
        ttk.Label(win, text="Paste the report messages (copied from the report channel):").pack(anchor="w", padx=10, pady=(10, 4))
        t = tk.Text(win, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", width=90, height=16, font=("Segoe UI", 10))
        t.pack(fill="both", expand=True, padx=10)

        def take():
            b, s = self.comm.owner_take_reports(t.get("1.0", "end"))
            self.comm_reader_msg.set(f"{b} new bug reports, {s} new suggestions.")
            self._comm_fill_owner()
            win.destroy()
        ttk.Button(win, text="Add to Waiting for approval", style="Accent.TButton", command=take).pack(anchor="e", padx=10, pady=10)

    def _comm_set_ticket(self):
        status = {v: k for k, v in self.comm.STATUS.items()}.get(self.comm_tstatus.get())
        for sel in self.comm_tickets.selection():
            self.comm.owner_set_ticket(str(self.comm_tickets.item(sel, "values")[6]), status, self.comm_tversion.get())
        self._comm_refresh()

    def _comm_bug_focus(self):
        for sel in self.comm_tickets.selection():
            self.comm.owner_bug_focus_toggle(str(self.comm_tickets.item(sel, "values")[6]))
        self._comm_fill(getattr(self, "_comm_feed", {}))

    def _comm_owner_sel(self, action):
        sel = self.comm_owner.selection()
        ids = [str(self.comm_owner.item(s, "values")[0]) for s in sel]
        for i in ids:
            action(i)
        self._comm_fill_owner()
        for iid in self.comm_owner.get_children():          # keep the moved item selected
            if str(self.comm_owner.item(iid, "values")[0]) in ids:
                self.comm_owner.selection_add(iid)

    def _comm_ticket_details(self):
        sel = self.comm_tickets.selection()
        if not sel:
            return
        v = self.comm_tickets.item(sel[0], "values")
        a = self.comm.owner_archive().get(str(v[6]), {})
        win = tk.Toplevel(self)
        win.title(f"Bug report {v[0]}")
        win.configure(bg=BG)
        t = tk.Text(win, bg=PANEL, fg=FG, relief="flat", wrap="word", width=90, height=14, font=("Segoe UI", 10),
                    padx=10, pady=8)
        t.pack(fill="both", expand=True, padx=10, pady=10)
        t.insert("end", f"{v[0]}   {v[1]}\nFrom: {v[2]}   Version: {v[3]}   Date: {v[4]}\n\n{v[5]}\n")
        if a.get("extra"):
            t.insert("end", f"\nAttached: {a['extra']}\n")
        t.configure(state="disabled")

    def _comm_owner_remove(self):
        for sel in self.comm_owner.selection():
            self.comm.owner_remove(str(self.comm_owner.item(sel, "values")[0]))
        self._comm_fill_owner()

    # development overview: the weekly board + roadmap the improvement cycles keep up to date
    def _build_dev(self):
        f = self.tab_dev
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="Development overview", style="Title.TLabel", foreground=ACCENT).pack(side="left")
        self.dev_info = tk.StringVar()
        ttk.Label(top, textvariable=self.dev_info, style="Muted.TLabel").pack(side="left", padx=12)
        ttk.Button(top, text="Releases on GitHub",
                   command=lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}/releases")).pack(side="right")
        ttk.Button(top, text="Refresh", command=self._fill_dev).pack(side="right", padx=8)
        panes = ttk.Frame(f)
        panes.pack(fill="both", expand=True, pady=(10, 0))
        panes.columnconfigure(0, weight=3)
        panes.columnconfigure(1, weight=2)
        panes.rowconfigure(1, weight=1)
        ttk.Label(panes, text="This week's board", style="H.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(panes, text="Test it in game  ·  Roadmap", style="H.TLabel").grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.board_text = tk.Text(panes, bg=PANEL, fg=FG, relief="flat", wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
        self.board_text.grid(row=1, column=0, sticky="nsew")
        self.road_text = tk.Text(panes, bg=PANEL, fg=FG, relief="flat", wrap="word", font=("Segoe UI", 10), padx=12, pady=10)
        self.road_text.grid(row=1, column=1, sticky="nsew", padx=(12, 0))
        for t in (self.board_text, self.road_text):
            t.tag_configure("h1", font=("Segoe UI Semibold", 13), foreground=ACCENT, spacing3=4)
            t.tag_configure("h2", font=("Segoe UI Semibold", 11), foreground=GOLD, spacing1=10, spacing3=2)
            t.tag_configure("h3", font=FONT_B, foreground=FG, spacing1=4)
            t.tag_configure("row", lmargin1=8, lmargin2=24)
            t.tag_configure("head", font=FONT_B, foreground=MUTED, lmargin1=8)
        self._fill_dev()

    def _fill_dev(self):
        board = _read_doc("docs/WEEKLY_BOARD.md")
        road = _read_doc("docs/IN_GAME_TEST.md") + "\n\n" + _read_doc("docs/ROADMAP.md")
        self._show_markdown(self.board_text, board)
        self._show_markdown(self.road_text, road)
        problems = sum(1 for l in board.splitlines() if l.startswith("| P"))
        open_high = sum(1 for l in board.splitlines() if l.startswith("| P") and "| High |" in l)
        self.dev_info.set(f"version {VERSION}  ·  {problems} open issues ({open_high} high priority)  ·  "
                          f"updated with every release")

    def _show_markdown(self, widget, md):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        for line in md.splitlines():
            line = line.replace("**", "").replace("*", "")
            if line.startswith("|"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    continue  # table divider
                is_head = widget.index("end-1c").endswith(".0") and getattr(widget, "_in_table", False) is False
                widget._in_table = True
                widget.insert("end", "   ·   ".join(cells) + "\n", "head" if is_head else "row")
                continue
            widget._in_table = False
            if line.startswith("### "):
                widget.insert("end", line[4:] + "\n", "h3")
            elif line.startswith("## "):
                widget.insert("end", line[3:] + "\n", "h2")
            elif line.startswith("# "):
                widget.insert("end", line[2:] + "\n", "h1")
            else:
                widget.insert("end", line + "\n")
        widget.configure(state="disabled")

    def _save_update_opts(self):
        self.settings.auto_check_updates = bool(self.auto_upd_var.get())
        self.settings.beta_updates = bool(self.beta_var.get())
        self.settings.github_token = self.token_var.get().strip()
        self.settings.save()

    def check_updates(self, quiet=False):
        self.upd_status.set("Checking GitHub...")
        self.upd_check_btn.configure(state="disabled")
        token = self.settings.github_token
        beta = self.settings.beta_updates

        def work():
            try:
                rel = updater.latest(token, beta=beta)
                self.after(0, lambda: self._update_result(rel, None, quiet))
            except updater.UpdateError as e:
                self.after(0, lambda: self._update_result(None, str(e), quiet))
        threading.Thread(target=work, daemon=True).start()

    def _update_result(self, rel, error, quiet):
        self.upd_check_btn.configure(state="normal")
        if error:
            self.upd_status.set(error)
            return
        self._release = rel
        if updater.is_newer(rel.version):
            kind = "Beta version" if updater.is_beta(rel.version) else "Version"
            self.upd_status.set(f"{kind} {rel.version} is available (released {rel.published}). You have {VERSION}.")
            self.upd_install_btn.configure(state="normal")
            self._show_markdown(self.news_text, rel.notes or "(no release notes)")
            if quiet and messagebox.askyesno("FlipForever update", f"FlipForever {rel.version} is available "
                                             f"(you have {VERSION}).\n\nInstall it now? The app restarts; your data stays."):
                self.install_update()
        else:
            self.upd_status.set(f"You're up to date ({VERSION}).")
            self.upd_install_btn.configure(state="disabled")

    def load_versions(self):
        self.upd_status.set("Loading the versions from GitHub...")
        token, beta = self.settings.github_token, self.settings.beta_updates

        def work():
            try:
                rels = updater.releases(token, beta=beta)
                self.after(0, lambda: self._versions_loaded(rels, None))
            except updater.UpdateError as e:
                self.after(0, lambda: self._versions_loaded([], str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _versions_loaded(self, rels, error):
        if error:
            self.upd_status.set(error)
            return
        self._old_releases = rels
        labels = [f"{r.version}  ({r.published})" + ("  - yours" if r.version == VERSION else "") for r in rels]
        self.ver_box["values"] = labels
        if labels:
            self.ver_box.current(0)
        self.upd_status.set(f"{len(rels)} versions found. Pick one and click Install this version.")

    def install_version(self):
        i = self.ver_box.current() if hasattr(self, "ver_box") else -1
        if i < 0 or i >= len(self._old_releases):
            self.upd_status.set("Click Load versions first, then pick one.")
            return
        rel = self._old_releases[i]
        if rel.version == VERSION:
            self.upd_status.set(f"You already have {VERSION}.")
            return
        older = not updater.is_newer(rel.version)
        msg = (f"Install FlipForever {rel.version}? You have {VERSION}. The app restarts and the addon is "
               "replaced with the one from that version; your data stays.")
        if older:
            msg += ("\n\nOlder versions may miss features and fixes. Checking for updates at start is turned off, "
                    "so the app stays on this version until you update again.")
        if not messagebox.askyesno("FlipForever", msg):
            return
        if older:
            self.settings.auto_check_updates = False
            self.settings.addon_match_app = True
            self.auto_upd_var.set(False)
            self.settings.save()
        self._release = rel
        self.install_update()

    def install_update(self):
        rel = self._release
        if not rel:
            return
        self.upd_install_btn.configure(state="disabled")
        self.upd_check_btn.configure(state="disabled")
        token = self.settings.github_token

        def progress(frac):
            self.after(0, lambda: self.upd_status.set(f"Downloading {rel.version}... {frac:.0%}"))

        def work():
            try:
                new_dir = updater.install(rel, token, progress)
                self.after(0, lambda: self._apply_update(new_dir, rel))
            except updater.UpdateError as e:
                self.after(0, lambda: (self.upd_status.set(str(e)), self.upd_check_btn.configure(state="normal")))
        threading.Thread(target=work, daemon=True).start()

    def _apply_update(self, new_dir, rel):
        try:
            updater.apply_and_restart(new_dir)
        except updater.UpdateError as e:
            self.upd_status.set(str(e))
            self.upd_check_btn.configure(state="normal")
            return
        self.upd_status.set(f"Installing {rel.version} - the app restarts in a moment...")
        self.after(600, self.destroy)

    def _startup_updates(self):
        """After an app update: bring the WoW addon up to the bundled version. Then (optionally) check GitHub."""
        try:
            addon = self.settings.addon_path()
            bundled = updater.bundled_addon_version()
            installed = updater.installed_addon_version(addon)
            match = self.settings.addon_match_app   # after going back to an older version
            if installed and bundled and (updater.is_newer(bundled, installed) or (match and bundled != installed)):
                engine.install_addon(self.settings)
                self.status(f"WoW addon changed {installed} -> {bundled}. Restart WoW (or /reload) to load it.")
            if match:
                self.settings.addon_match_app = False
                self.settings.save()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        # first start of the program: offer a desktop and Start menu shortcut (once)
        if getattr(sys, "frozen", False) and not self.settings.shortcut_asked:
            self.settings.shortcut_asked = True
            self.settings.save()
            if messagebox.askyesno("FlipForever", "Add FlipForever to your desktop and Start menu?\n\n"
                                   "Keep this FlipForever folder where it is: the app updates itself there."):
                self.add_shortcuts(quiet=True)
        if "--updated" in sys.argv:
            self.nb.select(self.tab_about)
            messagebox.showinfo("FlipForever", f"Updated to FlipForever {VERSION}!\n\nSee 'About & updates' for what's new.")
        elif self.settings.auto_check_updates:
            self.check_updates(quiet=True)

    # advisor (what the in-game advisor recommends, per character)
    def _build_advisor(self):
        self.adv_info = tk.StringVar(value="")
        self._text(self.tab_adv, "Muted.TLabel", textvariable=self.adv_info).pack(fill="x", pady=(0, 8))
        self.adv_text = tk.Text(self.tab_adv, bg=PANEL, fg=FG, relief="flat", wrap="word", font=("Segoe UI", 11),
                                padx=16, pady=12)
        self.adv_text.pack(fill="both", expand=True)
        self.adv_text.tag_configure("h", font=("Segoe UI Semibold", 13), foreground=ACCENT, spacing1=8, spacing3=4)
        self.adv_text.tag_configure("muted", foreground=MUTED)
        self.adv_text.tag_configure("sub", font=FONT_B, foreground=GOLD)

    def _fill_advisor(self):
        t = self.adv_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        chars = self.chars or {}
        names = [self.char] if self.char else sorted(chars)
        self.adv_info.set("In game: /ff guide opens the advisor. It detects your race and class, lets you pick the build "
                          "to follow (< > buttons), and re-checks after every level-up, quest, gear change and talent point. "
                          "This page shows what it said the last time the game saved (/reload or log out).")
        shown = 0
        for name in names:
            adv = (chars.get(name) or {}).get("advisor")
            if not isinstance(adv, dict):
                continue
            shown += 1
            t.insert("end", f"{name} - level {adv.get('level', '?')} {adv.get('race', '')} {adv.get('className', '')}\n", "h")
            t.insert("end", f"Following: {adv.get('build') or '-'}   ·   {adv.get('source') or ''}   ·   "
                            f"checked {ago(adv.get('t'))}\n", "muted")
            steps = adv.get("steps") or []
            steps = steps if isinstance(steps, list) else list(steps.values())
            for i, s in enumerate(steps[:12], 1):
                t.insert("end", f"  {i}. {s}\n")
            gear = engine._as_list(adv.get("gear"))
            if gear:
                t.insert("end", "\n  Auction house upgrades (Gear tab in game)\n", "sub")
                for g in gear:
                    better = f"+{g['pct']}%" if g.get("pct") is not None else "new slot"
                    t.insert("end", f"    {g.get('slot', '')}: {g.get('name', '?')}  {money(g['price'], True) if g.get('price') else 'in your bags'}  ({better})\n")
            auc = adv.get("auctions")
            if isinstance(auc, dict):
                n = auc.get("n") or 0
                head = (f"{auc.get('up', 0)} up, {n} undercut" if n else f"{auc.get('up', 0)} up, all still the cheapest")
                t.insert("end", f"\n  Your auctions ({head}, checked {ago(auc.get('t'))})\n", "sub")
                for u in engine._as_list(auc.get("undercut")):
                    t.insert("end", f"    {u.get('name', '?')} x{u.get('qty', 1)}: yours {money(u.get('mine'), True)}, "
                                    f"now {money(u.get('now'), True)}\n")
            crafts = engine._as_list(adv.get("crafts"))
            if crafts:
                t.insert("end", "\n  Profitable crafts (profession planner)\n", "sub")
                for c in crafts:
                    t.insert("end", f"    {c.get('crafts', 1)}x {c.get('name', '?')} ({c.get('prof', '')}): "
                                    f"+{money(c.get('profit'), True)} each, ~{c.get('perDay', '?')}/day\n")
            t.insert("end", "\n")
        if not shown:
            t.insert("end", "Nothing yet - log in with the character, let the addon check it once, then /reload.", "muted")
        t.configure(state="disabled")

    # gathering (the merged Ore Farmer module)
    def _build_gather(self):
        self._text(self.tab_gather, "Muted.TLabel", text="Your gathering runs (in game: /ore or /ff gather). Gold per hour appears once a "
                  "zone has 10+ nodes and 10+ minutes of farming. Resource values use FlipForever's own price scans.").pack(fill="x", pady=(0, 8))
        cols = ("Zone", "Spots known", "Nodes gathered", "Minutes farmed", "Loot value", "Gold / hour")
        frame, self.gather_tree = self._tree(self.tab_gather, cols, (260, 100, 120, 120, 120, 120), height=8)
        frame.pack(fill="x")
        ttk.Label(self.tab_gather, text="Value per node (from what you actually looted)", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        cols2 = ("Resource", "Nodes", "Items looted", "Value per node")
        frame2, self.res_tree = self._tree(self.tab_gather, cols2, (260, 100, 120, 160), height=10)
        frame2.pack(fill="both", expand=True)

    def _fill_gather(self):
        g = engine.gathering(self.con, self.model)
        rows = []
        for z in g["zones"]:
            rows.append(((z["zone"], z["spots"], z["nodes"], f"{z['minutes']:.0f}", money(z["value"], True),
                          money(z["rate"], True) if z["rate"] else "need more data"),
                         (z["zone"].lower(), z["spots"], z["nodes"], z["minutes"], z["value"], z["rate"] or 0),
                         "deal" if z["rate"] else None))
        self._fill(self.gather_tree, rows)
        rows2 = []
        for r in g["resources"]:
            rows2.append(((r["resource"], r["visits"], r["items"],
                           money(r["per_visit"], True) + ("" if r["priced"] else " (some items unpriced)")),
                          (r["resource"].lower(), r["visits"], r["items"], r["per_visit"]), None))
        self._fill(self.res_tree, rows2)

    def _text(self, parent, style="TLabel", **kw):
        """A paragraph that wraps at the width it gets; pack it with fill="x"."""
        label = ttk.Label(parent, style=style, justify="left", **kw)
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(px(80), e.width)))
        return label

    def _scroll_page(self, parent):
        """(frame for the content, canvas): the page scrolls when it is taller than the window."""
        canvas = tk.Canvas(parent, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        f = ttk.Frame(canvas, padding=(0, 0, 12, 0))
        win = canvas.create_window((0, 0), window=f, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        f.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.is_page = True
        return f, canvas

    def _wheel(self, e):
        """Scroll the page under the mouse, unless a table or text there scrolls by itself."""
        w = e.widget
        while isinstance(w, tk.Misc):
            if isinstance(w, (ttk.Treeview, tk.Text, tk.Listbox)) and w.yview() != (0.0, 1.0):
                return
            if getattr(w, "is_page", False):
                if w.yview() != (0.0, 1.0):
                    w.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")
                return
            w = w.master

    def _tree(self, parent, cols, widths, height=18):
        frame = ttk.Frame(parent)
        tree = ttk.Treeview(frame, columns=[c for c in cols], show="headings", height=height)
        for c, w in zip(cols, widths):
            side = "w" if w >= 160 or c in ("Item", "When", "What", "Character", "Group") else "e"
            tree.heading(c, text=c, anchor=side, command=lambda c=c, t=tree: self._sort(t, c))
            tree.column(c, width=px(w), anchor=side, stretch=w >= 160 or c == "Item")
        sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)

        def scrolled(first, last):          # the bar only shows when there is something to scroll
            sb.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                sb.pack_forget()
            elif not sb.winfo_manager():
                sb.pack(side="right", fill="y", before=tree)
        sbx = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)

        def scrolled_x(first, last):
            sbx.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                sbx.pack_forget()
            elif not sbx.winfo_manager():
                sbx.pack(side="bottom", fill="x", before=tree)
        tree.configure(yscrollcommand=scrolled, xscrollcommand=scrolled_x)
        tree.pack(side="left", fill="both", expand=True)
        tree.tag_configure("deal", foreground=ACCENT)
        tree.tag_configure("bad", foreground=RED)
        tree.tag_configure("muted", foreground=MUTED)
        tree.tag_configure("starter", foreground=GOLD)
        tree.tag_configure("odd", background=STRIPE)
        tree._sortkeys = {}
        tree._rows = height
        return frame, tree

    @staticmethod
    def _stripe(tree):
        """Alternate row shading (kept correct after sorting)."""
        for i, iid in enumerate(tree.get_children("")):
            tags = [t for t in tree.item(iid, "tags") if t != "odd"]
            if i % 2:
                tags.append("odd")
            tree.item(iid, tags=tags)

    def _sort(self, tree, col):
        rev = getattr(tree, "_rev", {}).get(col, False)
        keys = tree._sortkeys

        def key(iid):
            k = keys.get((iid, col))
            if k is not None:
                return (0, k)
            v = tree.set(iid, col)
            return (1, v.lower())
        items = sorted(tree.get_children(""), key=key, reverse=rev)
        for i, iid in enumerate(items):
            tree.move(iid, "", i)
        tree._rev = {col: not rev}
        self._stripe(tree)

    def _fill(self, tree, rows):
        tree.delete(*tree.get_children())
        tree._sortkeys = {}
        cols = tree["columns"]
        for row in rows:
            values, sortvals, tag = row
            iid = tree.insert("", "end", values=values, tags=(tag,) if tag else ())
            for c, s in zip(cols, sortvals):
                if s is not None:
                    tree._sortkeys[(iid, c)] = s
        self._stripe(tree)
        if tree._rows <= 8:             # a small table is as tall as what is in it
            tree.configure(height=max(1, min(tree._rows, len(rows))))
        for i, c in enumerate(cols):    # a notes column only shows when there is a note
            if c in ("Note", "Your note"):
                shown = cols if any(row[0][i] for row in rows) else cols[:i] + cols[i + 1:]
                if tuple(tree["displaycolumns"]) != tuple(shown):
                    tree.configure(displaycolumns=shown)

    # dashboard
    def _build_dash(self):
        page, _ = self._scroll_page(self.tab_dash)
        cards = ttk.Frame(page)
        cards.pack(fill="x")
        self.cards = {}
        self.card_values = {}
        for i, (key, label, accent) in enumerate((("realized", "Realized profit", ACCENT), ("week", "Last 7 days", ACCENT),
                                                  ("held", "Stock: cost / value", GOLD), ("st", "Sell-through", BLUE),
                                                  ("scan", "Last scan", BLUE), ("tracked", "Items tracked", MUTED))):
            outer = tk.Frame(cards, bg=CARD)
            outer.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            cards.columnconfigure(i, weight=1)
            tk.Frame(outer, bg=accent, height=3).pack(fill="x")      # colour strip: what kind of number this is
            f = ttk.Frame(outer, style="Card.TFrame", padding=(14, 8, 14, 10))
            f.pack(fill="both", expand=True)
            ttk.Label(f, text=label, style="Card.TLabel").pack(anchor="w")
            v = tk.StringVar(value="-")
            lbl = ttk.Label(f, textvariable=v, style="CardValue.TLabel")
            lbl.pack(anchor="w", pady=(4, 0))
            self.cards[key] = v
            self.card_values[key] = lbl
            if key == "realized":       # sales with no known buy price are shown apart, not as profit
                self.realized_note = tk.StringVar()
                ttk.Label(f, textvariable=self.realized_note, style="Card.TLabel").pack(anchor="w")
            if key == "scan":           # prices from Blizzard's web API between the scans
                self.scan_note = tk.StringVar()
                ttk.Label(f, textvariable=self.scan_note, style="Card.TLabel").pack(anchor="w")
            if key == "week":           # gold goals (Settings): progress today and this week
                self.goal_note = tk.StringVar()
                ttk.Label(f, textvariable=self.goal_note, style="Card.TLabel").pack(anchor="w")
        mid = ttk.Frame(page)
        mid.pack(fill="x", pady=(14, 0))
        for col, (title, attr, wrap) in enumerate((("Next steps", "steps", "word"), ("Best deals right now", "top_deals", "none"))):
            mid.columnconfigure(col, weight=1, uniform="top")
            ttk.Label(mid, text=title, style="H.TLabel").grid(row=0, column=col, sticky="w", padx=(14 * col, 0))
            box = tk.Text(mid, bg=PANEL, fg=FG, relief="flat", wrap=wrap, font=FONT, padx=12, pady=10, height=9, width=10)
            box.grid(row=1, column=col, sticky="nsew", padx=(14 * col, 0), pady=(6, 14))
            setattr(self, attr, box)
        self.steps.tag_configure("done", foreground=MUTED)
        self.steps.tag_configure("todo", foreground=FG)
        self.steps.tag_configure("now", foreground=GOLD, font=FONT_B)
        left = ttk.Frame(page)
        left.pack(fill="both", expand=True)
        ttk.Label(left, text="Profit over time", style="H.TLabel").pack(anchor="w")
        self.chart = Chart(left, bg=PANEL, highlightthickness=0, height=px(180))
        self.chart.pack(fill="both", expand=True, pady=(6, 0))
        self.chart.bind("<Configure>", lambda e: self._draw_chart())
        # profit per character (shown when more than one character trades)
        self.char_frame = ttk.Frame(left)
        ttk.Label(self.char_frame, text="Profit per character", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.char_tree = self._tree(self.char_frame, ("Character", "Realized profit", "Last 7 days", "Stock (cost)", "Sales", "Bought"),
                                           (180, 120, 110, 110, 70, 80), height=4)
        frame.pack(fill="x")
        # budget split across characters (switch budget_split): a suggestion with an Apply button
        self.split_row = ttk.Frame(self.char_frame)
        self.split_var = tk.StringVar()
        ttk.Button(self.split_row, text="Apply", command=self._apply_budget_split).pack(side="right")
        self._text(self.split_row, "Muted.TLabel", textvariable=self.split_var).pack(side="left", fill="x", expand=True)
        # every realm side by side (shown with two or more realms); double-click a row to switch
        self.realm_frame = ttk.Frame(left)
        ttk.Label(self.realm_frame, text="Realm overview", style="H.TLabel").pack(anchor="w", pady=(12, 0))
        ttk.Label(self.realm_frame, text="Double-click a realm to switch to it.", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        frame, self.realm_tree = self._tree(self.realm_frame, ("Realm", "Characters", "Gold", "Realized profit", "Last 7 days",
                                                               "Stock (cost)", "Last scan"),
                                            (270, 70, 90, 105, 95, 95, 80), height=3)
        frame.pack(fill="x")
        self.realm_tree.bind("<Double-1>", lambda e: self._realm_overview_switch())
        # weekly report: best and worst flips of the last 7 days, fastest sellers, what to stop buying
        # rising markets (switch rising_markets): items whose price went up most in the last 3 days
        self.rise_frame = ttk.Frame(left)
        ttk.Label(self.rise_frame, text="Rising markets", style="H.TLabel").pack(anchor="w", pady=(12, 0))
        self.rise_var = tk.StringVar()
        self._text(self.rise_frame, "Muted.TLabel", textvariable=self.rise_var).pack(fill="x", pady=(0, 4))
        # gold per hour (switch gold_per_hour): gold change per hour played, per character
        self.gph_frame = ttk.Frame(left)
        ttk.Label(self.gph_frame, text="Gold per hour", style="H.TLabel").pack(anchor="w", pady=(12, 0))
        self.gph_var = tk.StringVar()
        self._text(self.gph_frame, "Muted.TLabel", textvariable=self.gph_var).pack(fill="x", pady=(0, 4))
        frame, self.gph_tree = self._tree(self.gph_frame, ("Character", "Last 24 h", "Played", "Last 7 days", "Played",
                                                           "Auction sales"), (180, 110, 70, 110, 70, 110), height=4)
        frame.pack(fill="x")
        # fees report (switch fees_report): AH cut and lost deposits per week and per item
        self.fees_frame = ttk.Frame(left)
        ttk.Label(self.fees_frame, text="Auction fees", style="H.TLabel").pack(anchor="w", pady=(12, 0))
        self.fees_var = tk.StringVar()
        self._text(self.fees_frame, "Muted.TLabel", textvariable=self.fees_var).pack(fill="x", pady=(0, 4))
        frame, self.fees_tree = self._tree(self.fees_frame, ("Item", "AH cut", "Lost deposits", "Total"),
                                           (280, 110, 110, 110), height=5)
        frame.pack(fill="x")
        self.week_frame = ttk.Frame(left)
        ttk.Label(self.week_frame, text="Weekly report", style="H.TLabel").pack(anchor="w", pady=(12, 0))
        self.week_var = tk.StringVar()
        ttk.Label(self.week_frame, textvariable=self.week_var, style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        frame, self.week_tree = self._tree(self.week_frame, ("Group", "Item", "This week", "Detail"),
                                           (110, 220, 100, 300), height=6)
        frame.pack(fill="x")
        # profession cooldowns of every character (shown when the addon has read any)
        self.cd_frame = ttk.Frame(left)
        ttk.Label(self.cd_frame, text="Profession cooldowns", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.cd_tree = self._tree(self.cd_frame, ("Character", "Cooldown", "Ready"), (300, 220, 160), height=3)
        frame.pack(fill="x")
        # rested XP of every character below the level cap (switch rested_xp)
        self.rest_frame = ttk.Frame(left)
        ttk.Label(self.rest_frame, text="Rested XP", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.rest_tree = self._tree(self.rest_frame, ("Character", "Level", "Rested", "Full"), (300, 70, 150, 160), height=3)
        frame.pack(fill="x")
        # factions closest to their next reputation level (switch reputation)
        self.rep_frame = ttk.Frame(left)
        ttk.Label(self.rep_frame, text="Reputation", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.rep_tree = self._tree(self.rep_frame, ("Character", "Faction", "Standing", "To next"), (200, 200, 120, 160), height=3)
        frame.pack(fill="x")
        # free bag and bank slots per character and the items taking the most room (switch space_overview)
        self.space_frame = ttk.Frame(left)
        ttk.Label(self.space_frame, text="Bag and bank space", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.space_tree = self._tree(self.space_frame, ("Character", "Bags free", "Bank free"), (300, 190, 190), height=3)
        frame.pack(fill="x")
        ttk.Label(self.space_frame, text="Most space for their value (ideas to sell or move)").pack(anchor="w", pady=(6, 2))
        frame, self.space_items = self._tree(self.space_frame, ("Item", "Character", "Slots", "Value"), (260, 200, 80, 140), height=3)
        frame.pack(fill="x")
        # where each character's hearthstone is set and when it is ready (switch hearth_tracker)
        self.hearth_frame = ttk.Frame(left)
        ttk.Label(self.hearth_frame, text="Hearthstones", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.hearth_tree = self._tree(self.hearth_frame, ("Character", "Set to", "Ready"), (300, 220, 160), height=3)
        frame.pack(fill="x")
        # gold each character still needs for riding and the first mount at 40 (switch mount_goal)
        self.mount_frame = ttk.Frame(left)
        ttk.Label(self.mount_frame, text="Mount savings", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.mount_tree = self._tree(self.mount_frame, ("Character", "Level", "Saved", "Still needed"), (300, 80, 100, 180), height=3)
        frame.pack(fill="x")
        # dungeon keys and attunements per character (switch key_tracker)
        self.keys_frame = ttk.Frame(left)
        ttk.Label(self.keys_frame, text="Keys and attunements", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.keys_tree = self._tree(self.keys_frame, ("Character", "Has", "Still missing"), (220, 300, 300), height=3)
        frame.pack(fill="x")
        # raid and dungeon lockouts per character (switch lockout_tracker)
        self.lockout_frame = ttk.Frame(left)
        ttk.Label(self.lockout_frame, text="Instance lockouts", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.lockout_tree = self._tree(self.lockout_frame, ("Character", "Instance", "Bosses", "Resets"), (220, 260, 90, 250), height=3)
        frame.pack(fill="x")
        # weekly honor and PvP rank per character (switch honor_tracker)
        self.honor_frame = ttk.Frame(left)
        ttk.Label(self.honor_frame, text="Honor this week", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.honor_tree = self._tree(self.honor_frame, ("Character", "Rank", "To next", "Kills", "Honor", "Reset"),
                                            (200, 170, 80, 80, 90, 190), height=3)
        frame.pack(fill="x")
        # professions of every character and the gaps between them (switch alt_professions)
        self.altprof_frame = ttk.Frame(left)
        ttk.Label(self.altprof_frame, text="Professions of your characters", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.altprof_tree = self._tree(self.altprof_frame, ("Character", "Level", "Professions"), (220, 60, 540), height=4)
        frame.pack(fill="x")
        frame, self.altgap_tree = self._tree(self.altprof_frame, ("Gap", "How to fill it"), (380, 440), height=3)
        frame.pack(fill="x", pady=(6, 0))
        # world buffs per character (switch world_buffs)
        self.wbuff_frame = ttk.Frame(left)
        ttk.Label(self.wbuff_frame, text="World buffs", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.wbuff_tree = self._tree(self.wbuff_frame, ("Character", "Buff", "Time left"), (220, 320, 200), height=3)
        frame.pack(fill="x")
        # dungeon runs by gold per hour (switch dungeon_runs)
        self.runs_frame = ttk.Frame(left)
        ttk.Label(self.runs_frame, text="Dungeon runs", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.runs_tree = self._tree(self.runs_frame, ("Dungeon", "Runs", "Average time", "Per run", "Per hour"),
                                           (260, 60, 110, 140, 140), height=3)
        frame.pack(fill="x")
        # gold in and out this week per character (switch money_breakdown)
        self.money_frame = ttk.Frame(left)
        ttk.Label(self.money_frame, text="Gold this week", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.money_tree = self._tree(self.money_frame, ("Character", "In", "Out", "Net", "Most from", "Most to"),
                                            (200, 110, 110, 110, 140, 140), height=3)
        frame.pack(fill="x")
        # mail with items that runs out within 3 days (switch mail_expiry)
        self.mailx_frame = ttk.Frame(left)
        ttk.Label(self.mailx_frame, text="Mail running out", style="H.TLabel").pack(anchor="w", pady=(12, 4))
        frame, self.mailx_tree = self._tree(self.mailx_frame, ("Character", "From", "Contents", "Runs out"), (220, 160, 140, 160), height=3)
        frame.pack(fill="x")

    def _fill_char_profit(self, realm):
        """Profit per character on the Dashboard; only shown when more than one character trades."""
        rows = engine.profit_by_char(self.con, realm) if realm else []
        if len(rows) < 2:
            self.char_frame.pack_forget()
            return
        self.char_frame.pack(fill="x")
        self._fill(self.char_tree, [
            ((r["char"], money(r["realized"], True), money(r["week"], True), money(r["held_cost"], True), r["sold"], r["bought"]),
             (r["char"].lower(), r["realized"], r["week"], r["held_cost"], r["sold"], r["bought"]),
             "deal" if r["realized"] > 0 else "bad" if r["realized"] < 0 else None)
            for r in rows])
        self._fill_budget_split(realm, rows)

    def _fill_budget_split(self, realm, rows):
        """Budget split (switch budget_split): share the characters' total budget by recent results."""
        self.split_row.pack_forget()
        self._split = []
        if not getattr(self.settings, "budget_split", True):
            return
        budgets = {r["char"]: self.settings.budget_for(engine.char_key(r["char"], realm)) for r in rows}
        split = engine.budget_split(rows, budgets)
        if not split or all(abs(s["suggest"] - s["now"]) < 10 for s in split):
            return
        self._split = [(engine.char_key(s["char"], realm), s["suggest"]) for s in split]
        self.split_row.pack(fill="x", pady=(4, 0))
        total = sum(s["now"] for s in split)
        self.split_var.set("Budget split (by flip profit over the last 14 days, same total of "
                           f"{total:,.0f}g): " + ", ".join(f"{s['char']} {s['suggest']:,.0f}g (now {s['now']:,.0f}g)"
                                                          for s in split) + ".")

    def _apply_budget_split(self):
        if not getattr(self, "_split", None):
            return
        for key, gold in self._split:
            self.settings.budgets[key] = float(gold)
        self.settings.save()
        key = self._char_key()
        if key and hasattr(self, "budget_var"):
            self.budget_var.set(f"{self.settings.budget_for(key):g}")
        self.refresh()

    def _fill_realm_overview(self):
        """Realm overview on the Dashboard: only with the switch on and two or more realms."""
        rows = engine.realm_overview(self.con) if self.settings.realm_overview else []
        if len(rows) < 2:
            self.realm_frame.pack_forget()
            return
        self.realm_frame.pack(fill="x")
        self._fill(self.realm_tree, [
            ((r["realm"] + ("  (shown)" if r["realm"] == self.realm else ""), r["chars"], money(r["gold"], True),
              money(r["realized"], True), money(r["week"], True), money(r["held_cost"], True),
              ago(r["last_scan"]) if r["last_scan"] else "never"),
             (r["realm"].lower(), r["chars"], r["gold"], r["realized"], r["week"], r["held_cost"], r["last_scan"] or 0),
             "deal" if r["realized"] > 0 else "bad" if r["realized"] < 0 else None)
            for r in rows])

    def _fill_rising(self):
        """Rising markets on the Dashboard (switch rising_markets): ideas for what to post or craft now."""
        self.rise_frame.pack_forget()
        if not getattr(self.settings, "rising_markets", True) or not getattr(self, "model", None):
            return
        rows = engine.rising_markets(self.model, engine.item_names(self.con, self.realm),
                                     min_value=self.settings.min_value_copper)
        if not rows:
            return
        self.rise_frame.pack(fill="x")   # packed last: below the weekly report
        self.rise_var.set("Up most in the last 3 days (good to post or craft now): " + ", ".join(
            f"{r['name']} +{r['trend']:.0%} ({money(r['price'])}, ~{r['vol']:.0f}/day)" for r in rows) + ".")

    def _fill_gold_per_hour(self, realm):
        """Gold per hour played on the Dashboard (switch gold_per_hour), every character of the realm."""
        self.gph_frame.pack_forget()
        if not getattr(self.settings, "gold_per_hour", True) or not realm:
            return
        rows = engine.gold_per_hour(self.con, realm)
        if not rows:
            return
        self.gph_frame.pack(fill="x")   # packed last: below the other Dashboard reports

        def rate(v):
            return "-" if v is None else money(v, True) + "/h"

        def played(secs):
            h, m = divmod(int(secs) // 60, 60)
            return f"{h}h {m:02d}m" if h else f"{m}m"

        self.gph_var.set("Your gold change per hour played (everything earned minus everything spent, from login "
                         "to logout), and the auction sales part of it. Compare characters to see what pays best.")
        self._fill(self.gph_tree, [
            ((r["char"], rate(r["day_rate"]), played(r["day_secs"]), rate(r["week_rate"]), played(r["week_secs"]),
              rate(r["sales_rate"])),
             (r["char"].lower(), r["day_rate"] or 0, r["day_secs"], r["week_rate"] or 0, r["week_secs"], r["sales_rate"] or 0),
             "deal" if (r["week_rate"] or 0) > 0 else "bad" if (r["week_rate"] or 0) < 0 else None)
            for r in rows])

    def _fill_fees(self, realm, char):
        """Auction fees on the Dashboard (switch fees_report), for the shown character (or all)."""
        self.fees_frame.pack_forget()
        if not getattr(self.settings, "fees_report", True) or not realm:
            return
        rep = engine.fees_report(self.con, realm, getattr(self, "ledger", None), char)
        if not (rep["cut"] or rep["lost"]):
            return
        self.fees_frame.pack(fill="x")   # packed last: below the other Dashboard reports
        weeks = "; ".join(f"{money(w['cut'] + w['lost'], True)}" for w in rep["weeks"])
        self.fees_var.set(f"Last 4 weeks: {money(rep['cut'], True)} auction house cut and {money(rep['lost'], True)} "
                          f"in deposits lost on expired auctions. Per week, newest first: {weeks}.")
        self._fill(self.fees_tree, [
            ((r["name"], money(r["cut"], True), money(r["lost"], True), money(r["total"], True)),
             (r["name"].lower(), r["cut"], r["lost"], r["total"]), "bad" if r["lost"] > r["cut"] else None)
            for r in rep["items"]])

    def _fill_weekly_report(self):
        """Weekly report on the Dashboard (switch weekly_report), from the shown character's ledger."""
        self.week_frame.pack_forget()
        if not self.settings.weekly_report or not getattr(self, "ledger", None):
            return
        rep = engine.weekly_report(self.ledger, getattr(self, "learned", None))
        if not rep["items"]:
            return
        self.week_frame.pack(fill="x")   # packed last: always below the realm overview
        sign = "+" if rep["profit"] >= 0 else "-"
        self.week_var.set(f"Last 7 days: {sign}{money(abs(rep['profit']), True)} from {rep['sales']} sale"
                          f"{'' if rep['sales'] == 1 else 's'} across {rep['items']} item{'' if rep['items'] == 1 else 's'}.")
        rows, i = [], 0

        def add(group, w, result, detail, tag):
            nonlocal i
            i += 1
            rows.append(((group, w["name"], result, detail), (i, w["name"].lower(), w.get("profit", 0), detail), tag))

        for w in rep["best"]:
            add("Best", w, money(w["profit"], True), f"{w['sales']} sold", "deal")
        for w in rep["worst"]:
            add("Worst", w, "-" + money(-w["profit"], True), f"{w['sales']} sold, {w['expired']} expired", "bad")
        for w in rep["fastest"]:
            d = w["median_days"]
            add("Sold fastest", w, f"{w['sales']} sold", f"usually sells in {d * 24:.0f} h" if d < 1 else f"usually sells in {d:.1f} days", None)
        for w in rep["stop"]:
            add("Stop buying", w, money(w["profit"], True) if w["profit"] else "", w["why"], "bad")
        self._fill(self.week_tree, rows)

    def _fill_rested(self):
        """Rested XP on the Dashboard (switch rested_xp): who has the most and when it is full."""
        self.rest_frame.pack_forget()
        rows = engine.rested_xp(self.con) if getattr(self.settings, "rested_xp", True) else []
        if not rows:
            return
        self.rest_frame.pack(fill="x")   # below the profession cooldowns
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def when(t):
            left = t - now
            if left <= 60:
                return "full"
            if left < 48 * 3600:
                return f"in {math.ceil(left / 3600)} h"
            return f"in {round(left / 86400)} days"

        self._fill(self.rest_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["level"], f"{round(r['share'] * 100)}% of a level", when(r["full"])),
             (r["char"].lower(), r["level"], r["share"], r["full"]), "deal" if r["full"] - now <= 60 else None)
            for r in rows])

    def _fill_hearth(self):
        """Hearthstones on the Dashboard (switch hearth_tracker): where each one is set and when it is ready."""
        self.hearth_frame.pack_forget()
        rows = engine.hearthstones(self.con) if getattr(self.settings, "hearth_tracker", True) else []
        if not rows:
            return
        self.hearth_frame.pack(fill="x")   # below the bag and bank space
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def when(r):
            if not r["has"]:
                return "no stone in bags"
            left = r["ready"] - now
            if left <= 0:
                return "ready"
            if left < 3600:
                return f"in {math.ceil(left / 60)} min"
            return f"in {math.ceil(left / 3600)} h"

        self._fill(self.hearth_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["loc"], when(r)),
             (r["char"].lower(), r["loc"].lower(), r["ready"]), "deal" if r["has"] and r["ready"] <= now else None)
            for r in rows])

    def _fill_keys(self):
        """Keys and attunements on the Dashboard (switch key_tracker): what each character has and still needs."""
        self.keys_frame.pack_forget()
        rows = engine.key_status(self.con) if getattr(self.settings, "key_tracker", True) else []
        if not rows:
            return
        self.keys_frame.pack(fill="x")   # below the mount savings
        many = len({r["realm"] for r in rows}) > 1
        self._fill(self.keys_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), ", ".join(r["have"]) or "-", ", ".join(r["miss"]) or "-"),
             (r["char"].lower(), len(r["have"]), len(r["miss"])), None)
            for r in rows])

    def _fill_lockouts(self):
        """Instance lockouts on the Dashboard (switch lockout_tracker): what each character is saved to and when it resets."""
        self.lockout_frame.pack_forget()
        rows = engine.lockouts(self.con) if getattr(self.settings, "lockout_tracker", True) else []
        if not rows:
            return
        self.lockout_frame.pack(fill="x")   # below the keys
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def left(t):
            s = max(0, int(t - now))
            if s >= 86400:
                return f"in {s // 86400} d {s % 86400 // 3600} h"
            return f"in {s // 3600} h {s % 3600 // 60} min"

        self._fill(self.lockout_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["name"],
              f"{r['done']}/{r['total']}" if r["total"] else "-", left(r["reset"])),
             (r["char"].lower(), r["name"].lower(), r["done"], r["reset"]), None)
            for r in rows])

    def _fill_honor(self):
        """Honor on the Dashboard (switch honor_tracker): weekly kills, honor and rank progress per character."""
        self.honor_frame.pack_forget()
        rows = engine.honor_status(self.con) if getattr(self.settings, "honor_tracker", True) else []
        if not rows:
            return
        self.honor_frame.pack(fill="x")   # below the lockouts
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def reset(r):
            if r["new_week"]:
                return "new week"
            if not r["reset"]:
                return "-"
            s = max(0, int(r["reset"] - now))
            return f"in {s // 86400} d {s % 86400 // 3600} h" if s >= 86400 else f"in {s // 3600} h {s % 3600 // 60} min"

        self._fill(self.honor_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["rank"] or "none", f"{r['pct']}%", r["hk"], r["honor"], reset(r)),
             (r["char"].lower(), r["rank_id"], r["pct"], r["hk"], r["honor"], r["reset"]), None)
            for r in rows])

    def _fill_alt_profs(self):
        """Professions of every character on the Dashboard (switch alt_professions), with the gaps between them."""
        self.altprof_frame.pack_forget()
        realms_ = engine.alt_professions(self.con) if getattr(self.settings, "alt_professions", True) else []
        if not realms_:
            return
        self.altprof_frame.pack(fill="x")   # below the honor table
        many = len(realms_) > 1
        rows, gaps = [], []
        for r in realms_:
            tag = f"  ({r['realm']})" if many else ""
            for c in r["chars"]:
                profs = ", ".join(f"{p['name']} {p['rank']}/{p['max']}" for p in c["profs"]) or "none"
                rows.append(((c["char"] + tag, c["level"], profs), (c["char"].lower(), c["level"], profs.lower()), None))
            for g in r["gaps"]:
                gaps.append(((g["gap"] + tag, g["fill"]), (g["gap"].lower(), g["fill"].lower()), None))
        self._fill(self.altprof_tree, rows)
        self._fill(self.altgap_tree, gaps or [(("No gaps: every crafter has a gatherer and an enchanter", ""), ("", ""), None)])

    def _fill_world_buffs(self):
        """World buffs on the Dashboard (switch world_buffs): what each character has and how long it lasts."""
        self.wbuff_frame.pack_forget()
        rows = engine.world_buffs(self.con) if getattr(self.settings, "world_buffs", True) else []
        if not rows:
            return
        self.wbuff_frame.pack(fill="x")   # below the professions
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def left(t):
            s = max(0, int(t - now))
            return f"{s // 3600} h {s % 3600 // 60} min" if s >= 3600 else f"{max(1, s // 60)} min"

        self._fill(self.wbuff_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["name"], left(r["ends"])),
             (r["char"].lower(), r["name"].lower(), r["ends"]), "deal" if r["ends"] - now <= 600 else None)
            for r in rows])

    def _fill_runs(self):
        """Dungeon runs on the Dashboard (switch dungeon_runs): gold looted plus item value, per run and per hour."""
        self.runs_frame.pack_forget()
        rows = engine.dungeon_runs(self.con) if getattr(self.settings, "dungeon_runs", True) else []
        if not rows:
            return
        self.runs_frame.pack(fill="x")   # below the world buffs
        many = len({r["realm"] for r in rows}) > 1
        self._fill(self.runs_tree, [
            ((r["dungeon"] + (f"  ({r['realm']})" if many else ""), r["runs"], f"{r['secs'] // 60} min",
              money(r["total"], True), money(r["per_hour"], True)),
             (r["dungeon"].lower(), r["runs"], r["secs"], r["total"], r["per_hour"]), None)
            for r in rows])

    def _fill_money(self):
        """Gold in and out this week on the Dashboard (switch money_breakdown), per character."""
        self.money_frame.pack_forget()
        rows = engine.money_breakdown(self.con) if getattr(self.settings, "money_breakdown", True) else []
        if not rows:
            return
        self.money_frame.pack(fill="x")   # below the dungeon runs
        many = len({r["realm"] for r in rows}) > 1
        self._fill(self.money_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), money(r["income"], True), money(r["spending"], True),
              ("+" if r["net"] >= 0 else "-") + money(abs(r["net"]), True), r["top_in"], r["top_out"]),
             (r["char"].lower(), r["income"], r["spending"], r["net"], r["top_in"], r["top_out"]),
             "deal" if r["net"] > 0 else None)
            for r in rows])

    def _fill_mount(self):
        """Mount savings on the Dashboard (switch mount_goal): gold still needed for riding at 40."""
        self.mount_frame.pack_forget()
        rows = engine.mount_goals(self.con) if getattr(self.settings, "mount_goal", True) else []
        if not rows:
            return
        self.mount_frame.pack(fill="x")   # below the hearthstones
        many = len({r["realm"] for r in rows}) > 1
        self._fill(self.mount_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["level"], f"{r['pct']}%", money(r["need"], True) if r["need"] else "enough"),
             (r["char"].lower(), r["level"], r["pct"], r["need"]), "deal" if not r["need"] else None)
            for r in rows])

    def _fill_mail_expiry(self):
        """Mail running out on the Dashboard (switch mail_expiry): returned or deleted within 3 days."""
        self.mailx_frame.pack_forget()
        rows = engine.mail_expiry(self.con) if getattr(self.settings, "mail_expiry", True) else []
        if not rows:
            return
        self.mailx_frame.pack(fill="x")
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def when(r):
            left = r["exp"] - now
            t = f"{max(1, math.ceil(left / 3600))} h" if left < 86400 else f"{math.ceil(left / 86400)} days"
            return ("deleted in " if r["deleted"] else "returned in ") + t

        def contents(r):
            return f"{r['items']} items" if r["items"] else f"{r['money'] / 10000:.2f} g"

        self._fill(self.mailx_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["from"], contents(r), when(r)),
             (r["char"].lower(), r["from"].lower(), r["items"], r["exp"]), "deal" if r["deleted"] else None)
            for r in rows])

    def _fill_reputation(self):
        """Reputation on the Dashboard (switch reputation): each character's factions closest to the next level."""
        self.rep_frame.pack_forget()
        rows = engine.reputations(self.con) if getattr(self.settings, "reputation", True) else []
        if not rows:
            return
        self.rep_frame.pack(fill="x")   # below the rested XP
        many = len({r["realm"] for r in rows}) > 1
        self._fill(self.rep_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["faction"], r["standing"],
              f"{round(r['share'] * 100)}% to {r['next']}"),
             (r["char"].lower(), r["faction"].lower(), r["standing"], r["share"]), None)
            for r in rows])

    def _fill_space(self, realm):
        """Bag and bank space on the Dashboard (switch space_overview), characters of this realm."""
        self.space_frame.pack_forget()
        if not realm or not getattr(self.settings, "space_overview", True):
            return
        chars, items = engine.bag_space(self.con, realm, self.model, engine.item_names(self.con, realm))
        if not chars:
            return
        self.space_frame.pack(fill="x")   # below the reputation

        def slots(free, total):
            return "bank not opened yet" if free is None else f"{free} of {total}"

        self._fill(self.space_tree, [
            ((c["char"], slots(c["bag_free"], c["bag_total"]), slots(c["bank_free"], c["bank_total"])),
             (c["char"].lower(), c["bag_free"] if c["bag_free"] is not None else 999,
              c["bank_free"] if c["bank_free"] is not None else 999),
             "bad" if c["bag_free"] is not None and c["bag_free"] <= 2 else None)
            for c in chars])
        self._fill(self.space_items, [
            ((r["name"] + (f" x{r['count']}" if r["count"] > 1 else ""), r["char"] + (" (bank)" if r["where"] == "bank" else ""),
              r["slots"], money(r["value"])),
             (r["name"].lower(), r["char"].lower(), r["slots"], r["value"]), None)
            for r in items])

    def _fill_cooldowns(self):
        """Profession cooldowns on the Dashboard (switch prof_cooldowns), every character on every realm."""
        self.cd_frame.pack_forget()
        rows = engine.profession_cooldowns(self.con) if self.settings.prof_cooldowns else []
        if not rows:
            return
        self.cd_frame.pack(fill="x")   # packed last: below the realm overview and weekly report
        many = len({r["realm"] for r in rows}) > 1
        now = time.time()

        def when(t):
            left = t - now
            if left <= 0:
                return "ready"
            if left < 3600:
                return f"in {math.ceil(left / 60)} min"
            if left < 48 * 3600:
                return f"in {math.ceil(left / 3600)} h"
            return f"in {round(left / 86400)} days"

        self._fill(self.cd_tree, [
            ((r["char"] + (f"  ({r['realm']})" if many else ""), r["name"], when(r["ready"])),
             (r["char"].lower(), r["name"].lower(), r["ready"]), "deal" if r["ready"] <= now else None)
            for r in rows])

    def _realm_overview_switch(self):
        sel = self.realm_tree.selection()
        if not sel:
            return
        realm = str(self.realm_tree.item(sel[0], "values")[0]).replace("  (shown)", "")
        if realm and realm != self.realm and realm in (self.realm_box["values"] or ()):
            self.realm_var.set(realm)
            self._realm_changed()
            self.status(f"Switched to {realm}.")

    def _draw_chart(self):
        c = self.chart
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if not self.ledger or not self.ledger.timeline:
            c.create_text(w / 2, h / 2, text="Your profit appears here once you've sold something.", fill=MUTED, font=FONT)
            return
        pts, total = [], 0
        for t, p, _ in sorted(self.ledger.timeline):
            total += p
            pts.append((t, total))
        t0, t1 = pts[0][0], max(pts[-1][0], pts[0][0] + 1)
        lo, hi = min(0, min(v for _, v in pts)), max(1, max(v for _, v in pts))
        pad_l, pad_r, pad_t, pad_b = 70, 16, 16, 28

        def xy(t, v):
            return (pad_l + (t - t0) / (t1 - t0) * (w - pad_l - pad_r),
                    pad_t + (1 - (v - lo) / (hi - lo)) * (h - pad_t - pad_b))
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            _, y = xy(t0, v)
            c.create_line(pad_l, y, w - pad_r, y, fill="#262c36")
            c.create_text(pad_l - 8, y, text=money(v, short=True), fill=MUTED, anchor="e", font=("Segoe UI", 8))
        for k in range(4):
            t = t0 + (t1 - t0) * k / 3
            x, _ = xy(t, lo)
            c.create_text(x, h - 12, text=dt.datetime.fromtimestamp(t).strftime("%b %d"), fill=MUTED,
                          font=("Segoe UI", 8), anchor=("w", "center", "center", "e")[k])
        _, y0 = xy(t0, 0)
        c.create_line(pad_l, y0, w - pad_r, y0, fill="#3a4250")
        line = []
        prev = None
        for t, v in pts:
            x, y = xy(t, v)
            if prev:
                line += [x, prev[1]]
            line += [x, y]
            prev = (x, y)
        poly = [pad_l, y0] + line + [line[-2], y0]
        c.create_polygon(poly, fill="#1f3b31", outline="")
        if len(line) >= 4:
            c.create_line(line, fill=ACCENT, width=2)
        x, y = line[-2], line[-1]
        c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=ACCENT, outline="")

    # deals
    def _build_deals(self):
        top = ttk.Frame(self.tab_deals)
        top.pack(fill="x", pady=(0, 8))
        self.only_deals = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Only show buy-now deals", variable=self.only_deals, command=self._fill_deals).pack(side="left")
        self.fast_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Fast sellers only", variable=self.fast_only,
                        command=self._fill_deals).pack(side="left", padx=(12, 0))
        ttk.Label(top, text="   min. profit/unit (silver):", style="Muted.TLabel").pack(side="left")
        self.min_profit = tk.StringVar()
        ttk.Entry(top, textvariable=self.min_profit, width=6).pack(side="left", padx=4)
        self.min_profit.trace_add("write", lambda *a: self._fill_deals())
        ttk.Label(top, text="   search:", style="Muted.TLabel").pack(side="left")
        self.deal_filter = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.deal_filter, width=16)
        e.pack(side="left", padx=4)
        self.deal_filter.trace_add("write", lambda *a: self._fill_deals())
        ttk.Button(top, text="Never buy selected", command=self._blacklist_selected).pack(side="right")
        self.deal_note_btn = ttk.Button(top, text="Edit note", command=lambda: self._edit_note(self.deal_tree))
        self.deal_note_btn.pack(side="right", padx=(0, 6))
        self.deal_info = tk.StringVar()
        self._text(self.tab_deals, "Muted.TLabel", textvariable=self.deal_info).pack(fill="x", pady=(0, 6))
        cols = ("Item", "Now", "7-day trend", "Fair value", "Max buy", "Profit/unit", "ROI", "Sells/day", "Sells in",
                "Sell chance", "Buy qty", "Confidence", "Note")
        widths = (140, 72, 84, 74, 72, 80, 45, 68, 60, 80, 56, 80, 200)
        # price chart of the selected item (switch deal_chart), below the list
        self.deal_chart_box = ttk.Frame(self.tab_deals)
        self.deal_chart_title = tk.StringVar(value="Select an item to see its price and listed amount over 14 days.")
        ttk.Label(self.deal_chart_box, textvariable=self.deal_chart_title, style="Muted.TLabel").pack(anchor="w", pady=(6, 2))
        self.deal_chart = Chart(self.deal_chart_box, bg=PANEL, highlightthickness=0, height=px(170))
        self.deal_chart.pack(fill="x")
        self._deal_chart_hist, self._deal_chart_marks = [], ()
        self.deal_chart.bind("<Configure>", lambda e: self._draw_history(self.deal_chart, self._deal_chart_hist,
                                                                        self._deal_chart_marks))
        frame, self.deal_tree = self._tree(self.tab_deals, cols, widths)
        self.deal_chart_box.pack(side="bottom", fill="x")
        frame.pack(fill="both", expand=True)
        self.deal_tree.bind("<Double-1>", lambda e: self._show_item(self.deal_tree))
        self.deal_tree.bind("<<TreeviewSelect>>", lambda e: self._update_deal_chart())

    def _update_deal_chart(self):
        """Deals: draw the selected item's last 14 days (cheapest, typical, listed amount) below the list."""
        if not getattr(self.settings, "deal_chart", True):
            self.deal_chart_box.pack_forget()
            return
        if not self.deal_chart_box.winfo_ismapped():
            self.deal_chart_box.pack(side="bottom", fill="x", before=self.deal_tree.master)
        sel = self.deal_tree.selection()
        d = sel and getattr(self, "_deal_ids", {}).get(sel[0])
        if not d:
            self._deal_chart_hist, self._deal_chart_marks = [], ()
            self.deal_chart_title.set("Select an item to see its price and listed amount over 14 days.")
        else:
            self._deal_chart_hist = engine.price_history(self.con, self.realm, d.id)
            self._deal_chart_marks = tuple(x for x in ((d.max_buy, GOLD, "max buy"), (d.market, MUTED, "fair")) if x[0])
            bd = engine.best_day_text(getattr(self, "best_days", {}).get(d.id))
            self.deal_chart_title.set(f"{d.name}: last 14 days" + (f", {bd}" if bd else "") + " (double-click for a larger chart)")
        self._draw_history(self.deal_chart, self._deal_chart_hist, self._deal_chart_marks)

    def _fill_deals(self):
        rows = []
        n_deals = sum(1 for d in self.deals if d.is_deal)
        try:
            min_profit = max(0, round(float(self.min_profit.get().replace(",", ".") or 0) * 100))
        except ValueError:
            min_profit = 0
        shown = engine.filter_deals(self.deals, self.only_deals.get(), self.fast_only.get(), min_profit,
                                    self.deal_filter.get())
        notes = self._notes()
        for d in shown:
            tr = self.trends.get(d.id)
            trend = engine.trend_text(tr)
            if d.starter:
                rows.append(((d.name, money(d.cur), trend, money(d.market), "live", "live", "", "-", "?",
                              f"{d.p_sell:.0%}", "auto", "new", d.reason),
                             (d.name.lower(), d.cur, tr or 0, d.market, 0, 0, 0, 0, 999, d.p_sell, 0, 0, None), "starter"))
                continue
            vol = "-" if d.vol_day is None else f"{d.vol_day:.1f}"
            if d.est_days is None:
                speed = "?"
            elif d.est_days < 1:
                speed = f"~{max(1, round(d.est_days * 24))} h"
            else:
                speed = f"~{d.est_days:.1f} d"
            bd = engine.best_day_text(getattr(self, "best_days", {}).get(d.id))
            own = notes.get(d.id)
            reason = "; ".join(x for x in ((f"Your note: {own}" if own else ""), d.reason, bd) if x)
            rows.append(((d.name, money(d.cur), trend, money(d.market), money(d.max_buy), money(d.profit_unit),
                          f"{d.roi:.0%}", vol, speed, f"{d.p_sell:.0%}", d.qty_cap if d.fast else "-",
                          f"{d.confidence:.0%}", reason),
                         (d.name.lower(), d.cur, tr or 0, d.market, d.max_buy, d.profit_unit, d.roi, d.vol_day or 0,
                          d.est_days if d.est_days is not None else 999, d.p_sell, d.qty_cap, d.confidence, None),
                         "deal" if d.is_deal else ("bad" if not d.fast else "muted")))
        self._fill(self.deal_tree, rows)
        self._deal_ids = dict(zip(self.deal_tree.get_children(), shown))
        self._update_deal_chart()
        margin = self.settings.min_margin * (self.learned.margin_factor if self.learned else 1)
        n_fast = sum(1 for d in self.deals if d.fast and not d.starter)
        n_start = sum(1 for d in self.deals if d.starter)
        starter_txt = (f"{n_start} first-scan picks (gold): deep markets where the addon reads all listings live and "
                       f"only buys stacks far below the normal price. ") if n_start else ""
        if not self.model:
            self.deal_info.set("No prices from the last 14 days. Do a Full scan in game and type /reload, then the deals show up here.")
            return
        self.deal_info.set(f"{starter_txt}{n_deals} items with price history are under their max buy price. {n_fast} of "
                           f"{len(self.deals)} items pass the speed rules (at least {self.settings.min_sales_per_day:g} "
                           f"sales/day, sold within ~{self.settings.hold_days:g} days); red items are never bought. "
                           f"Required margin: {margin:.0%}. Double-click an item for its price history.")

    def _notes(self) -> dict:
        """Item notes of the shown realm (switch item_notes); empty when off."""
        on = getattr(self.settings, "item_notes", True)
        for b in (getattr(self, "deal_note_btn", None), getattr(self, "sell_note_btn", None)):
            if b is not None:
                b.configure(state="normal" if on else "disabled")
        if not on or not getattr(self, "realm", None):
            return {}
        return engine.notes_text(self.con, self.realm)

    def _game_notes(self):
        """Every realm's item notes for the addon (with the shopping list file); none when the switch is off."""
        return engine.all_notes(self.con) if getattr(self.settings, "item_notes", True) else None

    def _edit_note(self, tree):
        """Edit note: a short note for the selected item; empty removes it. Reaches the game with the next list."""
        sel = tree.selection()
        if not sel or not self.realm:
            messagebox.showinfo("FlipForever", "Select an item first.")
            return
        if tree is self.deal_tree:
            d = self._deal_ids.get(sel[0])
            iid, name = (d.id, d.name) if d else (None, None)
        else:
            e = getattr(self, "_sell_ids", {}).get(sel[0])
            iid, name = (e[0], e[1]) if e else (None, None)
        if iid is None:
            return
        cur = engine.notes_text(self.con, self.realm).get(iid, "")
        text = simpledialog.askstring("Item note", f"Your note for {name} (leave empty to remove):",
                                      initialvalue=cur, parent=self)
        if text is None:
            return
        engine.set_note(self.con, self.realm, iid, text)
        self.con.commit()
        self._fill_deals()
        self._fill_sell()

    def _blacklist_selected(self):
        sel = self.deal_tree.selection()
        if not sel:
            return
        for iid in sel:
            d = self._deal_ids.get(iid)
            if d and str(d.id) not in self.settings.blacklist:
                self.settings.blacklist.append(str(d.id))
        self.settings.save()
        self.refresh()

    def _show_item(self, tree):
        sel = tree.selection()
        if not sel:
            return
        d = self._deal_ids.get(sel[0])
        if not d:
            return
        trend = engine.trend_text(self.trends.get(d.id))
        self._show_chart(d.id, d.name,
                         f"{d.name}  ·  fair value {money(d.market)}  ·  max buy {money(d.max_buy)}"
                         + (f"  ·  7 days: {trend}" if trend else ""),
                         ((d.max_buy, GOLD, "max buy"), (d.market, MUTED, "fair")))

    def _show_held(self):
        """Inventory & selling: double-click an item for its price history with your cost and floor."""
        sel = self.sell_tree.selection()
        if not sel:
            return
        e = getattr(self, "_sell_ids", {}).get(sel[0])
        if not e:
            return
        iid, name, cost, floor, fair = e
        trend = engine.trend_text(self.trends.get(iid))
        self._show_chart(iid, name,
                         f"{name}  ·  your cost {money(cost)}  ·  floor {money(floor)}"
                         + (f"  ·  7 days: {trend}" if trend else ""),
                         tuple(x for x in ((floor, GOLD, "floor"), (cost, "#ff8a65", "your cost"),
                                           (fair, MUTED, "fair")) if x[0]))

    def _show_chart(self, iid, title, header, marks):
        """Price history window: cheapest listing and typical price per scan, with marker lines."""
        hist = engine.price_history(self.con, self.realm, iid)
        win = tk.Toplevel(self, bg=BG)
        win.title(title)
        win.geometry(f"{px(720)}x{px(380)}")
        ttk.Label(win, text=header, style="H.TLabel", padding=10).pack(anchor="w")
        c = Chart(win, bg=PANEL, highlightthickness=0)
        c.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        c.bind("<Configure>", lambda e: self._draw_history(c, hist, marks))

    @staticmethod
    def _draw_history(c, hist, marks):
        """Draw price history rows (t, cheapest, typical, listed) with marker lines; listed amount as grey bars."""
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if len(hist) < 2:
            c.create_text(w / 2, h / 2, text="Not enough history yet.", fill=MUTED)
            return
        t0, t1 = hist[0][0], hist[-1][0]
        vals = [p for row in hist for p in row[1:3] if p] + [m[0] for m in marks]
        if not vals:
            c.create_text(w / 2, h / 2, text="Not enough history yet.", fill=MUTED)
            return
        lo, hi = min(vals) * 0.9, max(vals) * 1.05
        if hi <= lo:
            hi = lo + 1

        def xy(t, v):
            return 60 + (t - t0) / max(1, t1 - t0) * (w - 80), 10 + (1 - (v - lo) / (hi - lo)) * (h - 40)
        # listed amount: thin bars along the bottom third, own scale
        qmax = max((row[3] or 0) for row in hist) if len(hist[0]) > 3 else 0
        if qmax:
            base = h - 30
            for row in hist:
                x, _ = xy(row[0], lo)
                top = base - (row[3] or 0) / qmax * (h - 40) / 3
                c.create_line(x, base, x, top, fill="#4a5060", width=3)
            c.create_text(w - 22, base - (h - 40) / 3 - 6, text=f"listed (max {qmax:,})", fill=MUTED, anchor="e",
                          font=("Segoe UI", 8))
        for v, col, label in marks:
            _, y = xy(t0, v)
            c.create_line(60, y, w - 20, y, fill=col, dash=(4, 3))
            c.create_text(w - 22, y - 8, text=label, fill=col, anchor="e", font=("Segoe UI", 8))
        for idx, col in ((2, "#6c8cff"), (1, ACCENT)):
            line = []
            for row in hist:
                if row[idx]:
                    line += xy(row[0], row[idx])
            if len(line) >= 4:
                c.create_line(line, fill=col, width=2)
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            _, y = xy(t0, v)
            c.create_text(54, y, text=money(v, short=True), fill=MUTED, anchor="e", font=("Segoe UI", 8))
        c.create_text(70, h - 14, text="green = cheapest listing   blue = typical (25th percentile)   grey = amount listed",
                      fill=MUTED, anchor="w", font=("Segoe UI", 8))

    # selling
    def _build_sell(self):
        self._text(self.tab_sell, "Muted.TLabel", text="Items you bought with FlipForever and still hold. The addon never posts below "
                  "the floor; the floor slowly drops if an item keeps expiring.").pack(fill="x", pady=(0, 2))
        hint_row = ttk.Frame(self.tab_sell)
        hint_row.pack(fill="x", pady=(0, 8))
        ttk.Label(hint_row, text="Double-click an item for its price history, with your cost and floor.",
                  style="Muted.TLabel").pack(side="left")
        # CSV export (switch csv_export): trades, inventory and the weekly report for a spreadsheet
        self.csv_button = ttk.Button(hint_row, text="Export to CSV", command=self._export_csv)
        self.csv_button.pack(side="right")
        self.sell_note_btn = ttk.Button(hint_row, text="Edit note", command=lambda: self._edit_note(self.sell_tree))
        self.sell_note_btn.pack(side="right", padx=(0, 6))
        self.aging_info = tk.StringVar()
        self.aging_label = self._text(self.tab_sell, textvariable=self.aging_info)
        self.aging_label.pack(fill="x", pady=(0, 6))
        cols = ("Item", "Holding", "Days held", "Avg cost", "Fair value", "Floor", "Target price", "Unrealized", "Expired in a row",
                "Your note")
        widths = (200, 62, 95, 78, 78, 78, 88, 85, 122, 200)
        frame, self.sell_tree = self._tree(self.tab_sell, cols, widths)
        frame.pack(fill="both", expand=True)
        self.sell_tree.bind("<Double-1>", lambda e: self._show_held())

    # history
    def _build_hist(self):
        cols = ("When", "What", "Item", "Qty", "Unit price", "Profit", "Character")
        widths = (140, 80, 260, 60, 110, 110, 120)
        frame, self.hist_tree = self._tree(self.tab_hist, cols, widths, height=22)
        frame.pack(fill="both", expand=True)

    # learning
    def _build_learn(self):
        self.learn_info = tk.StringVar()
        self._text(self.tab_learn, "Muted.TLabel", textvariable=self.learn_info).pack(fill="x", pady=(0, 8))
        cols = ("Item", "Sold", "Expired", "Sell chance", "Price accuracy", "Margin tweak", "Profit", "Avg days to sell", "Status")
        widths = (160, 46, 64, 86, 106, 102, 72, 122, 160)
        frame, self.learn_tree = self._tree(self.tab_learn, cols, widths, height=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(self.tab_learn, text="Margin auto-tuning log", style="H.TLabel").pack(anchor="w", pady=(10, 4))
        cols2 = ("When", "Required margin", "Losing flips", "Sell-through", "ROI", "Decision")
        frame2, self.tune_tree = self._tree(self.tab_learn, cols2, (140, 120, 100, 100, 80, 360), height=5)
        frame2.pack(fill="x")

    # settings
    def _build_settings(self):
        # the page scrolls, the Save button stays in view below it
        btns = ttk.Frame(self.tab_set)
        btns.pack(side="bottom", fill="x", pady=(10, 0))
        f, canvas = self._scroll_page(self.tab_set)
        f.columnconfigure(2, weight=1)
        self.settings_canvas = canvas
        self.vars, self.choices = {}, {}
        row = 0

        def add(label, key, kind="entry", width=50, values=None, hint=""):
            nonlocal row
            ttk.Label(f, text=tr_padded(label)).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 14))
            val = getattr(self.settings, key)
            if kind == "bool":
                v = tk.BooleanVar(value=val)
                w = ttk.Checkbutton(f, variable=v)
            elif kind == "secret":
                v = tk.StringVar(value=val)
                w = ttk.Entry(f, textvariable=v, width=width, show="*")
            elif kind == "combo":
                v = tk.StringVar(value=val)
                w = ttk.Combobox(f, textvariable=v, values=values or [], width=width)
            elif kind == "choice":              # saved as 1, 2, 3...
                v = tk.StringVar(value=values[val - 1] if 1 <= val <= len(values) else values[0])
                w = ttk.Combobox(f, textvariable=v, values=values, width=width, state="readonly")
            else:
                v = tk.StringVar(value=f"{val * 100:g}%" if kind == "percent" else str(val))
                w = ttk.Entry(f, textvariable=v, width=width)
            w.grid(row=row, column=1, sticky="w")
            if hint:
                self._text(f, "Muted.TLabel", text=tr(hint)).grid(row=row, column=2, sticky="we", padx=12)
            self.vars[key] = (v, kind)
            self.choices[key] = values
            row += 1
            return w

        def section(title):
            nonlocal row
            ttk.Label(f, text=tr(title), foreground=ACCENT, font=("Segoe UI Semibold", 11)).grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(14 if row else 0, 2))
            row += 1

        section("Game and language")
        # language (all languages the game supports); saved right away, applied on restart
        ttk.Label(f, text=tr("Language")).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 14))
        names = list(i18n.LANGUAGES.values())
        self.lang_var = tk.StringVar(value=i18n.LANGUAGES.get(self.settings.language or "enUS", "English"))
        lang_box = ttk.Combobox(f, textvariable=self.lang_var, values=names, state="readonly", width=24)
        lang_box.grid(row=row, column=1, sticky="w")
        ttk.Label(f, text=tr("Language changes apply after restarting the app."), style="Muted.TLabel").grid(
            row=row, column=2, sticky="w", padx=12)
        lang_box.bind("<<ComboboxSelected>>", lambda e: self._language_changed())
        row += 1
        self.path_box = add("WoW Forever folder", "wow_path", "combo", 46, store.find_wow_installs())
        browse = ttk.Frame(f)
        browse.grid(row=row - 1, column=2, sticky="w", padx=12)
        ttk.Button(browse, text="Browse...", command=self._browse).pack(side="left")
        ttk.Label(browse, text=tr("the _forever_ folder"), style="Muted.TLabel").pack(side="left", padx=(10, 0))
        self.acct_box = add("Account folder", "account", "combo", 30, store.find_accounts(self.settings.wow_path),
                            "under WTF\\Account (picked automatically)")
        self.path_box.bind("<<ComboboxSelected>>", lambda e: self._path_changed())
        section("Auction house: buying")
        add("Gold budget per shopping list", "budget_gold", width=12, hint="gold")
        add("Minimum profit margin", "min_margin", "percent", 12, hint="after the AH cut; the learner tunes around this")
        add("Must sell within (days)", "hold_days", width=12, hint="only buy as much as sells in this many days; slower items are skipped")
        add("Minimum market sales per day", "min_sales_per_day", width=12, hint="items the market buys fewer of are never bought")
        add("Minimum sell chance", "min_sell_chance", "percent", 12, hint="how many of its auctions must sell (learned from your sales)")
        add("Price chart under Deals", "deal_chart", "bool",
            hint="the selected item's cheapest and typical price and the amount listed over the last 14 days")
        add("Market flood warning", "flood_warning", "bool",
            hint="items listed at 3x their usual amount or more are marked on Deals and left off the buy list until it clears")
        add("Best day to buy", "best_day", "bool",
            hint="Deals and the price chart: the weekday an item was cheapest over the last 4 weeks (5%+ below usual)")
        add("First-scan mode", "starter_mode", "bool", hint="buy right after one scan: deep markets, price judged live in game")
        add("  deep market = units listed", "starter_min_listed", width=12, hint="only items with at least this many listed")
        add("Max units per item", "max_units_per_item", width=12)
        add("Max items on a shopping list", "max_plan_items", width=12)
        add("Ignore items worth less than", "min_value_copper", width=12, hint="copper (100 = 1 silver)")
        section("Auction house: selling")
        add("Auction duration", "duration", "choice", 10, ["2 hours", "8 hours", "24 hours"])
        add("Also post my farmed loot", "sell_farmed", "bool", hint="items you didn't flip get posted at fair value (floor 75%)")
        add("Daily profit goal", "goal_day_gold", width=12, hint="gold; progress under Last 7 days on the Dashboard (0 = off)")
        add("Weekly profit goal", "goal_week_gold", width=12, hint="gold; 0 = off")
        add("Let it tune the margin itself", "autotune", "bool", hint="the self-improving part: tightens after losses, loosens when winning")
        section("Prices between your scans")
        add("Blizzard auction prices", "api_prices", "bool",
            hint="about once an hour while the app is open; your own scans still count, and buying still checks the live price in game")
        self._text(f, "Muted.TLabel", text="1. Get a free key: sign in on Blizzard's page and create a client. Add some numbers to its "
                   "name, because a taken name only shows \"500 INTERNAL_SERVER_ERROR\".\n"
                   "2. Copy the client ID there and click Paste, then the same with the secret. Everything else happens by itself.\n"
                   "Works for Normal and Roleplay PvP realms in Europe so far. Prices from Blizzard are deleted after 30 days.").grid(
            row=row, column=0, columnspan=3, sticky="we", pady=(2, 4))
        row += 1
        ttk.Button(f, text="Get a free key", command=lambda: webbrowser.open(blizzard_prices.KEY_PAGE)).grid(
            row=row, column=1, sticky="w", pady=2)
        row += 1
        for label, key, kind, hint in (("Client ID", "api_client", "entry", ""),
                                       ("Client secret", "api_secret", "secret", "stored encrypted, only sent to Blizzard")):
            add(label, key, kind, 36)
            side = ttk.Frame(f)
            side.grid(row=row - 1, column=2, sticky="w", padx=12, pady=2)
            ttk.Button(side, text="Paste", command=lambda k=key: self._paste_key(k)).pack(side="left")
            ttk.Label(side, text=hint, style="Muted.TLabel").pack(side="left", padx=10)
        keys = ttk.Frame(f)
        keys.grid(row=row, column=1, columnspan=2, sticky="we", pady=(2, 4))
        self.prices_test = ttk.Button(keys, text="Test and turn on", command=self._test_prices_key)
        self.prices_test.pack(side="left", padx=(0, 10))
        self.prices_note = tk.StringVar()
        self._text(keys, textvariable=self.prices_note).pack(side="left", fill="x", expand=True)
        row += 1
        self.prices_state = tk.StringVar()
        self._text(f, textvariable=self.prices_state).grid(row=row, column=0, columnspan=3, sticky="we", pady=(4, 0))
        row += 1
        section("Automation")
        add("Auto-import when the game saves", "auto_import", "bool", hint="watches for /reload or logout")
        add("Auto-build the shopping list after a new scan", "auto_build", "bool",
            hint="then plays a sound and pops up: click Reload in game to load it")
        add("Switch to the character I play", "auto_character", "bool",
            hint="after each import, picks the character the game saved last")
        add("Realm overview", "realm_overview", "bool",
            hint="Dashboard: all your realms side by side (gold, profit, stock, last scan); double-click one to switch")
        add("Weekly report", "weekly_report", "bool",
            hint="Dashboard: your best and worst flips of the last 7 days, what sold fastest and what to stop buying")
        add("Rising markets", "rising_markets", "bool",
            hint="Dashboard: items whose price went up 15% or more in the last 3 days, with real sales, as ideas to post or craft")
        add("Budget split across characters", "budget_split", "bool",
            hint="Dashboard, Profit per character: how to share the same total budget by each character's flip profit over 14 days (Apply sets it)")
        add("Item notes", "item_notes", "bool",
            hint="Deals and Inventory: your own short note per item (Edit note button, or /ff note in game); notes sync with the game")
        add("Gold per hour", "gold_per_hour", "bool",
            hint="Dashboard: gold made per hour played on each character (last 24 hours and 7 days) and how much of it came from auction sales")
        add("Auction fees report", "fees_report", "bool",
            hint="Dashboard: the auction house cut and the deposits lost on expired auctions, per week and per item, over the last 4 weeks")
        add("Mail running out", "mail_expiry", "bool",
            hint="Dashboard: mail with items or gold that will be returned or deleted within 3 days, on every character")
        add("Rested XP", "rested_xp", "bool",
            hint="Dashboard: each character's rested XP and when it is full, so you know which alt to play")
        add("Reputation", "reputation", "bool",
            hint="Dashboard: each character's factions closest to their next reputation level")
        add("Bag and bank space", "space_overview", "bool",
            hint="Dashboard: free bag and bank slots per character and the items that take the most space for their value")
        add("Hearthstones", "hearth_tracker", "bool",
            hint="Dashboard: where each character's hearthstone is set and when it is ready again")
        add("Mount savings", "mount_goal", "bool",
            hint="Dashboard: the gold each character still needs for riding and the first mount at level 40")
        add("Keys and attunements", "key_tracker", "bool",
            hint="Dashboard: the dungeon keys and attunements each character has and the ones still missing near its level")
        add("Instance lockouts", "lockout_tracker", "bool",
            hint="Dashboard: the raids and dungeons each character is saved to and when they reset")
        add("Honor this week", "honor_tracker", "bool",
            hint="Dashboard: each character's honorable kills and honor this week, PvP rank and progress to the next one")
        add("Alt professions", "alt_professions", "bool",
            hint="Dashboard: the professions of every character on a realm, which gatherer feeds which crafter, and the gaps")
        add("World buffs", "world_buffs", "bool",
            hint="Dashboard: the world buffs each character has and the time they have left")
        add("Dungeon runs", "dungeon_runs", "bool",
            hint="Dashboard: each dungeon's runs with the gold and item value looted, per run and per hour")
        add("Gold this week", "money_breakdown", "bool",
            hint="Dashboard: each character's gold in and out this week and where most of it came from and went")
        add("Profession cooldowns", "prof_cooldowns", "bool",
            hint="Dashboard: when transmutes and other cooldown crafts are ready again on each character")
        add("Aging stock", "aging_stock", "bool",
            hint="Inventory: items you have held for over a week, today's price against what you paid")
        add("Falling price warning", "falling_warning", "bool",
            hint="Inventory: marks items you hold whose price in the last 3 days is 15% or more below the 14-day price")
        add("Sell-now signal", "sell_now", "bool",
            hint="Inventory: marks items you hold whose cheapest listing is 25% or more above their usual price")
        add("Export to CSV", "csv_export", "bool",
            hint="Inventory: a button that saves trades, inventory and the weekly report as CSV files for a spreadsheet")
        section("Community and sharing")
        add("Share anonymous combat data", "share_combat", "bool",
            hint="class, build, spell orders and fight times (no names) improve the combat helper for everyone")
        add("Choose an older version", "version_picker", "bool",
            hint="About & updates: go back to an earlier release (applies after restarting the app)")
        add("Community page", "community", "bool", hint="updates, roadmap, bug reports and suggestions (loaded from GitHub)")
        add("Rules page", "rules_page", "bool",
            hint="Community, Rules: how FlipForever stays inside the game's rules (applies after restarting the app)")
        add("Nickname for Top reporters", "nickname", width=24, hint="optional; empty = your reports stay anonymous")
        add("Gold scoreboard", "gold_board", "bool",
            hint="Community, Gold scoreboard: share your total flipping profit (whole gold) with your nickname once a day; off = not listed")
        ttk.Button(btns, text="Save settings", style="Accent.TButton", command=self.save_settings).pack(side="left")
        ttk.Button(btns, text="Install / update the addon", command=self.install_addon).pack(side="left", padx=8)
        ttk.Button(btns, text="Load demo data", command=self.load_demo).pack(side="left")
        ttk.Button(btns, text="Remove demo data", command=self.remove_demo).pack(side="left", padx=8)
        ttk.Button(btns, text="Clear blacklist", command=self.clear_blacklist).pack(side="left")
        row += 1
        self.addon_state = tk.StringVar()
        ttk.Label(f, textvariable=self.addon_state, style="Muted.TLabel").grid(row=row, column=0, columnspan=3, sticky="w", pady=(12, 0))

    def _browse(self):
        d = filedialog.askdirectory(title="Pick your World of Warcraft\\_forever_ folder")
        if d:
            self.vars["wow_path"][0].set(os.path.normpath(d))
            self._path_changed()

    def _path_changed(self):
        accts = store.find_accounts(self.vars["wow_path"][0].get())
        self.acct_box["values"] = accts
        if accts and self.vars["account"][0].get() not in accts:
            self.vars["account"][0].set(accts[0])

    # ------------------------------------------------------------- prices from Blizzard's web API
    def _in_background(self, work, done):
        """Run work() in a thread, then done(its result) in the window's own thread."""
        res = []
        threading.Thread(target=lambda: res.append(work()), daemon=True).start()

        def wait():
            if res:
                done(res[0])
            else:
                self.after(200, wait)
        wait()

    def _paste_key(self, key):
        """Paste button: the ID or secret from the clipboard; the secret also starts the test."""
        try:
            text = self.clipboard_get().strip()
        except tk.TclError:             # empty, or not text
            text = ""
        if not re.fullmatch(r"[A-Za-z0-9]{32}", text):
            self.prices_note.set("That's not a key: copy it on Blizzard's page first (32 letters and digits).")
            return
        if key == "api_secret" and text == self.vars["api_client"][0].get().strip():
            self.prices_note.set("That's the client ID. Click Show Secret on Blizzard's page and copy the secret.")
            return
        self.vars[key][0].set(text)
        if key == "api_secret":
            self.clipboard_clear()      # the secret doesn't stay behind
        if all(self.vars[k][0].get().strip() for k in ("api_client", "api_secret")):
            self._test_prices_key()
        else:
            self.prices_note.set("Now the secret." if key == "api_client" else "Now the client ID.")

    def _test_prices_key(self):
        """Test the key; when it works, save it and start."""
        client, secret = (self.vars[k][0].get().strip() for k in ("api_client", "api_secret"))
        self.prices_test.configure(state="disabled")
        self.prices_note.set("Asking Blizzard...")

        def work():
            try:
                return blizzard_prices.test_key(client, secret)
            except Exception as e:  # noqa: BLE001
                return False, f"The test failed ({type(e).__name__})."

        def done(result):
            works, text = result
            self.prices_note.set(text)
            self.prices_test.configure(state="normal")
            if works:
                s = self.settings
                s.api_prices, s.api_client, s.api_secret = True, client, secret
                s.save()
                self.vars["api_prices"][0].set(True)
                self._update_prices()
                self._show_prices_state()
        self._in_background(work, done)

    def _update_prices(self):
        """About every hour: new prices from Blizzard, and delete the ones older than 30 days."""
        if self.prices_busy:            # started by Save during an update: run again with the new settings
            self.after(2000, self._update_prices)
            return
        self.prices_busy = True
        self.after_cancel(self.prices_job)
        settings, realm = dataclasses.replace(self.settings), self.realm

        def work():
            con = None
            try:
                con = store.connect()        # its own connection: the window keeps working with the other one
                con.execute("PRAGMA busy_timeout=30000")
                error, ready = "", None
                try:
                    blizzard_prices.update(con, settings)
                except blizzard_prices.PriceError as e:
                    error = str(e)
                if realm and con.total_changes:           # also after an error: a part may have arrived before it
                    ready = (realm, *self._market(con, realm))
                return error, ready
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                return f"Updating the prices failed ({type(e).__name__}).", None
            finally:
                if con:
                    con.close()

        def done(result):
            error, ready = result
            self.prices_busy, self.prices_error = False, error
            self.prices_job = self.after(600_000 if error else 3_600_000, self._update_prices)
            if ready and ready[0] == self.realm:
                self.refresh(ready=ready)
            else:
                self._show_prices_state()
        self._in_background(work, done)

    def _market(self, con, realm):
        return (engine.market_model(con, realm), engine.price_trends(con, realm),
                engine.best_days(con, realm) if self.settings.best_day else {})

    def _show_prices_state(self):
        s = self.settings
        t = blizzard_prices.updated(self.con, self.realm) if self.realm else None
        self.scan_note.set(f"Blizzard prices: {ago(t)}" if t and s.api_prices else "")
        if not s.api_prices:
            text = "Prices from Blizzard are off."
        elif not (s.api_client and s.api_secret):
            text = "Enter your client ID and secret to start."
        else:
            text = "\n".join(x for x in (getattr(self, "prices_error", ""), blizzard_prices.report(self.con, ago)) if x)
        self.prices_state.set(text or "No prices yet, the first update takes a minute.")

    def save_settings(self, quiet=False):
        old_default = self.settings.budget_gold
        old_key = (self.settings.api_prices, self.settings.api_client, self.settings.api_secret)
        for key, (v, kind) in self.vars.items():
            cur = getattr(self.settings, key)
            raw = v.get()
            try:
                if kind == "bool":
                    val = bool(raw)
                elif kind == "percent":
                    val = read_percent(raw)
                elif kind == "choice":
                    val = self.choices[key].index(raw) + 1
                elif isinstance(cur, bool):
                    val = bool(raw)
                elif isinstance(cur, int):
                    val = int(float(raw))
                elif isinstance(cur, float):
                    val = float(raw)
                else:
                    val = str(raw).strip()
            except ValueError:
                messagebox.showerror("FlipForever", f"'{raw}' is not a valid number for {key}.")
                return False
            setattr(self.settings, key, val)
        # a new budget in Settings also applies to the selected character (and the box at the top)
        new_default = self.settings.budget_gold
        char_key = self._char_key()
        if new_default != old_default and char_key:
            self.settings.budgets[char_key] = new_default
            self.budget_var.set(f"{new_default:g}")
        self.settings.save()
        if not quiet:
            if new_default != old_default:
                self.status(f"Settings saved. Budget is now {new_default:g} gold: click Build shopping list, "
                            "then Reload in game, so the addon uses it.")
            else:
                self.status("Settings saved.")
        self.refresh()
        if old_key != (self.settings.api_prices, self.settings.api_client, self.settings.api_secret):
            self._update_prices()
        return True

    def clear_blacklist(self):
        self.settings.blacklist = []
        self.settings.save()
        self.refresh()

    def _build_help(self):
        t = tk.Text(self.tab_help, bg=PANEL, fg=FG, relief="flat", wrap="word", font=("Segoe UI", 11), padx=18, pady=14)
        t.pack(fill="both", expand=True)
        t.tag_configure("h", font=("Segoe UI Semibold", 13), foreground=ACCENT, spacing1=10, spacing3=4)
        from . import i18n_help
        for i, (kind, text) in enumerate(HELP):
            text = i18n_help.translate(i, text, i18n.language())
            t.insert("end", text + "\n", ("h",) if kind == "h" else ())
        t.configure(state="disabled")

    # ------------------------------------------------------------- actions
    def status(self, text):
        self.status_var.set(text)

    def _first_run(self):
        s = self.settings
        if not s.wow_path:
            found = store.find_wow_installs()
            if found:
                s.wow_path = found[0]
                self.vars["wow_path"][0].set(found[0])
        if s.wow_path and not s.account:
            accts = store.find_accounts(s.wow_path)
            if accts:
                s.account = accts[0]
                self.vars["account"][0].set(accts[0])
        s.save()

    def install_addon(self):
        if not self.save_settings(quiet=True):
            return
        try:
            path = engine.install_addon(self.settings)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("FlipForever", f"Couldn't install the addon:\n{e}\n\nIf it's a permissions error, run this app as administrator once.")
            return
        self.status(f"Addon installed to {path}")
        messagebox.showinfo("FlipForever", "Addon installed. If WoW is running, type /reload (or restart the game) "
                            "and make sure 'FlipForever' is ticked in the AddOns list on the character screen.")
        self.refresh()

    def import_now(self, quiet=False):
        path = self.settings.savedvars_path()
        if not path or not path.exists():
            if not quiet:
                messagebox.showinfo("FlipForever", "No FlipForever data from the game yet.\n\n1. Install the addon (Settings).\n"
                                    "2. In game, open the auction house and click 'Full scan'.\n3. Type /reload - the game saves "
                                    "the data, then click Import (or wait, it auto-imports).")
            return
        try:
            res = engine.import_savedvars(self.con, path)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            if not quiet:
                messagebox.showerror("FlipForever", f"Couldn't read the game data:\n{e}")
            return
        self.last_mtime = path.stat().st_mtime
        self.status(f"Imported {res['scans']} new scans and {res['events']} new trade events "
                    f"({dt.datetime.now():%H:%M}).")
        if res["realms"] and (not self.settings.realm or self.settings.realm == demo.DEMO_REALM):
            self.settings.realm = res["realms"][0]
            self.settings.save()
        switched = self._follow_played_character()
        self._share_combat(res.get("combat") or {}, res.get("combat_share", True))
        self._send_gold_score()
        if res.get("reports"):
            from . import community
            threading.Thread(target=lambda: community.forward_game_reports(res["reports"], self.settings.nickname),
                             daemon=True).start()
        self.refresh(commit_tuning=True)
        if switched:
            self.status(f"Switched to {switched}, the character you played last.")
        # a new scan arrived: build the shopping list straight away and tell the player
        if res["scans"] > 0 and self.settings.auto_build:
            self._auto_build()

    def _send_gold_score(self):
        """Gold scoreboard (opt-in): total realized profit over every realm, at most once a day, in the background."""
        from . import community
        if not self.settings.gold_board or not self.settings.nickname.strip():
            return
        if time.time() - community._load(community.SCORE_SENT, {}).get("t", 0) < 20 * 3600:
            return
        try:
            total = sum(sum(l.profit for l in engine.build_ledger(self.con, r).items.values())
                        for r in engine.realms(self.con) if r != demo.DEMO_REALM)
        except Exception:  # noqa: BLE001
            return
        threading.Thread(target=lambda: community.send_gold_score(self.settings, total), daemon=True).start()

    def _share_combat(self, learn, allowed_in_game):
        """Send the combat helper's anonymous learning (share.py): warn once first, then in the background."""
        from . import share
        if not self.settings.share_combat or not allowed_in_game or not share.summarize(learn):
            return
        if not self.settings.share_warned:
            self.settings.share_warned = True
            self.settings.save()
            try:
                messagebox.showinfo("FlipForever", share.WARNING)
            except tk.TclError:
                pass
            if not self.settings.share_combat:
                return
        threading.Thread(target=lambda: share.send(self.settings, learn, allowed_in_game), daemon=True).start()

    def _follow_played_character(self):
        """Switch realm and character to the one the game saved last, once per new character:
        a character you pick yourself stays until you play another one. Returns its name or None."""
        if not self.settings.auto_character:
            return None
        found = engine.last_played(self.con)
        if not found or found[0] == demo.DEMO_REALM:
            return None
        realm, name, _ = found
        key = engine.char_key(name, realm)
        if key == self.settings.auto_char_seen:
            return None
        self.settings.auto_char_seen = key
        changed = (self.settings.realm, self.settings.character) != (realm, name)
        self.settings.realm, self.settings.character = realm, name
        self.settings.save()
        return name if changed else None

    def _auto_build(self):
        key = self._char_key()
        if not key or not self.realm or self.realm == demo.DEMO_REALM:
            return
        try:
            budget = self.settings.budget_for(key)
            plan, spent = engine.build_plan(self.settings, self.deals, self.model, self.learned, self.ledger,
                                            engine.item_names(self.con, self.realm), self.realm, budget)
            plan["ctx"] = engine.planner_context(self.settings, self.learned, self.ledger_all, self.ledger, budget)
            engine.write_plan(self.settings, key, plan, self._game_notes())
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return
        self._notify(f"New shopping list for {self.char} ready: {len(plan['buy'])} items to check. "
                     "Click Reload in game to load it.")

    def _notify(self, text):
        """Sound + bring the window to the front + status line."""
        self.status(text)
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:  # noqa: BLE001
            self.bell()
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(2500, lambda: self.attributes("-topmost", False))
        except tk.TclError:
            pass

    def _watch(self):
        try:
            if self.settings.auto_import:
                path = self.settings.savedvars_path()
                if path and path.exists() and path.stat().st_mtime != self.last_mtime:
                    if self.last_mtime == 0 or time.time() - path.stat().st_mtime > 2:
                        self.import_now(quiet=True)
        finally:
            self.after(5000, self._watch)

    def build_plan(self):
        if not self.realm:
            messagebox.showinfo("FlipForever", "No market data yet - do a Full scan in game first (or load demo data).")
            return
        if self.realm == demo.DEMO_REALM:
            messagebox.showinfo("FlipForever", "That's the demo realm - pick your real realm at the top to build a real list.")
            return
        key = self._char_key()
        if not key:
            messagebox.showinfo("FlipForever", "Pick the character this list is for (top bar, 'character').\n\n"
                                "Each character has its own gold, bags and shopping list. If your character isn't "
                                "listed yet, log in with it once (or /reload) so the addon can record it.")
            return
        self._budget_changed()
        budget = self.settings.budget_for(key)
        plan, spent = engine.build_plan(self.settings, self.deals, self.model, self.learned, self.ledger,
                                        engine.item_names(self.con, self.realm), self.realm, budget)
        plan["ctx"] = engine.planner_context(self.settings, self.learned, self.ledger_all, self.ledger, budget)
        try:
            out = engine.write_plan(self.settings, key, plan, self._game_notes())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("FlipForever", str(e))
            return
        deals = sum(1 for b in plan["buy"] if any(d.id == b["id"] and d.is_deal for d in self.deals))
        live = sum(1 for b in plan["buy"] if b.get("gap"))
        self.status(f"Shopping list written: {len(plan['buy'])} items ({deals} deals now, {live} checked live), "
                    f"{len(plan['sell'])} sell rules.")
        why = ""
        if not plan["buy"]:
            why = "\n\nWhy nothing to buy yet: " + self._readiness()
        elif live:
            why = (f"\n\n{live} are first-scan picks: busy markets where the addon looks at every listing in game and "
                   "only buys stacks far below the normal price. Budget limit applies.")
        messagebox.showinfo("FlipForever", f"Shopping list for {self.char} ready (budget {budget:g}g)!\n\n"
                            f"{len(plan['buy'])} items to check "
                            f"({deals} known deals right now, about {money(spent, True)}).\n"
                            f"{len(plan['sell'])} items have sell prices (for posting your loot)."
                            f"{why}\n\nIn game: click 'Reload' on the FlipForever auction house panel (or in the "
                            "FlipForever window), then press the big button to work through the list.")

    def _readiness(self) -> str:
        """Plain-language reason the buy list is empty."""
        rows = self.con.execute("SELECT t FROM scans WHERE realm=? AND t>=? ORDER BY t",
                                (self.realm, int(time.time()) - 14 * 86400)).fetchall()
        times = [r[0] for r in rows]
        need = self.settings.min_scans
        if len(times) < need or (times[-1] - times[0]) < 6 * 3600:
            have_h = (times[-1] - times[0]) / 3600 if times else 0
            ready_at = dt.datetime.fromtimestamp(times[0] + 6 * 3600) if times else None
            msg = (f"you have {len(times)} scan(s) covering {have_h:.1f} hours. Buying needs at least {need} scans "
                   f"spread over 6+ hours, so the app knows normal prices and how fast items sell.")
            if ready_at:
                msg += f" Do a Full scan every couple of hours; after about {ready_at:%H:%M} it can start buying."
            return msg
        fast = sum(1 for d in self.deals if d.fast)
        if not fast:
            return "no item passes the speed rules yet (Settings: sales per day / sell chance). More scans help."
        return (f"{fast} items sell fast enough, but none is listed below its max buy price right now. "
                "Scan again later - cheap listings show up all the time.")

    def load_demo(self):
        demo.create_demo(self.con)
        self.settings.realm = demo.DEMO_REALM
        self.settings.save()
        self.refresh()
        self.status("Demo data loaded - this is a made-up market so you can look around.")

    def remove_demo(self):
        demo.clear_demo(self.con)
        if self.settings.realm == demo.DEMO_REALM:
            self.settings.realm = ""
            self.settings.save()
        self.refresh()

    def _realm_changed(self):
        self.settings.realm = self.realm_var.get()
        self.settings.character = ""
        self.settings.save()
        self.refresh()

    ALL_CHARS = "All characters"

    def _char_changed(self):
        v = self.char_var.get()
        self.settings.character = "*" if v == self.ALL_CHARS else v
        self.settings.save()
        self.refresh()

    def _char_key(self):
        return engine.char_key(self.char, self.realm) if (self.char and self.realm) else None

    def _budget_changed(self):
        key = self._char_key()
        if not key:
            return
        try:
            gold = float(self.budget_var.get().replace(",", ".").rstrip("g").strip())
        except ValueError:
            self.budget_var.set(f"{self.settings.budget_for(key):g}")
            return
        if gold != self.settings.budget_for(key):
            self.settings.budgets[key] = gold
            self.settings.save()
            self.status(f"Budget for {self.char}: {gold:g} gold. Click Build shopping list, then Reload in game, "
                        "so the addon uses it.")
            self.refresh()

    # ------------------------------------------------------------- refresh everything
    def refresh(self, commit_tuning=False, ready=None):
        try:
            self._refresh(commit_tuning, ready)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self.status("Something went wrong while refreshing - see the console.")

    def _refresh(self, commit_tuning, ready=None):
        """ready: (realm, model, trends, best days) when a background thread has worked them out already."""
        all_realms = engine.realms(self.con)
        self.realm_box["values"] = all_realms
        realm = self.settings.realm if self.settings.realm in all_realms else (all_realms[0] if all_realms else None)
        self.realm = realm
        self.realm_var.set(realm or "")
        addon = self.settings.addon_path()
        installed = bool(addon and (addon / "FlipForever.toc").exists())
        self._show_prices_state()
        self.addon_state.set(("Addon: installed at " + str(addon)) if installed else "Addon: not installed yet")
        # characters on this realm: each has its own gold, bags, budget and shopping list
        self.chars = engine.characters(self.con, realm) if realm else {}
        names_sorted = sorted(self.chars)
        self.char_box["values"] = [self.ALL_CHARS] + names_sorted
        if self.settings.character in self.chars:
            char = self.settings.character
        elif self.settings.character != "*" and len(names_sorted) == 1:
            char = names_sorted[0]          # only one character: pick it automatically
        else:
            char = ""
        self.char = char
        self.char_var.set(char or self.ALL_CHARS)
        key = self._char_key()
        if key:
            self.budget_entry.configure(state="normal")
            self.budget_var.set(f"{self.settings.budget_for(key):g}")
            info = self.chars.get(char) or {}
            self.char_gold.set(f"g  (has {money(info['money'], True)})" if info.get("money") is not None else "g")
        else:
            self.budget_var.set("")
            self.budget_entry.configure(state="disabled")
            self.char_gold.set("pick a character")
        if not realm:
            self.model, self.ledger, self.learned, self.deals = {}, engine.Ledger({}, [], []), None, []
            self.ledger_all = self.ledger
            for v in self.cards.values():
                v.set("-")
            self._draw_chart()
            self._fill_steps(installed)
            self._fill(self.deal_tree, [])
            self._deal_ids = {}
            return
        names = engine.item_names(self.con, realm)
        # best day to buy (switch best_day): the weekday each item was cheapest lately
        self.model, self.trends, self.best_days = ready[1:] if ready and ready[0] == realm else self._market(self.con, realm)
        # learning uses every character's trades; stock/profit/lists are per character
        self.ledger_all = engine.build_ledger(self.con, realm)
        self.ledger = engine.build_ledger(self.con, realm, char) if char else self.ledger_all
        self.learned = engine.learn(self.con, realm, self.settings, self.ledger_all, self.model, commit_tuning=commit_tuning)
        self.deals = engine.recommend(self.settings, self.model, self.learned, self.ledger_all, names, holder=self.ledger)
        s = engine.summary(self.con, realm, self.ledger, self.model)
        self.cards["realized"].set(money(s["realized"], True))
        self.realized_note.set(f"+ {money(s['other_income'], True)} loot and older stock" if s.get("other_income") else "")
        self.cards["week"].set(money(s["week"], True))
        self.goal_note.set(engine.goal_text(s.get("today", 0), s["week"], int(self.settings.goal_day_gold or 0),
                                            int(self.settings.goal_week_gold or 0)))
        for key in ("realized", "week"):        # green when you're up, red when you're down
            val = s[key] or 0
            self.card_values[key].configure(foreground=ACCENT if val > 0 else RED if val < 0 else FG)
        self.cards["held"].set(f"{money(s['held_cost'], True)} / "
                               + (money(s["held_value"], True) if s["held_value"] or not s["held_cost"] else "?"))
        self.cards["st"].set("-" if s["sell_through"] is None else f"{s['sell_through']:.0%}")
        self.cards["scan"].set(ago(s["last_scan"]["t"]) if s["last_scan"] else "never")
        self.cards["tracked"].set(f"{s['tracked']:,}")
        self._draw_chart()
        self._fill_char_profit(realm)
        self._fill_realm_overview()
        self._fill_weekly_report()
        self._fill_rising()
        self._fill_gold_per_hour(realm)
        self._fill_fees(realm, char)
        self._fill_cooldowns()
        self._fill_rested()
        self._fill_reputation()
        self._fill_space(realm)
        self._fill_hearth()
        self._fill_mount()
        self._fill_keys()
        self._fill_lockouts()
        self._fill_honor()
        self._fill_alt_profs()
        self._fill_world_buffs()
        self._fill_runs()
        self._fill_money()
        self._fill_mail_expiry()
        self._fill_steps(installed, s)
        self._fill_deals()
        self._fill_top_deals()
        self._fill_sell()
        self._fill_hist()
        self._fill_learn()
        self._fill_advisor()
        self._fill_gather()

    def _fill_steps(self, installed, s=None):
        t = self.steps
        t.configure(state="normal")
        t.delete("1.0", "end")
        scanned = bool(s and s["last_scan"])
        fresh = bool(s and s["last_scan"] and time.time() - s["last_scan"]["t"] < 6 * 3600)
        key = self._char_key()
        has_plan = bool(key and engine.plan_for(key))
        steps = [
            (installed, "Install the addon (Settings tab)"),
            (scanned, "In game: open the auction house and click Full scan (the list builds itself in game)"),
            (fresh, "Keep data fresh: scan every few hours (more scans = smarter prices)"),
            (bool(self.char), "Pick your character at the top and set its budget"),
            (has_plan, "Once: click 'Build shopping list' and Reload in game, so the addon learns your budget"),
            (False, "At the AH: press the big button (or your key) to buy deals; autopilot keeps checking"),
            (False, "Click 'Post my items' to sell; profits get learned automatically"),
        ]
        first_todo = next((i for i, (done, _) in enumerate(steps) if not done), None)
        for i, (done, text) in enumerate(steps):
            if not done:
                t.insert("end", ("→ " if i == first_todo else "• ") + text + "\n", "now" if i == first_todo else "todo")
        n_done = sum(1 for done, _ in steps if done)
        if n_done:
            t.insert("end", f"✓ {n_done} of {len(steps)} steps done", "done")
        t.configure(state="disabled")

    def _fill_top_deals(self):
        t = self.top_deals
        t.configure(state="normal")
        t.delete("1.0", "end")
        deals = [d for d in self.deals if d.is_deal][:6]
        if not deals:
            t.insert("end", "No deals right now. Scan again later -\nmarkets move all the time.")
        for d in deals:
            t.insert("end", f"{d.name[:24]:<24}  +{money(d.profit_unit, True)}/unit  ({d.roi:.0%})\n")
        t.configure(state="disabled")

    def _fill_sell(self):
        rows, held = [], []
        # sell-now signal (switch sell_now): held items whose cheapest listing is well above usual
        hot = engine.sell_now(self.ledger, self.model) if getattr(self.settings, "sell_now", True) else {}
        # falling price warning (switch falling_warning): held items whose price dropped lately
        falling = engine.falling_prices(self.ledger, self.model) if getattr(self.settings, "falling_warning", True) else {}
        notes = self._notes()
        for iid, led in self.ledger.items.items():
            if led.held <= 0:
                continue
            m = self.model.get(iid)
            cost = led.held_cost / led.held
            fair = m.market if m else 0
            overdue = max(0.0, (time.time() - led.inventory[0][3]) / 86400 - self.settings.hold_days * 2) if led.inventory else 0
            floor = cost * 1.02 / (1 - self.settings.ah_cut) * (0.95 ** led.last_expired_streak) * (0.95 ** overdue)
            floor = max(floor, cost * 0.85) if (led.last_expired_streak or overdue) else floor
            target = max(fair, floor * 1.05)
            unreal = (fair * (1 - self.settings.ah_cut) - cost) * led.held if fair else 0
            age = (time.time() - led.inventory[0][3]) / 86400 if led.inventory else 0
            slow = age > self.settings.hold_days * 2
            name = led.name + (f"  - SELL NOW (+{hot[iid]:.0%})" if iid in hot else "")
            if iid in falling and iid not in hot:
                name += f"  - price falling ({falling[iid]:.0%} in 3 days)"
            note = notes.get(iid, "")
            rows.append(((name, led.held, f"{age:.1f}" + (" (slow!)" if slow else ""), money(cost), money(fair) if fair else "-",
                          money(floor), money(target), money(unreal, True) if fair else "-", led.last_expired_streak, note),
                         (led.name.lower(), led.held, age, cost, fair, floor, target, unreal, led.last_expired_streak,
                          note.lower()),
                         "deal" if iid in hot else ("bad" if unreal < 0 or slow or iid in falling else None)))
            held.append((iid, led.name, cost, floor, fair))
        self._fill(self.sell_tree, rows)
        self._sell_ids = dict(zip(self.sell_tree.get_children(), held))
        self._fill_aging()

    def _export_csv(self):
        """Write trades.csv, inventory.csv and weekly_report.csv into a folder the player picks."""
        folder = filedialog.askdirectory(title="Pick a folder for the CSV files")
        if not folder:
            return
        try:
            paths = engine.export_csv(folder, self.ledger, self.model, getattr(self, "learned", None),
                                      ah_cut=self.settings.ah_cut)
        except OSError as e:
            messagebox.showerror("FlipForever", f"Could not write the CSV files: {e}")
            return
        self.status_var.set(f"Exported {len(paths)} CSV files to {folder}.")

    def _fill_aging(self):
        """Aging stock line on the Inventory tab (switch aging_stock): items held over a week."""
        if getattr(self.settings, "csv_export", True):
            if not self.csv_button.winfo_ismapped():
                self.csv_button.pack(side="right")
        else:
            self.csv_button.pack_forget()
        if not getattr(self.settings, "aging_stock", True):
            self.aging_info.set("")
            return
        rows, tot = engine.aging_stock(self.ledger, self.model, ah_cut=self.settings.ah_cut)
        if not rows:
            self.aging_info.set("Aging stock: nothing held for over a week.")
            return
        diff = tot["worth"] - sum(r["paid"] * r["held"] for r in rows if r["now"])      # only items with a price
        oldest = ", ".join(f"{r['name']} ({r['age']:.0f} d, "
                           + (f"now {money(r['now'])} vs paid {money(r['paid'])}" if r["now"] else "no price yet")
                           + ")" for r in rows[:3])
        unknown = f" ({tot['unknown']} without a price yet)" if tot["unknown"] else ""
        self.aging_info.set(f"Aging stock: {tot['items']} items held over a week, paid {money(tot['paid'])}, "
                            + ("today's prices unknown: do a Full scan in game. " if tot["unknown"] == tot["items"] else
                               f"worth {money(tot['worth'])} after the cut today ({money(diff, True)}){unknown}. ") +
                            f"Oldest: {oldest}. Sell these or take them to a merchant.")

    def _fill_hist(self):
        rows = []
        for t, what, name, q, p, profit, char in self.ledger.trades[:2000]:
            rows.append(((dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"), what, name, q if q is not None else "",
                          money(p) if p is not None else "", money(profit) if profit is not None else "", char or ""),
                         (t, what, name.lower(), q or 0, p or 0, profit or 0, char or ""),
                         "deal" if (profit or 0) > 0 and what == "Sold" else ("bad" if (profit or 0) < 0 else None)))
        self._fill(self.hist_tree, rows)

    def _fill_learn(self):
        L = self.learned
        margin = self.settings.min_margin * L.margin_factor
        info = (f"Current required margin: {margin:.0%} (your base {self.settings.min_margin:.0%} x learned factor "
                f"{L.margin_factor:.2f}).  Sale price accuracy across all flips: {L.global_calib:.0%} of predicted.  ")
        if L.paused:
            info += f"{len(L.paused)} items are auto-paused because they kept expiring."
        if L.notes:
            info += "\nLatest: " + "; ".join(L.notes)
        info += ("\nHow it learns: each sale teaches it how close its price predictions were (price accuracy), every sale "
                 "or expiry updates that item's sell chance, items that lose money need a bigger margin, and the overall "
                 "margin is tightened or loosened from your recent win/loss record.")
        self.learn_info.set(info)
        rows = []
        for iid, led in self.ledger_all.items.items():   # learning is shared by all characters
            if not isinstance(iid, int) or (led.sold_lots + led.expired_lots + led.bought_units) == 0:
                continue
            p, _ = L.item_sell.get(iid, (None, 0))
            calib = L.item_calib.get(iid)
            adj = L.item_margin_adj.get(iid, 0)
            dts = sum(led.days_to_sell) / len(led.days_to_sell) if led.days_to_sell else None
            status = L.paused.get(iid, "")
            if not status:
                status = "favourite" if adj < 0 else ("needs bigger margin" if adj > 0 else "")
            rows.append(((led.name, led.sold_lots, led.expired_lots, "-" if p is None else f"{p:.0%}",
                          "-" if calib is None else f"{calib:.0%}", f"{adj:+.0%}" if adj else "", money(led.profit, True),
                          "-" if dts is None else f"{dts:.1f}", status),
                         (led.name.lower(), led.sold_lots, led.expired_lots, p or 0, calib or 0, adj, led.profit, dts or 0, status),
                         "bad" if led.profit < 0 else ("deal" if adj < 0 else None)))
        self._fill(self.learn_tree, rows)
        rows2 = []
        for t, m, lr, st, roi, note in engine.tuning_history(self.con, self.realm):
            rows2.append(((dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"), f"{m:.0%}", f"{lr:.0%}", f"{st:.0%}",
                           f"{roi:.0%}", note), (t, m, lr, st, roi, note), None))
        self._fill(self.tune_tree, rows2)


HELP = [
    ("h", "What this is"),
    ("p", "FlipForever finds items on the WoW Forever auction house that are listed below what they normally sell for, "
          "tells the in-game addon exactly what to buy and the most it may pay, and then posts them back at a sensible price. "
          "It learns from every sale and expiry, so it gets better the more you use it."),
    ("h", "Why you still press a button"),
    ("p", "Blizzard only allows an addon to buy or post an auction during a real key press or click - fully automatic "
          "bots are against the rules and get accounts banned. FlipForever does all the thinking and searching; you press "
          "one key per purchase/post. Tip: in game type  /ff key SPACE  (or any key) so that key drives the big button "
          "while the auction house is open."),
    ("h", "The loop"),
    ("p", "1. Settings -> Install / update the addon.\n"
          "2. In game: open the auction house, click 'Full scan' on the FlipForever panel (allowed once every 15 min).\n"
          "3. When the scan finishes, the addon rebuilds your shopping list in game - no reload needed.\n"
          "4. Now and then click Reload in game: the app imports your scans and trades, learns from them and passes that back with the next list.\n"
          "5. At the auction house, press the big button: it searches each item and stops on deals - press again to buy "
          "(commodities ask once more to confirm the final price).\n"
          "6. Click 'Post my items' to list what you bought (and your farmed loot, if enabled). It undercuts the cheapest "
          "competitor by 1 copper but never goes below your floor.\n"
          "7. Open your mailbox now and then - sale invoices tell the app what really sold and for how much.\n"
          "Repeat a few times a day. More scans = better price knowledge."),
    ("h", "Reading the Deals tab"),
    ("p", "Now = cheapest listing at the last scan. Fair value = recency-weighted typical price over 14 days. Max buy = the most "
          "you can pay and still hit your margin after the 5% AH cut, deposits and the chance it doesn't sell. Sell chance "
          "starts as a guess from market activity and becomes your own track record. Confidence drops for jumpy prices and "
          "thin data."),
    ("h", "Staying safe"),
    ("p", "Start with a small gold budget while the app learns your server. Thin markets (few sales per day) can be "
          "manipulated - the app prefers items that actually sell. Use 'Never buy selected' on anything you don't trust."),
]


def main():
    app = App()
    app.mainloop()
