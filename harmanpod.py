"""HarmanPod: offline headphone EQ workbench. Usage: python harmanpod.py [response.csv target.csv]"""
import csv, json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.signal import sosfilt, sosfreqz

FS = 48000
GRID = np.geomspace(20, 20000, 400)
FULL = np.r_[0, np.geomspace(1, FS / 2 - 1, 8000)]
# Approximation: the K5 listing gives 20-250 Hz and 3-20 kHz, +/-10 dB. Corners and slopes are guesses.
K5 = (("lowshelf", 150.0), ("highshelf", 6000.0))
MODES = ("Flat", "K5 approx.", "5-band PEQ")

def band(kind, f, gain, q=0.707):
    return {"type": kind, "f": float(f), "gain_db": float(gain), "q": float(q)}

def sos(b):
    """RBJ Audio EQ Cookbook biquad."""
    A, w = 10 ** (b["gain_db"] / 40), 2 * np.pi * b["f"] / FS
    c, al = np.cos(w), np.sin(w) / (2 * b["q"])
    if b["type"] == "peak":
        num, den = [1 + al*A, -2*c, 1 - al*A], [1 + al/A, -2*c, 1 - al/A]
    else:
        s, r = (1 if b["type"] == "lowshelf" else -1), 2 * np.sqrt(A) * al
        p, m = A + 1, s * (A - 1) * c
        num = [A*(p - m + r), 2*s*A*((A - 1) - s*p*c), A*(p - m - r)]
        den = [p + m + r, -2*s*((A - 1) + s*p*c), p + m - r]
    return np.r_[num, den] / den[0]

def response(bands, f=GRID):
    if not bands:
        return np.zeros(len(f))
    h = sosfreqz(np.array([sos(b) for b in bands]), worN=f, fs=FS)[1]
    return 20 * np.log10(np.abs(h) + 1e-12)

def load_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = [r for r in csv.reader(fh) if r and not r[0].startswith("#")]
    if not rows or [c.strip() for c in rows[0]] != ["frequency_hz", "db"]:
        raise ValueError("header must be: frequency_hz,db")
    try:
        d = np.array([[float(x) for x in r] for r in rows[1:]])
    except ValueError:
        raise ValueError("rows must be two numbers")
    if d.ndim != 2 or d.shape[1] != 2 or len(d) < 10:
        raise ValueError("need at least 10 rows of two columns")
    f, y = d.T
    if not np.isfinite(d).all() or f[0] <= 0 or np.any(np.diff(f) <= 0):
        raise ValueError("values must be finite, frequencies positive and increasing")
    if f[0] > 20.5 or f[-1] < 19500 or np.abs(y).max() > 150:
        raise ValueError("data must cover 20 Hz to 20 kHz with sensible dB values")
    return np.interp(np.log(GRID), np.log(f), y)

def error(meas, target, bands):
    e = meas + response(bands) - target
    return e - e.mean()   # overall loudness is not a tonal error

def rms(x):
    return float(np.sqrt(np.mean(x ** 2)))

def k5_bands(bass, treble):
    return [band(k, f, g) for (k, f), g in zip(K5, (bass, treble))]

def fit_k5(meas, target):
    x = least_squares(lambda g: error(meas, target, k5_bands(*g)), [0, 0], bounds=(-10, 10)).x
    return k5_bands(*x)

def fit_peq(meas, target):
    kinds = ("lowshelf", "peak", "peak", "peak", "highshelf")
    make = lambda x: [band(k, np.exp(x[i]), x[i+1], x[i+2]) for k, i in zip(kinds, range(0, 15, 3))]
    lo, hi = np.tile([np.log(20), -10, .3], 5), np.tile([np.log(18000), 10, 5], 5)
    runs = []
    for freqs in ((60, 200, 1000, 3000, 8000), (100, 500, 2500, 5000, 10000), (50, 800, 3000, 6000, 9000)):
        x0 = np.ravel([[np.log(f), 0, 1] for f in freqs])
        runs.append(least_squares(lambda x: error(meas, target, make(x)), x0, bounds=(lo, hi)))
    return make(min(runs, key=lambda r: r.cost).x)

def preamp_db(bands, margin=1.0):
    peak = max(0.0, response(bands, FULL).max())
    return -float(np.ceil((peak + margin) * 10) / 10) if peak > 1e-6 else 0.0

def process(x, bands, preamp):
    x = np.asarray(x) * 10 ** (preamp / 20)
    return sosfilt(np.array([sos(b) for b in bands]), x) if bands else x

def check_preset(p):
    try:
        if p["version"] != 1 or p["sample_rate"] != FS or len(p["bands"]) > 5:
            raise ValueError("unsupported preset")
        if not -60 <= p["preamp_db"] <= 0:
            raise ValueError("preamp out of range")
        for b in p["bands"]:
            if b["type"] not in ("peak", "lowshelf", "highshelf") or not (
                    20 <= b["f"] <= 20000 and abs(b["gain_db"]) <= 10 and .3 <= b["q"] <= 5):
                raise ValueError("band out of range")
    except (KeyError, TypeError) as e:
        raise ValueError(f"malformed preset: {e}")
    return p

