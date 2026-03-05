"""Umbra client __main__ — run with ``python -m umbra.client``."""

import anyio

from umbra.client.daemon import main

anyio.run(main)
