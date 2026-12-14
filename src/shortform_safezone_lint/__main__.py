"""Allow running the CLI via `python -m shortform_safezone_lint`."""

import sys

from shortform_safezone_lint.cli import main

if __name__ == "__main__":
    sys.exit(main())
