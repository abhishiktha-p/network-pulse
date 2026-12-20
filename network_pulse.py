import bisect
import csv
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import psutil
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

BG, PANEL, EDGE = "#0b0f17", "#121927", "#1f2a3d"
TEXT, MUTED = "#e8eef9", "#8190aa"
DOWN, UP, TOTAL, WARN = "#2dffb2", "#ff5fa2", "#ffc857", "#ff4d4d"
ALL = "All interfaces"
FONT = "Helvetica"
NAMES = {"down": "Download", "up": "Upload", "total": "Total"}


def human_rate(bps, units):
    if units == "Mbit/s":
        return f"{bps * 8 / 1e6:,.2f}", "Mbit/s"
    value = float(bps)
    for unit in ("B/s", "KB/s", "MB/s"):
        if value < 1024:
            return (f"{value:,.0f}" if unit == "B/s" else f"{value:,.1f}"), unit
        value /= 1024
    return f"{value:,.2f}", "GB/s"


def split_bytes(n):
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024:
            return (f"{value:,.0f}" if unit == "B" else f"{value:,.1f}"), unit
        value /= 1024
    return f"{value:,.2f}", "TB"


def bytes_text(n):
    return " ".join(split_bytes(n))


def axis_scale(peak_bps, units):
    if units == "Mbit/s":
        return 125_000.0, "Mbit/s"
    for div, label in ((1, "B/s"), (1024, "KB/s"), (1024 ** 2, "MB/s")):
        if peak_bps / div < 1024:
            return float(div), label
    return float(1024 ** 3), "GB/s"


