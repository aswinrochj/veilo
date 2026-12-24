# Veilo — Indian PII Scanner for DPDP

[![CI](https://github.com/aswinrochj/veilo/actions/workflows/ci.yml/badge.svg)](https://github.com/aswinrochj/veilo/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-green.svg)](LICENSE)

Veilo finds Indian personal data in code, logs and databases, reports it, redacts it, and blocks new
leaks in pull requests. It covers Aadhaar, PAN, GSTIN, UPI, IFSC, mobile numbers and pincodes.

> **Not legal advice.** Veilo is an engineering aid. A clean report does not prove that no personal
> data is present, and using Veilo does not make you compliant with the DPDP Act or Rules.

## The problem

India's DPDP Rules were notified in November 2025, and most duties apply from about May 2027.
Companies need to know where personal data lives. In practice it leaks into debug logs, test files,
CSV exports and database columns. General tools either miss Indian IDs or flag every 12-digit order
number as an Aadhaar.

## Demo

`veilo demo` runs on made-up data. Two of the numbers pass the Aadhaar checksum, but only one is an
Aadhaar:

```
  1  aadhaar = ********6447
  2  order_id = 284262986084
  3  pay to **************bank
  4  mobile = ******5940

 Level     Type                   Place    Masked value         Score
 error     Aadhaar number         demo:1   ********6447         0.95
 error     UPI ID                 demo:3   **************bank   1.00
 warning   Indian mobile number   demo:4   ******5940           0.65
```

**See it block a real pull request:** [demo pull request #1](https://github.com/aswinrochj/veilo/pull/1/files)
adds a made-up Aadhaar, and Veilo fails the check and marks the line.

## How it works

```mermaid
flowchart LR
    A[Files, git diff,<br>logs, database] --> B[Patterns<br>7 ID types]
    B --> C[Checksums<br>reject impossible IDs]
    C --> D[Nearby words<br>raise or lower the score]
    D --> E{Score at least 0.5?}
    E -- yes --> F[Table, JSON,<br>SARIF, HTML]
    E -- yes --> G[Mask, hash<br>or fake]
    E -- no --> H[Not reported]
    F --> I[Pull request blocked<br>at 0.8 or more]
```

About 1 in 10 random 12-digit numbers pass the Aadhaar checksum, so a checksum alone is not enough.
Veilo also reads the words around a value, and the closest label decides: `aadhaar=` raises the score
and `order_id=` lowers it.

## Install and use

Needs Python 3.12 or newer. Install it from GitHub (it is not on PyPI yet):

```bash
python3 -m venv veilo-env && . veilo-env/bin/activate
pip install git+https://github.com/aswinrochj/veilo@v0.1.0
veilo demo
veilo scan path/to/your/project
```

More options:

| Task | Command |
|---|---|
| Scan a log of any size, or a .gz | `veilo logs app.log --workers 4` |
| Scan text from another program | `cat app.log \| veilo scan -` |
| See what is detected, and which words help | `veilo types` |
| Create settings files for a project | `veilo init` |
| Check that everything is ready | `veilo doctor` |
| Scan only what a branch adds | `veilo scan . --diff main...HEAD` |
| Write a report (.json, .sarif or .html) | `veilo scan . --out report.html` |
| Fail on weaker findings too | `veilo scan . --fail-on warning` |
| Replace values with realistic fakes | `VEILO_SALT=... veilo redact data --mode fake --out fake-data` |
| Run the API on this computer | `veilo serve` |
| Run the API in Docker | `docker build -t veilo-api . && docker run -p 127.0.0.1:8000:8000 veilo-api` |

`veilo scan` skips files over 5 MB and names them; `veilo logs` has no limit. Turn on Tab completion with
`veilo --install-completion`.

Exit codes: 0 is clean, 1 is findings at or above `--fail-on`, 2 means the scan had a problem.

To accept a finding you have checked, add the comment `veilo: ignore[IN_PAN]` to the line, or list
the file in `.veiloignore`. Reports show how many findings were suppressed.

## GitHub Action

Save this as `.github/workflows/veilo.yml` in your repository. It checks the lines each pull request
adds, shows findings next to the code, and fails the check if it finds a leak.

```yaml
name: Veilo
on: pull_request
permissions:
  contents: read
jobs:
  veilo:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0 # Veilo compares the two branches, so it needs their history
      - uses: aswinrochj/veilo/action@v0.1.0
```

| Input | Default | Meaning |
|---|---|---|
| `paths` | `.` | Files or folders to scan, separated by spaces |
| `fail-on` | `error` | Lowest level that fails the check: `warning`, `error` or `never` |
| `threshold` | `0.5` | Lowest score to report, from 0 to 1 |
| `diff-only` | `true` | Scan only the lines the pull request adds |

To also list findings in the repository's Security tab, add an upload step. GitHub offers this for
public repositories, and for private ones with a paid plan.
[This repository's own workflow](.github/workflows/veilo.yml) shows how.

## Pre-commit hook

To stop a leak before it is even committed, add this to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/aswinrochj/veilo
    rev: v0.1.0
    hooks:
      - id: veilo
```

## Benchmark

All data is synthetic, and the numbers come from running `bench/evaluate.py`. There are two frozen
datasets:

- **v1** (3,120 samples) includes real LogHub log lines with synthetic IDs added. Its wording is close
  to what the rules were tuned on.
- **v2** (1,224 samples) uses different wording, and was frozen before the rules were improved.

F1 score, exact match, all seven entities. Higher is better:

| System | v1 | v2 |
|---|---|---|
| **Veilo** | **93.5%** | **85.7%** on unseen wording, 90.0% today* |
| Presidio + its Indian recognizers, score ≥ 0.5 | 62.2% | 58.6% |
| Presidio + its Indian recognizers | 34.4% | 57.9% |
| Presidio stock | 19.7% | 23.1% |

\* After the 85.7% measurement I added common words such as "tel" and "postcode". Some of them appear
in v2, so 85.7% is the fairer number.

Presidio has no recognizer for UPI, IFSC or pincode, which lowers its totals. This is the fairer
comparison, per entity on v1:

| Entity | Veilo precision | Veilo recall | Veilo F1 | Presidio + Indian F1 (≥ 0.5) |
|---|---|---|---|---|
| Aadhaar | 99.1% | 99.5% | 99.3% | 96.1% |
| PAN | 91.3% | 100.0% | 95.5% | 87.6% |
| GSTIN | 100.0% | 100.0% | 100.0% | 86.8% |
| UPI | 100.0% | 100.0% | 100.0% | not supported |
| IFSC | 100.0% | 73.6% | 84.8% | not supported |
| Mobile | 100.0% | 75.0% | 85.7% | 63.0% |
| Pincode | 100.0% | 74.9% | 85.6% | not supported |

| Other measurements | Veilo | Presidio + Indian (≥ 0.5) |
|---|---|---|
| Look-alikes wrongly flagged, v1 | 1.3% | 9.6% |
| Look-alikes wrongly flagged, v2 | 13.2% | 25.5% |
| Log lines per second, one process | 11,677 | 100 |
| Database columns classified correctly | 18 of 18 | not measured |

Most of the speed difference is the spaCy language model, which Presidio runs on every line and Veilo
does not need. Memory stayed at 132 MB for both a 2.5 MB and a 25.1 MB log.

Run it yourself with `veilo bench` in a copy of this repository.

## Design decisions

- [ADR-001: Build on Presidio](docs/decisions/ADR-001-build-on-presidio.md)
- [ADR-002: Scores and threshold](docs/decisions/ADR-002-scores-and-threshold.md)
- [ADR-003: What blocks a pull request](docs/decisions/ADR-003-fail-open-or-closed.md)

## Known limitations

- The benchmark is synthetic, and the same person designed the rules and the data. Expect lower
  accuracy on real systems.
- Only English context words are understood. There is no OCR and no Tamil or Hindi script support.
- IFSC codes, mobile numbers and pincodes are found only when a word near them says what they are.
- PAN has no public checksum, so other codes with the same shape can be reported. In v2, all 54 of
  them were.
- CSV headers are used when scanning files, but not when scanning a git diff.
- Database scans read text columns only. An Aadhaar stored as a number is not found.
- `fake` mode leaves a real value alone if it matches our hidden pattern by chance: about 1 in 1,000
  for pincodes and 1 in 100,000 for mobile and Aadhaar numbers.
- The API has no login and keeps its rate limit in memory. Do not put it on the public internet.

## What didn't work

- **Presidio's own context matching.** It matches parts of words, so "pan" matched "company".
- **Trusting one benchmark.** The Phase 5 changes raised F1 by 10.2 points on v1 but only 2.8 on v2.
- **Lowering the score for any "order" in the line.** It hid real Aadhaar numbers, and Presidio beat
  Veilo on Aadhaar until the closest label decided.
- **Making the engine faster by skipping work.** Skipping lines with no match and caching phrases
  gained only about 7%. Using more processes helped more, but only on large files.
- **A Dockerfile inside `action/`.** GitHub builds from the Dockerfile's own folder, so it could not
  reach the source code.

## Contributing

Reports of missed or wrong detections are very welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Please
never include real personal data. For security problems, see [SECURITY.md](SECURITY.md).

## Credits

| Project | Used for | Licence |
|---|---|---|
| [Presidio](https://github.com/data-privacy-stack/presidio) | Detection framework and benchmark baseline | MIT |
| [spaCy](https://spacy.io) and en_core_web_sm | Language model for the Presidio baselines | MIT |
| [python-stdnum](https://arthurdejong.org/python-stdnum/) | Aadhaar, PAN and GSTIN checks | LGPL 2.1 or later |
| [Faker](https://github.com/joke2k/faker) | Names and cities in the test data | MIT |
| [LogHub](https://github.com/logpai/loghub) | Real log lines in the benchmark | Free for research and academic work |

LogHub citation: Jieming Zhu, Shilin He, Pinjia He, Jinyang Liu, Michael R. Lyu. *Loghub: A Large
Collection of System Log Datasets for AI-driven Log Analytics.* ISSRE, 2023.

Veilo's own code is under the [MIT licence](LICENSE).
