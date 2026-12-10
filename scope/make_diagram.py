"""Draws wiring_diagram.png"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

COL = ["#e53935", "#43a047", "#1e88e5"]
fig, ax = plt.subplots(figsize=(13, 15))
ax.set_xlim(0, 26); ax.set_ylim(0, 31); ax.axis("off")
K = dict(color="black", lw=2, solid_capstyle="round")

def line(xs, ys, **kw): ax.plot(xs, ys, **{**K, **kw})
def dot(x, y): ax.plot([x], [y], "o", color="black", ms=8)

def res_h(x, y, w, label):
    zx = [x, x+.3] + [x+.3+(w-.6)*(i+.5)/6 for i in range(6)] + [x+w-.3, x+w]
    zy = [y, y] + [y+(.35 if i % 2 == 0 else -.35) for i in range(6)] + [y, y]
    line(zx, zy)
    ax.text(x+w/2, y+.7, label, ha="center", fontsize=11, fontweight="bold")

def res_v(x, y, h, label):
    zy = [y, y+.3] + [y+.3+(h-.6)*(i+.5)/6 for i in range(6)] + [y+h-.3, y+h]
    zx = [x, x] + [x+(.35 if i % 2 == 0 else -.35) for i in range(6)] + [x, x]
    line(zx, zy)
    ax.text(x+.6, y+h/2, label, va="center", fontsize=11, fontweight="bold")

def gnd(x, y):
    line([x, x], [y, y-.4])
    for i, w in enumerate((.6, .4, .2)):
        line([x-w, x+w], [y-.4-.2*i, y-.4-.2*i], lw=2)

def v5(x, y):
    line([x, x], [y, y+.4])
    line([x-.5, x+.5], [y+.4, y+.4], lw=3, color="#d81b60")
    ax.text(x, y+.65, "5V", ha="center", fontsize=11, color="#d81b60", fontweight="bold")

ax.text(13, 30.3, "3-Phase Generator → Arduino Uno Scope: Wiring", ha="center",
        fontsize=17, fontweight="bold")
ax.text(13, 29.5, "Build this circuit 3 times, once per phase. Parts per channel: 1× 33k, 2× 10k.",
        ha="center", fontsize=11)

rows = [(24.5, "A", "A0"), (16.5, "B", "A1"), (8.5, "C", "A2")]
for (y, ph, pin), c in zip(rows, COL):
    # generator wire
    ax.add_patch(Rectangle((0.3, y-.7), 3.6, 1.4, fc="#f5f5f5", ec=c, lw=2.5))
    ax.text(2.1, y, f"Generator\nwire {ph}", ha="center", va="center", fontsize=11,
            color=c, fontweight="bold")
    line([3.9, 5.2], [y, y], color=c)
    res_h(5.2, y, 3.4, "33k")
    line([8.6, 12], [y, y], color=c)
    dot(12, y)
    # bias divider
    line([12, 12], [y, y+.9]); res_v(12, y+.9, 1.8, "10k"); v5(12, y+2.7)
    line([12, 12], [y, y-.9]); res_v(12, y-2.7, 1.8, "10k")
    line([12, 12], [y-2.7, y-2.7]); gnd(12, y-2.7)
    # to Uno pin
    line([12, 20], [y, y], color=c)
    ax.add_patch(Rectangle((20, y-.55), 2.6, 1.1, fc=c, ec="black", lw=2))
    ax.text(21.3, y, f"Uno {pin}", ha="center", va="center", color="white",
            fontsize=12, fontweight="bold")
    ax.text(15.5, y+.35, "signal, centred at 2.5V", ha="center", fontsize=9, style="italic")

# power pins
ax.add_patch(Rectangle((22.8, 12.0), 0.01, 0.01, alpha=0))
ax.add_patch(Rectangle((20, 0.2), 5.6, 3.0, fc="#fff8e1", ec="black", lw=1.5))
ax.text(22.8, 2.55, "Uno power pins", ha="center", fontsize=11, fontweight="bold")
ax.text(22.8, 1.5, "5V pin  →  every 5V symbol\nGND pin →  every ground symbol", ha="center",
        fontsize=9, va="center")

ax.add_patch(Rectangle((0.3, 0.2), 18.4, 3.0, fc="#ffebee", ec="#c62828", lw=2))
ax.text(9.5, 2.4, "DO NOT connect the generator to Uno GND.", ha="center",
        fontsize=12, fontweight="bold", color="#c62828")
ax.text(9.5, 1.3, "The generator floats. The three 33k resistors pin its centre to 2.5V.\n"
        "Check the circuit with the generator leads open first: all traces read ~0 V.",
        ha="center", va="center", fontsize=10)
fig.savefig("wiring_diagram.png", dpi=110, bbox_inches="tight")
