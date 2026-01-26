#!/usr/bin/env python3
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Create the PostGIS schema for site images.

This script creates the database schema by reading and executing schema.sql.
It uses PostgreSQLClient with Microsoft Entra ID authentication.

Usage:
    python create_schema.py
"""

import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

# Add mcp_app package to path (same approach as conftest.py)
SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_SRC = SCRIPT_DIR.parent.parent / "src"
if PACKAGE_SRC not in [Path(p) for p in sys.path]:
    sys.path.insert(0, str(PACKAGE_SRC))

from mcp_app.services.postgres_client import PostgreSQLClient  # noqa: E402

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)

# Load environment variables from .env file in script directory
env_file = Path(__file__).parent / '.env'
if env_file.exists():
    load_dotenv(env_file)


def verify_table_created(client: PostgreSQLClient) -> None:
    """Verify that the site_images table was created successfully.

    Args:
        client: PostgreSQL client instance

    Raises:
        SystemExit: If table verification fails
    """
    result = client.execute_query(
        "SELECT table_name FROM information_schema.tables WHERE table_name = 'site_images'",
        fetch_one=True
    )

    if not result:
        logger.error("✗ Table 'site_images' was not created")
        sys.exit(1)

    logger.info("✓ Verified: Table 'site_images' exists")

    # Show column info
    columns = client.execute_query(
        """
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'site_images'
        ORDER BY ordinal_position
        """
    )

    logger.info("✓ Table has %d columns:", len(columns))
    for col in columns:
        nullable = 'NULL' if col['is_nullable'] == 'YES' else 'NOT NULL'
        logger.info(
            "  - %s: %s (%s)",
            col['column_name'],
            col['data_type'],
            nullable
        )


def main():
    """Create database schema from schema.sql file."""
    schema_file = Path(__file__).parent / "schema.sql"

    if not schema_file.exists():
        logger.error(f"Schema file not found: {schema_file}")
        sys.exit(1)

    try:
        # Read schema SQL
        logger.info(f"Reading schema from: {schema_file}")
        with open(schema_file, 'r', encoding='utf-8') as f:
            schema_sql = f.read()

        # Create client and connect
        logger.info("Connecting to PostgreSQL database...")
        client = PostgreSQLClient.from_environment()

        with client:
            logger.info("Database connection established")
            logger.info("Creating schema...")

            # Execute the entire schema file as one statement
            # This handles multi-line functions, triggers, and comments correctly
            try:
                client.execute_write(schema_sql, commit=True)
                logger.info("Schema executed successfully")
            except Exception as e:
                error_msg = str(e).lower()
                if "already exists" in error_msg:
                    logger.info("Schema objects already exist (this is OK)")
                else:
                    logger.error(f"Error executing schema: {e}")
                    raise

            logger.info("Schema creation completed successfully!")

            # Verify table was created
            verify_table_created(client)

    except FileNotFoundError:
        logger.error(f"Schema file not found: {schema_file}")
        sys.exit(1)
    except Exception as e:
        logger.exception(f"Failed to create schema: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
