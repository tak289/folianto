"""Allow ``python -m folianto``."""

from folianto.cli import main

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
