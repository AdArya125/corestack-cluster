"""Draw the cluster architecture diagram for the docs landing page.

    python3 diagrams/architecture.py docs/assets/diagrams/architecture.svg

The diagram is generic: every node is drawn the same way (Node 1, Node 2, ...,
Node N) with what runs on each one, and the shared services below. No host
names, addresses or disk sizes, so it does not need redrawing when a node is
added.

Boxes with an entry in diagrams/links.yaml (key: page path, relative to the
site root) become links. Boxes without one are drawn as plain shapes.
"""
import math
import os
import sys
from xml.sax.saxutils import escape

try:
    import yaml
except ImportError:  # links are optional
    yaml = None

W = 1340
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


def text_width(s, size, bold=False):
    return len(s) * size * (0.60 if bold else 0.55)


def text(x, y, s, size=12, fill=INK, bold=False, anchor="start", maxw=None):
    if maxw and text_width(s, size, bold) > maxw:
        warnings.append(f"text may overflow ({text_width(s, size, bold):.0f} > {maxw}): {s}")
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    b = ' font-weight="700"' if bold else ""
    out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"{a}{b}>{escape(s)}</text>')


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
    top = y + h / 2 - (len(lines) * 14) / 2 + 3
    text(x + w / 2, top, name, 12.5, INK, True, "middle", maxw=w - 14)
    for i, s in enumerate(lines):
        text(x + w / 2, top + 16 + i * 14, s, 10.5, MUTED, anchor="middle", maxw=w - 14)
    link_close(key)


def band(x, y, w, h, title, sub, color, bg):
    rect(x, y, w, h, fill=bg, stroke=color, sw=2, rx=10)
    text(x + 16, y + 24, title, 14.5, color, True, maxw=w - 30)
    if sub:
        text(x + 16, y + 41, sub, 11, MUTED, maxw=w - 30)


# ---------------------------------------------------------------- top row
TOP = 16
box("users", 470, TOP, 400, 54, "Users and client apps",
    "HTTP on port 80 of any node", C_NET, fill="#eef6ff")
box("earth-engine", 970, TOP, 340, 54, "Google Earth Engine and Cloud Storage",
    "external; called by the backend", C_EXT, fill="#f5f5f5", dash="5,4")

# ---------------------------------------------------------------- nodes
NY, NW, NH = 120, 380, 354
NODES = [("Node 1", 30), ("Node 2", 434), ("Node N", 926)]
PW = (NW - 36 - 10) / 2


def node(label, x):
    link_open("node", label)
    rect(x, NY, NW, NH, fill="#eef3f8", stroke=C_NODE, sw=2.2, rx=12)
    text(x + 18, NY + 27, label, 16, INK, True)
    text(x + 18, NY + 44, "control-plane or worker node", 11, MUTED)
    link_close("node")
    box("ingress-nginx", x + 18, NY + 58, NW - 36, 46, "ingress-nginx",
        "hostNetwork, ports 80 and 443", C_DS, fill="#fff3cd")
    py = NY + 118
    box("backend-api", x + 18, py, PW, 52, "backend API", "Django, gunicorn", C_POD)
    box("backend-worker", x + 28 + PW, py, PW, 52, "backend worker", "Celery", C_POD)
    box("airflow-webserver", x + 18, py + 62, PW, 52, "Airflow webserver", "UI, browsers, catalog", C_POD)
    box("airflow-scheduler", x + 28 + PW, py + 62, PW, 52, "Airflow scheduler", "runs the DAG tasks", C_POD)
    text(x + NW / 2, py + 136, "node agents: Calico, kube-proxy, ceph-csi, node-exporter", 10.5, MUTED,
         anchor="middle", maxw=NW - 30)
    text(x + NW / 2, py + 152, "control-plane nodes also run etcd and the API server", 10.5, MUTED,
         anchor="middle", maxw=NW - 30)
    box("ceph-daemons", x + 18, NY + NH - 70, NW - 36, 52, "Ceph daemons (cephadm, outside Kubernetes)",
        "OSDs on this node's data disks", C_CEPH, fill="#dff0d8",
        detail2="MON, MGR and MDS on some of the nodes")


