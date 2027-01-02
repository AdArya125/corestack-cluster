"""Drawing helpers shared by the diagram scripts: text, boxes, bands and arrows as SVG."""
import math
import os
from xml.sax.saxutils import escape

try:
    import yaml
except ImportError:  # links are optional
    yaml = None

out = []
warnings = []

HERE = os.path.dirname(os.path.abspath(__file__))
LINKS = {}
links_file = os.path.join(HERE, "links.yaml")
if yaml and os.path.exists(links_file):
    LINKS = yaml.safe_load(open(links_file)) or {}

# colours
INK, MUTED = "#1f2933", "#52606d"
C_POD, C_DS, C_SVC = "#2e86ab", "#d9822b", "#6c5ce7"
C_CEPH, C_DB, C_NODE, C_NET, C_EXT = "#2e8b57", "#c77d2e", "#34495e", "#3d6fa5", "#8a8a8a"
C_LB = "#c0392b"

# All letters are drawn this much larger. Use more than 1 for a picture that is shown small.
FONT = 1


def set_font(factor):
    global FONT
    FONT = factor


def text_width(s, size, bold=False):
    return len(s) * size * FONT * (0.60 if bold else 0.55)


def text(x, y, s, size=12, fill=INK, bold=False, anchor="start", maxw=None):
    if maxw and text_width(s, size, bold) > maxw:
        warnings.append(f"text may overflow ({text_width(s, size, bold):.0f} > {maxw}): {s}")
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    b = ' font-weight="700"' if bold else ""
    out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{round(size * FONT, 1):g}" fill="{fill}"{a}{b}>{escape(s)}</text>')


def rect(x, y, w, h, fill="#fff", stroke="#999", sw=1.4, rx=8, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
               f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def line(points, color="#555", sw=1.8, dash=None, arrow=True):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    if arrow:
        (ax, ay), (bx, by) = points[-2], points[-1]
        ang = math.atan2(by - ay, bx - ax)
        head = 10
        points = points[:-1] + [(bx - math.cos(ang) * head * 0.8, by - math.sin(ang) * head * 0.8)]
        p1 = (bx - head * math.cos(ang) + 4.5 * math.sin(ang), by - head * math.sin(ang) - 4.5 * math.cos(ang))
        p2 = (bx - head * math.cos(ang) - 4.5 * math.sin(ang), by - head * math.sin(ang) + 4.5 * math.cos(ang))
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{sw}"{d}/>')
    if arrow:
        out.append(f'<polygon points="{bx:.1f},{by:.1f} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}" fill="{color}"/>')


def link_open(key, title):
    """Start an <a> around a box if links.yaml has a page for it."""
    href = LINKS.get(key)
    if not href:
        out.append(f'<g class="box" data-key="{key}">')
        return
    out.append(f'<a class="box" href="{escape(href)}" data-key="{key}"><title>{escape(title)}</title>')


def link_close(key):
    out.append("</a>" if LINKS.get(key) else "</g>")


def box(key, x, y, w, h, name, detail, accent, fill="#fff", dash=None, detail2=None):
    """A component: bold name, one or two detail lines, centred."""
    link_open(key, name)
    rect(x, y, w, h, fill=fill, stroke=accent, sw=1.6, rx=7, dash=dash)
    lines = [detail] + ([detail2] if detail2 else [])
    top = y + h / 2 - (len(lines) * 14 * FONT) / 2 + 3 * FONT
    text(x + w / 2, top, name, 12.5, INK, True, "middle", maxw=w - 14)
    for i, s in enumerate(lines):
        text(x + w / 2, top + (16 + i * 14) * FONT, s, 10.5, MUTED, anchor="middle", maxw=w - 14)
    link_close(key)


def band(x, y, w, h, title, sub, color, bg):
    rect(x, y, w, h, fill=bg, stroke=color, sw=2, rx=10)
    text(x + 16, y + 24 * FONT, title, 14.5, color, True, maxw=w - 30)
    if sub:
        text(x + 16, y + 41 * FONT, sub, 11, MUTED, maxw=w - 30)


def save(path, width, height, label):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
           f'font-family="Roboto, Segoe UI, Helvetica, Arial, sans-serif" role="img" '
           f'aria-label="{escape(label)}">\n'
           + "\n".join(out) + "\n</svg>\n")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    print("\n".join(warnings) or "no overflow warnings", f"({width}x{height})")
