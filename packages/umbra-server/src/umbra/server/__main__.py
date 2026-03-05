"""Umbra server __main__ — run with ``python -m umbra.server``."""

import anyio

from umbra.server.daemon import main

anyio.run(main)