for label, x in NODES:
    node(label, x)
# the "..." between Node 2 and Node N
for i in range(3):
    out.append(f'<circle cx="{850 + i * 20}" cy="{NY + NH / 2}" r="4" fill="{C_NODE}"/>')

# users -> ingress on every node
BUS = TOP + 54 + 22
line([(670, TOP + 54), (670, BUS)], C_NET, 2, arrow=False)
ingress_x = [x + NW - 60 for _, x in NODES]
line([(ingress_x[0], BUS), (ingress_x[-1], BUS)], C_NET, 2, arrow=False)
for ix in ingress_x:
    line([(ix, BUS), (ix, NY + 58)], C_NET, 2)

# ---------------------------------------------------------------- single-instance services
SY = NY + NH + 26
band(30, SY, 1276, 110, "Single-instance services", "one replica each, scheduled on any node", C_SVC, "#f3f1fd")
sg = 16
sw_ = (1276 - 32 - 3 * sg) / 4
for i, (key, name, detail) in enumerate([
        ("rabbitmq", "RabbitMQ", "Celery broker"),
        ("geoserver", "GeoServer", "map layers, WMS / WFS"),
        ("registry", "Container registry", "the cluster's own images"),
        ("monitoring", "Prometheus and Grafana", "metrics, alerts, dashboards")]):
    box(key, 46 + i * (sw_ + sg), SY + 48, sw_, 48, name, detail, C_SVC)

# ---------------------------------------------------------------- storage and database
DY = SY + 110 + 26
DH = 150
band(30, DY, 820, DH, "Shared storage: CephFS",
     "mounted ReadWriteMany through ceph-csi, from any node; erasure-coded 2+1", C_CEPH, "#eaf7ea")
box("cephfs", 46, DY + 56, 384, 76, "cephfs  (NVMe tier)",
    "code, DAGs, catalog, GeoServer data,", C_CEPH, fill="#dff0d8",
    detail2="registry images")
box("cephfs-hdd", 450, DY + 56, 384, 76, "cephfs-hdd  (HDD tier)",
    "nightly backups with snapshot history", C_CEPH, fill="#dff0d8",
    detail2="larger and slower")

band(870, DY, 436, DH, "PostgreSQL: CloudNativePG", "three instances on different nodes", C_DB, "#fdf3e3")
box("postgres", 886, DY + 56, 404, 76, "1 primary + 2 replicas",
    "node-local volumes, automatic failover", C_DB,
    detail2="corestack_db, airflow, stacd_catalog, grafana")

# ---------------------------------------------------------------- networks
WY = DY + DH + 22
box("node-network", 30, WY, 628, 46, "Node network",
    "user traffic, SSH, outbound access", C_NET, fill="#eef6ff")
box("storage-network", 678, WY, 628, 46, "Storage network  (10GbE, MTU 9000)",
    "Ceph traffic and pod-to-pod traffic (Calico)", C_CEPH, fill="#eaf7ea")

# ---------------------------------------------------------------- legend
LY = WY + 46 + 26
items = [("#fff", C_POD, None, "one pod on every node (Deployment)"),
         ("#fff3cd", C_DS, None, "DaemonSet"),
         ("#fff", C_SVC, None, "single replica"),
         ("#dff0d8", C_CEPH, None, "Ceph"),
         ("#f5f5f5", C_EXT, "4,3", "external service")]
x = 30
for fill, stroke, dash, label in items:
    rect(x, LY, 22, 15, fill=fill, stroke=stroke, sw=1.6, rx=3, dash=dash)
    text(x + 30, LY + 12, label, 11, "#333")
    x += 30 + text_width(label, 11) + 34
H = LY + 30

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
       f'font-family="Roboto, Segoe UI, Helvetica, Arial, sans-serif" role="img" '
       f'aria-label="Cluster architecture">\n'
       + "\n".join(out) + "\n</svg>\n")
with open(sys.argv[1], "w") as f:
    f.write(svg)
print("\n".join(warnings) or "no overflow warnings", f"({W}x{H})")
