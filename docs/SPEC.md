# Veilo — Full Specification

Veilo is an Indian PII scanner for DPDP. This is the full project spec.
Changes agreed after the first draft are in [Amendments](#amendments); where they differ from
the text below, the amendments win.

## 1. The project

India's DPDP Rules (notified Nov 2025, most duties from about May 2027) require companies to
know where personal data lives. In real systems it leaks into debug logs, test files, CSV
exports and database columns. Veilo finds Indian personal data in code, logs and databases,
reports it, redacts it, and blocks new leaks in pull requests.

It is an engineering aid, NOT legal advice — the README must say this.

Out of scope: OCR, Tamil/Hindi-script NER, LLM calls, any paid API.

**Tech stack:** Python 3.12, uv, presidio-analyzer, presidio-anonymizer, spaCy en_core_web_sm,
python-stdnum, Faker (en_IN), FastAPI, uvicorn, Pydantic v2, Typer, Rich, SQLAlchemy 2, psycopg,
Jinja2, pytest, pytest-cov, Hypothesis, ruff, mypy, pre-commit, Docker, GitHub Actions,
SARIF 2.1.0.

**Folder structure**

```
src/veilo/   recognizers/ (aadhaar, pan, gstin, upi, ifsc, mobile, pincode), engine.py,
             models.py, scanners/ (files, repo_diff, logs, db), redact/ (mask, hash, fake),
             report/ (json, sarif, html + templates), suppress.py, config.py, api/main.py, cli.py
bench/       generate.py, inject_logs.py, evaluate.py, truth/, v1/
action/      action.yml, Dockerfile, entrypoint.sh
demo-repo/   small sample app with planted synthetic leaks
docs/        SPEC.md, decisions/
tests/       mirrors src/
```

## 2. Detection rules

Presidio PatternRecognizers + validation + context.
Normalise (remove spaces/hyphens, uppercase) before validating.

| Entity | Pattern and validation | Base score | Context words |
|---|---|---|---|
| IN_AADHAAR | 12 digits, first digit 2–9, optional 4-4-4 grouping; Verhoeff via `stdnum.in_.aadhaar` | 0.4; 0.6 if valid | aadhaar, aadhar, uid, uidai |
| IN_PAN | 5 letters + 4 digits + 1 letter; 4th letter in P,C,H,F,A,T,B,L,J,G; `stdnum.in_.pan` | 0.5 | pan, pan card, permanent account |
| IN_GSTIN | 15 chars: state code + PAN + entity char + Z + check char; Luhn mod 36 via `stdnum.in_.gstin` | 0.6 | gst, gstin, tax id |
| IN_UPI | handle@psp; psp has NO dot (unlike email domains) | 0.3; 0.7 known psp | upi, vpa, gpay, phonepe, pay to |
| IN_IFSC | 4 letters + `0` + 6 alphanumeric | 0.4 | ifsc, branch, bank |
| IN_MOBILE | 10 digits starting 6–9, optional +91/91/0 prefix; reject all-same digits | 0.3 | mobile, phone, contact, whatsapp, mob |
| IN_PINCODE | 6 digits, first 1–9 (very noisy) | 0.1 | pin, pincode, postal |

- Known PSPs: okaxis, okhdfcbank, okicici, oksbi, ybl, ibl, axl, paytm, upi, apl.
- About 1 in 10 random 12-digit numbers pass Verhoeff, so context scoring is required.
- Presidio's built-in Aadhaar recognizer is disabled by default — register ours.
- Negative context (score −0.2): order, order_id, txn, transaction, invoice, ref, timestamp,
  epoch, uuid, version, build.
- Default report threshold 0.5 (configurable).
- Faker en_IN has `aadhaar_id()`; write our own PAN and GSTIN generators.

## 3. Features

**Scanners**
- files: scan folders recursively; skip binaries, .git, node_modules, .venv, files > 5 MB;
  respect .veiloignore.
- repo_diff: `git diff --unified=0 base...head`; scan only added lines; correct new line numbers.
- logs: stream line by line (also .gz) with constant memory; optional `--workers`.
- db: SQLAlchemy URL (SQLite + PostgreSQL); sample 200 rows per table; check text columns;
  classify a column as an entity if ≥30% of non-null samples match; never store raw values.

**Outputs**
- JSON findings.
- SARIF 2.1.0: rule per entity, level error ≥0.8 / warning ≥0.5, file + line; validated against
  the schema in tests.
- HTML data-inventory report (Jinja2): counts per entity, top files, DB column map, suppression
  count, scan time.

**Redaction** (must be idempotent)
- mask: keep last 4.
- hash: HMAC-SHA256 with the VEILO_SALT env var, prefix `veilo_h:`.
- fake: synthetic value of the same type with a valid checksum.

**Suppression:** .veiloignore globs; inline `veilo: ignore` or `veilo: ignore[IN_PAN]`; report
how many findings were suppressed.

**CLI** (exit codes 0/1/2)
```
veilo scan PATH [--diff BASE...HEAD] [--format json|sarif|html] [--out] [--threshold]
                [--fail-on warning|error|never]
veilo inventory --db-url URL
veilo redact PATH --mode mask|hash|fake
veilo bench --data bench/v1 --report out/bench.md
```

**API** (FastAPI): POST /scan, POST /redact, GET /health; 1 MB limit; simple rate limit.

**GitHub Action:** Docker action with inputs paths, threshold, fail-on, diff-only; checkout with
fetch-depth 0; upload SARIF with github/codeql-action/upload-sarif; job summary table.
Also .pre-commit-hooks.yaml for staged files.

**demo-repo:** a tiny app with planted synthetic leaks (debug log printing an Aadhaar, test
fixture with a PAN, config with a UPI ID) and a 12-digit order ID that must NOT be flagged.

## 4. Benchmark (the most important part)

- bench/generate.py (seeded, reproducible): valid IDs of every type, invalid-checksum versions,
  and hard negatives (12-digit order IDs, epoch timestamps, invoice numbers, emails that look
  like UPI IDs, 6-digit amounts), placed in code lines, log lines, CSV rows and JSON payloads,
  with and without context words.
- bench/inject_logs.py: insert PII into LogHub 2k-line sample logs (download only the small
  sample files from the logpai/loghub GitHub repo; cite LogHub in the README).
- Truth format JSONL: text, spans (start, end, entity), kind (positive|hard_negative), source.
- bench/evaluate.py: per-entity precision, recall, F1 (exact + overlap match), false-positive
  rate on hard negatives, throughput (lines/sec, MB/min) on a large log file, and DB column
  classification accuracy on a synthetic "clinic" database (include tricky columns like "notes"
  and "ref_no").
- Compare against two baselines: stock Presidio default, and stock Presidio with its built-in
  Indian recognizers enabled.
- Output out/bench.md + timestamped JSON in out/runs/. Freeze dataset v1 in bench/v1.

## 5. Quality

- Unit tests for every recognizer (valid, invalid checksum, hard negatives, with/without context).
- Hypothesis property tests: valid Aadhaar in context always detected, redaction idempotent,
  masked output never contains the full value.
- SARIF schema test; CLI exit-code tests; API tests; diff-scanner test with a temporary git repo.
- Target ≥80% coverage. mypy strict on src/.
- CI on GitHub Actions: ruff, mypy, pytest + coverage, benchmark smoke run, Docker build.
- Dockerfile: slim image, non-root user.

## Amendments

Changes made since the first version of this spec.

1. **Pincode context boost.** Presidio's default context boost is 0.35, so a pincode could reach
   only 0.1 + 0.35 = 0.45, below the 0.5 threshold. Pincodes get a boost of 0.45, so they are
   reported only with context. Confirm the 0.35 default against the installed Presidio version.
2. **PAN has no public checksum.** The formula for its last letter is not published and stdnum
   checks only the format. "Valid PAN" means correct structure; "invalid" PAN tests use a bad 4th
   letter. GSTIN has a real check character.
3. **Idempotent fakes.** Each fake carries a pattern keyed by VEILO_SALT, so a second run can
   recognise and skip it. A real value can match by chance and be skipped; this is most likely for
   short values such as pincodes, and must be listed as a known limitation.
4. **Action testing without a push.** The Action's Docker container is run locally against a test
   git repo. Trying it on a real GitHub PR is a manual step for the owner.
5. **pip and venv instead of uv.** Standard tools are easier for contributors. Exact versions are pinned in
   requirements.lock, which replaces uv.lock.
6. **Invalid checksums are rejected.** "Base 0.4, 0.6 if valid" left open what happens to an Aadhaar
   that fails Verhoeff. It is dropped, as Presidio itself does; otherwise a context word would lift
   it to 0.75 and report a number that cannot be an Aadhaar.
7. **Context rules improved in Phase 5.** The closest label decides, CSV headers count as labels, and
   words after a value can count. See the update in ADR-002.
8. **Where truth data lives.** There is no bench/truth/. The correct answers are stored with each
   sample in bench/v1 and bench/v2.
9. **Action Dockerfile.** It is Dockerfile.action at the top level, because GitHub builds from the
   Dockerfile's own folder and it needs the source code.
10. **More commands.** `veilo` alone shows an intro. Added: `logs`, `demo`, `types`, `init`, `doctor`,
    `serve`, `--version`, short options, `--quiet`, and `veilo scan -` for piped text. The report
    format can come from the `--out` file name.
