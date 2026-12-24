"""Recovery after overload, from raw packet logs: PDR before / after, share of senders below 0.5, and message bunching
(busiest 5 ms of each 100 ms relative to an even spread; 1 = even, 20 = all in one slice).

Usage: python -m simulation.network.msvan3t.recovery_check RUN_DIR... --out results/dataset_v2_recovery.csv
Runs with less than 10 s after the last overload are skipped.
"""
import argparse
import pandas as pd,numpy as np
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor


def one(p):
    m=pd.read_csv(p/"meta.csv").iloc[0]; sch=[(float(a),int(b)) for a,b in (x.split(":") for x in m.schedule.split(","))]
    d=pd.read_csv(p/"pkt.csv",usecols=["tx_ms","sender","n_expected","n_received"]); d["s"]=d.tx_ms//1000; T=int(m.sim_time_s)
    st=[a for a,b in sch if b<100]; first=st[0] if st else None; last=sch[-1][0] if len(sch)>1 and sch[-1][1]==100 else None
    def ph(lo,hi):
        x=d[(d.s>=lo)&(d.s<hi)]
        if x.empty: return [np.nan]*4
        s=x.groupby("sender")[["n_expected","n_received"]].sum(); r=s.n_received/s.n_expected.clip(lower=1)
        h=np.bincount((x.tx_ms%100)//5,minlength=20)/len(x)
        return [x.n_received.sum()/x.n_expected.sum(), (r<.5).mean(), h.max()*20, d[(d.s>=lo)&(d.s<hi)].sender.nunique()]
    out=dict(run=p.name,veh=int(m.vehicles))
    if first: out.update(zip(["pre","pre_bad","pre_clump","n"],ph(first-5,first)))
    if last and T-1-last>=10:
        out.update(zip(["r0_5","b0","c0","_"],ph(last+1,last+5))); out.update(zip(["end","end_bad","end_clump","_"],ph(T-6,T-1)))
        i=len(sch)-1; dur=0;pk=100
        while i>0 and sch[i-1][1]<100: i-=1
        out.update(stress_s=last-sch[i][0],peak=min(b for a,b in sch[i:-1])); out["load_pre_msgs"]=len(d[(d.s>=last-3)&(d.s<last)])/3
    if not st: out.update(L5=ph(5,10)[0],L20=ph(18,23)[0],L35=ph(33,38)[0],c5=ph(5,10)[2],c35=ph(33,38)[2])
    return out
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with ProcessPoolExecutor(6) as e:
        r = pd.DataFrame(e.map(one, a.runs))
    r = r[r["end"].notna()].rename(columns={"n": "senders", "r0_5": "pdr_0_5s", "end": "pdr_end", "pre": "pdr_before",
                                            "c0": "clump_0_5s"})
    r = r[["run", "veh", "senders", "peak", "stress_s", "pdr_before", "pdr_0_5s", "pdr_end", "pre_bad", "end_bad",
           "pre_clump", "clump_0_5s", "end_clump"]].sort_values("pdr_end")
    r.round(3).to_csv(a.out, index=False)
    print(r.round(2).to_string(index=False))
