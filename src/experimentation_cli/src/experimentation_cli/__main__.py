# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Module entrypoint for `python -m experimentation_cli`.

Delegates to the CLI group's main function defined in `cli.py`.
"""

from __future__ import annotations

from .cli import main


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
