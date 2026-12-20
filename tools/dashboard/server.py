"""Live progress dashboard for long-running project tasks (stdlib only).

    python3 tools/dashboard/server.py [--port 8765] [--config tools/dashboard/tasks.json]
    then open http://localhost:8765

Two kinds of task are shown (configured in tasks.json):
  sim_queue     an ms-van3t job queue: jobs file + queue log + run directories (dataset_queue.sh format).
                Status, simulated-time progress, per-run and overall ETA, VM memory/CPU, and quick results
                (mean PDR, share of degraded seconds) for finished runs.
  progress_dir  any number of JSON progress files written by tools/progress.py, e.g. model training or FL rounds.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

# Wall-clock seconds per simulated second at 100 vehicles, per CAM interval (measured, several runs in parallel).
# Scaled by (vehicles/100)^COST_EXP and calibrated online against runs in progress.
BASE_COST = {100: 19.0, 50: 32.0, 20: 61.0}
COST_EXP = 1.8
STALE_S = 300          # minimum silence before a running run is reported as "stalled"
PDR_BAD = 0.75         # configs/labels.yaml pdr_bad (for the quick "degraded seconds" preview)

_cache: dict = {}
_cache_lock = threading.Lock()


def expand(p: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(p.replace("{user}", os.environ.get("USER", "")))))


# ---------------------------------------------------------------- simulation queue

def parse_schedule(s: str) -> list[tuple[float, int]]:
    out = []
    for item in s.split(","):
        a, b = item.split(":")
        out.append((float(a), int(b)))
    return out


def phase_cost(n: int, iv: int) -> float:
    base = BASE_COST.get(iv) or BASE_COST[min(BASE_COST, key=lambda k: abs(k - iv))]
    return base * (n / 100.0) ** COST_EXP


def predicted_cost(n: int, sched, t0: float, t1: float) -> float:
    """Predicted wall seconds to simulate [t0, t1) with this schedule."""
    pts = sched + [(1e9, 0)]
    total = 0.0
    for (a, iv), (b, _) in zip(pts, pts[1:]):
        lo, hi = max(a, t0), min(b, t1)
        if hi > lo:
            total += (hi - lo) * phase_cost(n, iv)
    return total


def read_progress(log: Path):
    """(first_wall, last_wall, last_sim, finished, crashed) from a run log; reads only head and tail."""
    if not log.exists():
        return None
    size = log.stat().st_size
    with open(log, "rb") as f:
        head = f.read(65536).decode(errors="replace")
        f.seek(max(0, size - 65536))
        tail = f.read().decode(errors="replace")
    first = re.search(r"PROGRESS sim_s=([\d.]+) wall_s=(\d+)", head)
    lasts = re.findall(r"PROGRESS sim_s=([\d.]+) wall_s=(\d+)", tail)
    return {
        "first_wall": int(first.group(2)) if first else None,
        "last_wall": int(lasts[-1][1]) if lasts else None,
        "sim_s": float(lasts[-1][0]) if lasts else 0.0,
        "finished": "CAMS-SENT" in tail,
        "crashed": bool(re.search(r"died with <Signals\.\w+", tail)),
        "mtime": log.stat().st_mtime,
    }


def run_results(run_dir: Path):
    """Quick results of a finished run (cached by file mtime): mean PDR and share of seconds with PDR < PDR_BAD."""
    pkt = run_dir / "pkt.csv"
    if not pkt.exists():
        return None
    key = (str(pkt), pkt.stat().st_mtime)
    with _cache_lock:
        if key in _cache:
            return _cache[key]
    exp, rec = {}, {}
    with open(pkt, newline="") as f:
        for r in csv.DictReader(f):
            t = int(r["tx_ms"])
            if t < 3000:
                continue
            w = t // 1000
            exp[w] = exp.get(w, 0) + int(r["n_expected"])
            rec[w] = rec.get(w, 0) + int(r["n_received"])
    if exp:
        last = max(exp)
        ws = [w for w in exp if w < last]                # final second is partial
        pdr = [rec[w] / exp[w] for w in ws if exp[w]]
        res = {"pdr_mean": sum(pdr) / len(pdr) if pdr else None,
               "degraded_share": sum(p < PDR_BAD for p in pdr) / len(pdr) if pdr else None,
               "pdr_series": [round(p, 3) for p in pdr]}
    else:
        res = None
    with _cache_lock:
        _cache[key] = res
    return res


def vm_stats(machine: str):
    key = ("vm", machine)
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < 10:
            return hit[1]
    try:
        out = subprocess.run(["orb", "-m", machine, "cat", "/proc/meminfo", "/proc/loadavg", "/proc/cpuinfo"],
                             capture_output=True, text=True, timeout=8).stdout
        mem = {k: int(v) for k, v in re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", out, re.M)}
        load = re.search(r"^([\d.]+) ([\d.]+) ([\d.]+) ", out, re.M)
        res = {"mem_total_mb": mem.get("MemTotal", 0) // 1024,
               "mem_used_mb": (mem.get("MemTotal", 0) - mem.get("MemAvailable", 0)) // 1024,
               "load1": float(load.group(1)) if load else None,
               "cpus": len(re.findall(r"^processor\s*:", out, re.M)), "ok": True}
    except Exception as e:  # noqa: BLE001 - dashboard must not crash
        res = {"ok": False, "error": str(e)}
    with _cache_lock:
        _cache[key] = (now, res)
    return res


def sim_queue_status(cfg: dict) -> dict:
    now = time.time()
    jobs_path, runs_dir, qlog = expand(cfg["jobs"]), expand(cfg["runs_dir"]), expand(cfg["queue_log"])
    parallel, mem_cap = cfg.get("parallel", 5), cfg.get("mem_cap_mb", 11000)
    started_now, failed_now, finished_queue = set(), set(), False
    if qlog.exists():
        text = qlog.read_text(errors="replace")
        started_now = set(re.findall(r" start (\S+)", text))
        failed_now = set(re.findall(r" FAILED (\S+)", text))
        finished_queue = "queue finished" in text
    calib_guess = cfg.get("_calib", 1.5)
    runs = []
    if not jobs_path.exists():
        return {"error": f"jobs file not found: {jobs_path}", "runs": []}
    for line in jobs_path.read_text().split("\n"):
        if not line.strip():
            continue
        rid, n, sched, _port, T, seed = line.split()[:6]
        n, T, sched_l = int(n), float(T), parse_schedule(sched)
        p = read_progress(runs_dir / rid / "log.txt")
        r = {"id": rid, "vehicles": n, "schedule": sched_l, "sim_time": T, "seed": int(seed),
             "sim_s": 0.0, "elapsed_s": None, "eta_s": None, "results": None}
        if p and p["finished"]:
            r["status"] = "done"
            r["sim_s"] = T
            if p["first_wall"] and p["last_wall"]:
                r["elapsed_s"] = p["last_wall"] - p["first_wall"]
            r["results"] = run_results(runs_dir / rid)
        elif rid in started_now and p:
            r["sim_s"] = p["sim_s"]
            r["elapsed_s"] = (now - p["first_wall"]) if p["first_wall"] else 0
            # one simulated second can take minutes in an overload phase: allow 3x the predicted time, min STALE_S
            next_cost = calib_guess * predicted_cost(n, sched_l, p["sim_s"], p["sim_s"] + 1)
            fresh = now - max(p["last_wall"] or 0, p["mtime"]) < max(STALE_S, 3 * next_cost)
            r["status"] = "failed" if (p["crashed"] or rid in failed_now) else ("running" if fresh else "stalled")
        elif rid in failed_now:
            r["status"] = "failed"
        else:
            r["status"] = "waiting" if rid in started_now else "queued"
        runs.append(r)

    # online calibration: actual / predicted wall time for observed progress
    ratios = []
    for r in runs:
        if r["status"] in ("running", "done") and r["elapsed_s"] and r["sim_s"] > 3:
            pred = predicted_cost(r["vehicles"], r["schedule"], 0, r["sim_s"])
            if pred > 0:
                ratios.append(r["elapsed_s"] / pred)
    calib = sorted(ratios)[len(ratios) // 2] if ratios else 1.0
    for r in runs:
        if r["status"] in ("running", "queued", "waiting", "stalled"):
            r["remaining_s"] = calib * predicted_cost(r["vehicles"], r["schedule"], r["sim_s"], r["sim_time"])
            if r["status"] == "running":
                r["eta_s"] = r["remaining_s"]
        else:
            r["remaining_s"] = 0.0

    # overall ETA: list scheduling with `parallel` slots and the memory reservation rule
    active = [(r["remaining_s"], 500 + 12 * r["vehicles"]) for r in runs if r["status"] == "running"]
    pending = [(r["remaining_s"], 500 + 12 * r["vehicles"]) for r in runs
               if r["status"] in ("queued", "waiting")]
    t, slots = 0.0, list(active)
    while pending or slots:
        while pending and len(slots) < parallel and sum(m for _, m in slots) + pending[0][1] <= mem_cap:
            slots.append(pending.pop(0))
        if not slots:
            break
        step = min(s for s, _ in slots)
        t += step
        slots = [(s - step, m) for s, m in slots if s - step > 1e-6]
    total_sim = sum(r["sim_time"] for r in runs)
    done_sim = sum(r["sim_s"] for r in runs)
    counts = {}
    for r in runs:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    finished = [r for r in runs if r["results"] and r["results"].get("pdr_mean") is not None]
    return {
        "runs": runs, "counts": counts, "total": len(runs),
        "progress": done_sim / total_sim if total_sim else 0,
        "eta_s": t if (pending or active) else 0, "calibration": calib,
        "queue_finished": finished_queue,
        "vm": vm_stats(cfg.get("machine", "cv2x")),
        "summary": {
            "runs_with_results": len(finished),
            "pdr_mean": sum(r["results"]["pdr_mean"] for r in finished) / len(finished) if finished else None,
            "degraded_share": sum(r["results"]["degraded_share"] for r in finished) / len(finished) if finished else None,
        },
    }


# ---------------------------------------------------------------- generic progress files

def progress_dir_status(cfg: dict) -> dict:
    d = expand(cfg["dir"]) if cfg["dir"].startswith(("~", "/")) else REPO / cfg["dir"]
    items = []
    if d.exists():
        for f in sorted(d.glob("*.json")):
            try:
                items.append(json.loads(f.read_text()))
            except (json.JSONDecodeError, OSError):
                continue
    now = time.time()
    for it in items:
        it["stale"] = it.get("status") == "running" and now - it.get("updated", now) > it.get("stale_after_s", 600)
    return {"items": sorted(items, key=lambda x: -x.get("updated", 0))}


def status(config_path: Path) -> dict:
    cfg = json.loads(config_path.read_text())
    out = []
    for t in cfg["tasks"]:
        try:
            body = sim_queue_status(t) if t["kind"] == "sim_queue" else progress_dir_status(t)
        except Exception as e:  # noqa: BLE001 - show the error instead of failing the page
            body = {"error": f"{type(e).__name__}: {e}"}
        out.append({"id": t["id"], "title": t["title"], "kind": t["kind"],
                    "description": t.get("description", ""), **body})
    return {"generated": time.time(), "tasks": out}


def make_handler(config_path: Path):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path.startswith("/api/status"):
                body = json.dumps(status(config_path)).encode()
                ctype = "application/json"
            elif self.path in ("/", "/index.html"):
                body = (HERE / "index.html").read_bytes()
                ctype = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--config", default=str(HERE / "tasks.json"))
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(Path(a.config)))
    print(f"dashboard on http://localhost:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
