"""Build the progress report PDF (HTML -> headless Chrome).

Usage (from repo root):  .venv/bin/python docs/reports/build_progress_report.py
Output: docs/reports/progress-report-2026-12-19.pdf
"""
from __future__ import annotations

import csv
import io
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BLUE, INK, INK2, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"


def stress_rows():
    with open(ROOT / "results/msvan3t_stress_grid.csv") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["offered"] = float(r["active_ues"]) * float(r["cams_per_ue_s"])
        r["interval"] = r["run"].split("_i")[1]
    return sorted(rows, key=lambda r: r["offered"])


def chart_svg(rows) -> str:
    plt.rcParams.update({"font.family": "Helvetica", "font.size": 9})
    fig, ax = plt.subplots(figsize=(6.4, 2.9), dpi=100)
    x = [r["offered"] for r in rows]
    y = [float(r["PRR"]) for r in rows]
    ax.plot(x, y, color=BLUE, lw=2, zorder=2)
    ax.scatter(x, y, s=64, color=BLUE, edgecolor="white", linewidth=2, zorder=3)
    for r, xi, yi in zip(rows, x, y):
        if r["run"] in ("n100_i100", "n200_i50", "n250_i20", "n100_i20"):
            off = (-10, -16) if r["run"] == "n100_i20" else (8, 6)
            ax.annotate(f'{r["vehicles"]} veh, {r["interval"]} ms', (xi, yi), xytext=off,
                        ha="right" if r["run"] == "n100_i20" else "left",
                        textcoords="offset points", color=INK2, fontsize=8)
    ax.set_xlabel("Offered load (CAMs per second, all vehicles)", color=INK2)
    ax.set_ylabel("Packet reception ratio", color=INK2)
    ax.set_ylim(0, 1)
    ax.set_xlim(0, 9500)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=INK2)
    fig.tight_layout()
    buf = io.StringIO()
    fig.savefig(buf, format="svg")
    plt.close(fig)
    svg = buf.getvalue()
    return svg[svg.index("<svg"):]


def stress_table(rows) -> str:
    body = "".join(
        f'<tr><td>{r["vehicles"]} ({r["active_ues"]})</td><td>{r["interval"]} ms</td>'
        f'<td class="n">{r["offered"]:,.0f}</td><td class="n">{float(r["PRR"]):.2f}</td>'
        f'<td class="n">{float(r["latency_ms"]):.0f} ms</td><td class="n">{float(r["resel_per_ue_s"]):.2f}</td>'
        f'<td class="n">{float(r["kept_frac"])*100:.0f} %</td></tr>'
        for r in rows)
    return ('<table><thead><tr><th>Vehicles (transmitting)</th><th>CAM interval</th><th class="n">Offered CAMs/s</th>'
            '<th class="n">PRR</th><th class="n">Latency</th><th class="n">Reselections / veh / s</th>'
            f'<th class="n">Kept</th></tr></thead><tbody>{body}</tbody></table>')


CSS = """
@page { size: A4; margin: 16mm 16mm 16mm 16mm; }
* { box-sizing: border-box; }
body { font-family: -apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #191919;
       font-size: 9.6pt; line-height: 1.42; margin: 0; }
h1 { font-size: 19pt; margin: 0 0 2mm; letter-spacing: -0.2px; }
h2 { font-size: 12.5pt; margin: 6mm 0 2mm; padding-bottom: 1mm; border-bottom: 1px solid #ddd; break-after: avoid; }
h3 { font-size: 10.5pt; margin: 4mm 0 1.5mm; break-after: avoid; }
p { margin: 0 0 2mm; }
ul, ol { margin: 0 0 2mm; padding-left: 5mm; }
li { margin-bottom: 0.8mm; }
.meta { color: #666; font-size: 9pt; margin-bottom: 4mm; }
.box { border: 1px solid #cfe0f5; background: #f4f8fd; border-radius: 4px; padding: 3mm 4mm; margin: 2mm 0 3mm; break-inside: avoid; }
.box.decision { border-color: #f0c98a; background: #fdf8ef; }
table { border-collapse: collapse; width: 100%; margin: 1.5mm 0 3mm; font-size: 8.8pt; break-inside: avoid; }
th, td { text-align: left; padding: 1.2mm 2mm; border-bottom: 1px solid #e6e6e6; vertical-align: top; }
th { color: #666; font-weight: 600; border-bottom: 1px solid #bbb; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
.fig { break-inside: avoid; margin: 2mm 0 3mm; }
.fig svg { width: 100%; height: auto; }
.cap { color: #666; font-size: 8.4pt; }
.ok { color: #0a7a1f; font-weight: 600; } .warn { color: #a15c00; font-weight: 600; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; }
.opt { border: 1px solid #ddd; border-radius: 4px; padding: 3mm 3.5mm; break-inside: avoid; }
.opt h3 { margin-top: 0; }
.pb { break-before: page; }
code { font-family: Menlo, monospace; font-size: 8.4pt; background: #f3f3f3; padding: 0 1mm; border-radius: 2px; }
"""


