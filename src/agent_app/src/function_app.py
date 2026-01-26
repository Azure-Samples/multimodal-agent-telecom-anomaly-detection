# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure Function App - Main entry point with optional debug attach.

Sets up conditional debugpy listening if ENABLE_DEBUGPY=1 is present in the
environment. DEBUGPY_PORT can override the default port (defaults to 9091).
This avoids using languageWorkers__python__arguments which was causing
startup timeouts and version/env conflicts.
"""

import logging
import os

if os.getenv("ENABLE_DEBUGPY") == "1":
    try:
        import debugpy
        port = int(os.getenv("DEBUGPY_PORT", "9091"))
        host = os.getenv("DEBUGPY_HOST", "127.0.0.1")
        logging.getLogger(__name__).info(
            f"[debug] Starting debugpy listener on {host}:{port}"
        )
        debugpy.listen((host, port))
        # Do NOT wait-for-client to avoid worker timeout; attach is optional.
    except Exception as e:
        logging.getLogger(__name__).warning(f"Failed to start debugpy: {e}")

from agent_app.app import initialize_app

# Initialize the application after optional debug initialization
app = initialize_app()
