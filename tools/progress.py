"""Report progress of any long task to the dashboard (tools/dashboard).

    from tools.progress import report
    for epoch in range(50):
        ...
        report("train-mlp", "Train MLP (FedAvg)", done=epoch + 1, total=50, unit="rounds", message=f"val F1 {f1:.3f}")

Each call rewrites ~/.cv2x-progress/<task_id>.json; the dashboard shows it with a progress bar and an ETA.
Call report(..., state="failed", message=...) on errors. Delete the file to remove the task from the dashboard.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

PROGRESS_DIR = Path(os.environ.get("CV2X_PROGRESS_DIR", Path.home() / ".cv2x-progress"))


def report(task_id: str, title: str, done: float, total: float | None = None, unit: str = "steps",
           message: str = "", state: str | None = None) -> None:
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    path = PROGRESS_DIR / f"{task_id}.json"
    now = time.time()
    started = now
    if path.exists():
        try:
            old = json.loads(path.read_text())
            # keep the start time unless the task restarted from zero
            if done >= old.get("done", 0):
                started = old.get("started", now)
        except (OSError, ValueError):
            pass
    if state is None:
        state = "done" if total and done >= total else "running"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"id": task_id, "title": title, "done": done, "total": total, "unit": unit,
                               "message": message, "state": state, "started": started, "updated": now}))
    tmp.replace(path)
