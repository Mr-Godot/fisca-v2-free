"""Allow ``python -m fisca_free``."""

import sys

from fisca_free.cli import main

if __name__ == "__main__":
    sys.exit(main())
