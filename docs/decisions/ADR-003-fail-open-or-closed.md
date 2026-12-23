# ADR-003: What blocks a pull request

- Status: accepted
- Date: 2026-12-23

## Context

A check that blocks too much gets switched off. A check that quietly passes when it is broken gives
false confidence. We have to choose what happens for weak findings, and what happens when Veilo
itself fails.

"Fail closed" means a broken check blocks the change. "Fail open" means it lets the change through.

## Decision

**Fail closed when Veilo cannot do its job.** Exit codes: 0 is clean, 1 is findings, 2 is a problem
with the scan. Codes 1 and 2 both fail the job. Code 2 covers a wrong branch name, a bad setting, a
crash, and any file that could not be read.

**Block only on strong findings by default** (`fail-on: error`, score 0.8 or more). Weaker findings
from 0.5 are shown as warnings and do not block.

| Finding | Score | Default result |
|---|---|---|
| Aadhaar, PAN, GSTIN or UPI with a label | 0.85 to 1.00 | blocks |
| Aadhaar, GSTIN or known UPI without a label | 0.60 to 0.70 | warning |
| IFSC, mobile or pincode with a label | 0.55 to 0.75 | warning |
| PAN without a label | 0.50 | warning |

**Check only added lines** in pull requests (`diff-only: true`), so old leaks do not block people who
did not write them.

## Why

- In bench/v1, 0.3% of hard negatives scored 0.55 or more, and none scored 0.65 or more. At 0.8 a
  false alarm should be rare, so a block is worth taking seriously.
- A full scan of an old project could report hundreds of old leaks at once. Teams can clean those up
  separately with `veilo scan .`.

## Consequences

- A mobile number leak does not block by default. Use `fail-on: warning` for stricter projects.
- `fail-on: never` reports without blocking, which is useful for a first trial.
- The person opening a pull request can add `veilo: ignore`, edit `.veiloignore` or change
  `.veilo.toml` in that same pull request. Veilo shows how many findings were suppressed, but a
  reviewer has to look. It protects against accidents, not against someone hiding a leak on purpose.
- Moving a file does not report its old lines, even if it moves out of an ignored folder.
