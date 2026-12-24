# Security

## Report a problem

Please report security problems privately, with **Report a vulnerability** in this repository's
Security tab. Do not open a public issue. Never include real personal data.

Examples of what to report: a raw value appearing in a report or log, a way for a file name or a pull
request to run commands, or a redacted value that can be recovered.

## What Veilo does not protect against

- **People hiding a leak on purpose.** Anyone who can edit the code can add `veilo: ignore` or change
  `.veiloignore`. Veilo counts what was suppressed, but a reviewer has to look.
- **Exposing the API to the internet.** It has no login, and its rate limit is kept in memory.
- **Missed values.** A clean report does not prove that no personal data is present.

## Versions

Only the latest release gets fixes.
