"""Draws breadboard_diagram.png (half-size breadboard, 30 columns)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch

COL = ["#e53935", "#43a047", "#1e88e5"]
fig, ax = plt.subplots(figsize=(15, 13))
ax.set_xlim(-1.5, 39); ax.set_ylim(-9.5, 33); ax.axis("off"); ax.set_aspect("equal")

ROW = dict(a=18, b=17, c=16, d=15, e=14, f=12, g=11, h=10, i=9, j=8)
X = lambda col: col + 1            # column 1 sits at x=2
R5, RG = 20, 6                      # 5V rail (top inner), GND rail (bottom inner)

# board
ax.add_patch(Rectangle((0.7, 3.8), 32.6, 18.2, fc="#efe6d2", ec="#8d7b57", lw=2.5))
ax.add_patch(Rectangle((1.0, 12.9 - 0.0), 32.0, 0.0, fc="none"))
ax.add_patch(Rectangle((1.0, 12.8), 32.0, 0.4, fc="#cfc3a6", ec="none"))
for y, c in ((R5, "#d32f2f"), (21, "#9e9e9e"), (RG, "#1976d2"), (5, "#9e9e9e")):
    ax.plot([1.4, 32.6], [y + .0, y], color=c, lw=3, alpha=.55, solid_capstyle="round")
for col in range(1, 31):
    x = X(col)
    for r, y in ROW.items():
        ax.plot(x, y, "o", color="#6d6248", ms=3)
    for y in (R5, 21, RG, 5):
        if col % 5 != 0 or True:
            ax.plot(x, y, "o", color="#6d6248", ms=2.5)
    if col == 1 or col % 5 == 0:
        ax.text(x, 22.5, str(col), ha="center", fontsize=8, color="#555")
        ax.text(x, 3.0, str(col), ha="center", fontsize=8, color="#555")
for r, y in ROW.items():
    ax.text(1.1, y, r, ha="center", va="center", fontsize=9, color="#555")
ax.text(33.0, R5 + .0, "5V rail", fontsize=9, color="#d32f2f", ha="left", va="center", fontweight="bold")
ax.text(33.0, RG + 1.1, "GND rail", fontsize=9, color="#1976d2", ha="left", va="center", fontweight="bold")
ax.text(33.0, 21, "unused", fontsize=8, color="#888", ha="left", va="center")
ax.text(33.0, 5, "unused", fontsize=8, color="#888", ha="left", va="center")
ax.text(17, 13.0, "centre gap: top and bottom halves are NOT connected", ha="center",
        fontsize=8, color="#7a6c4a", va="center")

def wire(pts, color, lw=3.2):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle="round", solid_joinstyle="round", zorder=5)
    for x, y in (pts[0], pts[-1]):
        ax.plot(x, y, "o", color=color, ms=7, zorder=6, mec="black", mew=.8)

def plug(x, y):
    ax.plot(x, y, "o", color="#222", ms=6, zorder=7)

def resistor(p, q, label, lab_off=(0, 0)):
    (x1, y1), (x2, y2) = p, q
    ax.plot([x1, x2], [y1, y2], color="#999", lw=1.6, zorder=3)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    horiz = abs(x2 - x1) > abs(y2 - y1)
    w, h = (2.0, .8) if horiz else (.8, 1.0)
    ax.add_patch(FancyBboxPatch((mx - w / 2, my - h / 2), w, h, boxstyle="round,pad=0.05",
                                fc="#e8c98a", ec="#7a5c1e", lw=1.5, zorder=4))
    ax.text(mx + lab_off[0], my + lab_off[1], label, ha="center", va="center",
            fontsize=9, fontweight="bold", zorder=5)
    plug(x1, y1); plug(x2, y2)

chan = [("A", 2, 6, COL[0], "A0"), ("B", 11, 15, COL[1], "A1"), ("C", 20, 24, COL[2], "A2")]

# Uno (top)
ax.add_patch(FancyBboxPatch((5.5, 27.3), 28, 4.2, boxstyle="round,pad=0.1",
                            fc="#00979d", ec="#005f63", lw=2.5))
ax.text(19.5, 29.6, "ARDUINO UNO (USB to PC)", ha="center", color="white",
        fontsize=14, fontweight="bold")
def uno_pin(x, label, color):
    ax.add_patch(Rectangle((x - .6, 26.7), 1.2, 0.8, fc=color, ec="black", lw=1.5, zorder=4))
    ax.text(x, 26.0, label, ha="center", va="top", fontsize=10, fontweight="bold")

for ph, P, N, c, pin in chan:
    # generator wire -> P, row a
    ax.add_patch(Rectangle((X(P) - 2.1, 23.7), 4.2, 1.5, fc="#f5f5f5", ec=c, lw=2.5))
    ax.text(X(P), 24.45, f"Generator\nwire {ph}", ha="center", va="center", fontsize=9,
            color=c, fontweight="bold")
    wire([(X(P), 23.7), (X(P), ROW["a"])], c)
    # 33k from P row c to N row c
    resistor((X(P), ROW["c"]), (X(N), ROW["c"]), "33k", (0, .0))
    # 10k to 5V rail (N row a)
    resistor((X(N), ROW["a"]), (X(N), R5), "10k", (1.1, 0))
    # jumper N row e -> row f
    wire([(X(N), ROW["e"]), (X(N), ROW["f"])], "#fbc02d", lw=3)
    # 10k to GND rail (N row j)
    resistor((X(N), ROW["j"]), (X(N), RG), "10k", (1.1, 0))
    # Uno analog wire into N row d
    ux = X(N) + 1.0
    uno_pin(ux, pin, c)
    wire([(ux, 26.7), (ux, ROW["d"]), (X(N), ROW["d"])], c)

# power wires
uno_pin(29.5, "5V", "#d32f2f")
wire([(29.5, 26.7), (29.5, R5)], "#b71c1c")
uno_pin(31.5, "GND", "#212121")
wire([(31.5, 26.7), (31.5, 25.5), (37.2, 25.5), (37.2, RG - 0.0), (X(30), RG)], "#212121")

# annotations
ax.text(X(2) - 2.2, 21.9, "", fontsize=9)
ax.text(17, -1.0,
        "Columns used (top half = rows a-e, bottom half = rows f-j)", ha="center",
        fontsize=12, fontweight="bold")
lines = [
    "Each channel: generator wire -> row a of its input column.  33k from input column to node column (row c).",
    "10k from node column row a up to the 5V rail.   Yellow jumper from node row e to row f (bridges the centre gap).",
    "10k from node column row j down to the GND rail.   Coloured wire from node row d to the Uno analog pin.",
    "",
    "Channel A: input col 2,  node col 6,  Uno A0          Channel B: input col 11, node col 15, Uno A1",
    "Channel C: input col 20, node col 24, Uno A2          Uno 5V -> top 5V rail      Uno GND -> bottom GND rail",
    "",
    "Parts: 3x 33k, 6x 10k, 3x yellow jumpers, 3x signal wires, 1x 5V wire, 1x GND wire.",
    "Do NOT connect the generator wires to the GND rail. Power the Uno from USB only.",
]
for i, t in enumerate(lines):
    ax.text(-1.0, -2.3 - i * 0.85, t, fontsize=10, family="monospace",
            color="#c62828" if t.startswith("Do NOT") else "black",
            fontweight="bold" if t.startswith("Do NOT") else "normal")
ax.text(17, 32.6, "Breadboard Wiring (half-size, 30 columns)", ha="center", fontsize=17, fontweight="bold")
fig.savefig("breadboard_diagram.png", dpi=100, bbox_inches="tight")
