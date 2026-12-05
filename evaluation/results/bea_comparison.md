Dataset: bea (300 sentences, 100 correct controls), guard margin = 0.50

| Configuration | TP | FP | FN | P | R | F0.5 | GLEU | Exact | Det.F0.5 | Overcorr. |
|---|---|---|---|---|---|---|---|---|---|---|
| A. Rule-based only | 8 | 19 | 490 | 0.296 | 0.016 | 0.066 | 0.618 | 0.333 | 0.394 | 0.000 |
| B. Pretrained T5 only | 133 | 110 | 365 | 0.547 | 0.267 | 0.452 | 0.700 | 0.370 | 0.831 | 0.170 |
| C. Hybrid (rules + T5), no guard | 131 | 119 | 367 | 0.524 | 0.263 | 0.437 | 0.697 | 0.373 | 0.833 | 0.170 |
| D. Hybrid + over-correction guard | 63 | 46 | 435 | 0.578 | 0.127 | 0.337 | 0.656 | 0.367 | 0.742 | 0.020 |
