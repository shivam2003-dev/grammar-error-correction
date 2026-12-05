Dataset: custom (60 sentences, 16 correct controls), guard margin = 0.50

| Configuration | TP | FP | FN | P | R | F0.5 | GLEU | Exact | Det.F0.5 | Overcorr. |
|---|---|---|---|---|---|---|---|---|---|---|
| A. Rule-based only | 34 | 2 | 12 | 0.944 | 0.739 | 0.895 | 0.865 | 0.817 | 0.931 | 0.062 |
| B. Pretrained T5 only | 25 | 0 | 21 | 1.000 | 0.543 | 0.856 | 0.767 | 0.683 | 0.868 | 0.000 |
| C. Hybrid (rules + T5), no guard | 38 | 1 | 8 | 0.974 | 0.826 | 0.941 | 0.906 | 0.883 | 0.950 | 0.062 |
| D. Hybrid + over-correction guard | 37 | 2 | 9 | 0.949 | 0.804 | 0.916 | 0.900 | 0.867 | 0.950 | 0.062 |
