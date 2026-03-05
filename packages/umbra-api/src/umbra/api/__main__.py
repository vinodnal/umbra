"""umbra-api __main__."""

import anyio

from umbra.api.app import main

anyio.run(main)