def save_preset(stem, bands):
    pre = preamp_db(bands)
    p = check_preset({"version": 1, "sample_rate": FS, "preamp_db": pre, "bands": bands})
    Path(f"{stem}.json").write_text(json.dumps(p, indent=2))
    names = ["preamp"] + [f"band{i+1}" for i in range(len(bands))]
    y = ["# CamillaDSP v3 fragment: add your own devices section", "filters:",
         f"  preamp: {{type: Gain, parameters: {{gain: {pre}}}}}"]
    kinds = {"peak": "Peaking", "lowshelf": "Lowshelf", "highshelf": "Highshelf"}
    for n, b in zip(names[1:], bands):
        y.append(f"  {n}: {{type: Biquad, parameters: {{type: {kinds[b['type']]}, "
                 f"freq: {b['f']:.2f}, gain: {b['gain_db']:.3f}, q: {b['q']:.3f}}}}}")
    y += ["pipeline:", f"  - {{type: Filter, channels: [0, 1], names: [{', '.join(names)}]}}"]
    Path(f"{stem}.yml").write_text("\n".join(y) + "\n")

def load_preset(path):
    return check_preset(json.loads(Path(path).read_text()))

class App:
    def __init__(self, meas_path="data/synthetic_iem.csv", target_path="data/target.csv"):
        import matplotlib.pyplot as plt
        from matplotlib.widgets import Button, RadioButtons, Slider
        self.fig = plt.figure("HarmanPod", figsize=(11, 7))
        self.ax = self.fig.add_axes([.07, .46, .9, .47])
        self.err = self.fig.add_axes([.07, .25, .9, .15], sharex=self.ax)
        self.radio = RadioButtons(self.fig.add_axes([.02, .02, .15, .16]), MODES)
        self.bass = Slider(self.fig.add_axes([.27, .13, .3, .03]), "Bass dB", -10, 10, valinit=0)
        self.treble = Slider(self.fig.add_axes([.27, .07, .3, .03]), "Treble dB", -10, 10, valinit=0)
        self.buttons = []
        for i, (label, fn) in enumerate((("Load CSV", self.browse), ("Auto K5", self.auto),
                                         ("Export", self.export), ("Reload", self.reload))):
            b = Button(self.fig.add_axes([.62 + .09*i, .1, .085, .05]), label)
            b.on_clicked(fn)
            self.buttons.append(b)
        self.note = self.fig.text(.62, .05, "")
        self.target = load_csv(target_path)
        self.load(meas_path)
        for w in (self.bass, self.treble):
            w.on_changed(lambda _: self.draw())
        self.radio.on_clicked(lambda _: self.draw())

    def load(self, path):
        self.meas = load_csv(path)
        self.peq = fit_peq(self.meas, self.target)
        self.loaded = None
        self.draw()

    def bands(self):
        mode = self.radio.value_selected
        if mode == MODES[0]:
            return []
        return k5_bands(self.bass.val, self.treble.val) if mode == MODES[1] else self.peq

    def draw(self):
        b = self.bands()
        e = error(self.meas, self.target, b)
        self.ax.clear(); self.err.clear()
        self.ax.semilogx(GRID, self.target, "k--", label="Target")
        self.ax.semilogx(GRID, self.meas - (self.meas - self.target).mean(), alpha=.4, label="Uncorrected")
        self.ax.semilogx(GRID, self.target + e, label="Expected corrected")
        self.ax.legend(); self.ax.set_ylabel("dB"); self.ax.grid(alpha=.3)
        self.ax.set_title(f"HarmanPod  |  {self.radio.value_selected}  |  RMS error {rms(e):.2f} dB  |  preamp {preamp_db(b):.1f} dB")
        self.err.semilogx(GRID, e); self.err.axhline(0, color="k", lw=.7)
        self.err.set_ylabel("Error dB"); self.err.set_xlabel("Hz"); self.err.set_xlim(20, 20000)
        self.fig.canvas.draw_idle()

    def say(self, text):
        self.note.set_text(text); self.fig.canvas.draw_idle()

    def auto(self, _=None):
        g = [b["gain_db"] for b in fit_k5(self.meas, self.target)]
        self.radio.set_active(1); self.bass.set_val(g[0]); self.treble.set_val(g[1])

    def export(self, _=None):
        Path("presets").mkdir(exist_ok=True)
        save_preset("presets/current", self.bands()); self.say("Saved presets/current")

    def reload(self, _=None):
        try:
            p = load_preset("presets/current.json")
        except (OSError, ValueError) as e:
            return self.say(f"Reload failed: {e}"[:60])
        b = p["bands"]
        if len(b) == 5:
            self.peq = b; self.radio.set_active(2)
        elif len(b) == 2:
            self.radio.set_active(1); self.bass.set_val(b[0]["gain_db"]); self.treble.set_val(b[1]["gain_db"])
        else:
            self.radio.set_active(0)
        self.draw(); self.say("Preset reloaded")

    def browse(self, _=None):
        try:
            from tkinter import filedialog
            path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
            if path:
                self.load(path)
        except Exception as e:
            self.say(f"Load failed: {e}"[:60])

if __name__ == "__main__":
    app = App(*sys.argv[1:3])
    import matplotlib.pyplot as plt
    plt.show()
