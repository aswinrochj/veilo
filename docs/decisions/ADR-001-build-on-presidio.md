# ADR-001: Build on Microsoft Presidio

- Status: accepted
- Date: 2026-12-23

## Context

Veilo must find seven types of Indian ID in free text, score how sure it is, and use nearby words
("aadhaar", "order_id") to raise or lower that score. We could write this from scratch, use only
regular expressions, or build on an existing framework.

## Decision

Build on Presidio, an open-source PII framework. We write our own recognizers for the Indian
entities and use Presidio for running them and for boosting scores from context words. Checksums
come from python-stdnum.

## Why

- Presidio already handles pattern matching, scoring and context words.
- It is easy to extend: each ID type is one small recognizer class that can be tested alone.
- Stock Presidio gives us a fair baseline, so the benchmark can show whether our work helps.

## Alternatives considered

- **Regex only:** simple and fast, but has no scoring, so 12-digit order IDs look like Aadhaar.
- **Our own framework:** full control, but we would rebuild what Presidio already does.
- **LLM or paid API:** out of scope, and it would send personal data to another service.

## Consequences

- Presidio and spaCy are large dependencies, which means slower start-up and bigger Docker images.
- Presidio boosts scores for context words but has no built-in way to lower them, so negative
  context is our own code.
- Presidio upgrades can change scores. We lock versions and re-run the benchmark after upgrades.

## To confirm in Phase 1

The points about Presidio's behaviour come from general knowledge of the library. Check them
against the installed version and correct this ADR if any are wrong.
