#!/bin/sh
# Try the GitHub Action on this computer, without pushing anything.
#
# Makes a throwaway repository from demo-repo. Its main branch has no leaks, and a feature branch
# adds them, like a pull request would. Then it runs the real action container on that branch.
set -eu
cd "$(dirname "$0")/.."
root=$(pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "Building the action image..."
docker build -q -f Dockerfile.action -t veilo-action:local . > /dev/null

g() { git -C "$work/origin" -c user.name=demo -c user.email=demo@example.com "$@"; }
mkdir "$work/origin"
g init -q -b main
cp demo-repo/README.md "$work/origin/"
g add -A
g commit -q --no-gpg-sign -m "Start"
g checkout -q -b feature
cp -R demo-repo/. "$work/origin/"
g add -A
g commit -q --no-gpg-sign -m "Add the clinic app"
git clone -q --branch feature "$work/origin" "$work/checkout"

mkdir "$work/github"
touch "$work/github/output" "$work/github/summary.md"
code=0
docker run --rm \
    -v "$work/checkout:/github/workspace:z" -v "$work/github:/github/files:z" -w /github/workspace \
    -e GITHUB_WORKSPACE=/github/workspace -e GITHUB_BASE_REF=main \
    -e GITHUB_OUTPUT=/github/files/output -e GITHUB_STEP_SUMMARY=/github/files/summary.md \
    -e VEILO_PATHS="${VEILO_PATHS:-.}" -e VEILO_THRESHOLD="${VEILO_THRESHOLD:-0.5}" \
    -e VEILO_FAIL_ON="${VEILO_FAIL_ON:-error}" -e VEILO_DIFF_ONLY=true \
    veilo-action:local || code=$?

echo
echo "--- Job summary ---"
cat "$work/github/summary.md"
mkdir -p "$root/out"
cp "$work/checkout/veilo.sarif" "$root/out/action-demo.sarif"
echo "--- Exit code: $code (1 means the pull request is blocked) ---"
# The container writes as root, so let a container clean up what it made.
docker run --rm -v "$work/checkout:/w:z" --entrypoint rm veilo-action:local -f /w/veilo.sarif
exit "$code"
