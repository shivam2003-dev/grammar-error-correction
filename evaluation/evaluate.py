"""Task 4 - Experimental evaluation, comparison of configurations and error analysis.

    python evaluation/evaluate.py                       # 60 hand-written test sentences
    python evaluation/evaluate.py --data bea            # 300 unseen BEA-2019 dev sentences
    python evaluation/evaluate.py --data tune --sweep   # choose the guard threshold on 200 tuning sentences

Edit-level Precision / Recall / F0.5 follow the ERRANT methodology: the edits
between source and system output are compared with the edits between source and
gold reference (both extracted automatically by ERRANT).
"""
import argparse
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from gec.pipeline import GrammarCorrector   # noqa: E402
from gec import categories as C             # noqa: E402
from metrics import edit_set, gleu, prf     # noqa: E402

CONFIGS = [
    ("rule", "A. Rule-based only"),
    ("model", "B. Pretrained T5 only"),
    ("hybrid_noguard", "C. Hybrid (rules + T5), no guard"),
    ("hybrid", "D. Hybrid + over-correction guard"),
]
DATA = {
    "custom": os.path.join(HERE, "test_sentences.json"),
    "bea": os.path.join(ROOT, "data", "processed", "bea_eval.jsonl"),
    "tune": os.path.join(ROOT, "data", "processed", "bea_tune.jsonl"),
}


def load(name):
    path = DATA[name]
    with open(path, encoding="utf-8") as fh:
        if path.endswith(".json"):
            return json.load(fh)
        rows = [json.loads(line) for line in fh]
    for r in rows:
        r["category"] = ", ".join(r["categories"]) if r["categories"] else C.NONE
    return rows


def evaluate(gc, rows, mode):
    tp = fp = fn = exact = 0
    det = collections.Counter()
    controls = overcorrected = cat_total = cat_hit = 0
    per_cat = collections.defaultdict(lambda: [0, 0])
    outputs = []
    for r in rows:
        res = gc.correct_sentence(r["source"], mode)
        hyp = res["corrected"]
        src_doc, ref_doc, hyp_doc = gc.nlp(r["source"]), gc.nlp(r["reference"]), gc.nlp(hyp)
        gold, pred = edit_set(gc.annotator, src_doc, ref_doc), edit_set(gc.annotator, src_doc, hyp_doc)
        tp += len(gold & pred); fp += len(pred - gold); fn += len(gold - pred)
        ok = hyp == r["reference"]
        exact += ok
        has_error, flagged = r["source"] != r["reference"], hyp != r["source"]
        det[(has_error, flagged)] += 1
        if not has_error:
            controls += 1
            overcorrected += flagged
        elif r["category"] in C.CORE_CATEGORIES:           # single-category test items
            cat_total += 1
            cat_hit += r["category"] in res["error_categories"]
            per_cat[r["category"]][0] += ok
            per_cat[r["category"]][1] += 1
        outputs.append({"id": r["id"], "category": r["category"], "source": r["source"], "reference": r["reference"],
                        "output": hyp, "predicted_category": res["error_category"], "exact_match": ok,
                        "tp": len(gold & pred), "fp": len(pred - gold), "fn": len(gold - pred),
                        "outcome": outcome(has_error, flagged, ok, gold, pred),
                        "blocked_by_guard": "; ".join("%s -> %s" % (x["original_text"], x["suggested_text"]) for x in res["rejected_edits"])})
    p, r_, f = prf(tp, fp, fn)
    dp, dr, df = prf(det[(True, True)], det[(False, True)], det[(True, False)])
    summary = {
        "sentences": len(rows), "TP": tp, "FP": fp, "FN": fn,
        "precision": p, "recall": r_, "f0.5": f,
        "gleu": gleu([x["source"] for x in rows], [o["output"] for o in outputs], [x["reference"] for x in rows]),
        "exact_match": exact / len(rows),
        "detection_precision": dp, "detection_recall": dr, "detection_f0.5": df,
        "control_sentences": controls, "overcorrected": overcorrected,
        "overcorrection_rate": overcorrected / controls if controls else 0.0,
        "category_accuracy": cat_hit / cat_total if cat_total else None,
        "per_category_exact": {k: "%d/%d" % tuple(v) for k, v in per_cat.items()},
    }
    return summary, outputs


def outcome(has_error, flagged, ok, gold, pred):
    if not has_error:
        return "OVERCORRECTION (correct sentence modified)" if flagged else "correct sentence left unchanged"
    if ok:
        return "fully corrected"
    if not flagged:
        return "MISSED (error not detected)"
    if pred - gold:
        return "WRONG/EXTRA EDIT" if not (gold & pred) else "partially corrected + extra edit"
    return "partially corrected"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", choices=list(DATA), default="custom")
    ap.add_argument("--sweep", action="store_true", help="sweep the guard margin instead of comparing configurations")
    ap.add_argument("--margin", type=float, default=None)
    args = ap.parse_args()

    rows = load(args.data)
    gc = GrammarCorrector(margin=args.margin)
    out_dir = os.path.join(HERE, "results")
    os.makedirs(out_dir, exist_ok=True)

    if args.sweep:
        print("margin  P      R      F0.5   GLEU   overcorr")
        table = []
        for m in (-1e9, 0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0):
            gc.margin = m
            s, _ = evaluate(gc, rows, "hybrid")
            table.append({"margin": "type filter only" if m < -1e8 else m, **{k: round(s[k], 4) for k in ("precision", "recall", "f0.5", "gleu", "exact_match", "overcorrection_rate")}})
            print("%-7s %.3f  %.3f  %.3f  %.3f  %.3f" % (table[-1]["margin"], s["precision"], s["recall"], s["f0.5"], s["gleu"], s["overcorrection_rate"]))
        with open(os.path.join(out_dir, "threshold_sweep_%s.json" % args.data), "w") as fh:
            json.dump(table, fh, indent=1)
        return

    results = {}
    for mode, label in CONFIGS:
        summary, outputs = evaluate(gc, rows, mode)
        results[label] = summary
        with open(os.path.join(out_dir, "%s_outputs_%s.csv" % (args.data, mode)), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(outputs[0]))
            w.writeheader(); w.writerows(outputs)
    with open(os.path.join(out_dir, "%s_metrics.json" % args.data), "w") as fh:
        json.dump({"guard_margin": gc.margin, "results": results}, fh, indent=1)

    cols = [("precision", "P"), ("recall", "R"), ("f0.5", "F0.5"), ("gleu", "GLEU"), ("exact_match", "Exact"),
            ("detection_f0.5", "Det.F0.5"), ("overcorrection_rate", "Overcorr.")]
    lines = ["| Configuration | TP | FP | FN | " + " | ".join(c for _, c in cols) + " |", "|---|" + "---|" * (len(cols) + 3)]
    for label, s in results.items():
        lines.append("| %s | %d | %d | %d | " % (label, s["TP"], s["FP"], s["FN"]) + " | ".join("%.3f" % s[k] for k, _ in cols) + " |")
    table = "\n".join(lines)
    with open(os.path.join(out_dir, "%s_comparison.md" % args.data), "w") as fh:
        fh.write("Dataset: %s (%d sentences, %d correct controls), guard margin = %.2f\n\n%s\n" % (
            args.data, len(rows), results[CONFIGS[0][1]]["control_sentences"], gc.margin, table))
    print(table)
    for label, s in results.items():
        print(label, "| overcorrected %d/%d | category accuracy %s | %s" % (
            s["overcorrected"], s["control_sentences"], s["category_accuracy"], s["per_category_exact"]))


if __name__ == "__main__":
    main()
