# Veilo — Indian PII Scanner for DPDP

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

_Demo GIF to be added._ Try it yourself with `action/try-local.sh`: it builds the real GitHub Action
and runs it on a pretend pull request that adds three leaks.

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
Veilo also reads the words before a value: `aadhaar=` raises the score and `order_id=` lowers it.

## Install and use

Needs Python 3.12.

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock -e .
veilo scan demo-repo
veilo inventory --db-url sqlite:///clinic.db --format html --out inventory.html
veilo redact demo-repo --mode mask --out clean-copy
```

More options:

| Task | Command |
|---|---|
| Scan only what a branch adds | `veilo scan . --diff main...HEAD` |
| Write SARIF or JSON | `veilo scan . --format sarif --out veilo.sarif` |
| Fail on weaker findings too | `veilo scan . --fail-on warning` |
| Replace values with realistic fakes | `VEILO_SALT=... veilo redact data --mode fake --out fake-data` |
| Run the API | `docker build -t veilo-api . && docker run -p 8000:8000 veilo-api` |

Exit codes: 0 is clean, 1 is findings at or above `--fail-on`, 2 means the scan had a problem.

To accept a finding you have checked, add the comment `veilo: ignore[IN_PAN]` to the line, or list
the file in `.veiloignore`. Reports show how many findings were suppressed.

## GitHub Action

```yaml
on: pull_request
permissions:
  contents: read
  security-events: write
jobs:
  veilo:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - id: veilo
        uses: OWNER/veilo/action@TAG   # replace with the published name
        with:
          fail-on: error
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: ${{ steps.veilo.outputs.sarif }}
```

Inputs: `paths`, `threshold`, `fail-on` and `diff-only`. There is also a
[pre-commit hook](.pre-commit-hooks.yaml).

## Benchmark

<!-- benchmark:start -->
<!-- benchmark:end -->

Run it yourself with `veilo bench`.

## Design decisions

- [ADR-001: Build on Presidio](docs/decisions/ADR-001-build-on-presidio.md)
- [ADR-002: Scores and threshold](docs/decisions/ADR-002-scores-and-threshold.md)
- [ADR-003: What blocks a pull request](docs/decisions/ADR-003-fail-open-or-closed.md)

## Known limitations

- The benchmark is synthetic, and the same person designed the rules and the data. Expect lower
  accuracy on real systems.
- Only English context words are understood. There is no OCR and no Tamil or Hindi script support.
- IFSC codes, mobile numbers and pincodes are found only when a word near them says what they are.
- PAN has no public checksum, so other codes with the same shape can be reported.
- Database scans read text columns only. An Aadhaar stored as a number is not found.
- `fake` mode leaves a real value alone if it matches our hidden pattern by chance: about 1 in 1,000
  for pincodes and 1 in 100,000 for mobile and Aadhaar numbers.
- The API has no login and keeps its rate limit in memory. Do not put it on the public internet.

## What didn't work

- **Presidio's own context matching.** It matches parts of words, so "pan" matched "company".
- **Making the engine faster by skipping work.** Skipping lines with no match and caching phrases
  gained only about 7%. Using more processes helped more, but only on large files.
- **A Dockerfile inside `action/`.** GitHub builds from the Dockerfile's own folder, so it could not
  reach the source code.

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
