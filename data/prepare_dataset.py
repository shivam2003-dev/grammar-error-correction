"""Task 1 - Dataset preparation and preprocessing for BEA-2019 (W&I+LOCNESS v2.1).

The dataset is the one referenced by https://github.com/chrisjbryant/doc-gec
(direct link taken from that repository's README).  Run:

    python data/prepare_dataset.py --download

Outputs (data/processed/):
    bea_dev_sentences.jsonl   every dev sentence: detokenised source, gold reference, error categories
    category_stats.csv        number of gold edits / sentences per error category
    category_samples.csv      example sentence pairs for each of the seven target categories
    bea_tune.jsonl            200 sentences used ONLY to choose the guard threshold
    bea_eval.jsonl            300 different, unseen sentences used for the reported evaluation
    preprocessing_demo.txt    raw learner essay -> normalised text -> sentence tokenisation
"""
import argparse
import collections
import csv
import json
import os
import random
import sys
import tarfile
import urllib.request

from nltk.tokenize.treebank import TreebankWordDetokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from gec import categories as C                      # noqa: E402
from gec.preprocess import normalize, split_sentences  # noqa: E402

URL = "https://www.cl.cam.ac.uk/research/nl/bea2019st/data/wi+locness_v2.1.bea19.tar.gz"
RAW = os.path.join(HERE, "bea2019")
OUT = os.path.join(HERE, "processed")
M2 = os.path.join(RAW, "wi+locness", "m2", "ABCN.dev.gold.bea19.m2")
DETOK = TreebankWordDetokenizer()


def download():
    os.makedirs(RAW, exist_ok=True)
    archive = os.path.join(RAW, "wi+locness_v2.1.bea19.tar.gz")
    if not os.path.exists(archive):
        print("Downloading", URL)
        urllib.request.urlretrieve(URL, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(RAW)


def detokenize(tokens):
    """M2 files are tokenised ('do n't', 'It 's'); the web app receives raw text."""
    text = DETOK.detokenize(tokens)
    return normalize(text.replace(" n't", "n't").replace(" 's", "'s").replace(" 'm", "'m").replace(" 're", "'re")
                     .replace(" 've", "'ve").replace(" 'll", "'ll").replace(" 'd", "'d"))


def read_m2(path):
    """Yield (source_tokens, [(start, end, type, correction)]) for annotator 0."""
    with open(path, encoding="utf-8") as fh:
        for block in fh.read().strip().split("\n\n"):
            lines = block.split("\n")
            tokens = lines[0][2:].split()
            edits = []
            for line in lines[1:]:
                span, etype, cor, _, _, annotator = line[2:].split("|||")
                start, end = map(int, span.split())
                if etype in ("noop", "UNK") or start < 0 or annotator != "0":
                    continue
                edits.append((start, end, etype, cor))
            yield tokens, edits


def apply_gold(tokens, edits):
    out, offset = list(tokens), 0
    for start, end, _, cor in sorted(edits):
        new = cor.split()
        out[start + offset:end + offset] = new
        offset += len(new) - (end - start)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()
    if args.download or not os.path.exists(M2):
        download()
    os.makedirs(OUT, exist_ok=True)

    rows, edit_count, sent_count, samples = [], collections.Counter(), collections.Counter(), collections.defaultdict(list)
    for n, (tokens, edits) in enumerate(read_m2(M2)):
        cats = [C.category_of(t) for _, _, t, _ in edits]
        row = {"id": "bea-dev-%04d" % n, "source": detokenize(tokens), "reference": detokenize(apply_gold(tokens, edits)),
               "errant_types": [t for _, _, t, _ in edits], "categories": sorted(set(cats))}
        rows.append(row)
        edit_count.update(cats)
        sent_count.update(set(cats) or {C.NONE})
        if len(set(cats)) == 1 and len(edits) == 1 and 5 <= len(tokens) <= 22:
            samples[cats[0]].append(row)            # clean single-error examples

    with open(os.path.join(OUT, "bea_dev_sentences.jsonl"), "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    total = sum(edit_count.values())
    with open(os.path.join(OUT, "category_stats.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["category", "core_category", "gold_edits", "share_of_edits_%", "sentences_containing"])
        for cat, k in edit_count.most_common():
            w.writerow([cat, "yes" if cat in C.CORE_CATEGORIES else "no", k, round(100.0 * k / total, 2), sent_count[cat]])
        w.writerow([C.NONE + " (already correct)", "-", 0, 0, sent_count[C.NONE]])

    rng = random.Random(args.seed)
    with open(os.path.join(OUT, "category_samples.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["category", "errant_type", "source", "reference"])
        for cat in C.CORE_CATEGORIES:
            for r in rng.sample(samples[cat], min(8, len(samples[cat]))):
                w.writerow([cat, r["errant_types"][0], r["source"], r["reference"]])

    pool = [r for r in rows if 4 <= len(r["source"].split()) <= 40]
    rng.shuffle(pool)
    for name, part in (("bea_tune.jsonl", pool[:200]), ("bea_eval.jsonl", pool[200:500])):
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
            for r in part:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Preprocessing demonstration on a raw (untokenised) learner essay from the JSON release
    with open(os.path.join(RAW, "wi+locness", "json", "B.dev.json"), encoding="utf-8") as fh:
        essay = json.loads(fh.readline())
    clean = normalize(essay["text"])
    sents = split_sentences(clean)
    with open(os.path.join(OUT, "preprocessing_demo.txt"), "w", encoding="utf-8") as fh:
        fh.write("RAW ESSAY (CEFR %s), first 600 characters\n%r\n\n" % (essay.get("cefr"), essay["text"][:600]))
        fh.write("AFTER normalize(): %d characters -> %d characters\n\n" % (len(essay["text"]), len(clean)))
        fh.write("AFTER split_sentences(): %d sentences\n" % len(sents))
        for i, s in enumerate(sents[:12], 1):
            fh.write("%2d. %s\n" % (i, s))

    print("Sentences: %d | gold edits: %d | already-correct sentences: %d" % (len(rows), total, sent_count[C.NONE]))
    for cat in C.CORE_CATEGORIES:
        print("  %-26s edits=%5d  single-error samples=%d" % (cat, edit_count[cat], len(samples[cat])))
    print("Wrote files to", OUT)


if __name__ == "__main__":
    main()
