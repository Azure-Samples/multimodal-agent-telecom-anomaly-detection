# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure Function App - Main entry point with optional debug attach.

Supports conditional debugpy activation via ENABLE_DEBUGPY=1 environment var.
Adds a lightweight listener on DEBUGPY_PORT (default 9092). Does not block
startup with wait_for_client to prevent language worker timeouts.

"""
import logging
import os

if os.getenv("ENABLE_DEBUGPY") == "1":
    try:
        import debugpy
        port = int(os.getenv("DEBUGPY_PORT", "9092"))
        host = os.getenv("DEBUGPY_HOST", "127.0.0.1")
        logging.getLogger(__name__).info(
            f"[debug] Starting debugpy listener on {host}:{port}"
        )
        debugpy.listen((host, port))
    except Exception as e:
        logging.getLogger(__name__).warning(f"Failed to start debugpy: {e}")

from mcp_app.app import initialize_app

app = initialize_app()
