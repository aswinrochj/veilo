#!/bin/sh
# Runs inside the action's container. Any failure here fails the job (see ADR-003).
set -eu

# The checkout belongs to another user, and git refuses to read it unless we allow it.
git config --global --add safe.directory "$GITHUB_WORKSPACE"

sarif="veilo.sarif"
echo "sarif=$sarif" >> "$GITHUB_OUTPUT"

set -f # split the paths on spaces, but do not expand wildcards
# shellcheck disable=SC2086
set -- $VEILO_PATHS
set +f

if [ "$VEILO_DIFF_ONLY" = "true" ] && [ -n "${GITHUB_BASE_REF:-}" ]; then
    set -- "$@" --diff "origin/$GITHUB_BASE_REF...HEAD"
fi

exec veilo scan "$@" --threshold "$VEILO_THRESHOLD" --fail-on "$VEILO_FAIL_ON" \
    --format sarif --out "$sarif" --github
