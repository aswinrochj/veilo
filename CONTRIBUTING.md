# Contributing to Veilo

Thank you for helping. The most useful thing you can send is an example Veilo gets wrong.

**Never put real personal data in an issue, a test or a commit.** Change the digits, or make up a
value of the same type. `veilo.synthetic` creates IDs with valid checksums.

## Report a wrong result

Open an issue and choose "Missed or wrong detection". Keep the words around the value, because they
decide the score.

## Set up

Needs Python 3.12 or newer.

```bash
git clone https://github.com/aswinrochj/veilo && cd veilo
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock -e .
pytest
```

## Before you open a pull request

```bash
ruff check . && ruff format --check .
mypy
pytest --cov=veilo
```

- Add a test for every change in behaviour.
- If you change detection rules, include the output of `veilo bench` from before and after.
- Tune rules on development data (`python -m bench.generate --seed 7 --out out/dev`), not on
  `bench/v2`. It is there to check wording the rules have not seen.
- `bench/v1` and `bench/v2` are frozen. New benchmark data goes in a new folder.

## Where things are

| Path | What it does |
|---|---|
| `src/veilo/recognizers/` | One file per type of ID |
| `src/veilo/context.py` | How nearby words change the score |
| `src/veilo/scanners/` | Files, git diffs, logs and databases |
| `src/veilo/redact/` | Mask, hash and fake |
| `src/veilo/report/` | JSON, SARIF, HTML and GitHub output |
| `action/` | The GitHub Action. `action/try-local.sh` runs it on your computer |
| `docs/decisions/` | Why things are the way they are |

To add a type of ID: add it to `Entity` in `models.py`, write a recognizer, list it in
`recognizers/__init__.py`, and add tests. mypy points out most other places that need it.
