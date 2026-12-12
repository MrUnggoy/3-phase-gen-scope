#!/usr/bin/env python3
"""3-phase scope GUI: live view, trigger, RMS / frequency / phase readouts,
record to CSV, playback from CSV, selectable themes.

Run:  .venv/bin/python scope_gui.py
Pick "Demo (simulated)" in the port box to try it without hardware.
"""
import glob
import os
import sys
import threading
import time
import traceback

import numpy as np
import pyqtgraph as pg
import serial
from PyQt6 import QtCore, QtGui, QtWidgets

# ---- Input circuit calibration (per channel: 33k from phase, 10k to 5V, 10k to GND)
RS = 33_000.0
RBIAS_PAR = 5_000.0            # 10k || 10k
GAIN = RBIAS_PAR / (RS + RBIAS_PAR)

# ---- Must match scope.ino
BAUD = 500000
SAMPLE_RATE = 2000             # samples per second per channel (SAMPLE_US = 500)
FRAME = 9                      # 0xA5, seq, 3 x uint16 LE, xor

BUF_SECONDS = 60
TB_STEPS = [0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0]   # auto timebase screen widths (s)
TB_TARGET_CYCLES = 4          # auto timebase aims for about this many waves on screen
TB_KEEP = (2.5, 10)           # ...and keeps the current width while it shows this many
DIAG_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diag.log")
DEMO = "Demo (simulated)"
REC_DIR = os.environ.get("SCOPE_REC_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "recordings")   # SCOPE_REC_DIR is for tests
NAMES = ["Phase A", "Phase B", "Phase C"]
CHAN = ["A", "B", "C"]
TRIG_HOLD_S = 1.0             # Auto: keep showing the last trigger this long before free-running
TIER_DOWN_MS = 24             # drop drawing quality when a frame costs more than this
TIER_UP_MS = {1: 10.0, 2: 4.0}  # try a better tier when frames are this cheap
MAX_POINTS = 1500             # points drawn per trace
MIN_SIGNAL_PP = 0.5           # volts peak-to-peak below this count as no signal
TRIG_HYST = 0.4                # volts the signal must retreat before a new trigger

THEMES = {
    "CRT Green": dict(bg="#020b05", panel="#04170a", fg="#6dff8f", dim="#1c5c30",
                      grid="#1f7a3a", grid_alpha=0.55, glow=True, crt=True,
                      curves=["#39ff14", "#d6ff3d", "#3dffe0"], font="DejaVu Sans Mono"),
    "CRT Amber": dict(bg="#0d0700", panel="#170d00", fg="#ffb347", dim="#6b4510",
                      grid="#8a5a14", grid_alpha=0.55, glow=True, crt=True,
                      curves=["#ffb000", "#ff6a1a", "#fff06a"], font="DejaVu Sans Mono"),
    "Dark": dict(bg="#14161a", panel="#1c1f25", fg="#d7dae0", dim="#4a505c",
                 grid="#3a3f4a", grid_alpha=0.6, glow=False, crt=False,
                 curves=["#ff5252", "#69f0ae", "#40c4ff"], font="DejaVu Sans"),
    "Light": dict(bg="#ffffff", panel="#f2f2f2", fg="#222222", dim="#aaaaaa",
                  grid="#999999", grid_alpha=0.35, glow=False, crt=False,
                  curves=["#e53935", "#43a047", "#1e88e5"], font="DejaVu Sans"),
}
GLOW_LAYERS = [(6, 45), (2.2, 255)]   # (pen width, alpha)


# ------------------------------------------------------------------ analysis
def _crossings(t, s, h):
    """Times where s rises through 0, only counted after it was below -h and then rose above +h."""
    state = np.zeros(len(s), dtype=np.int8)
    state[s > h] = 1
    state[s < -h] = -1
    nz = np.flatnonzero(state)
    if len(nz) < 2:
        return np.empty(0), np.empty(0, dtype=int)
    st = state[nz]
    j = np.flatnonzero((st[:-1] == -1) & (st[1:] == 1))
    times, idxs = [], []
    for a, b in zip(nz[j], nz[j + 1]):
        q = a + int(np.argmax(s[a:b + 1] >= 0))     # first sample at/above zero
        if q == 0:
            continue
        times.append(t[q - 1] + (-s[q - 1]) / (s[q] - s[q - 1]) * (t[q] - t[q - 1]))
        idxs.append(q)
    return np.array(times), np.array(idxs, dtype=int)


def analyze(t, v):
    """Per-channel numbers for the visible segment."""
    out = dict(now=float(v[-1]), pp=float(v.max() - v.min()), rms=None, freq=None, ct=None)
    if len(v) < 10:
        return out
    center = float(v.mean())
    out["rms"] = float(np.sqrt(np.mean((v - center) ** 2)))
    if out["pp"] < MIN_SIGNAL_PP:             # too small to be a real signal
        return out
    h = max(0.15, 0.04 * out["pp"])
    ct, idx = _crossings(t, v - center, h)
    if len(ct) < 2:
        return out
    cyc = v[idx[0]:idx[-1]]                   # whole cycles only
    center = float(cyc.mean())                # second pass with a better zero
    ct, idx = _crossings(t, v - center, h)
    if len(ct) < 2:
        return out
    cyc = v[idx[0]:idx[-1]]
    out["rms"] = float(np.sqrt(np.mean((cyc - cyc.mean()) ** 2)))
    out["ct"] = ct
    out["freq"] = (len(ct) - 1) / (ct[-1] - ct[0])
    return out


def phase_angles(an):
    """Phase of B and C relative to A in degrees (negative = lags). None if unknown.

    Each crossing of B or C is placed inside the cycle of A that contains it, so the
    result stays correct while the speed changes."""
    ca = an[0]["ct"]
    if ca is None or len(ca) < 2:
        return None
    res = []
    for k in (1, 2):
        cx = an[k]["ct"]
        if cx is None:
            return None
        j = np.searchsorted(ca, cx, "right") - 1
        ok = (j >= 0) & (j < len(ca) - 1)
        if not ok.any():
            return None
        frac = (cx[ok] - ca[j[ok]]) / (ca[j[ok] + 1] - ca[j[ok]])
        z = np.exp(2j * np.pi * frac).mean()           # circular mean of lag fraction
        res.append(-float(np.degrees(np.angle(z))))
    return res


def find_trigger(data, src, level, rising, pre, post, min_t=None):
    """Index of the newest trigger crossing whose full window is already captured.

    A crossing only counts if the signal was last beyond the hysteresis band on the
    other side of the level, so noise right at the level cannot fire it."""
    t = data[:, 0]
    v = data[:, src + 1]
    lo = np.searchsorted(t, t[0] + pre)
    if min_t is not None:
        lo = max(lo, np.searchsorted(t, min_t))
    lo = max(lo, 1)
    hi = np.searchsorted(t, t[-1] - post, "right")
    if hi - lo < 1:
        return None
    span = float(np.ptp(v[lo - 1:hi]))
    if span < MIN_SIGNAL_PP:                         # just noise: nothing to trigger on
        return None
    h = max(0.15, min(TRIG_HYST, 0.1 * span))
    a, b = v[lo - 1:hi - 1], v[lo:hi]
    if rising:
        cand = np.flatnonzero((a < level) & (b >= level)) + lo
    else:
        cand = np.flatnonzero((a > level) & (b <= level)) + lo
    if len(cand) == 0:
        return None
    state = np.zeros(len(v), dtype=np.int8)
    state[v < level - h] = -1
    state[v > level + h] = 1
    nz = np.flatnonzero(state)
    j = np.searchsorted(nz, cand) - 1                 # last time beyond the band before each crossing
    ok = j >= 0
    armed = np.zeros(len(cand), dtype=bool)
    armed[ok] = state[nz[j[ok]]] == (-1 if rising else 1)
    good = cand[armed]
    return int(good[-1]) if len(good) else None


# ------------------------------------------------------------------ data sources
class Source:
    """Ring buffer of (t_s, vA, vB, vC) rows plus an optional recording."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cap = BUF_SECONDS * SAMPLE_RATE
        self.ring = np.zeros((self.cap, 4))
        self.n = 0
        self.rec = None
        self.rec_n = 0
        self.stop = False
        self.error = None
        self.drops = 0
        self.bad = 0
        self.t_first = None             # wall clock when the first row arrived

    def push(self, rows):
        k = len(rows)
        if k == 0:
            return
        if self.t_first is None:
            self.t_first = time.time()
        with self.lock:
            if k > self.cap:
                rows = rows[-self.cap:]
                k = self.cap
            w = self.n % self.cap
            first = min(k, self.cap - w)
            self.ring[w:w + first] = rows[:first]
            if first < k:
                self.ring[:k - first] = rows[first:]
            self.n += k
            if self.rec is not None:
                self.rec.append(rows.copy())
                self.rec_n += k

    def snapshot(self, seconds=None):
        with self.lock:
            m = min(self.n, self.cap)
            if seconds is not None:
                m = min(m, int(seconds * SAMPLE_RATE) + 1)
            if m == 0:
                return np.empty((0, 4))
            return self.ring[np.arange(self.n - m, self.n) % self.cap]

    def start_rec(self):
        with self.lock:
            self.rec, self.rec_n = [], 0

    def stop_rec(self):
        with self.lock:
            chunks, self.rec, self.rec_n = self.rec or [], None, 0
        return np.concatenate(chunks) if chunks else np.empty((0, 4))

    def close(self):
        self.stop = True


class SerialReader(Source):
    def __init__(self, port, vref):
        super().__init__()
        self.vref = vref
        self.ser = serial.Serial(port, BAUD, timeout=1)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def volts(self, counts):
        return (counts * self.vref / 1023.0 - self.vref / 2) / GAIN

    def _run(self):
        try:
            time.sleep(2)                       # Uno resets when the port opens
            self.ser.reset_input_buffer()
            buf = bytearray()
            last_seq = None
            idx = 0
            warm = 30                           # ignore stale frames right after the reset
            while not self.stop:
                buf += self.ser.read(max(1, self.ser.in_waiting))
                i, counts = 0, []
                while len(buf) - i >= FRAME:
                    f = buf[i:i + FRAME]
                    if f[0] == 0xA5 and (f[1] ^ f[2] ^ f[3] ^ f[4] ^ f[5] ^ f[6] ^ f[7]) == f[8]:
                        if warm > 0:
                            warm -= 1
                            last_seq = f[1]
                            i += FRAME
                            continue
                        if last_seq is not None:
                            gap = (f[1] - last_seq) & 0xFF
                            if gap > 1:
                                self.drops += gap - 1
                                idx += gap - 1
                        last_seq = f[1]
                        counts.append((idx, f[2] | f[3] << 8, f[4] | f[5] << 8, f[6] | f[7] << 8))
                        idx += 1
                        i += FRAME
                    else:
                        self.bad += 1
                        i += 1
                del buf[:i]
                if counts:
                    arr = np.array(counts, dtype=float)
                    rows = np.empty((len(arr), 4))
                    rows[:, 0] = arr[:, 0] / SAMPLE_RATE
                    rows[:, 1:] = self.volts(arr[:, 1:])
                    self.push(rows)
        except Exception as e:                  # port unplugged etc.
            self.error = str(e)

    def close(self):
        self.stop = True
        self.thread.join(timeout=1.5)
        try:
            self.ser.close()
        except Exception:
            pass


class DemoReader(Source):
    """Simulated 2.5 Hz 3-phase generator with a slowly changing amplitude."""

    def __init__(self):
        super().__init__()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        rng = np.random.default_rng()
        t0, done = time.time(), 0
        while not self.stop:
            want = int((time.time() - t0) * SAMPLE_RATE)
            if want > done:
                t = np.arange(done, want) / SAMPLE_RATE
                amp = 9 * (0.65 + 0.35 * np.sin(2 * np.pi * t / 20))
                rows = np.empty((len(t), 4))
                rows[:, 0] = t
                for k in range(3):
                    rows[:, k + 1] = amp * np.sin(2 * np.pi * 2.5 * t - k * 2 * np.pi / 3) \
                        + rng.normal(0, 0.04, len(t))
                self.push(rows)
                done = want
            time.sleep(0.01)


# ------------------------------------------------------------------ files
def save_csv(rows):
    rows = np.array(rows, dtype=float)
    rows[:, 0] -= rows[0, 0]
    os.makedirs(REC_DIR, exist_ok=True)
    path = os.path.join(REC_DIR, time.strftime("rec_%Y%m%d_%H%M%S.csv"))
    np.savetxt(path, rows, delimiter=",", header="t_s,vA,vB,vC", comments="",
               fmt=["%.6f", "%.3f", "%.3f", "%.3f"])
    return path


def load_csv(path):
    data = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2)
    if data.shape[1] != 4:
        raise ValueError("expected 4 columns: t_s,vA,vB,vC")
    data[:, 0] -= data[0, 0]
    return data


# ------------------------------------------------------------------ GUI
class CrtOverlay(QtWidgets.QWidget):
    """Scanlines + vignette over the plot. Drawn once per resize into a cached pixmap."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.pix = None
        parent.installEventFilter(self)
        self.resize(parent.size())

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Type.Resize:
            self.resize(obj.size())
            self.pix = None
        return False

    def build(self):
        w, h = max(1, self.width()), max(1, self.height())
        pix = QtGui.QPixmap(w, h)
        pix.fill(QtCore.Qt.GlobalColor.transparent)
        p = QtGui.QPainter(pix)
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 45), 1))
        for y in range(0, h, 3):
            p.drawLine(0, y, w, y)
        g = QtGui.QRadialGradient(w / 2, h / 2, max(w, h) * 0.65)
        g.setColorAt(0.55, QtGui.QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QtGui.QColor(0, 0, 0, 150))
        p.fillRect(pix.rect(), QtGui.QBrush(g))
        p.end()
        self.pix = pix

    def paintEvent(self, _):
        if self.pix is None or self.pix.size() != self.size():
            self.build()
        QtGui.QPainter(self).drawPixmap(0, 0, self.pix)


