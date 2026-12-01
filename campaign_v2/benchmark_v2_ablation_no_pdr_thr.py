#!/usr/bin/env python3
"""
benchmark_v2_ablation_no_pdr_thr.py: extra ablation "without PDR and Throughput" on iwcs_v2_features.csv.

    python3 -I benchmark_v2_ablation_no_pdr_thr.py [--features path/to/iwcs_v2_features.csv]
                                                   [--out ablation_no_pdr_thr_results.csv]

Does not modify or import benchmark_v2.py; it reproduces the same models and protocols:
    RF  RandomForestClassifier(n_estimators=200, random_state=42)
    LR  Pipeline(StandardScaler, LogisticRegression(max_iter=5000))
    random 80/20  train_test_split(test_size=0.2, stratify=condition, random_state=42)
    LOTO          train on 3 topologies, test on the 4th; mean of the 4 folds
Target: condition (5 classes). topology/run/seed/config/cell_id and the auxiliary columns are never
predictors.

Feature sets:
    F6 (control)                 the 6 features of benchmark_v2.py, to confirm that the paper's
                                 benchmark table is reproduced by this script
    without PDR (control)        same as the "without PDR" ablation of benchmark_v2.py
    without PDR and Throughput   DIO_Count, Rank_Changes, Avg_Delay_ms, Energy_Consumed_J
Reason: Throughput_kbps = PDR_percent x tx x 56 x 8 / (100 x 3520 x 1000), and tx (legitimate packets
sent) is practically constant per topology, so the "without PDR" ablation keeps the same
information in Throughput.
"""
import argparse, csv, hashlib, os, sys

F6 = ["DIO_Count", "Rank_Changes", "PDR_percent", "Avg_Delay_ms", "Throughput_kbps", "Energy_Consumed_J"]
SETS = [
    ("F6 (control)", F6),
    ("without PDR (control)", [f for f in F6 if f != "PDR_percent"]),
    ("without PDR and Throughput", [f for f in F6 if f not in ("PDR_percent", "Throughput_kbps")]),
]


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    default_features = next((p for p in (os.path.join(here, "release", "iwcs_v2_features.csv"),
                                         os.path.join(here, "..", "dataset", "iwcs_v2_features.csv"))
                             if os.path.exists(p)), os.path.join(here, "release", "iwcs_v2_features.csv"))
    ap.add_argument("--features", default=default_features)
    ap.add_argument("--out", default=os.path.join(here, "ablation_no_pdr_thr_results.csv"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--n-jobs", type=int, default=2)
    a = ap.parse_args()

    import numpy as np, sklearn
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    def model(name):
        if name == "RF":
            return RandomForestClassifier(n_estimators=200, random_state=a.seed, n_jobs=a.n_jobs)
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=5000))

    rows = list(csv.DictReader(open(a.features, newline="", encoding="utf-8")))
    y = np.array([r["condition"] for r in rows])
    topo = np.array([r["topology"] for r in rows])
    idx = np.arange(len(rows))
    itr, ite = train_test_split(idx, test_size=0.2, stratify=y, random_state=a.seed)
    rtr, rte = np.isin(idx, itr), np.isin(idx, ite)
    topos = sorted(set(topo), key=lambda s: int(s.replace("Grid", "")))

    out = []
    for label, feats in SETS:
        X = np.array([[float(r[f]) for f in feats] for r in rows])
        for mname in ("RF", "LR"):
            p = model(mname).fit(X[rtr], y[rtr]).predict(X[rte])
            out.append(dict(feature_set=label, features=";".join(feats), protocol="random", model=mname, fold="",
                            accuracy=accuracy_score(y[rte], p), macro_f1=f1_score(y[rte], p, average="macro")))
            accs = []
            for t in topos:
                tr, te = topo != t, topo == t
                p = model(mname).fit(X[tr], y[tr]).predict(X[te])
                r = (accuracy_score(y[te], p), f1_score(y[te], p, average="macro"))
                accs.append(r)
                out.append(dict(feature_set=label, features=";".join(feats), protocol="loto", model=mname, fold=t,
                                accuracy=r[0], macro_f1=r[1]))
            out.append(dict(feature_set=label, features=";".join(feats), protocol="loto", model=mname, fold="mean",
                            accuracy=float(np.mean([x[0] for x in accs])), macro_f1=float(np.mean([x[1] for x in accs]))))

    fsha = hashlib.sha256(open(a.features, "rb").read()).hexdigest()
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# benchmark_v2_ablation_no_pdr_thr.py; features sha256={fsha}; python {sys.version.split()[0]}, "
                 f"numpy {np.__version__}, scikit-learn {sklearn.__version__}; seed={a.seed}\n")
        w = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator="\n")
        w.writeheader()
        for r in out:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    for r in out:
        print(f"{r['feature_set']:28s} {r['protocol']:6s} {r['model']:2s} {r['fold']:6s} "
              f"acc={r['accuracy']:.4f} F1={r['macro_f1']:.4f}")


if __name__ == "__main__":
    main()
