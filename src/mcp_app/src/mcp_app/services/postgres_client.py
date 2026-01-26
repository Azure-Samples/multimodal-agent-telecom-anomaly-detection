# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Lightweight PostgreSQL client for database operations.

This module provides a simple, focused client for PostgreSQL connectivity
and query execution. Implementation-specific business logic (e.g., spatial
queries, image record management) should be built in separate service layers.

Supports both traditional username/password authentication and Microsoft Entra ID
(formerly Azure AD) passwordless authentication for Azure Database for PostgreSQL.
"""

from __future__ import annotations

import logging
import os
import urllib.parse
from typing import Any

import psycopg2
import psycopg2.extras
from azure.identity import DefaultAzureCredential
from azure.core.credentials import AccessToken


logger = logging.getLogger(__name__)


class PostgreSQLClient:
    """PostgreSQL database client with connection management and query execution.

    This client provides low-level database connectivity and query execution.
    It does not contain business logic - that should be implemented in
    service layers that use this client.

    Environment Variables (for from_environment method):
        DB_HOST: Database host (default: localhost)
        DB_PORT: Database port (default: 5432)
        DB_NAME: Database name (default: site-gis)
        DB_USER: Database user (default: postgres)
        DB_PASSWORD: Database password (default: postgres)
        DB_USE_ENTRA_AUTH: Use Microsoft Entra ID auth (default: false)

    Example:
        Basic usage with context manager:

        >>> with PostgreSQLClient() as client:
        ...     results = client.execute_query(
        ...         "SELECT * FROM users WHERE id = %s",
        ...         (user_id,),
        ...         fetch_one=True
        ...     )

        Manual connection management:

        >>> client = PostgreSQLClient(host="localhost", database="mydb")
        >>> client.connect()
        >>> try:
        ...     results = client.execute_query("SELECT COUNT(*) FROM users")
        ... finally:
        ...     client.disconnect()

        Using from_environment:

        >>> client = PostgreSQLClient.from_environment()
        >>> with client:
        ...     results = client.execute_query("SELECT * FROM users")

        Using Microsoft Entra ID authentication:

        >>> client = PostgreSQLClient(
        ...     host="<my-postgres-resource>.postgres.database.azure.com",
        ...     database="mydb",
        ...     user="<user-id>",
        ...     use_entra_auth=True
        ... )
        >>> with client:
        ...     results = client.execute_query("SELECT * FROM users")
    """

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        database: str | None = None,
        user: str | None = None,
        password: str | None = None,
        use_entra_auth: bool | None = None,
    ):
        """Initialize PostgreSQL client with connection parameters.

        Args:
            host: Database host. Defaults to DB_HOST env var or 'localhost'.
            port: Database port. Defaults to DB_PORT env var or 5432.
            database: Database name. Defaults to DB_NAME env var or 'site-gis'.
            user: Database user. For Entra auth, use just the username (not full email).
                  Defaults to DB_USER env var or 'postgres'.
            password: Database password. Ignored if use_entra_auth=True.
                      Defaults to DB_PASSWORD env var or 'postgres'.
            use_entra_auth: If True, use Microsoft Entra ID passwordless authentication.
                           Defaults to DB_USE_ENTRA_AUTH env var or False.
        """
        self.config = {
            "host": host or os.getenv("DB_HOST", "localhost"),
            "port": port or int(os.getenv("DB_PORT", "5432")),
            "database": database or os.getenv("DB_NAME", "site-gis"),
            "user": user or os.getenv("DB_USER", "postgres"),
        }

        # Determine authentication method
        if use_entra_auth is None:
            use_entra_auth_str = os.getenv("DB_USE_ENTRA_AUTH", "false").lower()
            self.use_entra_auth = use_entra_auth_str in ("true", "1", "yes")
        else:
            self.use_entra_auth = use_entra_auth

        # Only set password if NOT using Entra auth
        if not self.use_entra_auth:
            self.config["password"] = password or os.getenv("DB_PASSWORD", None)
            if not self.config["password"]:
                raise ValueError(
                    "Database password must be provided when not using Entra authentication."
                )

        self._connection: psycopg2.extensions.connection | None = None
        self._cursor: psycopg2.extras.RealDictCursor | None = None
        self._credential: DefaultAzureCredential | None = None
        self._current_token: AccessToken | None = None

        logger.info(
            "PostgreSQLClient initialized for database '%s' at %s:%s (Entra auth: %s)",
            self.config["database"],
            self.config["host"],
            self.config["port"],
            self.use_entra_auth,
        )

    @classmethod
    def from_environment(
        cls,
        host_key: str = "DB_HOST",
        port_key: str = "DB_PORT",
        database_key: str = "DB_NAME",
        user_key: str = "DB_USER",
        password_key: str = "DB_PASSWORD",
        use_entra_auth_key: str = "DB_USE_ENTRA_AUTH",
    ) -> PostgreSQLClient:
        """Create a PostgreSQLClient from environment variables.

        This method reads database connection parameters from environment variables,
        providing a consistent pattern similar to LLMRequestManager.from_environment().
        All parameters have sensible defaults for local development.

        Args:
            host_key: Environment variable name for host. Defaults to "DB_HOST".
            port_key: Environment variable name for port. Defaults to "DB_PORT".
            database_key: Environment variable name for database. Defaults to "DB_NAME".
            user_key: Environment variable name for user. Defaults to "DB_USER".
            password_key: Environment variable name for password. Defaults to "DB_PASSWORD".
            use_entra_auth_key: Environment variable name for Entra auth flag.
                               Defaults to "DB_USE_ENTRA_AUTH".

        Returns:
            Initialized PostgreSQLClient instance.

        Example:
            >>> # Standard usage with default environment variables
            >>> client = PostgreSQLClient.from_environment()
            >>>
            >>> # Custom environment variable names
            >>> client = PostgreSQLClient.from_environment(
            ...     host_key="CUSTOM_DB_HOST",
            ...     database_key="CUSTOM_DB_NAME"
            ... )
            >>>
            >>> # Use with context manager
            >>> with PostgreSQLClient.from_environment() as client:
            ...     results = client.execute_query("SELECT * FROM users")

        Note:
            Unlike LLMRequestManager, this method does not require all environment
            variables to be set - it will use sensible defaults (localhost:5432,
            site-gis database, postgres user) suitable for local development.
        """
        host = os.getenv(host_key, "localhost")
        port_str = os.getenv(port_key, "5432")
        database = os.getenv(database_key, "site-gis")
        user = os.getenv(user_key, "postgres")
        password = os.getenv(password_key, "postgres")
        use_entra_auth_str = os.getenv(use_entra_auth_key, "true").lower()
        use_entra_auth = use_entra_auth_str == "true"

        try:
            port = int(port_str)
        except ValueError:
            logger.warning(
                "Invalid port value '%s' in environment variable %s, using default 5432",
                port_str,
                port_key
            )
            port = 5432

        logger.debug(
            "Creating PostgreSQLClient from environment: host=%s, port=%s, database=%s, user=%s, entra_auth=%s",
            host,
            port,
            database,
            user,
            use_entra_auth
        )

        return cls(
            host=host,
            port=port,
            database=database,
            user=user,
            password=password,
            use_entra_auth=use_entra_auth
        )

    def connect(self) -> None:
        """Establish database connection.

        For Microsoft Entra ID authentication, obtains an access token using
        DefaultAzureCredential and uses it as the password.

        Raises:
            psycopg2.DatabaseError: If connection fails.
        """
        if self._connection is not None:
            logger.warning("Connection already established, skipping connect()")
            return

        try:
            # If using Entra auth, get access token
            if self.use_entra_auth:
                if self._credential is None:
                    self._credential = DefaultAzureCredential()

                # Azure Database for PostgreSQL scope
                self._current_token = self._credential.get_token(
                    "https://ossrdbms-aad.database.windows.net/.default"
                )

                # Build connection config with token as password
                # URL encode the username and password for connection string
                encoded_user = urllib.parse.quote(self.config["user"])
                encoded_password = urllib.parse.quote(self._current_token.token)

                # Azure PostgreSQL requires connection string format with SSL
                # Using connection string instead of kwargs often works better with Azure
                connection_string = (
                    f"postgresql://{encoded_user}:{encoded_password}"
                    f"@{self.config['host']}:{self.config['port']}"
                    f"/{self.config['database']}?sslmode=require"
                )

                logger.info(
                    "Connecting with Microsoft Entra ID authentication to '%s' at %s:%s (user: %s)",
                    self.config["database"],
                    self.config["host"],
                    self.config["port"],
                    self.config["user"],  # Log original username, not encoded
                )
                logger.debug(f"Token length: {len(self._current_token.token)} chars")

                self._connection = psycopg2.connect(connection_string)
                logger.info("Successfully connected to PostgreSQL database")
            else:
                connection_config = self.config.copy()

                connection_config["sslmode"] = "require"
                logger.info(
                    "Connecting with username/password to Azure PostgreSQL at '%s':%s",
                    connection_config["host"],
                    connection_config["port"],
                )

                self._connection = psycopg2.connect(**connection_config)
                logger.info("Successfully connected to PostgreSQL database")

        except psycopg2.DatabaseError:
            logger.exception("Failed to connect to PostgreSQL database")
            raise

    def disconnect(self) -> None:
        """Close database connection and cleanup resources."""
        if self._cursor is not None:
            try:
                self._cursor.close()
                self._cursor = None
            except Exception as exc:  # pragma: no cover
                logger.warning("Error closing cursor: %s", exc)

        if self._connection is not None:
            try:
                self._connection.close()
                self._connection = None
                logger.info("Disconnected from PostgreSQL database")
            except Exception as exc:  # pragma: no cover
                logger.warning("Error closing connection: %s", exc)

    def __enter__(self) -> PostgreSQLClient:
        """Context manager entry - establish connection."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit - ensure connection cleanup."""
        self.disconnect()

    def execute_query(
        self,
        query: str,
        params: tuple[Any, ...] | None = None,
        fetch_one: bool = False,
    ) -> list[dict[str, Any]] | dict[str, Any] | None:
        """Execute a parameterized query and return results as dictionaries.

        Args:
            query: SQL query string with %s placeholders for parameters.
            params: Query parameters tuple. Defaults to None.
            fetch_one: If True, return single result dict; if False, return list of dicts.

        Returns:
            - If fetch_one=True: Single dict or None if no results.
            - If fetch_one=False: List of dicts (empty list if no results).

        Raises:
            RuntimeError: If connection not established.
            psycopg2.DatabaseError: If query execution fails.

        Example:
            >>> client.execute_query(
            ...     "SELECT * FROM users WHERE age > %s",
            ...     (18,)
            ... )
            [{'id': 1, 'name': 'Alice', 'age': 25}, ...]

            >>> client.execute_query(
            ...     "SELECT * FROM users WHERE id = %s",
            ...     (42,),
            ...     fetch_one=True
            ... )
            {'id': 42, 'name': 'Bob', 'age': 30}
        """
        if self._connection is None:
            raise RuntimeError(
                "Database connection not established. Call connect() first or use context manager."
            )

        cursor = None
        try:
            cursor = self._connection.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cursor.execute(query, params)

            if fetch_one:
                result = cursor.fetchone()
                return dict(result) if result else None
            else:
                results = cursor.fetchall()
                return [dict(row) for row in results]

        except psycopg2.DatabaseError:
            logger.exception("Query execution failed: %s", query)
            raise
        finally:
            if cursor is not None:
                cursor.close()

    def execute_write(
        self,
        query: str,
        params: tuple[Any, ...] | None = None,
        commit: bool = True,
    ) -> int:
        """Execute a write operation (INSERT, UPDATE, DELETE) and return affected rows.

        Args:
            query: SQL query string with %s placeholders for parameters.
            params: Query parameters tuple. Defaults to None.
            commit: If True, commit transaction immediately. Defaults to True.

        Returns:
            Number of rows affected by the operation.

        Raises:
            RuntimeError: If connection not established.
            psycopg2.DatabaseError: If query execution fails.

        Example:
            >>> client.execute_write(
            ...     "INSERT INTO users (name, age) VALUES (%s, %s)",
            ...     ("Alice", 25)
            ... )
            1

            >>> client.execute_write(
            ...     "DELETE FROM users WHERE age < %s",
            ...     (18,)
            ... )
            5
        """
        if self._connection is None:
            raise RuntimeError(
                "Database connection not established. Call connect() first or use context manager."
            )

        cursor = None
        try:
            cursor = self._connection.cursor()
            cursor.execute(query, params)
            affected_rows = cursor.rowcount

            if commit:
                self._connection.commit()

            return affected_rows

        except psycopg2.DatabaseError:
            logger.exception("Write operation failed: %s", query)
            if commit:
                self._connection.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()

    def execute_many(
        self,
        query: str,
        params_list: list[tuple[Any, ...]],
        commit: bool = True,
    ) -> int:
        """Execute a query multiple times with different parameters (batch operation).

        Args:
            query: SQL query string with %s placeholders for parameters.
            params_list: List of parameter tuples to execute.
            commit: If True, commit transaction immediately. Defaults to True.

        Returns:
            Number of rows affected by all operations combined.

        Raises:
            RuntimeError: If connection not established.
            psycopg2.DatabaseError: If query execution fails.

        Example:
            >>> client.execute_many(
            ...     "INSERT INTO users (name, age) VALUES (%s, %s)",
            ...     [("Alice", 25), ("Bob", 30), ("Charlie", 35)]
            ... )
            3
        """
        if self._connection is None:
            raise RuntimeError(
                "Database connection not established. Call connect() first or use context manager."
            )

        cursor = None
        try:
            cursor = self._connection.cursor()
            cursor.executemany(query, params_list)
            affected_rows = cursor.rowcount

            if commit:
                self._connection.commit()

            return affected_rows

        except psycopg2.DatabaseError:
            logger.exception("Batch operation failed: %s", query)
            if commit:
                self._connection.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()

    def begin_transaction(self) -> None:
        """Begin an explicit transaction.

        Raises:
            RuntimeError: If connection not established.

        Note:
            Transactions are automatically started with the first query.
            This method is provided for explicit transaction control.
        """
        if self._connection is None:
            raise RuntimeError(
                "Database connection not established. Call connect() first or use context manager."
            )
        # psycopg2 automatically starts transactions, but we can explicitly begin
        if self._connection.autocommit:
            self._connection.autocommit = False

    def commit(self) -> None:
        """Commit the current transaction.

        Raises:
            RuntimeError: If connection not established.
        """
        if self._connection is None:
            raise RuntimeError(
                "Database connection not established. Call connect() first or use context manager."
            )
        self._connection.commit()

    def rollback(self) -> None:
        """Rollback the current transaction.

        Raises:
            RuntimeError: If connection not established.
        """
        if self._connection is None:
            raise RuntimeError(
                "Database connection not established. Call connect() first or use context manager."
            )
        self._connection.rollback()

    @property
    def is_connected(self) -> bool:
        """Check if database connection is active.

        Returns:
            True if connected, False otherwise.
        """
        return self._connection is not None and not self._connection.closed


__all__ = ["PostgreSQLClient"]
