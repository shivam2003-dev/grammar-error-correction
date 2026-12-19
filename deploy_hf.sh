#!/usr/bin/env bash
# Publish the app to a Hugging Face Docker Space.
# Prerequisite: `hf auth login` (write token). Usage: ./deploy_hf.sh [space-name]
set -euo pipefail
cd "$(dirname "$0")"
NAME="${1:-grammar-error-correction}"
USER_NAME="$(hf auth whoami | sed -n 's/^user=\([^ ]*\).*/\1/p')"
SPACE="$USER_NAME/$NAME"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

hf repo create "$SPACE" --repo-type space --space-sdk docker --exist-ok >/dev/null
cp -R app.py gec templates static requirements.txt Dockerfile "$STAGE"/
find "$STAGE" -name __pycache__ -prune -exec rm -rf {} +
cat > "$STAGE/README.md" <<'META'
---
title: Grammar Error Correction
emoji: ✍️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

Grammar error detection and correction: spaCy rules + pretrained T5 + over-correction guard + ERRANT explanations.
Source: https://github.com/shivam2003-dev/grammar-error-correction
META
hf upload "$SPACE" "$STAGE" . --repo-type space --commit-message "Deploy grammar error correction app"
echo "Space: https://huggingface.co/spaces/$SPACE"
echo "App:   https://$(echo "$USER_NAME-$NAME" | tr "[:upper:]" "[:lower:]").hf.space"
