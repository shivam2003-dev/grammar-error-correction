"""Draw the three-layer architecture diagram used in the report (report/architecture.png)."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "architecture.png")
INK, MUTED = "#1f2933", "#52606d"
LAYERS = [  # (y, height, fill, edge, title, lines)
    (7.55, 1.75, "#e8f1fb", "#2f6fb5", "Layer 1: Frontend (browser)",
     ["templates/index.html  ·  static/css/style.css  ·  static/js/app.js",
      "Text area, Check Grammar, Clear, highlighted original / corrected text, error table"]),
    (4.55, 1.75, "#eaf6ec", "#2e8540", "Layer 2: Backend (Flask, app.py)",
     ["Validate request  →  normalise  →  split sentences  →  call engine  →  jsonify",
      "Error handling: 400 invalid / empty, 415 not JSON, 404, 405, 500"]),
    (0.25, 3.05, "#fdf1e3", "#c0661a", "Layer 3: NLP engine (gec/)", []),
]
STAGES = [
    ("1  rules.py", "8 rule families on\nthe spaCy dependency\nparse (+ explanations)"),
    ("2  model.py", "Pretrained T5 seq2seq\nproposes a correction\n(inference only)"),
    ("3  pipeline.py", "Over-correction guard\nfilters the model's\nedits"),
    ("4  ERRANT", "Aligns original and\ncorrected → edit spans\n→ error categories"),
]

fig, ax = plt.subplots(figsize=(9.2, 6.6), dpi=200)
ax.set_xlim(0, 12)
ax.set_ylim(0, 9.6)
ax.axis("off")


def box(x, y, w, h, fill, edge, lw=1.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor=fill, edgecolor=edge, linewidth=lw))


for y, hgt, fill, edge, title, lines in LAYERS:
    box(0.3, y, 11.4, hgt, fill, edge)
    ax.text(0.55, y + hgt - 0.38, title, fontsize=12.5, fontweight="bold", color=edge, va="center")
    for i, line in enumerate(lines):
        ax.text(0.55, y + hgt - 0.92 - 0.45 * i, line, fontsize=9.6, color=INK, va="center")

# stages inside the engine layer
w, gap, x0, y0, sh = 2.58, 0.2, 0.55, 0.5, 1.95
for i, (name, desc) in enumerate(STAGES):
    x = x0 + i * (w + gap)
    box(x, y0, w, sh, "white", "#c0661a", lw=1.1)
    ax.text(x + 0.15, y0 + sh - 0.33, name, fontsize=10, fontweight="bold", color=INK, va="center", family="monospace")
    ax.text(x + 0.15, y0 + sh - 0.68, desc, fontsize=8.3, color=INK, va="top", linespacing=1.35)
    if i < len(STAGES) - 1:
        ax.annotate("", xy=(x + w + gap, y0 + sh / 2), xytext=(x + w, y0 + sh / 2),
                    arrowprops=dict(arrowstyle="-|>", color="#c0661a", lw=1.3))


def arrow(x, y_from, y_to, color):
    ax.annotate("", xy=(x, y_to), xytext=(x, y_from), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.8))


# frontend <-> backend
arrow(4.6, 7.55, 6.3, INK)
arrow(7.4, 6.3, 7.55, INK)
ax.text(4.4, 6.93, 'fetch()  POST /correct\n{"text": "..."}', fontsize=9.2, color=INK, ha="right", va="center", family="monospace")
ax.text(7.6, 6.93, "JSON response\nresults[], corrected_text, summary", fontsize=9.2, color=INK, ha="left", va="center", family="monospace")
# backend <-> engine
arrow(4.6, 4.55, 3.3, INK)
arrow(7.4, 3.3, 4.55, INK)
ax.text(4.4, 3.93, "sentences", fontsize=9.2, color=MUTED, ha="right", va="center")
ax.text(7.6, 3.93, "corrections, error spans,\ncategories, explanations", fontsize=9.2, color=MUTED, ha="left", va="center")

fig.savefig(OUT, bbox_inches="tight", pad_inches=0.08, facecolor="white")
print("Saved", OUT)
