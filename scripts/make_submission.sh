#!/usr/bin/env bash
# Build GIZ2027_Pragun_Kathuria_ChVIII.zip: tracked files (minus .claude/, .githooks/) + report, slides, demo script, images.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
for f in docs/report.pdf docs/slides.pptx docs/demo-script.md docs/img; do [ -e "$f" ] || { echo "missing $f" >&2; exit 1; }; done
name=GIZ2027_Pragun_Kathuria_ChVIII
root=$PWD
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/$name/docs"
git archive HEAD | tar -x -C "$tmp/$name"
rm -rf "$tmp/$name/.claude" "$tmp/$name/.githooks" "$tmp/$name/CLAUDE.md" "$tmp/$name/docs/superpowers" "$tmp/$name/.superpowers"
cp -R docs/report.pdf docs/slides.pptx docs/demo-script.md docs/img "$tmp/$name/docs/"
rm -f "$root/$name.zip"
(cd "$tmp" && zip -qr "$root/$name.zip" "$name" -x '*.env' '*/.venv/*' '*.db' '*.pyc' '*/__pycache__/*' '*.DS_Store')
echo "built $name.zip"