def html(rows) -> str:
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>B1127 progress report</title>
<style>{CSS}</style></head><body>

<h1>Progress report: ML Framework for Mitigating Implicit Signaling Collapse in C-V2X</h1>
<div class="meta">Major project B1127 &nbsp;·&nbsp; Status as of 19 December 2026 &nbsp;·&nbsp; Phases 1–2 complete, simulator
validated, decision needed before dataset generation</div>

<div class="box">
<b>In one paragraph.</b> We chose and built the network simulator (ms-van3t: ns-3 + SUMO, NR-V2X Mode 2), fixed four
simulator problems that blocked the study, and stressed the sidelink with up to 250 vehicles. Delivery falls from
<b>0.88 to 0.21</b> as load rises, predictably and on a single curve. But the simulator never shows the
<i>collisions → reselections → more collisions</i> loop that the project title assumes: reselections stay at
<b>0.23 per vehicle per second</b> at every load. We need a decision on how to define "collapse" (Section 6) before
generating the ML dataset.
</div>

<h2>1. What has been done</h2>
<table>
<thead><tr><th style="width:24%">Area</th><th>Work</th><th style="width:16%">Status</th></tr></thead>
<tbody>
<tr><td>Problem definition</td><td>Working definition of implicit signaling collapse; research question; 1 s windows,
Normal / Warning / Degraded labels from PDR and latency; predict 3 windows ahead from 5 past windows; leakage rules;
experiments A–D</td><td class="ok">Done (awaiting approval)</td></tr>
<tr><td>Literature</td><td>27 papers in 6 groups (SPS, congestion control, predictive QoS, vehicular FL,
event-triggered FL, datasets); draft research gap; 25 open-access PDFs collected</td><td class="ok">First pass done</td></tr>
<tr><td>Simulator choice</td><td>5 candidates compared; ms-van3t chosen, WiLabV2Xsim as fallback; Simu5G and OpenCV2X
rejected (no autonomous sidelink / unmaintained)</td><td class="ok">Done</td></tr>
<tr><td>Code &amp; scenarios</td><td>Python environment; leakage-safe windowing and lead-time code with tests (3/3 pass);
SUMO highway scenarios (20–164 vehicles, within ~8 % of targets)</td><td class="ok">Done</td></tr>
<tr><td>Build environment</td><td>Ubuntu 22.04 (arm64) on the Mac via OrbStack; gRPC/protobuf built from source; ms-van3t
built in optimised mode</td><td class="ok">Done</td></tr>
<tr><td>Simulator validation</td><td>6 hands-on checks (below); four upstream problems fixed and saved as patches</td>
<td class="ok">Done</td></tr>
<tr><td>Load experiments</td><td>Dense 2 km ring scenario; density sweep (6 runs); stress grid (9 runs)</td>
<td class="ok">Done</td></tr>
</tbody></table>