class Card(tk.Frame):

    def __init__(self, parent, title, accent):
        super().__init__(parent, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        self.accent = accent
        self.stripe = tk.Frame(self, bg=accent, width=5)
        self.stripe.pack(side="left", fill="y")
        body = tk.Frame(self, bg=PANEL)
        body.pack(side="left", fill="both", expand=True, padx=14, pady=10)
        tk.Label(body, text=title, bg=PANEL, fg=MUTED, font=(FONT, 10), anchor="w").pack(fill="x")
        row = tk.Frame(body, bg=PANEL)
        row.pack(fill="x")
        self.value = tk.Label(row, text="0", bg=PANEL, fg=TEXT, font=(FONT, 28, "bold"))
        self.value.pack(side="left")
        self.unit = tk.Label(row, text="", bg=PANEL, fg=accent, font=(FONT, 11, "bold"))
        self.unit.pack(side="left", padx=(6, 0), pady=(12, 0))
        self.sub = tk.Label(body, text="", bg=PANEL, fg=MUTED, font=(FONT, 9), anchor="w")
        self.sub.pack(fill="x")

    def set(self, value, unit, sub="", alert=False):
        self.value.config(text=value, fg=WARN if alert else TEXT)
        self.unit.config(text=unit)
        self.sub.config(text=sub)
        self.stripe.config(bg=WARN if alert else self.accent)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Network Pulse")
        self.configure(bg=BG)
        self.geometry("1120x780")
        self.minsize(940, 660)

        self.running = False
        self.job = None
        self.pulse = False
        self.last_d = self.last_u = 0.0
        self.div = 1.0
        self.units = tk.StringVar(value="Auto")
        self.iface = tk.StringVar(value=ALL)
        self.interval = tk.StringVar(value="1 s")
        self.window = tk.DoubleVar(value=60)
        self.limit = tk.StringVar(value="0")
        self.show = {k: tk.BooleanVar(value=True) for k in NAMES}

        self._style()
        self._build()
        self._clear()
        self._redraw()
        self.bind("<space>", lambda e: self._toggle())
        self.protocol("WM_DELETE_WINDOW", self._quit)
        self._start()

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL, font=(FONT, 10))
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG, foreground=MUTED)
        s.configure("TCheckbutton", background=BG, foreground=TEXT)
        s.map("TCheckbutton", background=[("active", BG)])
        s.configure("TButton", background=EDGE, foreground=TEXT, borderwidth=0, padding=(14, 8), focusthickness=0)
        s.map("TButton", background=[("active", "#2a3a57")])
        s.configure("Go.TButton", background=DOWN, foreground="#04130d", font=(FONT, 10, "bold"))
        s.map("Go.TButton", background=[("active", "#6dffcb")])
        s.configure("Stop.TButton", background=UP, foreground="#1a0610", font=(FONT, 10, "bold"))
        s.map("Stop.TButton", background=[("active", "#ff8cbd")])
        s.configure("TCombobox", fieldbackground=PANEL, background=EDGE, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE)
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
        s.configure("TSpinbox", fieldbackground=PANEL, foreground=TEXT, background=EDGE,
                    arrowcolor=TEXT, bordercolor=EDGE)
        s.configure("Horizontal.TScale", background=BG, troughcolor=EDGE)
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", EDGE)

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        head = tk.Frame(self, bg=BG)
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 6))
        tk.Label(head, text="Network Pulse", bg=BG, fg=TEXT, font=(FONT, 24, "bold")).pack(side="left")
        self.status = tk.Label(head, text="Idle", bg=EDGE, fg=MUTED, font=(FONT, 10, "bold"), padx=12, pady=4)
        self.status.pack(side="left", padx=14)
        for text, cmd in (("Save PNG", self._save_png), ("Save CSV", self._save_csv), ("Reset", self._reset)):
            ttk.Button(head, text=text, command=cmd, takefocus=False).pack(side="right", padx=(8, 0))
        self.go = ttk.Button(head, text="Pause", style="Stop.TButton", command=self._toggle, takefocus=False)
        self.go.pack(side="right", padx=(8, 14))

        cards = tk.Frame(self, bg=BG)
        cards.grid(row=1, column=0, sticky="ew", padx=22, pady=8)
        self.c_down = Card(cards, "Download now", DOWN)
        self.c_up = Card(cards, "Upload now", UP)
        self.c_peak = Card(cards, "Peak total", TOTAL)
        self.c_data = Card(cards, "Data this session", "#6ea8ff")
        for i, c in enumerate((self.c_down, self.c_up, self.c_peak, self.c_data)):
            cards.columnconfigure(i, weight=1, uniform="c")
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 7, 0 if i == 3 else 7))

        # chart
        self.fig = Figure(figsize=(8, 4), dpi=100, facecolor=BG)
        self.ax = ax = self.fig.add_subplot(111)
        self.fig.subplots_adjust(left=0.08, right=0.985, top=0.96, bottom=0.12)
        ax.set_facecolor(PANEL)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=9, length=0)
        ax.grid(True, color=EDGE, lw=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel("seconds of monitoring", color=MUTED, fontsize=9)
        self.series = {}
        for key, color, lw, ls in (("down", DOWN, 2.2, "-"), ("up", UP, 2.2, "-"), ("total", TOTAL, 1.4, "--")):
            glow, = ax.plot([], [], color=color, lw=lw * 3.5, alpha=0.15, solid_capstyle="round")
            line, = ax.plot([], [], color=color, lw=lw, ls=ls, label=NAMES[key])
            self.series[key] = {"line": line, "glow": glow, "fill": None, "color": color}
        self.limit_line = ax.axhline(0, color=WARN, lw=1.2, ls=(0, (6, 4)), visible=False)
        self.cross = ax.axvline(0, color=MUTED, lw=1, ls=":", visible=False)
        self.tip = ax.annotate("", xy=(0, 0), xytext=(14, 14), textcoords="offset points", color=TEXT,
                               fontsize=9, bbox=dict(boxstyle="round,pad=0.5", fc=BG, ec=EDGE), visible=False)
        wrap = tk.Frame(self, bg=EDGE)
        wrap.grid(row=2, column=0, sticky="nsew", padx=22, pady=8)
        self.canvas = FigureCanvasTkAgg(self.fig, master=wrap)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=1, pady=1)
        self.canvas.mpl_connect("motion_notify_event", self._hover)
        self.canvas.mpl_connect("figure_leave_event", lambda e: self._unhover())

        bar = ttk.Frame(self)
        bar.grid(row=3, column=0, sticky="ew", padx=22, pady=(4, 6))
        ifaces = [ALL] + sorted(psutil.net_io_counters(pernic=True))
        ttk.Label(bar, text="Interface").grid(row=0, column=0, sticky="w")
        cb = ttk.Combobox(bar, textvariable=self.iface, values=ifaces, state="readonly", width=18)
        cb.grid(row=1, column=0, padx=(0, 16))
        cb.bind("<<ComboboxSelected>>", lambda e: self._reset())
        ttk.Label(bar, text="Update every").grid(row=0, column=1, sticky="w")
        ttk.Combobox(bar, textvariable=self.interval, values=("0.5 s", "1 s", "2 s", "5 s"),
                     state="readonly", width=7).grid(row=1, column=1, padx=(0, 16))
        ttk.Label(bar, text="Units").grid(row=0, column=2, sticky="w")
        u = ttk.Combobox(bar, textvariable=self.units, values=("Auto", "Mbit/s"), state="readonly", width=8)
        u.grid(row=1, column=2, padx=(0, 16))
        u.bind("<<ComboboxSelected>>", lambda e: self._refresh())
        self.win_label = ttk.Label(bar, text="Window: 60 s")
        self.win_label.grid(row=0, column=3, sticky="w")
        ttk.Scale(bar, from_=15, to=300, variable=self.window, length=170,
                  command=self._on_window).grid(row=1, column=3, padx=(0, 16))
        ttk.Label(bar, text="Alert above (MB/s, 0 = off)").grid(row=0, column=4, sticky="w")
        sp = ttk.Spinbox(bar, from_=0, to=1000, increment=0.5, textvariable=self.limit, width=7,
                         command=self._refresh)
        sp.grid(row=1, column=4, sticky="w", padx=(0, 16))
        sp.bind("<KeyRelease>", lambda e: self._refresh())
        ttk.Label(bar, text="Show lines").grid(row=0, column=5, sticky="w")
        tg = ttk.Frame(bar)
        tg.grid(row=1, column=5)
        for key in NAMES:
            ttk.Checkbutton(tg, text=NAMES[key], variable=self.show[key], command=self._redraw,
                            takefocus=False).pack(side="left", padx=(0, 8))
        tk.Label(self, text="Hover the chart for exact values  \u00b7  Space pauses or resumes",
                 bg=BG, fg=MUTED, font=(FONT, 9)).grid(row=4, column=0, pady=(0, 10))

    def _counters(self):
        name = self.iface.get()
        c = psutil.net_io_counters() if name == ALL else psutil.net_io_counters(pernic=True).get(name)
        return (c.bytes_recv, c.bytes_sent) if c else (0, 0)

    def _baseline(self):
        self.last_rx, self.last_tx = self._counters()
        self.last_t = time.monotonic()

    def _clear(self):
        self.xs = []
        self.data = {k: [] for k in NAMES}
        self.elapsed = 0.0
        self.sum_rx = self.sum_tx = 0
        self.peak = self.peak_at = 0.0
        self.last_d = self.last_u = 0.0
        self._baseline()
        self._update_cards(0, 0, False)

    def _limit_bps(self):
        try:
            return max(0.0, float(self.limit.get())) * 1024 ** 2
        except ValueError:
            return 0.0

    def _interval_ms(self):
        return int(float(self.interval.get().split()[0]) * 1000)

    def _sample(self):
        now = time.monotonic()
        rx, tx = self._counters()
        dt = now - self.last_t
        if dt <= 0:
            return
        d = max(0, rx - self.last_rx) / dt  # guards against counter resets
        u = max(0, tx - self.last_tx) / dt
        self.sum_rx += max(0, rx - self.last_rx)
        self.sum_tx += max(0, tx - self.last_tx)
        self.elapsed += dt
        self.xs.append(self.elapsed)
        self.data["down"].append(d)
        self.data["up"].append(u)
        self.data["total"].append(d + u)
        if d + u > self.peak:
            self.peak, self.peak_at = d + u, self.elapsed
        self.last_rx, self.last_tx, self.last_t = rx, tx, now
        self.last_d, self.last_u = d, u
        limit = self._limit_bps()
        alert = limit > 0 and d + u > limit
        self._update_cards(d, u, alert)
        self.pulse = not self.pulse
        if alert:
            self._status("\u25cf OVER LIMIT", WARN)
        else:
            self._status("\u25cf LIVE", DOWN if self.pulse else "#1f9c72")
        self._redraw()

    def _tick(self):
        if not self.running:
            return
        self._sample()
        self.job = self.after(self._interval_ms(), self._tick)

    def _start(self):
        self._baseline()  # skip the paused gap so there is no false spike
        self.running = True
        self.go.config(text="Pause", style="Stop.TButton")
        self.job = self.after(self._interval_ms(), self._tick)

    def _pause(self):
        self.running = False
        if self.job:
            self.after_cancel(self.job)
        self.go.config(text="Resume", style="Go.TButton")
        self._status("Paused", MUTED)

    def _toggle(self):
        self._pause() if self.running else self._start()

    def _reset(self):
        self._clear()
        self._redraw()

    def _refresh(self):
        limit = self._limit_bps()
        self._update_cards(self.last_d, self.last_u, limit > 0 and self.last_d + self.last_u > limit)
        self._redraw()

    def _on_window(self, _=None):
        self.win_label.config(text=f"Window: {int(self.window.get())} s")
        self._redraw()

    def _status(self, text, fg):
        self.status.config(text=text, fg=fg)

    def _save_csv(self):
        if not self.xs:
            messagebox.showinfo("Nothing to save", "Let the monitor collect a few samples first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                            initialfile=f"bandwidth_{datetime.now():%Y%m%d_%H%M%S}.csv")
        if path:
            with open(path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["seconds", "download_bytes_per_s", "upload_bytes_per_s", "total_bytes_per_s"])
                for row in zip(self.xs, self.data["down"], self.data["up"], self.data["total"]):
                    w.writerow([f"{row[0]:.2f}", *[f"{v:.0f}" for v in row[1:]]])

    def _save_png(self):
        path = filedialog.asksaveasfilename(defaultextension=".png",
                                            initialfile=f"bandwidth_{datetime.now():%Y%m%d_%H%M%S}.png")
        if path:
            self.fig.savefig(path, facecolor=BG, dpi=150)

    def _quit(self):
        self.running = False
        if self.job:
            self.after_cancel(self.job)
        self.destroy()

    def _update_cards(self, d, u, alert):
        units, t = self.units.get(), max(self.elapsed, 1e-9)
        v, un = human_rate(d, units)
        self.c_down.set(v, un, "avg " + " ".join(human_rate(self.sum_rx / t, units)), alert)
        v, un = human_rate(u, units)
        self.c_up.set(v, un, "avg " + " ".join(human_rate(self.sum_tx / t, units)), alert)
        v, un = human_rate(self.peak, units)
        self.c_peak.set(v, un, f"at {self.peak_at:,.0f} s" if self.peak else "no traffic yet")
        v, un = split_bytes(self.sum_rx + self.sum_tx)
        self.c_data.set(v, un, f"\u2193 {bytes_text(self.sum_rx)}    \u2191 {bytes_text(self.sum_tx)}")

    def _redraw(self):
        win = int(self.window.get())
        end = max(self.elapsed, win)
        start = end - win
        i = bisect.bisect_left(self.xs, start - 1)
        visible = [k for k in NAMES if self.show[k].get()]
        peak = max([max(self.data[k][i:], default=0) for k in visible] + [self._limit_bps(), 1])
        self.div, label = axis_scale(peak, self.units.get())
        for key, s in self.series.items():
            x = self.xs[i:]
            y = [v / self.div for v in self.data[key][i:]]
            on = key in visible
            for art in (s["line"], s["glow"]):
                art.set_data(x, y)
                art.set_visible(on)
            if s["fill"] is not None:
                s["fill"].remove()
                s["fill"] = None
            if on and key != "total" and x:
                s["fill"] = self.ax.fill_between(x, y, color=s["color"], alpha=0.13, lw=0)
        self.ax.set_xlim(start, end)
        self.ax.set_ylim(0, peak / self.div * 1.25)
        self.ax.set_ylabel(label, color=MUTED, fontsize=9)
        lim = self._limit_bps()
        self.limit_line.set_visible(lim > 0)
        self.limit_line.set_ydata([lim / self.div] * 2)
        handles = [self.series[k]["line"] for k in visible]
        if handles:
            self.ax.legend(handles=handles, loc="upper left", facecolor=PANEL, edgecolor=EDGE, labelcolor=TEXT)
        elif self.ax.get_legend():
            self.ax.get_legend().remove()
        self.canvas.draw_idle()

    def _hover(self, ev):
        if ev.inaxes is not self.ax or not self.xs or ev.xdata is None:
            return self._unhover()
        j = bisect.bisect_left(self.xs, ev.xdata)
        j = min(max(j, 0), len(self.xs) - 1)
        if j > 0 and abs(self.xs[j - 1] - ev.xdata) < abs(self.xs[j] - ev.xdata):
            j -= 1
        x = self.xs[j]
        lines = [f"t = {x:,.0f} s"]
        for k in NAMES:
            if self.show[k].get():
                lines.append(f"{NAMES[k]:<9}" + " ".join(human_rate(self.data[k][j], self.units.get())))
        right = ev.x > self.fig.bbox.width * 0.65
        self.tip.set_horizontalalignment("right" if right else "left")
        self.tip.set_position((-14 if right else 14, 14))
        self.tip.set_text("\n".join(lines))
        self.tip.xy = (x, ev.ydata)
        self.cross.set_xdata([x, x])
        self.cross.set_visible(True)
        self.tip.set_visible(True)
        self.canvas.draw_idle()

    def _unhover(self):
        if self.cross.get_visible():
            self.cross.set_visible(False)
            self.tip.set_visible(False)
            self.canvas.draw_idle()


if __name__ == "__main__":
    App().mainloop()