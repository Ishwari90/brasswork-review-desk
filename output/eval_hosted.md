# Drafting Evaluation Report

- **Mode:** `llm (openai/gpt-oss-20b)`
- **Samples evaluated:** 30
- **Stability runs:** 1

## Tag Matching

- **Exact-set accuracy:** 16/30 (53.3%)
- **Micro Precision:** 0.700
- **Micro Recall:** 0.667
- **Micro F1:** 0.683
- **Macro F1 (across 8 allowed tags):** 0.599

## `needs_review` Matching

- **Accuracy:** 29/30 (96.7%)
- **Precision:** 0.800
- **Recall:** 1.000
- **F1:** 0.889
- **Confusion matrix:** TP=4, FP=1, TN=25, FN=0

## Run-to-Run Stability

- **Identical `tags` across 1 runs:** 30/30 (100.0%)
- **Identical `needs_review` across 1 runs:** 30/30 (100.0%)
- **Identical both across 1 runs:** 30/30 (100.0%)

## Drafting Latency

- **Drafts timed:** 30
- **Mean:** 4.41981 s
- **Median:** 3.83886 s
- **p95:** 7.99661 s

## Incorrect / Mismatched Cases (14)

| Sample | Expected Tags | Predicted Tags | Expected Review | Predicted Review | Text |
|---|---|---|---|---|---|
| S02 | `['3d_printing', 'software']` | `['woodworking']` | `False` | `False` | I own a small printer but want to use bigger ones. I write Python scripts at work. / Br... |
| S03 | `['repair']` | `['electronics']` | `False` | `False` | I fix friends' broken gadgets. / Bring my broken toaster back to life. |
| S04 | `['electronics', 'repair']` | `['electronics']` | `False` | `False` | I solder small kits and play with Arduino boards. I fix friends' broken gadgets. / An L... |
| S05 | `['software']` | `['electronics', 'software']` | `False` | `False` | I write Python scripts at work. / Code for a small home-automation hub. |
| S06 | `['software']` | `['electronics', 'software']` | `False` | `False` | I write Python scripts at work. / A sensor dashboard for my building's water tank. |
| S09 | `['metalwork', 'repair']` | `['metalwork']` | `False` | `False` | I've done some MIG welding on a short course. I fix friends' broken gadgets. / A metal ... |
| S12 | `['electronics', 'metalwork']` | `['electronics', 'repair']` | `False` | `False` | I repair old radios as a hobby. I worked in a fabrication shop years ago. / A weather s... |
| S13 | `['metalwork']` | `['woodworking', 'metalwork']` | `False` | `False` | I've done some MIG welding on a short course. / A small barbecue grill. |
| S14 | `['software', 'textiles']` | `['electronics', 'textiles']` | `False` | `False` | I'm a programmer and want to pair my code with hardware. I do embroidery and want to le... |
| S16 | `['3d_printing', 'electronics']` | `['electronics', 'metalwork']` | `False` | `False` | Total beginner, but I've watched lots of tutorials on printing. I solder small kits and... |
| S18 | `['3d_printing', 'metalwork']` | `['woodworking']` | `False` | `False` | Total beginner, but I've watched lots of tutorials on printing. I've done some MIG weld... |
| S19 | `['metalwork', 'repair']` | `['woodworking', 'electronics']` | `False` | `True` | I worked in a fabrication shop years ago. I fix friends' broken gadgets. / A small barb... |
| S20 | `['software', 'textiles']` | `['electronics', 'textiles']` | `False` | `False` | I write Python scripts at work. I knit and want to try a proper sewing machine. / Code ... |
| S22 | `['electronics', 'repair']` | `['electronics']` | `False` | `False` | I solder small kits and play with Arduino boards. I fix friends' broken gadgets. / A we... |
