from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from easy_agent import run_cli


if __name__ == "__main__":
    raise SystemExit(run_cli())
