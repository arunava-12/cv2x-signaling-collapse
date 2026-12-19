"""Dense ring-road scenarios for ms-van3t (run INSIDE the Ubuntu machine, needs SUMO's netconvert on PATH).

Geometry: closed rectangle 900 m x 100 m (perimeter 2 km), 3 lanes per direction, both directions.
Every vehicle is inserted at t=0 at a random position and loops for the whole run, so the density is
at its target from the start and stays constant (vehicles start at rest: departSpeed=0 is the only setting that fits 400 vehicles at t=0) (ms-van3t creates one ns-3 node per <vehicle>).
The net is geo-referenced (UTM) because ms-van3t's metrics use lat/lon distances.

Usage:  python3 build_ring_msvan3t.py OUT_DIR N1 [N2 ...] [--seed S]
Output: OUT_DIR/ring.net.xml and OUT_DIR/ring_<N>/{cars.rou.xml, map.sumo.cfg}
"""
from __future__ import annotations

import argparse
import math
import random
import subprocess
from pathlib import Path

LON0, LAT0 = 7.660, 45.060           # arbitrary origin (same region as ms-van3t's sample maps)
W_M, H_M = 900.0, 100.0              # rectangle size -> perimeter 2000 m
LANES, SPEED = 3, 25.0               # lanes per direction, speed limit m/s (90 km/h)
LOOPS = 40                           # route repetitions (enough for > 60 s at full speed)


def lonlat(dx: float, dy: float) -> tuple[float, float]:
    return (LON0 + dx / (111_320 * math.cos(math.radians(LAT0))), LAT0 + dy / 110_540)


def build_net(out: Path) -> None:
    pts = {"sw": (0, 0), "se": (W_M, 0), "ne": (W_M, H_M), "nw": (0, H_M)}
    nod = ["<nodes>"] + [f'  <node id="{k}" x="{lonlat(*v)[0]:.7f}" y="{lonlat(*v)[1]:.7f}"/>' for k, v in pts.items()]
    (out / "ring.nod.xml").write_text("\n".join(nod + ["</nodes>"]) + "\n")
    ring = ["sw", "se", "ne", "nw", "sw"]
    edg = ["<edges>"]
    for a, b in zip(ring, ring[1:]):
        edg.append(f'  <edge id="{a}_{b}" from="{a}" to="{b}" numLanes="{LANES}" speed="{SPEED}"/>')
        edg.append(f'  <edge id="{b}_{a}" from="{b}" to="{a}" numLanes="{LANES}" speed="{SPEED}"/>')
    (out / "ring.edg.xml").write_text("\n".join(edg + ["</edges>"]) + "\n")
    subprocess.run(["netconvert", "-n", "ring.nod.xml", "-e", "ring.edg.xml", "--proj.utm", "true",
                    "--no-turnarounds", "true", "--junctions.corner-detail", "5",
                    "-o", "ring.net.xml"], cwd=out, check=True)


def edge_lengths(out: Path) -> dict[str, float]:
    import sumolib  # available wherever SUMO's Python tools are installed
    net = sumolib.net.readNet(str(out / "ring.net.xml"))
    return {e.getID(): e.getLength() for e in net.getEdges() if not e.getID().startswith(":")}


def build_routes(out: Path, n: int, seed: int) -> None:
    """Evenly spaced slots around each direction of the ring, rotating over the lanes, with a small random
    jitter (seeded) so runs with different seeds differ."""
    rnd = random.Random(seed)
    lengths = edge_lengths(out)
    rings = {"cw": ["sw_se", "se_ne", "ne_nw", "nw_sw"], "ccw": ["sw_nw", "nw_ne", "ne_se", "se_sw"]}
    lines = [f"<!-- number of vehicles:{n} -->", "<routes>",
             '  <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="4.5" minGap="2.0" '
             'maxSpeed="25" speedFactor="normc(1,0.1,0.8,1.2)"/>']
    per_dir = {"cw": (n + 1) // 2, "ccw": n // 2}
    vid = 0
    for d, ring in rings.items():
        total = sum(lengths[e] for e in ring)
        m = per_dir[d]
        if m == 0:
            continue
        spacing = total / m
        for j in range(m):
            off = (j * spacing + rnd.uniform(0, 0.3 * spacing)) % total
            k = 0
            while off >= lengths[ring[k]] - 1.0:      # walk to the edge containing this offset
                off -= lengths[ring[k]]
                k = (k + 1) % 4
                off = max(off, 0.0)
            pos = min(max(off, 1.0), lengths[ring[k]] - 1.0)
            edges = (ring[k:] + ring[:k]) * LOOPS
            vid += 1
            lines.append(f'  <vehicle id="veh{vid}" type="car" depart="0" departPos="{pos:.1f}" departLane="{j % LANES}" '
                         f'departSpeed="0">\n    <route edges="{" ".join(edges)}"/>\n  </vehicle>')
    lines.append("</routes>")
    d = out / f"ring_{n}"
    d.mkdir(exist_ok=True)
    (d / "cars.rou.xml").write_text("\n".join(lines) + "\n")
    (d / "map.sumo.cfg").write_text(f"""<configuration>
  <input><net-file value="../ring.net.xml"/><route-files value="cars.rou.xml"/></input>
  <time><begin value="0"/><end value="1000"/><step-length value="0.1"/></time>
</configuration>
""")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("n", type=int, nargs="+")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    build_net(out)
    for n in a.n:
        build_routes(out, n, a.seed)
        print(f"built ring_{n}")


if __name__ == "__main__":
    main()
