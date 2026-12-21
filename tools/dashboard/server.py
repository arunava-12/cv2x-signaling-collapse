"""Live progress dashboard for ms-van3t simulation batches (stdlib only, runs on the Mac).

Reads the Ubuntu machine's files through OrbStack's folder (~/OrbStack/<machine>/home/<user>/runs) and the
machine's memory/CPU through `orb`. Serves http://127.0.0.1:8765 (page) and /api/status (JSON).

What it shows, discovered automatically:
  * batches: every RUNS/<name>_jobs.txt with RUNS/<name>_queue.log; runs live in RUNS/<name>/<run_id>/
    (the layout written by simulation/network/msvan3t/dataset_queue.sh) -> future batches appear by themselves;
  * other runs: any log under RUNS (two levels deep) that printed PROGRESS lines in the last 30 minutes;
  * other tasks (dataset building, model training, ...): anything reported through tools/progress.py.

Usage: python3 tools/dashboard/server.py [--machine cv2x] [--user NAME] [--port 8765]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROGRESS_RE = re.compile(rb"PROGRESS sim_s=([0-9.]+) wall_s=([0-9]+)")
SIMTIME_RE = re.compile(rb"--simTime=([0-9.]+)")
STALL_MIN_S = 600                # "stalled": no PROGRESS line for max(10 min, 4x the run's recent seconds per step)
OTHER_RECENT_S = 1800
COST = {100: 1.0, 50: 1.7, 20: 3.2}   # relative wall cost per simulated second by CAM interval (measured, 100 veh)


def read_tail(path: Path, nbytes: int = 65536) -> bytes:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - nbytes))
            return f.read()
    except OSError:
        return b""


def read_head(path: Path, nbytes: int = 8192) -> bytes:
    try:
        with open(path, "rb") as f:
            return f.read(nbytes)
    except OSError:
        return b""


def parse_schedule(s: str | None) -> list[tuple[float, int]]:
    out = []
    for item in (s or "").split(","):
        if ":" in item:
            a, b = item.split(":", 1)
            try:
                out.append((float(a), int(b)))
            except ValueError:
                pass
    return out


def interval_at(sched, t):
    v = None
    for start, iv in sched:
        if t >= start:
            v = iv
    return v


def work_units(sched, t0, t1):
    """Schedule-weighted amount of simulation work between simulated times t0 and t1 (1 unit = 1 s at 100 ms)."""
    if not sched:
        return max(t1 - t0, 0.0)
    total, t = 0.0, t0
    while t < t1 - 1e-9:
        step = min(1.0, t1 - t)
        total += step * COST.get(interval_at(sched, t) or 100, 1.0)
        t += step
    return total


class PdrCache:
    """Incrementally aggregates pkt.csv into per-second PDR (sum received / sum expected)."""

    def __init__(self):
        self.state: dict[str, dict] = {}
        self.lock = threading.Lock()

    def series(self, pkt: Path):
        key = str(pkt)
        with self.lock:
            st = self.state.setdefault(key, {"offset": 0, "rx": {}, "exp": {}, "rest": b""})
            try:
                size = pkt.stat().st_size
            except OSError:
                return []
            if size < st["offset"]:                      # file was rewritten (run restarted)
                st.update(offset=0, rx={}, exp={}, rest=b"")
            if size > st["offset"]:
                with open(pkt, "rb") as f:
                    f.seek(st["offset"])
                    data = st["rest"] + f.read(size - st["offset"])
                st["offset"] = size
                lines = data.split(b"\n")
                st["rest"] = lines.pop()
                for ln in lines:
                    p = ln.split(b",")
                    if len(p) < 6 or not p[0][:1].isdigit():
                        continue
                    sec = int(p[0]) // 1000
                    st["exp"][sec] = st["exp"].get(sec, 0) + int(float(p[4]))
                    st["rx"][sec] = st["rx"].get(sec, 0) + int(p[5])
            secs = sorted(st["exp"])
            if secs:
                secs = secs[:-1]                          # newest second is still being scored
            # sidelink bearers come up at 2 s: earlier seconds are always 0 and say nothing about the channel
            return [[s, round(st["rx"][s] / st["exp"][s], 4)] for s in secs if s >= 2 and st["exp"][s] > 0]


PDR = PdrCache()


def run_status(run_dir: Path, log: Path, job: dict | None, queue_events: dict, now: float) -> dict:
    head, tail = read_head(log), read_tail(log)
    prog = [(float(a), int(b)) for a, b in PROGRESS_RE.findall(tail)]
    first = PROGRESS_RE.search(head)
    meta = {}
    mpath = run_dir / "meta.csv"
    if mpath.exists():
        try:
            rows = mpath.read_text().splitlines()
            import csv
            meta = next(csv.DictReader(rows))
        except Exception:
            meta = {}
    sim_total = float((job or {}).get("sim_time") or meta.get("sim_time_s") or 0) or None
    if sim_total is None:
        m = SIMTIME_RE.search(head)
        sim_total = float(m.group(1)) if m else None
    sched_s = (job or {}).get("schedule") or meta.get("schedule")
    sched = parse_schedule(sched_s)
    finished = b"CAMS-SENT" in tail or b"Average PRR" in tail
    rid = (job or {}).get("id") or run_dir.name
    ev = queue_events.get(rid, {})
    try:
        mtime = log.stat().st_mtime
    except OSError:
        mtime = None

    st = {
        "id": rid, "vehicles": (job or {}).get("vehicles") or meta.get("vehicles"),
        "schedule": sched_s, "sim_total": sim_total, "sim_s": None, "elapsed_s": None,
        "eta_s": None, "rate": None, "final_pdr": None, "pdr": [], "interval_now": None,
        "started": ev.get("start"), "ended": ev.get("end"),
    }
    m = re.search(rb"Average PRR: ([0-9.]+)", tail)
    if m:
        st["final_pdr"] = float(m.group(1))
    if prog:
        sim_s, wall = prog[-1]
        st["sim_s"] = sim_s
        if first:
            st["elapsed_s"] = wall - int(first.group(2))
        st["interval_now"] = interval_at(sched, sim_s)
        # recent speed: wall seconds per simulated second over the last few progress lines
        if len(prog) >= 2:
            a = prog[max(0, len(prog) - 6)]
            st["rate"] = (prog[-1][1] - a[1]) / max(prog[-1][0] - a[0], 1e-9)
        if sim_total and st["elapsed_s"]:
            done_u = work_units(sched, 0, sim_s)
            left_u = work_units(sched, sim_s, sim_total)
            if done_u > 0:
                st["eta_s"] = left_u * st["elapsed_s"] / done_u
                st["sec_per_unit"] = st["elapsed_s"] / done_u
    if (run_dir / "pkt.csv").exists():
        st["pdr"] = PDR.series(run_dir / "pkt.csv")

    if finished:
        st["state"] = "done"
        st["eta_s"] = 0
    elif ev.get("failed"):
        st["state"] = "failed"
    elif prog and mtime and now - mtime < max(STALL_MIN_S, 4 * (st["rate"] or 0)):
        st["state"] = "running"
    elif prog:
        st["state"] = "stalled"
    else:
        st["state"] = "queued" if job else "unknown"
    return st


def parse_queue_log(path: Path) -> tuple[dict, list[str], bool]:
    events: dict[str, dict] = {}
    lines = []
    finished = False
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return events, lines, finished
    for ln in text.splitlines():
        lines.append(ln)
        p = ln.split()
        if len(p) >= 3 and p[1] in ("start", "done", "FAILED", "skip"):
            e = events.setdefault(p[2], {})
            if p[1] == "start":
                e.update(start=p[0], failed=False)
            elif p[1] == "done":
                e["end"] = p[0]
            elif p[1] == "FAILED":
                e.update(end=p[0], failed=True)
        if "queue finished" in ln:
            finished = True
    return events, lines[-12:], finished


def machine_stats(machine: str) -> dict:
    try:
        out = subprocess.run(["orb", "-m", machine, "cat", "/proc/meminfo", "/proc/loadavg"],
                             capture_output=True, text=True, timeout=8).stdout
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}
    mem = {}
    for ln in out.splitlines():
        m = re.match(r"(\w+):\s+(\d+) kB", ln)
        if m:
            mem[m.group(1)] = int(m.group(2)) // 1024
    load = None
    for ln in out.splitlines():
        if re.match(r"^\d+\.\d+ \d+\.\d+ \d+\.\d+ ", ln):
            load = [float(x) for x in ln.split()[:3]]
    try:
        ncpu = int(subprocess.run(["orb", "-m", machine, "nproc"], capture_output=True, text=True,
                                  timeout=8).stdout.strip())
    except Exception:  # noqa: BLE001
        ncpu = None
    return {"mem_total_mb": mem.get("MemTotal"), "mem_available_mb": mem.get("MemAvailable"),
            "load": load, "ncpu": ncpu}


class Collector:
    def __init__(self, runs: Path, machine: str):
        self.runs, self.machine_name = runs, machine
        self._machine_cache = (0.0, {})

    def machine(self):
        t, v = self._machine_cache
        if time.time() - t > 5:
            v = machine_stats(self.machine_name)
            self._machine_cache = (time.time(), v)
        return v

    def batches(self, now):
        out = []
        for jobs_file in sorted(self.runs.glob("*_jobs.txt")):
            name = jobs_file.name[: -len("_jobs.txt")]
            qlog = self.runs / f"{name}_queue.log"
            events, recent, qfinished = parse_queue_log(qlog)
            jobs = []
            for ln in jobs_file.read_text().splitlines():
                p = ln.split()
                if len(p) >= 5:
                    jobs.append({"id": p[0], "vehicles": int(p[1]), "schedule": p[2], "sim_time": float(p[4])})
            runs = [run_status(self.runs / name / j["id"], self.runs / name / j["id"] / "log.txt", j, events, now)
                    for j in jobs]
            for r in runs:   # not started by this queue yet: ignore leftovers from an earlier, interrupted attempt
                if r["id"] not in events and r["state"] != "done":
                    r.update(state="queued", sim_s=None, elapsed_s=None, eta_s=None, rate=None, pdr=[],
                             interval_now=None, final_pdr=None)
                    r.pop("sec_per_unit", None)
            out.append(self.summarise(name, runs, recent, qfinished, qlog))
        return out

    def summarise(self, name, runs, recent, qfinished, qlog):
        counts = {s: sum(r["state"] == s for r in runs) for s in ("done", "running", "queued", "stalled", "failed")}
        # estimate unfinished work in wall-seconds, using observed seconds-per-work-unit by vehicle count
        per_n: dict[int, list[float]] = {}
        for r in runs:
            if r.get("sec_per_unit") and r["vehicles"]:
                per_n.setdefault(int(r["vehicles"]), []).append(r["sec_per_unit"])
        def spu(n):
            if n in per_n:
                return sum(per_n[n]) / len(per_n[n])
            known = [(k, sum(v) / len(v)) for k, v in per_n.items()]
            if not known:
                return None
            k, v = min(known, key=lambda kv: abs(kv[0] - n))
            return v * (n / k) ** 1.7          # cost grows ~ n^1.7 (measured on the stress grid)
        remaining = 0.0
        unknown = False
        for r in runs:
            if r["state"] == "running" and r["eta_s"] is not None:
                remaining += r["eta_s"]
            elif r["state"] in ("queued", "stalled"):
                s = spu(int(r["vehicles"] or 0))
                if s is None:
                    unknown = True
                    continue
                sched = parse_schedule(r["schedule"])
                remaining += s * work_units(sched, 0, r["sim_total"] or 60)
        parallel = max(counts["running"], 1)
        eta = None if unknown or (counts["running"] == 0 and counts["queued"] == 0) else remaining / parallel
        if counts["running"] == 0 and counts["queued"] + counts["stalled"] == 0:
            eta = 0
        try:
            qmtime = qlog.stat().st_mtime
        except OSError:
            qmtime = None
        return {"name": name, "runs": runs, "counts": counts, "total": len(runs), "eta_s": eta,
                "queue_finished": qfinished, "recent": recent, "queue_log_mtime": qmtime}

    def others(self, now, batch_dirs):
        out = []
        for log in glob.glob(str(self.runs / "*" / "*.log")) + glob.glob(str(self.runs / "*" / "*" / "log.txt")) \
                + glob.glob(str(self.runs / "*" / "log.txt")):
            lp = Path(log)
            if any(str(lp).startswith(str(self.runs / b) + "/") for b in batch_dirs):
                continue
            try:
                if now - lp.stat().st_mtime > OTHER_RECENT_S:
                    continue
            except OSError:
                continue
            if not PROGRESS_RE.search(read_tail(lp, 4096)):
                continue
            run_dir = lp.parent
            st = run_status(run_dir, lp, None, {}, now)
            st["id"] = str(lp.relative_to(self.runs))
            out.append(st)
        return sorted(out, key=lambda r: r["id"])

    def tasks(self, now):
        """Tasks reported through tools/progress.py (~/.cv2x-progress/*.json)."""
        out = []
        pdir = Path(os.environ.get("CV2X_PROGRESS_DIR", Path.home() / ".cv2x-progress"))
        for f in sorted(pdir.glob("*.json")):
            try:
                t = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            el = max(t.get("updated", now) - t.get("started", now), 0)
            t["elapsed_s"] = el
            t["eta_s"] = None
            if t.get("total") and t.get("done") and t["state"] == "running":
                t["eta_s"] = el * (t["total"] - t["done"]) / t["done"]
            if t["state"] == "running" and now - t.get("updated", now) > STALL_MIN_S:
                t["state"] = "stalled"
            out.append(t)
        return out

    def status(self):
        now = time.time()
        batches = self.batches(now)
        reserved = 0
        for f in glob.glob(str(self.runs / ".queue" / "*.mem")):
            if Path(f).stem in ("hold", "pad"):  # queue throttles, not run reservations
                continue
            try:
                reserved += int(Path(f).read_text().strip() or 0)
            except (OSError, ValueError):
                pass
        return {"now": now, "machine": {**self.machine(), "reserved_mb": reserved},
                "batches": batches, "others": self.others(now, [b["name"] for b in batches]),
                "tasks": self.tasks(now)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", default="cv2x")
    ap.add_argument("--user", default=os.environ.get("USER"))
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--runs", help="runs folder (default: ~/OrbStack/<machine>/home/<user>/runs)")
    a = ap.parse_args()
    runs = Path(a.runs or Path.home() / "OrbStack" / a.machine / "home" / a.user / "runs")
    col = Collector(runs, a.machine)
    page = (HERE / "index.html").read_bytes

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/api/status"):
                body = json.dumps(col.status()).encode()
                ctype = "application/json"
            elif self.path in ("/", "/index.html"):
                body, ctype = page(), "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    print(f"dashboard: http://127.0.0.1:{a.port}  (runs: {runs})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