<h2>2. Simulator validation</h2>
<table>
<thead><tr><th style="width:30%">Check</th><th>Outcome</th></tr></thead>
<tbody>
<tr><td>1. Builds and runs</td><td><span class="ok">Pass.</span> LTE-V2X example: PRR 0.987, 16.2 ms. NR-V2X example:
PRR 0.983, 12.3 ms (30 s runs).</td></tr>
<tr><td>2. Log resource reselections</td><td><span class="ok">Pass</span> for NR after adding a trace (kept / reselected /
no resources / initial, with candidates left after sensing).</td></tr>
<tr><td>3. Measure channel busy ratio</td><td><span class="warn">Partial.</span> Fixed two bugs that left it always
empty. The built-in metric sums everyone's airtime network-wide (values up to ~2 300), so it is a load indicator,
<i>not</i> a true CBR. A per-vehicle CBR must still be written.</td></tr>
<tr><td>4. Change a parameter mid-run</td><td><span class="ok">Pass.</span> Tx power 23 → 0 dBm at 15 s: PRR 0.975 →
0.935, latency 11.1 → 14.8 ms.</td></tr>
<tr><td>5. Sensing-based selection usable</td><td><span class="ok">Fixed.</span> Originally &gt; 240 s of computing per
simulated second. Rewrote the candidate search (exact: 600 checks against the original, 0 mismatches, 286 of them
on resources excluded by sensing) and skipped selection for vehicles with nothing to send. Now ~1.7 s (light) to
~2 min (heaviest) per simulated second.</td></tr>
<tr><td>6. Control the load</td><td><span class="ok">Added.</span> Fixed-rate CAM option with a sent-message counter;
separate SUMO ports and seeds so runs can go in parallel.</td></tr>
</tbody></table>

<h2>3. Density sweep: when does the channel fill?</h2>
<p>2 km ring, 3 lanes each way, sensing on, 20 s per run. With the default 40 MHz band the channel never fills
(PRR 0.89 → 0.88 from 50 to 250 vehicles; sensing excluded at most 2 of 80 resources). With a realistic
<b>10 MHz</b> band, 200 vehicles give PRR <b>0.82</b>, latency <b>21 ms</b>, and as few as 17 of 80 resources
left after sensing, which is just above the 20 % floor where the standard starts tolerating more interference.</p>

<h2>4. Stress grid: what happens past the floor?</h2>
<p>10 MHz, 100–250 vehicles, CAMs strictly every 100 / 50 / 20 ms with the reservation period matched to the
interval. Offered load = transmitting vehicles × CAMs per second.</p>
<div class="fig">{chart_svg(rows)}
<div class="cap">Figure 1. Delivery vs offered load, 9 runs. Every run reached the 20 % resource floor.</div></div>
{stress_table(rows)}

<h2>5. Main outcomes</h2>
<ol>
<li><b>Degradation is strong and predictable.</b> PRR falls from 0.88 to 0.21 as offered load grows ~13×. All runs
lie on one curve (e.g. 100 vehicles at 50 ms ≈ 200 vehicles at 100 ms), so load-related features should predict it
well. Good news for the ML stage.</li>
<li><b>It is gradual, not a cliff.</b> There is no sudden tipping point in this model.</li>
<li><b>Signaling does not react to load.</b> Reselections are constant (0.23 / vehicle / s, ~77 % of decisions keep
the resource). In this simulator a vehicle changes resource only when a random counter expires; collisions never
trigger it. The 3GPP Release 16 mechanisms that react to contention (re-evaluation, pre-emption) are not implemented.</li>
<li><b>Wasted implicit signaling exists.</b> With the default 20 ms reservation period and CAMs at ≤ 10 Hz, most
announced reservations are never used, inflating the occupancy other vehicles sense.</li>
</ol>

<h3>Known limitations</h3>
<ul>
<li>At most <b>255 vehicles</b> per simulation (8-bit sender ID in the simulator; 400 vehicles crashed). Load is raised
via bandwidth and message rate instead.</li>
<li>No true per-vehicle CBR yet (Section 2, check 3).</li>
<li>Delivery is scored 3 s after sending, so per-window labels need our own logging.</li>
<li>Dense runs need ~1.5 GB RAM each: at most ~5 in parallel on the 8 GB machine.</li>
<li>Only ~70 % of vehicles transmit (default penetration rate), to be checked. One unexplained crash at the end of
an early 10 s run, not seen since.</li>
<li>We moved from LTE-V2X to <b>NR-V2X Mode 2</b> (the only one where reselection logging works); please confirm.</li>
</ul>

