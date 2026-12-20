import sys
from pathlib import Path

# `python -m pytest` from the repository root already has it on sys.path; plain `pytest` may not
REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
