#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 tools/publication.py --check
python3 tools/build_docs.py
python3 tools/build_construction_regulations.py

git ls-files --error-unmatch -- docs/country-review-register.md docs/verification-log.md docs/errata.md \
  research/docs/country-review-register.md research/docs/construction-regulations/senegal.md >/dev/null
git diff --exit-code -- README.md data/ docs/ research/README.md research/data/manifest.json research/docs/