<h2 class="pb">6. Decision needed: how do we define "collapse"?</h2>
<div class="box decision">The title assumes a feedback loop (collisions → reselections → worse sensing → more
collisions). Our simulator produces heavy degradation but not that loop. The dataset labels and the mitigation
depend on which definition we adopt.</div>

<div class="two">
<div class="opt"><h3>Option A: build the loop into the simulator</h3>
<p>Implement Release 16 re-evaluation (and possibly pre-emption) in the NR MAC, so vehicles reselect when a chosen
resource turns out to be occupied.</p>
<p><b>For:</b> closest to the title; a real contribution (the feature is missing in the open-source simulator).</p>
<p><b>Against:</b> ~1–2 weeks of C++ work plus validation. Even in the standard the loop is weak: re-evaluation only
checks resources not yet announced, and pre-emption needs higher-priority traffic, which uniform CAMs lack. We might
build it and still see little collapse.</p></div>
<div class="opt"><h3>Option B: collapse = load-driven degradation</h3>
<p>Keep the simulator as it is. Collapse is the predicted transition into the Degraded state, caused by rising
load and contention. Signaling overhead is <i>measured</i>: reselection rate, unused reservations, resources left
after sensing.</p>
<p><b>For:</b> works today; degradation is strong and repeatable; dataset, ML and FL can start now; the mitigation
acts on the measured cause.</p>
<p><b>Against:</b> "implicit signaling collapse" becomes a framing for contention-driven degradation rather than a
demonstrated loop; the report must say so.</p></div>
</div>

<h3>Our recommendation</h3>
<p><b>Option B as the main line, with a limited Option A as a stretch goal.</b> B keeps the 16-week plan on track and
is honest about what the simulator shows. If time allows after the ML and FL stages, we add re-evaluation only and
compare the degradation curves with and without it, which would be a result in its own right.</p>

<h3>Questions for the guide</h3>
<ol>
<li>Is Option B acceptable for the research claim, or must the reselection feedback loop be demonstrated (Option A)?</li>
<li>If B: may we keep the title, or should it change (e.g. "…Mitigating Congestion-Induced Degradation…")?</li>
<li>NR-V2X Mode 2 instead of LTE-V2X Mode 4: acceptable?</li>
<li>Default reservation period matched to the message interval, with the wasteful 20 ms mismatch as an extra
scenario: acceptable?</li>
<li>Stated scope limits: ≤ 255 vehicles per run; our own per-vehicle CBR. Acceptable?</li>
</ol>

<h3>What happens next</h3>
<table>
<thead><tr><th style="width:18%">If</th><th>Next 2–3 weeks</th></tr></thead>
<tbody>
<tr><td>Option B</td><td>Per-window logging (PDR, latency, our CBR, reselections, unused reservations); scenario
matrix with seeds; generate and label the dataset; first Random Forest / XGBoost baselines.</td></tr>
<tr><td>Option A</td><td>Implement and validate re-evaluation in the NR MAC; repeat the stress grid; then the dataset
steps above, about 2 weeks later.</td></tr>
</tbody></table>
<p class="cap">Sources in the project repository: <code>docs/decisions.md</code>, <code>docs/research-spec.md</code>,
<code>docs/literature/comparison.md</code>, <code>results/msvan3t_density_sweep.csv</code>,
<code>results/msvan3t_stress_grid.csv</code>, simulator patches in <code>simulation/network/msvan3t/patches/</code>.</p>
</body></html>"""


def main():
    rows = stress_rows()
    page = OUT / "progress-report-2026-12-19.html"
    pdf = OUT / "progress-report-2026-12-19.pdf"
    page.write_text(html(rows))
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", page.as_uri()], check=True, capture_output=True)
    page.unlink()
    print(pdf)


if __name__ == "__main__":
    main()
