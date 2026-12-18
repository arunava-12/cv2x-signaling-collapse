"""Build the starter two-way highway and one route file per traffic scenario.

Usage:  python simulation/sumo/build_highway.py
Output: simulation/scenarios/highway/{highway.net.xml, <scenario>.rou.xml, <scenario>.sumocfg}
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "simulation" / "scenarios" / "highway"
CFG = yaml.safe_load((ROOT / "configs" / "scenarios.yaml").read_text())


def build_net(road: dict) -> Path:
    L, lanes, v = road["length_m"], road["lanes_per_direction"], road["speed_limit_mps"]
    (OUT / "highway.nod.xml").write_text(
        f'<nodes>\n  <node id="west" x="0" y="0"/>\n  <node id="east" x="{L}" y="0"/>\n</nodes>\n')
    (OUT / "highway.edg.xml").write_text(
        "<edges>\n"
        f'  <edge id="eb" from="west" to="east" numLanes="{lanes}" speed="{v}"/>\n'
        f'  <edge id="wb" from="east" to="west" numLanes="{lanes}" speed="{v}"/>\n'
        "</edges>\n")
    net = OUT / "highway.net.xml"
    subprocess.run(["netconvert", "-n", "highway.nod.xml", "-e", "highway.edg.xml",
                    "-o", net.name, "--no-turnarounds", "true"], cwd=OUT, check=True)
    return net


def flow_per_hour(target_vehicles: float, road: dict) -> float:
    """Insertion rate per direction so that, at free-flow speed, the road holds ~target vehicles.
    N_dir = rate * travel_time  ->  rate = N_dir / (L / v)."""
    travel_time_s = road["length_m"] / road["speed_limit_mps"]
    return (target_vehicles / 2) / travel_time_s * 3600


def build_routes(name: str, scen: dict, road: dict) -> Path:
    lines = ['<routes>',
             '  <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="4.5" '
             'maxSpeed="36" speedFactor="normc(1,0.1,0.8,1.2)"/>',
             '  <route id="r_eb" edges="eb"/>', '  <route id="r_wb" edges="wb"/>']
    begin = 0
    for i, ph in enumerate(scen["phases"]):
        rate = flow_per_hour(ph["target_vehicles"], road)
        for d in ("eb", "wb"):
            lines.append(f'  <flow id="{d}_{i}" type="car" route="r_{d}" begin="{begin}" end="{ph["until_s"]}" '
                         f'vehsPerHour="{rate:.1f}" departLane="random" departSpeed="max"/>')
        begin = ph["until_s"]
    lines.append("</routes>")
    rou = OUT / f"{name}.rou.xml"
    rou.write_text("\n".join(lines) + "\n")
    return rou


def build_cfg(name: str, duration: int) -> Path:
    cfg = OUT / f"{name}.sumocfg"
    cfg.write_text(f"""<configuration>
  <input><net-file value="highway.net.xml"/><route-files value="{name}.rou.xml"/></input>
  <time><begin value="0"/><end value="{duration}"/><step-length value="0.1"/></time>
  <report><no-step-log value="true"/></report>
</configuration>
""")
    return cfg


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    road = CFG["road"]
    build_net(road)
    for name, scen in CFG["scenarios"].items():
        build_routes(name, scen, road)
        build_cfg(name, CFG["duration_s"])
        print(f"built {name}")


if __name__ == "__main__":
    main()