def spin(minv, maxv, val, step=None, suffix="", prefix="", dec=2):
    s = QtWidgets.QDoubleSpinBox()
    s.setRange(minv, maxv)
    s.setDecimals(dec)
    s.setValue(val)
    if step:
        s.setSingleStep(step)
    s.setSuffix(suffix)
    s.setPrefix(prefix)
    return s


class Window(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("3-Phase Scope")
        self.resize(1250, 800)
        self.reader = None
        self.pb = None             # playback data (N x 4) or None
        self.pb_pos = 0.0
        self.pb_playing = False
        self.pb_last = 0.0
        self.paused = False
        self.frozen = None
        self.last_frame = None
        self.last_div = None
        self._title = None
        self._msg = ("", 0.0)
        self.tier, self.cost_ema = 0, 0.0
        self.tier_t = self.last_up = 0.0
        self.up_wait, self.good_since = 4.0, None
        self.core_pens = []
        self.tb_idle = None
        self.xlabel = None
        self.last_trig_t = None
        self.last_frame_trig = False
        self._dc, self._dt, self._dprev = [], time.time(), (0, 0, 0)

        # ---- row 1 controls
        self.port = QtWidgets.QComboBox()
        self.port.setEditable(True)
        self.refresh_ports()
        self.vref = spin(4.0, 5.5, 5.0, suffix=" V ref", dec=3)
        self.vref.setToolTip("Measure the Uno 5V pin with a multimeter and enter it here")
        self.btn_conn = QtWidgets.QPushButton("Connect")
        self.btn_rec = QtWidgets.QPushButton("Record")
        self.btn_rec.setCheckable(True)
        self.btn_pause = QtWidgets.QPushButton("Pause")
        self.btn_pause.setCheckable(True)
        self.btn_open = QtWidgets.QPushButton("Open recording…")
        self.btn_live = QtWidgets.QPushButton("Back to live")
        self.btn_play = QtWidgets.QPushButton("Play")
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.window_s = spin(0.01, 30, 1, suffix=" s / screen", dec=3)
        self.auto_tb = QtWidgets.QCheckBox("Auto timebase")
        self.auto_tb.setChecked(True)
        self.auto_tb.setToolTip("Pick the screen width from the measured frequency\n"
                                "so about 4 waves are visible at any speed")
        self.auto_tb.toggled.connect(lambda on: self.window_s.setEnabled(not on))
        self.window_s.setEnabled(False)
        self.yrange = spin(1, 30, 16, prefix="±", suffix=" V")
        self.theme_box = QtWidgets.QComboBox()
        self.theme_box.addItems(list(THEMES))

        top = QtWidgets.QHBoxLayout()
        for w in (self.port, self.btn_conn, self.vref, self.btn_rec, self.btn_pause,
                  self.btn_open, self.btn_live, self.btn_play, self.auto_tb, self.window_s,
                  self.yrange, self.theme_box):
            top.addWidget(w)
        top.addStretch()

        # ---- row 2: trigger
        self.trig_mode = QtWidgets.QComboBox()
        self.trig_mode.addItems(["Auto", "Normal", "Roll"])
        self.trig_mode.setToolTip("Auto: waves held still on the trigger; free-runs on a fixed\n"
                                  "    screen when there is no signal.\n"
                                  "Normal: waves held still; keeps the last wave when the signal stops.\n"
                                  "Roll: no trigger, the trace scrolls like a chart recorder.")
        self.trig_src = QtWidgets.QComboBox()
        self.trig_src.addItems(["Source A", "Source B", "Source C"])
        self.trig_edge = QtWidgets.QComboBox()
        self.trig_edge.addItems(["Rising", "Falling"])
        self.trig_level = spin(-30, 30, 0.0, step=0.5, suffix=" V", dec=2)
        self.trig_mode.setCurrentText("Auto")
        trig = QtWidgets.QHBoxLayout()
        trig.addWidget(QtWidgets.QLabel("Trigger:"))
        for w in (self.trig_mode, self.trig_src, self.trig_edge, self.trig_level):
            trig.addWidget(w)
        trig.addStretch()

        # ---- plot
        self.plot = pg.PlotWidget()
        self.curves = []
        self.overlay = CrtOverlay(self.plot)
        self.zero_line = self.trig_line = None

        # ---- readouts
        self.readouts = []
        ro = QtWidgets.QHBoxLayout()
        for n in NAMES:
            lab = QtWidgets.QLabel(n)
            self.readouts.append(lab)
            ro.addWidget(lab)
        self.phase_lab = QtWidgets.QLabel("")
        self.status = QtWidgets.QLabel("Not connected")

        lay = QtWidgets.QVBoxLayout()
        lay.addLayout(top)
        lay.addLayout(trig)
        lay.addWidget(self.plot, 1)
        lay.addWidget(self.slider)
        lay.addLayout(ro)
        lay.addWidget(self.phase_lab)
        lay.addWidget(self.status)
        root = QtWidgets.QWidget()
        root.setLayout(lay)
        self.setCentralWidget(root)

        # ---- wiring
        self.btn_conn.clicked.connect(self.toggle_connect)
        self.btn_rec.clicked.connect(self.toggle_record)
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_open.clicked.connect(self.open_recording)
        self.btn_live.clicked.connect(self.to_live)
        self.btn_play.clicked.connect(self.toggle_play)
        self.slider.valueChanged.connect(self.on_slider)
        self.yrange.valueChanged.connect(self.set_yrange)
        self.trig_level.valueChanged.connect(self.on_level_spin)
        self.trig_mode.currentTextChanged.connect(self.on_trig_change)
        self.trig_src.currentTextChanged.connect(self.on_trig_change)
        self.trig_edge.currentTextChanged.connect(self.on_trig_change)
        self.theme_box.currentTextChanged.connect(self.apply_theme)
        self.settings = QtCore.QSettings("3phasegen", "scope")
        saved = self.settings.value("theme", "CRT Green")
        self.theme_box.blockSignals(True)
        self.theme_box.setCurrentText(saved if saved in THEMES else "CRT Green")
        self.theme_box.blockSignals(False)
        self.apply_theme(self.theme_box.currentText())
        self.set_yrange()
        self.set_mode_ui()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(20)

    # ---- theme
    def apply_theme(self, name):
        t = THEMES[name]
        self.theme = t
        self.settings.setValue("theme", name)
        fg, dim, bg, panel = t["fg"], t["dim"], t["bg"], t["panel"]
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background:{bg}; color:{fg}; font-family:'{t['font']}'; }}
            QPushButton, QComboBox, QDoubleSpinBox {{
                background:{panel}; color:{fg}; border:1px solid {dim};
                border-radius:3px; padding:3px 8px; }}
            QPushButton:hover {{ border-color:{fg}; }}
            QPushButton:checked {{ background:{dim}; border-color:{fg}; }}
            QPushButton:disabled, QDoubleSpinBox:disabled {{ color:{dim}; }}
            QComboBox QAbstractItemView {{ background:{panel}; color:{fg};
                selection-background-color:{dim}; }}
            QSlider::groove:horizontal {{ height:4px; background:{dim}; }}
            QSlider::handle:horizontal {{ background:{fg}; width:12px; margin:-5px 0;
                border-radius:6px; }}
        """)
        self.plot.setBackground(panel if t["crt"] else bg)
        self.plot.clear()
        self.curves, self.core_pens = [], []
        layers = GLOW_LAYERS if t["glow"] else [(2.2, 255)]
        for col in t["curves"]:
            group = []
            for width, alpha in layers:
                c = QtGui.QColor(col)
                c.setAlpha(alpha)
                group.append(self.plot.plot(pen=pg.mkPen(c, width=width)))
            self.curves.append(group)
            self.core_pens.append((pg.mkPen(col, width=layers[-1][0]), pg.mkPen(col, width=1)))
        self.tier, self.cost_ema, self.good_since = 0, 0.0, None
        pi = self.plot.getPlotItem()
        pi.showGrid(x=True, y=True, alpha=t["grid_alpha"])
        for axn in ("left", "bottom"):
            ax = pi.getAxis(axn)
            ax.setPen(pg.mkPen(t["grid"], width=1))
            ax.setTextPen(pg.mkPen(fg))
        pi.setLabel("left", "Volts", color=fg)
        pi.setLabel("bottom", "Time (s)", color=fg)
        self.zero_line = pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen(t["grid"], width=1.5))
        self.plot.addItem(self.zero_line)
        self.trig_line = pg.InfiniteLine(
            pos=self.trig_level.value(), angle=0, movable=True,
            pen=pg.mkPen(t["fg"], width=1, style=QtCore.Qt.PenStyle.DashLine),
            hoverPen=pg.mkPen(t["fg"], width=3))
        self.trig_line.sigPositionChangeFinished.connect(self.on_level_line)
        self.plot.addItem(self.trig_line)
        self.trig_line.setVisible(self.trig_mode.currentText() != "Roll")
        self.overlay.setVisible(t["crt"])
        self.overlay.raise_()
        for lab, col in zip(self.readouts, t["curves"]):
            lab.setStyleSheet(f"color:{col}; font: bold 13px '{t['font']}';"
                              f"background:{panel}; padding:4px; border:1px solid {dim};")
        self.phase_lab.setStyleSheet(f"color:{fg}; font: bold 13px '{t['font']}';"
                                     f"background:{panel}; padding:4px; border:1px solid {dim};")
        self.status.setStyleSheet(f"color:{dim if t['crt'] else fg};")
        self.last_div = None
        self._title = None
        self.last_frame = None
        self.xlabel = None

    # ---- helpers
    def refresh_ports(self):
        self.port.clear()
        ports = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
        self.port.addItems(ports + [DEMO])

    def set_yrange(self):
        y = self.yrange.value()
        self.plot.setYRange(-y, y, padding=0)

    def on_trig_change(self, *_):
        self.trig_line.setVisible(self.trig_mode.currentText() != "Roll")
        self.last_frame = None

    def on_level_spin(self, v):
        self.trig_line.setValue(v)

    def on_level_line(self):
        self.trig_level.blockSignals(True)
        self.trig_level.setValue(round(float(self.trig_line.value()), 2))
        self.trig_level.blockSignals(False)

    def flash(self, text, secs=8):
        self._msg = (text, time.time() + secs)

    def set_mode_ui(self):
        playback = self.pb is not None
        live = self.reader is not None and not playback
        self.btn_rec.setEnabled(live)
        self.btn_pause.setEnabled(live)
        self.btn_live.setEnabled(playback)
        self.btn_play.setEnabled(playback)
        self.slider.setVisible(playback)
        self.vref.setEnabled(self.reader is None)

    # ---- connection
    def toggle_connect(self):
        if self.reader:
            self.disconnect_port()
            return
        try:
            name = self.port.currentText()
            self.reader = DemoReader() if name == DEMO else SerialReader(name, self.vref.value())
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Cannot connect", str(e))
            return
        self.pb = None
        self.paused, self.frozen = False, None
        self.btn_pause.setChecked(False)
        self.btn_pause.setText("Pause")
        self.btn_conn.setText("Disconnect")
        self.last_frame = None
        self.set_mode_ui()

    def disconnect_port(self):
        if self.reader:
            if self.btn_rec.isChecked():
                self.btn_rec.setChecked(False)
                self.toggle_record()
            self.reader.close()
            self.reader = None
        self.btn_conn.setText("Connect")
        self.set_mode_ui()

    # ---- record / pause
    def toggle_record(self):
        if not self.reader:
            self.btn_rec.setChecked(False)
            return
        if self.btn_rec.isChecked():
            self.reader.start_rec()
            self.btn_rec.setText("Stop recording")
        else:
            rows = self.reader.stop_rec()
            self.btn_rec.setText("Record")
            if len(rows):
                path = save_csv(rows)
                self.flash(f"Saved {len(rows)} samples to {path}")

    def toggle_pause(self):
        self.paused = self.btn_pause.isChecked()
        self.btn_pause.setText("Resume" if self.paused else "Pause")
        self.frozen = self.reader.snapshot() if self.paused and self.reader else None

    # ---- playback
    def open_recording(self):
        os.makedirs(REC_DIR, exist_ok=True)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Open recording", REC_DIR, "CSV (*.csv)")
        if not path:
            return
        try:
            data = load_csv(path)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Cannot open", str(e))
            return
        if len(data) < 2:
            QtWidgets.QMessageBox.warning(self, "Cannot open", "File has no data.")
            return
        if self.btn_rec.isChecked():
            self.btn_rec.setChecked(False)
            self.toggle_record()
        self.start_playback(data, os.path.basename(path))

    def start_playback(self, data, name):
        self.pb = data
        self.pb_pos = 0.0
        self.pb_playing = True
        self.pb_last = time.time()
        self.last_frame = None
        self.slider.blockSignals(True)
        self.slider.setRange(0, int(data[-1, 0] * 100))
        self.slider.setValue(0)
        self.slider.blockSignals(False)
        self.btn_play.setText("Pause")
        self.pb_name = f"{name}  ({data[-1, 0]:.1f} s, {len(data)} samples)"
        self.set_mode_ui()

    def to_live(self):
        self.pb = None
        self.pb_playing = False
        self.last_frame = None
        self.set_mode_ui()

    def toggle_play(self):
        self.pb_playing = not self.pb_playing
        self.pb_last = time.time()
        if self.pb_playing and self.pb_pos >= self.pb[-1, 0]:
            self.pb_pos = 0.0
        self.btn_play.setText("Pause" if self.pb_playing else "Play")

    def on_slider(self, v):
        if self.pb is not None:
            self.pb_pos = v / 100.0
            self.pb_last = time.time()

    # ---- drawing
    def current_data(self, win):
        """Returns data (N x 4) ending at the 'now' of live or playback, or None."""
        if self.pb is not None:
            now = time.time()
            if self.pb_playing:
                self.pb_pos += now - self.pb_last
                end = self.pb[-1, 0]
                if self.pb_pos >= end:
                    self.pb_pos = end
                    self.pb_playing = False
                    self.btn_play.setText("Play")
                self.slider.blockSignals(True)
                self.slider.setValue(int(self.pb_pos * 100))
                self.slider.blockSignals(False)
            self.pb_last = now
            t = self.pb[:, 0]
            hi = np.searchsorted(t, self.pb_pos, "right")
            lo = np.searchsorted(t, self.pb_pos - 3 * win - 2)
            return self.pb[lo:hi]
        if self.reader:
            if self.reader.error:
                msg = self.reader.error
                self.disconnect_port()
                self.flash(f"Connection lost: {msg}")
                return None
            if self.paused and self.frozen is not None:
                return self.frozen
            return self.reader.snapshot(3 * win + 2)
        return None

    def tick(self):
        try:
            t0 = time.perf_counter()
            drew = self._tick()
            if drew:
                self.plot.viewport().repaint()          # paint now so we can time it
                self.adapt((time.perf_counter() - t0) * 1000)
            self.diag((time.perf_counter() - t0) * 1000)
        except Exception as e:                          # never let the display die silently
            traceback.print_exc()
            self.flash(f"Display error: {e!r}", 5)

    def diag(self, cost):
        """Once a second, append a line of health numbers to diag.log."""
        self._dc.append(cost)
        now = time.time()
        if now - self._dt < 1.0:
            return
        r = self.reader
        line = f"{time.strftime('%H:%M:%S')} tick n={len(self._dc)} mean={np.mean(self._dc):.1f} max={max(self._dc):.1f}ms tier={self.tier} interval={self.timer.interval()}"
        if r is not None:
            n, d, b = r.n, r.drops, r.bad
            pn, pd, pb = self._dprev
            behind = (now - r.t_first) * SAMPLE_RATE - n if r.t_first else 0
            line += f" | rx={n - pn}/s drops+={d - pd} bad+={b - pb} behind={behind:.0f}"
            self._dprev = (n, d, b)
            last = r.snapshot(1.0)
            if len(last) > 10:
                pp = np.ptp(last[:, 1:], axis=0)
                a = analyze(last[:, 0], last[:, 1])
                line += f" | pp={pp[0]:.1f},{pp[1]:.1f},{pp[2]:.1f}V fA={a['freq'] or 0:.1f}Hz"
        line += f" | trig={self.trig_mode.currentText()} win={self.window_s.value()} theme={self.theme_box.currentText()}"
        try:
            with open(DIAG_LOG, "a") as f:
                f.write(line + "\n")
        except OSError:
            pass
        self._dc, self._dt = [], now

    # ---- adaptive drawing quality
    # tier 0: glow + 2.2 px line, tier 1: no glow, tier 2: thin 1 px line.
    # Wide pens are slow to draw when the waves are dense (fast generator speeds).
    def set_tier(self, n):
        self.tier = n
        for group, (full, thin) in zip(self.curves, self.core_pens):
            for k, cv in enumerate(group):
                if k < len(group) - 1:
                    cv.setVisible(n == 0)
                else:
                    cv.setPen(thin if n == 2 else full)

    def adapt(self, cost_ms):
        now = time.time()
        self.cost_ema = cost_ms if self.cost_ema == 0 else 0.7 * self.cost_ema + 0.3 * cost_ms
        if self.cost_ema > TIER_DOWN_MS and self.tier < 2 and now - self.tier_t > 0.7:
            if now - self.last_up < 3:                  # we just upgraded and it was too slow
                self.up_wait = min(self.up_wait * 2, 60)
            self.set_tier(self.tier + 1)
            self.tier_t, self.good_since, self.cost_ema = now, None, 0.0
        elif self.tier > 0 and self.cost_ema < TIER_UP_MS[self.tier]:
            if self.good_since is None:
                self.good_since = now
            elif now - self.good_since > self.up_wait:
                self.set_tier(self.tier - 1)
                self.tier_t, self.last_up, self.good_since, self.cost_ema = now, now, None, 0.0
        else:
            self.good_since = None
        self.timer.setInterval(max(20, int(self.cost_ema * 1.4)))

    def _tick(self):
        win = self.window_s.value()
        yr = self.yrange.value()
        data = self.current_data(win)
        if data is None or len(data) < 20:
            self.update_status("")
            return False
        if self.auto_tb.isChecked():
            win = self.auto_timebase(data, win)
        pre, post = win * 0.1, win * 0.9           # trigger point sits 1 division in
        t_end = data[-1, 0]
        mode = self.trig_mode.currentText()
        src = self.trig_src.currentIndex()
        level = self.trig_level.value()
        rising = self.trig_edge.currentText() == "Rising"

        frame, tstate = None, ""
        if mode == "Roll":                          # chart-recorder view, scrolls on purpose
            lo = np.searchsorted(data[:, 0], t_end - win)
            seg = data[lo:]
            frame = (seg[:, 0], seg, (t_end - win, t_end))
            tstate = "ROLL"
        else:
            # Like a real scope: the screen axis never moves. Each refresh shows the newest
            # captured trigger. Between triggers the last one is held.
            i = find_trigger(data, src, level, rising, pre, post,
                             t_end - post - TRIG_HOLD_S)
            if i is not None:
                # exact crossing time between samples, so the waves don't jitter
                va, vb = data[i - 1, src + 1], data[i, src + 1]
                fr = (level - va) / (vb - va) if vb != va else 0.0
                t0 = data[i - 1, 0] + fr * (data[i, 0] - data[i - 1, 0])
                lo = np.searchsorted(data[:, 0], t0 - pre)
                hi = np.searchsorted(data[:, 0], t0 + post, "right")
                seg = data[lo:hi]
                frame = (seg[:, 0] - t0, seg, (-pre, post))
                tstate = "TRIG'D"
            elif mode == "Normal" or (self.last_trig_t is not None
                                      and time.time() - self.last_trig_t < TRIG_HOLD_S):
                frame = self.last_frame if self.last_frame_trig else None
                tstate = "WAITING" if mode == "Normal" else "HOLD"
            else:
                # Auto with no trigger (generator stopped or level outside the signal):
                # free-run sweep on the same fixed axis, so nothing scrolls.
                lo = np.searchsorted(data[:, 0], t_end - win)
                seg = data[lo:]
                frame = (seg[:, 0] - (t_end - post), seg, (-pre, post))
                tstate = "AUTO"
            if tstate == "TRIG'D":
                self.last_trig_t = time.time()
        self.last_frame_trig = tstate in ("TRIG'D", "WAITING", "HOLD")
        if frame is None:                           # Normal mode, nothing triggered yet
            self.update_title(win, yr, mode, src, rising, level, tstate)
            self.update_status(tstate)
            return False
        self.last_frame = frame

        x, seg, xr = frame
        if len(seg) < 2:
            return False
        step = max(1, len(x) // MAX_POINTS)           # keep drawing cheap on long windows
        xd = x[::step]
        for k, group in enumerate(self.curves):
            yd = seg[::step, k + 1]
            for cv in group:
                cv.setData(xd, yd)
        self.plot.setXRange(*xr, padding=0)
        lab = "Time (s)" if tstate == "ROLL" else "Time from trigger (s)"
        if lab != self.xlabel:
            self.xlabel = lab
            self.plot.getPlotItem().setLabel("bottom", lab, color=self.theme["fg"])
        self.update_title(win, yr, mode, src, rising, level, tstate)

        an = [analyze(x, seg[:, k + 1]) for k in range(3)]
        for k, lab in enumerate(self.readouts):
            a = an[k]
            rms = f"{a['rms']:6.2f} V" if a["rms"] is not None else "    -- V"
            fq = f"{a['freq']:6.2f} Hz" if a["freq"] else "    -- Hz"
            lab.setText(f"{NAMES[k]}\nnow  {a['now']:+7.2f} V\npp   {a['pp']:7.2f} V\n"
                        f"rms  {rms}\nfreq {fq}")
        ph = phase_angles(an)
        if ph is None:
            self.phase_lab.setText("Phase vs A:   --   (needs a clear signal on all three channels)")
        else:
            seq = "ABC" if ph[0] < 0 else "ACB"
            self.phase_lab.setText(
                f"Phase vs A:   B {ph[0]:+7.1f}°    C {ph[1]:+7.1f}°    sequence {seq}"
                f"    (ideal 3-phase: B -120°, C +120°)")
        self.update_status(tstate)
        return True

    def auto_timebase(self, data, win):
        """Choose a screen width from the frequency of the trigger source channel."""
        t_end = data[-1, 0]
        lo = np.searchsorted(data[:, 0], t_end - 2.0)
        seg = data[lo:]
        f = analyze(seg[:, 0], seg[:, self.trig_src.currentIndex() + 1])["freq"]
        if not f:
            if self.tb_idle is None:
                self.tb_idle = time.time()
            elif time.time() - self.tb_idle > 1.5 and win != 1.0:
                self.window_s.setValue(1.0)              # stopped: back to a 1 s screen
                self.last_frame = None
                return 1.0
            return win
        self.tb_idle = None
        if win in TB_STEPS and TB_KEEP[0] <= f * win <= TB_KEEP[1]:
            return win
        new = next((w for w in TB_STEPS if f * w >= TB_TARGET_CYCLES), TB_STEPS[-1])
        if new != win:
            self.window_s.setValue(new)
            self.last_frame = None
        return new

    def update_title(self, win, yr, mode, src, rising, level, tstate):
        div = win / 10
        tdiv = f"{div * 1000:g} ms/div" if div < 1 else f"{div:g} s/div"
        txt = f"{tdiv}     {yr / 4:g} V/div"
        if mode != "Roll":
            txt += f"     TRIG {mode} {CHAN[src]} {'↑' if rising else '↓'} {level:g} V  {tstate}"
        if txt == self._title and self.last_div == (win, yr):
            return
        self._title = txt
        pi = self.plot.getPlotItem()
        if self.last_div != (win, yr):
            self.last_div = (win, yr)
            pi.getAxis("bottom").setTickSpacing(win / 10, win / 50)
            pi.getAxis("left").setTickSpacing(yr / 4, yr / 20)
        pi.setTitle(txt, color=self.theme["fg"], size="10pt")

    def update_status(self, _tstate):
        if self._msg[0] and time.time() < self._msg[1]:
            self.status.setText(self._msg[0])
            return
        if self.pb is not None:
            self.status.setText(f"Playback: {self.pb_name}")
        elif self.reader:
            s = "Demo" if isinstance(self.reader, DemoReader) else "Live"
            if self.paused:
                s += " (paused)"
            if self.reader.drops:
                s += f"   dropped frames: {self.reader.drops}"
            if self.btn_rec.isChecked():
                s += f"   ● REC {self.reader.rec_n} samples"
            self.status.setText(s)
        else:
            self.status.setText("Not connected")

    def closeEvent(self, e):
        self.disconnect_port()
        e.accept()


def main():
    app = QtWidgets.QApplication(sys.argv)
    w = Window()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
