# Grammar Error Detection and Correction (GED/GEC) Web Application

NLP Applications (AIMLCZG519) - Assignment 1, Problem Statement E - **Group 162**

A three-layer web application that detects, classifies, explains and corrects English grammatical errors.

| Layer | Technology | Files |
|---|---|---|
| 1. Frontend | HTML, CSS, JavaScript (`fetch()`) | `templates/index.html`, `static/css/style.css`, `static/js/app.js` |
| 2. Backend | Python Flask REST API (`POST /correct`) | `app.py` |
| 3. NLP engine | Hybrid: spaCy dependency rules + pretrained T5 + over-correction guard + ERRANT classification | `gec/` |

Static demo of the interface (GitHub Pages, replays recorded API responses): https://shivam2003-dev.github.io/grammar-error-correction/

Live app (Hugging Face Space, runs the full hybrid engine): https://shivam-kumar17-grammar-error-correction.hf.space

Docker: `docker build -t gec . && docker run -p 7860:7860 gec` (CPU image; `deploy_hf.sh` publishes it to a Hugging Face Space).

![Architecture: frontend, Flask backend, NLP engine](report/architecture.png)

## Group members

| Name | Contribution |
|---|---|
| SHIVAM KUMAR | 100% (equal) |
| RAKESHKUMAR PUDI | 100% (equal) |
| S H AISHWARYA | 100% (equal) |
| S LOURDU LEO | 100% (equal) |

## How it works

```
text -> normalise -> sentence split
     -> [1] rule engine on the spaCy dependency parse (8 rule families, each with an explanation)
     -> [2] pretrained T5 (vennify/t5-base-grammar-correction) proposes a rewrite
     -> [3] over-correction guard: keep a model edit only if it is a grammatical ERRANT type,
            the rewrite is small, and the model's own log-likelihood rises by >= 0.5
     -> [4] ERRANT aligns original vs corrected -> error spans, categories, explanations -> JSON
```

The T5 checkpoint is used **for inference only**. Nothing is trained or fine-tuned in this project.

| Component | Pretrained? | Trained/fine-tuned by us? |
|---|---|---|
| T5-base `vennify/t5-base-grammar-correction` | Yes (fine-tuned on JFLEG by its authors) | No: frozen weights, generation and likelihood scoring only |
| spaCy `en_core_web_sm` | Yes | No |
| ERRANT, lemminflect | Tools / libraries | No |
| 8 rule families, over-correction guard | Written by hand | No learning; only the guard margin (0.5) was chosen on a 200-sentence BEA tuning split |

Error categories: subject-verb agreement, verb tense and aspect, verb form, article and determiner,
preposition, pronoun, word order, singular/plural noun (plus spelling / word form from the model).

## Install and run

Python 3.9+ (tested on 3.13). About 1.5 GB of disk for PyTorch wheels and the T5 weights.

```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt                         # also installs the spaCy model en_core_web_sm
python app.py                                           # first start downloads the T5 model (~900 MB)
```

Open http://127.0.0.1:5000 . Use `PORT=8000 python app.py` for another port and `GEC_NO_MODEL=1 python app.py`
to start in rule-only mode without downloading the model.

### API

```bash
curl -X POST http://127.0.0.1:5000/correct -H "Content-Type: application/json" \
     -d '{"text": "She go to college every day. They was playing cricket."}'
```

```json
{"results": [{"original": "She go to college every day.",
              "error_category": "Subject-verb agreement",
              "corrected": "She goes to college every day.",
              "errors": [{"original_text": "go", "corrected_text": "goes", "category": "Subject-verb agreement",
                          "explanation": "The subject 'She' is singular, so the verb must be 'goes', not 'go'.",
                          "source": "rule"}], "...": "..."}],
 "corrected_text": "She goes to college every day. They were playing cricket.",
 "summary": {"sentences": 2, "sentences_with_errors": 2, "total_errors": 2}}
```

Optional field `"mode"`: `hybrid` (default), `hybrid_noguard`, `model`, `rule`.
Errors: 400 (empty / invalid / too long input), 415 (not JSON), 500. `GET /health` reports status.

## Dataset (Task 1)

BEA-2019 W&I+LOCNESS v2.1, as referenced by https://github.com/chrisjbryant/doc-gec. The corpus licence does not
allow redistribution, so it is downloaded by the script:

```bash
python data/prepare_dataset.py --download
```

This writes category statistics, per-category examples, a 200-sentence tuning split, a disjoint 300-sentence
evaluation split and a preprocessing demonstration to `data/processed/`.

## Evaluation (Task 4)

```bash
python evaluation/evaluate.py                        # 60 test sentences (44 incorrect, 16 correct controls)
python evaluation/evaluate.py --data bea             # 300 unseen BEA-2019 dev sentences
python evaluation/evaluate.py --data tune --sweep    # guard threshold selection
```

Results are written to `evaluation/results/`. Summary on the 60-sentence test set:

| Configuration | P | R | F0.5 | GLEU | Exact match | Over-correction |
|---|---|---|---|---|---|---|
| A. Rule-based only | 0.944 | 0.739 | 0.895 | 0.865 | 0.817 | 1/16 |
| B. Pretrained T5 only | 1.000 | 0.543 | 0.856 | 0.767 | 0.683 | 0/16 |
| C. Hybrid, no guard | 0.974 | 0.826 | 0.941 | 0.906 | 0.883 | 1/16 |
| D. Hybrid + guard (default) | 0.949 | 0.804 | 0.916 | 0.900 | 0.867 | 1/16 |

On 300 unseen BEA-2019 learner sentences the guard cuts over-correction of already-correct sentences from
17% to 2% at the cost of recall (F0.5 0.437 -> 0.337). See the technical report for the full analysis.

## Repository layout

```
app.py                     Flask backend
gec/preprocess.py          normalisation, validation, sentence tokenisation
gec/rules.py               rule-based detector/corrector (spaCy dependency parse)
gec/model.py               pretrained T5 wrapper (generation + likelihood scoring)
gec/pipeline.py            hybrid pipeline and over-correction guard
gec/categories.py          error categories, ERRANT mapping, explanations
templates/, static/        frontend
data/prepare_dataset.py    BEA-2019 preparation
evaluation/                test sentences, metrics, evaluation script, results
report/                    technical report
screenshots/               application screenshots
docs/                      static GitHub Pages demo (built by build_pages.py)
```
