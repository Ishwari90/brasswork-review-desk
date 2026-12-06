# Drafting Evaluation Report

- **Mode:** `offline`
- **Samples evaluated:** 30
- **Stability runs:** 3

## Tag Matching

- **Exact-set accuracy:** 25/30 (83.3%)
- **Micro Precision:** 0.911
- **Micro Recall:** 0.976
- **Micro F1:** 0.943
- **Macro F1 (across 8 allowed tags):** 0.837

## `needs_review` Matching

- **Accuracy:** 29/30 (96.7%)
- **Precision:** 1.000
- **Recall:** 0.750
- **F1:** 0.857
- **Confusion matrix:** TP=3, FP=0, TN=26, FN=1

## Run-to-Run Stability

- **Identical `tags` across 3 runs:** 30/30 (100.0%)
- **Identical `needs_review` across 3 runs:** 30/30 (100.0%)
- **Identical both across 3 runs:** 30/30 (100.0%)

## Drafting Latency

- **Drafts timed:** 90
- **Mean:** 0.00025 s
- **Median:** 0.00022 s
- **p95:** 0.00041 s

## Incorrect / Mismatched Cases (5)

| Sample | Expected Tags | Predicted Tags | Expected Review | Predicted Review | Text |
|---|---|---|---|---|---|
| S06 | `['software']` | `['electronics', 'software']` | `False` | `False` | I write Python scripts at work. / A sensor dashboard for my building's water tank. |
| S12 | `['electronics', 'metalwork']` | `['electronics', 'metalwork', 'repair']` | `False` | `False` | I repair old radios as a hobby. I worked in a fabrication shop years ago. / A weather s... |
| S14 | `['software', 'textiles']` | `['electronics', 'textiles', 'software']` | `False` | `False` | I'm a programmer and want to pair my code with hardware. I do embroidery and want to le... |
| S24 | `['woodworking']` | `['woodworking', 'repair']` | `False` | `False` | I restore old wooden furniture on weekends. / A wooden toy chest for my nephew. |
| S30 | `['electronics', 'repair']` | `['electronics']` | `True` | `False` | Me encanta reparar radios viejas. / Arreglar la radio de mi abuelo. |
