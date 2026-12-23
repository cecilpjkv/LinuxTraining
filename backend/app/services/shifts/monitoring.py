"""The simulated monitoring screen: hosts with plausible, slowly moving metrics; a host with an open alert shows it. The
values are computed from the host name and the time, nothing is stored."""
import math
import zlib
from datetime import datetime

from ...content.alerts import HEALTHY_HOSTS
from ...models import WorkItem

STEP = 30  # seconds between two points of the CPU graph
POINTS = 24


def _wave(seed: int, t: float, low: float, high: float) -> float:
    a = math.sin(t / 400 + seed % 97) + 0.6 * math.sin(t / 130 + seed % 53) + 0.3 * math.sin(t / 37 + seed % 31)
    return low + (high - low) * (a / 1.9 + 1) / 2


def hosts(items: list[WorkItem], at: datetime) -> list[dict]:
    alerts: dict[str, list[WorkItem]] = {h: [] for h in HEALTHY_HOSTS}
    for i in items:
        if i.kind == "alert":
            alerts.setdefault(i.content["host"], []).append(i)
    out, now = [], at.timestamp()
    for host, mine in sorted(alerts.items()):
        live = [i for i in mine if i.status in ("firing", "acknowledged")]
        worst = min(live, key=lambda i: (i.status != "firing", i.content["severity"] != "critical"), default=None)
        seed, checks = zlib.crc32(host.encode()), " ".join(i.content["check"] for i in live)
        since = min((i.arrives_at.timestamp() for i in live), default=now)
        cpu = []
        for n in range(POINTS):
            t = now - now % STEP - (POINTS - 1 - n) * STEP
            hot = "CPU" in checks and t >= since - 120
            cpu.append(round(_wave(seed, t, 94, 100) if hot else _wave(seed, t, 6, 42)))
        out.append({
            "host": host, "state": worst.content["severity"] if worst else "ok", "acknowledged": bool(worst and worst.status == "acknowledged"),
            "check": worst.content["check"] if worst else "", "output": worst.content["output"] if worst else "All checks OK",
            "item_id": worst.id if worst else None, "cpu": cpu,
            "memory": 97 if "Memory" in checks else round(_wave(seed + 7, now, 35, 68)), "disk": 100 if "Disk" in checks else 30 + seed % 41,
        })
    return out
