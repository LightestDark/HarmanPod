"""Regenerate data, experiments, plots, screenshots and the demo video."""
import subprocess, tempfile
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import harmanpod as hp

for d in ("data", "results", "presets"):
    Path(d).mkdir(exist_ok=True)

f = hp.GRID
bell = lambda fc, g, w: g * np.exp(-.5 * (np.log2(f / fc) / w) ** 2)
target = 6 / (1 + (f / 120) ** 2) + bell(3000, 8, .8) - 3 / (1 + (9000 / f) ** 3)
rng = np.random.default_rng(42)
iem = (target + 4 / (1 + (f / 200) ** 2) - bell(1800, 3, .5) + bell(5500, 6, .25)
       + bell(9000, -5, .2) + np.convolve(rng.normal(0, .25, len(f)), np.ones(9) / 9, "same"))
for name, y in (("target", target), ("synthetic_iem", iem)):
    np.savetxt(f"data/{name}.csv", np.c_[f, y], delimiter=",", header="frequency_hz,db", comments="", fmt="%.4f")

m, t = hp.load_csv("data/synthetic_iem.csv"), hp.load_csv("data/target.csv")
eq = dict(zip(hp.MODES, ([], hp.fit_k5(m, t), hp.fit_peq(m, t))))
errs = {k: hp.error(m, t, b) for k, b in eq.items()}
base = hp.rms(errs["Flat"])
table = ["| Mode | RMS error (dB) | Improvement | Preamp (dB) |", "|---|---|---|---|"]
for k, b in eq.items():
    r = hp.rms(errs[k])
    table.append(f"| {k} | {r:.2f} | {100*(1-r/base):.0f}% | {hp.preamp_db(b):.1f} |")
    hp.save_preset("presets/" + k.split()[0].lower(), b)

# Headroom: full-scale sine at the peak-gain frequency, and a harsher full-scale square wave
n = np.arange(hp.FS)
head = ["", "| Mode | Sine peak, no preamp | Sine peak | Square peak | Worst-case safe preamp (dB) |", "|---|---|---|---|---|"]
peaks = {}
for k, b in eq.items():
    fp = max(20, hp.FULL[np.argmax(hp.response(b, hp.FULL))]) if b else 1000
    sine = np.sin(2 * np.pi * fp * n / hp.FS)
    square = np.where(sine >= 0, 1.0, -1.0)
    pre = hp.preamp_db(b)
    peaks[k] = [np.abs(hp.process(sine, b, 0))[4800:].max(), np.abs(hp.process(sine, b, pre))[4800:].max()]
    sq = np.abs(hp.process(square, b, pre)).max()
    imp = np.zeros(hp.FS); imp[0] = 1
    safe = -20 * np.log10(max(1, np.abs(hp.process(imp, b, 0)).sum()))
    head.append(f"| {k} | {peaks[k][0]:.2f} | {peaks[k][1]:.2f} | {sq:.2f} | {safe:.1f} |")
Path("results/results.md").write_text("\n".join(table + head) + "\n")

def plot(name, title, series, ylabel="dB"):
    plt.figure(figsize=(9, 4))
    for label, y in series:
        plt.semilogx(f, y, label=label)
    plt.title(title + " (synthetic data)"); plt.xlabel("Hz"); plt.ylabel(ylabel)
    plt.grid(alpha=.3); plt.legend(); plt.tight_layout(); plt.savefig(f"results/{name}.png", dpi=130); plt.close()

plot("1_response", "Expected response", [("Target", t)] + [(k, t + e) for k, e in errs.items()])
plot("2_error", "Error from target", list(errs.items()), "Error dB")
plot("3_filters", "EQ filters", [(k, hp.response(b)) for k, b in eq.items()])
x = np.arange(3); plt.figure(figsize=(9, 4))
for i, label in enumerate(("No preamp", "Recommended preamp")):
    plt.bar(x + .4*i, [p[i] for p in peaks.values()], .4, label=label)
plt.axhline(1, color="r", ls="--", label="Digital full scale"); plt.xticks(x + .2, peaks); plt.ylabel("Sine peak")
plt.title("Headroom check"); plt.legend(); plt.tight_layout(); plt.savefig("results/4_headroom.png", dpi=130); plt.close()

app = hp.App()
with tempfile.TemporaryDirectory() as tmp:
    count = 0
    def hold(k=8):
        global count
        for _ in range(k):
            app.fig.savefig(f"{tmp}/{count:04d}.png", dpi=100); count += 1
    hold(12)
    app.radio.set_active(1)
    for g in np.linspace(0, -5, 11):
        app.bass.set_val(g); hold(2)
    app.auto(); hold(16); app.fig.savefig("results/screenshot_k5.png", dpi=100)
    app.radio.set_active(2); hold(16); app.fig.savefig("results/screenshot_peq.png", dpi=100)
    app.export(); hold(8); app.radio.set_active(0); hold(4); app.reload(); hold(12)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "8", "-i", f"{tmp}/%04d.png",
                    "-pix_fmt", "yuv420p", "results/demo.mp4"], check=True)
