"""Report progress of a long-running task to the dashboard (tools/dashboard).

    from tools.progress import report
    for fold in range(10):
        ...
        report("train-rf", "Train random forest", done=fold + 1, total=10, unit="folds")
    report("train-rf", "Train random forest", done=10, total=10, unit="folds", status="done",
           message="macro-F1 0.81")

Writes results/progress/<task>.json atomically. The ETA is estimated from the average time per unit so far.
Status: "running" (default), "done" or "failed". A running task that stops reporting for `stale_after_s`
seconds is shown as stalled.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

PROGRESS_DIR = Path(__file__).resolve().parent.parent / "results" / "progress"


def report(task: str, title: str, done: float, total: float | None = None, unit: str = "",
           status: str = "running", message: str = "", stale_after_s: float = 600) -> dict:
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    path = PROGRESS_DIR / f"{task}.json"
    now = time.time()
    started = now
    if path.exists():
        try:
            prev = json.loads(path.read_text())
            # keep the start time unless this is a fresh run (progress went back to zero)
            if done >= prev.get("done", 0):
                started = prev.get("started", now)
        except (json.JSONDecodeError, OSError):
            pass
    eta = None
    if total and 0 < done < total and status == "running" and now - started > 1:
        eta = (now - started) / done * (total - done)
    state = {"task": task, "title": title, "done": done, "total": total, "unit": unit, "status": status,
             "message": message, "started": started, "updated": now, "eta_s": eta, "stale_after_s": stale_after_s}
    fd, tmp = tempfile.mkstemp(dir=PROGRESS_DIR, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)
    return state
