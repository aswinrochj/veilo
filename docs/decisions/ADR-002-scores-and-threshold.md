# ADR-002: Scores, context and the report threshold

- Status: accepted
- Date: 2026-12-23

## Context

A pattern alone cannot prove that a number is personal data. About 1 in 10 random 12-digit numbers
pass the Aadhaar check, and every 6-digit number looks like a pincode. Each match therefore gets a
score from 0 to 1, and only scores at or above a threshold are reported.

## Decision

`score = base score + boost (if a describing word is near) − 0.2 (if a word like "order" is near)`

| Entity | Base | Boost | With a label | Reported without a label? |
|---|---|---|---|---|
| Aadhaar (checksum passes) | 0.6 | 0.35 | 0.95 | yes |
| PAN (structure is right) | 0.5 | 0.35 | 0.85 | yes |
| GSTIN (checksum passes) | 0.6 | 0.35 | 0.95 | yes |
| UPI, known provider | 0.7 | 0.35 | 1.00 | yes |
| UPI, unknown provider | 0.3 | 0.35 | 0.65 | no |
| IFSC | 0.4 | 0.35 | 0.75 | no |
| Mobile | 0.3 | 0.35 | 0.65 | no |
| Pincode | 0.1 | 0.45 | 0.55 | no |

- The default threshold is 0.5.
- An Aadhaar or GSTIN whose checksum fails is dropped, not given a low score.
- "Near" means within the five words before the value, on the same line, matched as whole words.
- If two matches cover the same text, the higher score wins, then the longer match.

## Evidence

`python -m bench.sweep --data bench/v1`, exact match, all seven entities:

| Threshold | Precision | Recall | F1 | Hard negatives flagged |
|---|---|---|---|---|
| 0.30 | 88.7% | 90.1% | 89.4% | 8.7% |
| 0.40 | 95.3% | 82.9% | 88.7% | 3.3% |
| **0.50** | **95.3%** | **74.0%** | **83.3%** | **2.9%** |
| 0.60 | 98.9% | 60.0% | 74.7% | 0.3% |
| 0.80 | 100.0% | 28.2% | 44.0% | 0.0% |

**0.5 does not have the best F1 here.** At 0.4, every IFSC-shaped code is reported even without a
label. That looks free only because bench/v1 has no hard negatives shaped like an IFSC code, so the
data cannot show the cost. We keep 0.5 and improve recall through better context rules (Phase 5),
rather than choosing a threshold that suits a gap in our own test data.

## Consequences

- IFSC, mobile and pincode are never found without a label. This is the main cause of missed values.
- PAN is reported on structure alone, so part numbers with the same shape are flagged (44 of 60).
- Users can change the threshold in `.veilo.toml`.
