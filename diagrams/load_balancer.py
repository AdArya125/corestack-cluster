"""Draw how the load balancer handles a request, for its page in the docs.

    python3 diagrams/load_balancer.py docs/assets/diagrams/load-balancer.svg

The numbers in the picture are the steps explained on the page.
"""
import sys

from shapes import C_LB, C_NET, C_POD, C_SVC, INK, MUTED, band, box, line, out, rect, save, set_font, text

W, H = 1200, 590
set_font(1.5)


def step(x, y, n):
    out.append(f'<circle cx="{x}" cy="{y}" r="17" fill="#ffd54f" stroke="{INK}" stroke-width="1.2"/>')
    text(x, y + 6, str(n), 12.5, INK, True, "middle")


box("airflow-scheduler", 10, 128, 136, 76, "Caller", "Airflow task", C_POD)

band(186, 20, 580, 556, "Load balancer", None, C_LB, "#fdf1ef")
box("check", 206, 128, 196, 76, "Check the API", "is it known?", C_LB)
box("listener", 556, 128, 196, 76, "Event listener", "hears of free pods", C_LB)
box("routing", 556, 306, 196, 96, "Routing policy", "brings requests", C_LB, fill="#fbdcd7", detail2="to free pods")
rect(206, 290, 196, 186, fill="#fff", stroke=C_LB, sw=1.6, rx=7)
text(304, 318, "Queues", 12.5, INK, True, "middle")
for i, n in enumerate((4, 2, 3)):
    y = 332 + i * 36
    text(218, y + 19, f"S{i + 1}", 11, MUTED)
    for k in range(5):
        rect(252 + k * 28, y, 24, 24, fill="#fbdcd7" if k < n else "#fff", stroke=C_LB, sw=1, rx=3)
text(304, 464, "one per service", 10.5, MUTED, anchor="middle")

band(890, 20, 300, 236, "Pod registry", "state of every pod", C_SVC, "#f3f1fd")
box("mapping", 904, 92, 272, 70, "API mapping", "which service, which API", C_SVC)
box("states", 904, 174, 272, 70, "Pod states", "free, busy, unknown", C_SVC)

band(890, 340, 300, 236, "Service S1", "each pod has a sidecar", C_POD, "#eef6ff")
box("pod-a", 904, 418, 130, 72, "Pod A", "busy", C_LB, fill="#fbdcd7")
box("pod-b", 1046, 418, 130, 72, "Pod B", "free", "#2e8b57", fill="#dff0d8")

line([(146, 166), (206, 166)], C_NET, 2.4)
step(170, 138, 1)
line([(304, 128), (304, 92), (850, 92), (850, 118), (904, 118)], C_SVC, 2.4)
step(440, 92, 2)
text(466, 82, "look up the API", 10.5, MUTED)
line([(304, 204), (304, 290)], C_LB, 2.4)
step(304, 244, 3)
text(330, 250, "put in the queue", 10.5, MUTED)
line([(402, 330), (556, 330)], C_LB, 2.4, dash="6,5")
text(479, 320, "new request", 10.5, MUTED, anchor="middle")
line([(904, 194), (752, 194)], C_SVC, 2.4, dash="6,5")
text(828, 184, "pod is free", 10.5, MUTED, anchor="middle")
line([(654, 204), (654, 306)], C_LB, 2.4, dash="6,5")
line([(752, 330), (838, 330), (838, 226), (904, 226)], C_SVC, 2.4)
step(838, 276, 4)
text(862, 282, "reserve", 10.5, MUTED)
line([(556, 378), (402, 378)], C_LB, 2.4)
step(479, 378, 5)
text(479, 418, "take the first", 10.5, MUTED, anchor="middle")
line([(752, 378), (826, 378), (826, 516), (1111, 516), (1111, 490)], C_LB, 2.4)
step(826, 450, 6)
text(848, 456, "send", 10.5, MUTED)
line([(1040, 340), (1040, 256)], C_POD, 2.4)
text(1052, 304, "every 5 s", 10.5, MUTED)
line([(969, 490), (969, 548), (78, 548), (78, 204)], C_NET, 2.4)
step(304, 548, 7)
text(330, 536, "the answer goes back unchanged", 10.5, MUTED)

save(sys.argv[1], W, H, "How the load balancer handles a request")
