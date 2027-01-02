"""Draw the cluster architecture diagram for the docs landing page.

    python3 diagrams/architecture.py docs/assets/diagrams/architecture.svg

The diagram is generic: every node is drawn the same way (Node 1, Node 2, ...,
Node N) with what runs on each one, and the shared services below. No host
names, addresses or disk sizes, so it does not need redrawing when a node is
added.

Boxes with an entry in diagrams/links.yaml (key: page path, relative to the
site root) become links. Boxes without one are drawn as plain shapes.
"""
import sys

from shapes import (C_CEPH, C_DB, C_DS, C_EXT, C_LB, C_NET, C_NODE, C_POD, C_SVC, INK, MUTED, band, box,
                    line, link_close, link_open, out, rect, save, text, text_width)

W = 1340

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

# ---------------------------------------------------------------- load balancer and pod registry
LBY = NY + NH + 26
LBH = 224
band(30, LBY, 1276, LBH, "Sharing the backend: load balancer and pod registry",
     "a second way from Airflow to the backend, next to the direct one through corestack-api-service", C_LB, "#fdf1ef")
r1, r2 = LBY + 58, LBY + 158
box("airflow-scheduler", 46, r1, 190, 54, "Airflow task", "sends one request per layer", C_POD)
box("load-balancer", 380, r1, 300, 54, "Load balancer", "one queue for each service", C_LB, fill="#fbdcd7")
box("pod-registry", 380, r2, 300, 50, "Pod registry", "knows which pods are free or busy", C_LB, fill="#fbdcd7")
rect(870, LBY + 50, 420, 72, fill="#fff", stroke=C_POD, sw=1.6, rx=10, dash="5,4")
text(1080, LBY + 138, "backend pod for the load balancer", 11, MUTED, anchor="middle")
box("state-sidecar", 884, r1, 180, 54, "State sidecar", "one request at a time", C_LB, fill="#fbdcd7")
box("backend-api", 1096, r1, 180, 54, "backend API", "Django, gunicorn", C_POD)
mid = r1 + 27
line([(236, mid), (380, mid)], C_LB, 2)
text(308, mid - 8, "request", 10.5, MUTED, anchor="middle")
line([(680, mid), (884, mid)], C_LB, 2)
text(775, mid - 8, "to one free pod", 10.5, MUTED, anchor="middle")
line([(1064, mid), (1096, mid)], C_LB, 2)
line([(500, r1 + 54), (500, r2)], C_LB, 2)
text(490, (r1 + 54 + r2) / 2 + 4, "reserve a free pod", 10.5, MUTED, anchor="end")
line([(560, r2), (560, r1 + 54)], C_LB, 2)
text(570, (r1 + 54 + r2) / 2 + 4, "a pod became free", 10.5, MUTED)
line([(974, r1 + 54), (974, r2 + 25), (680, r2 + 25)], C_LB, 2)
text(828, r2 + 18, "free or busy, every 5 s", 10.5, MUTED, anchor="middle")

# ---------------------------------------------------------------- single-instance services
SY = LBY + LBH + 26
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
         ("#fbdcd7", C_LB, None, "load balancing"),
         ("#dff0d8", C_CEPH, None, "Ceph"),
         ("#f5f5f5", C_EXT, "4,3", "external service")]
x = 30
for fill, stroke, dash, label in items:
    rect(x, LY, 22, 15, fill=fill, stroke=stroke, sw=1.6, rx=3, dash=dash)
    text(x + 30, LY + 12, label, 11, "#333")
    x += 30 + text_width(label, 11) + 34
H = LY + 30

save(sys.argv[1], W, H, "Cluster architecture")
