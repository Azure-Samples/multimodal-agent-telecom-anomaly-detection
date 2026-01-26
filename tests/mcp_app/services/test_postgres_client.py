# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for PostgreSQL client.

These tests mock psycopg2 to avoid requiring an actual PostgreSQL database
during testing. They verify connection management, query execution, and
error handling.
"""

from unittest.mock import MagicMock, patch
import pytest
import psycopg2

from mcp_app.services.postgres_client import PostgreSQLClient


# Fixture to mock DefaultAzureCredential for tests using Entra auth
@pytest.fixture
def mock_azure_credential():
    """Mock Azure credential for Entra auth tests."""
    with patch("mcp_app.services.postgres_client.DefaultAzureCredential") as mock_cred:
        mock_token = MagicMock()
        mock_token.token = "mock_access_token_for_testing"
        mock_token.expires_on = 9999999999  # Far future

        mock_credential_instance = MagicMock()
        mock_credential_instance.get_token.return_value = mock_token
        mock_cred.return_value = mock_credential_instance

        yield mock_cred


class TestPostgreSQLClientInit:
    """Test PostgreSQLClient initialization."""

    def test_init_with_all_parameters(self):
        """Test initialization with all parameters provided."""
        client = PostgreSQLClient(
            host="testhost",
            port=5433,
            database="testdb",
            user="testuser",
            password="testpass"
        )

        assert client.config["host"] == "testhost"
        assert client.config["port"] == 5433
        assert client.config["database"] == "testdb"
        assert client.config["user"] == "testuser"
        assert client.config["password"] == "testpass"
        assert client._connection is None
        assert client._cursor is None

    def test_init_with_defaults(self):
        """Test initialization uses environment defaults."""
        with patch.dict("os.environ", {}, clear=True):
            # Without password and with default (false) Entra auth, should raise error
            with pytest.raises(ValueError, match="Database password must be provided"):
                PostgreSQLClient()

    def test_init_with_password(self):
        """Test initialization with password provided."""
        client = PostgreSQLClient(password="testpass")

        assert client.config["host"] == "localhost"
        assert client.config["port"] == 5432
        assert client.config["database"] == "site-gis"
        assert client.config["user"] == "postgres"
        assert client.config["password"] == "testpass"
        assert not client.use_entra_auth

    def test_init_with_environment_variables(self):
        """Test initialization from environment variables."""
        with patch.dict("os.environ", {
            "DB_HOST": "envhost",
            "DB_PORT": "5555",
            "DB_NAME": "envdb",
            "DB_USER": "envuser",
            "DB_PASSWORD": "envpass"
        }):
            client = PostgreSQLClient()

            assert client.config["host"] == "envhost"
            assert client.config["port"] == 5555
            assert client.config["database"] == "envdb"
            assert client.config["user"] == "envuser"
            assert client.config["password"] == "envpass"

    def test_init_parameters_override_environment(self):
        """Test explicit parameters override environment variables."""
        with patch.dict("os.environ", {
            "DB_HOST": "envhost",
            "DB_PORT": "5555"
        }):
            client = PostgreSQLClient(
                host="paramhost",
                port=6666,
                password="testpass"
            )

            assert client.config["host"] == "paramhost"
            assert client.config["port"] == 6666


class TestPostgreSQLClientFromEnvironment:
    """Test PostgreSQLClient.from_environment() factory method."""

    def test_from_environment_with_all_vars_set(self):
        """Test from_environment with all environment variables set."""
        with patch.dict("os.environ", {
            "DB_HOST": "envhost",
            "DB_PORT": "5555",
            "DB_NAME": "envdb",
            "DB_USER": "envuser",
            "DB_PASSWORD": "envpass",
            "DB_USE_ENTRA_AUTH": "false"
        }):
            client = PostgreSQLClient.from_environment()

            assert client.config["host"] == "envhost"
            assert client.config["port"] == 5555
            assert client.config["database"] == "envdb"
            assert client.config["user"] == "envuser"
            assert client.config["password"] == "envpass"
            assert not client.use_entra_auth

    def test_from_environment_with_defaults(self):
        """Test from_environment uses defaults when vars not set."""
        with patch.dict("os.environ", {}, clear=True):
            client = PostgreSQLClient.from_environment()

            assert client.config["host"] == "localhost"
            assert client.config["port"] == 5432
            assert client.config["database"] == "site-gis"
            assert client.config["user"] == "postgres"
            # from_environment defaults to Entra auth = true when env var not set,
            # so password won't be in config
            assert client.use_entra_auth
            assert "password" not in client.config

    def test_from_environment_with_custom_keys(self):
        """Test from_environment with custom environment variable names."""
        with patch.dict("os.environ", {
            "CUSTOM_HOST": "customhost",
            "CUSTOM_PORT": "7777",
            "CUSTOM_DB": "customdb"
        }):
            client = PostgreSQLClient.from_environment(
                host_key="CUSTOM_HOST",
                port_key="CUSTOM_PORT",
                database_key="CUSTOM_DB"
            )

            assert client.config["host"] == "customhost"
            assert client.config["port"] == 7777
            assert client.config["database"] == "customdb"

    def test_from_environment_with_invalid_port(self):
        """Test from_environment handles invalid port gracefully."""
        with patch.dict("os.environ", {"DB_PORT": "not_a_number"}):
            client = PostgreSQLClient.from_environment()

            # Should fall back to default port 5432
            assert client.config["port"] == 5432


class TestPostgreSQLClientConnection:
    """Test connection management."""

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_connect_success(self, mock_connect):
        """Test successful connection."""
        mock_conn = MagicMock()
        mock_conn.closed = False  # Set closed attribute for is_connected check
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(host="testhost", database="testdb", password="testpass")
        client.connect()

        mock_connect.assert_called_once_with(
            host="testhost",
            port=5432,
            database="testdb",
            user="postgres",
            password="testpass",
            sslmode="require"
        )
        assert client._connection is mock_conn
        assert client.is_connected

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_connect_already_connected(self, mock_connect, mock_azure_credential):
        """Test connect when already connected."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        # Try to connect again
        client.connect()

        # Should only connect once
        assert mock_connect.call_count == 1

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_connect_failure(self, mock_connect, mock_azure_credential):
        """Test connection failure raises exception."""
        mock_connect.side_effect = psycopg2.DatabaseError("Connection failed")

        client = PostgreSQLClient(use_entra_auth=True)

        with pytest.raises(psycopg2.DatabaseError):
            client.connect()

        assert client._connection is None
        assert not client.is_connected

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_disconnect(self, mock_connect, mock_azure_credential):
        """Test disconnect closes connection."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()
        client.disconnect()

        mock_conn.close.assert_called_once()
        assert client._connection is None
        assert not client.is_connected

    def test_disconnect_when_not_connected(self):
        """Test disconnect when not connected."""
        client = PostgreSQLClient(use_entra_auth=True)
        client.disconnect()  # Should not raise exception

        assert client._connection is None

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_context_manager(self, mock_connect, mock_azure_credential):
        """Test context manager connects and disconnects."""
        mock_conn = MagicMock()
        mock_conn.closed = False  # Set closed attribute for is_connected check
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)

        with client:
            assert client._connection is mock_conn
            assert client.is_connected

        mock_conn.close.assert_called_once()
        assert client._connection is None

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_context_manager_with_exception(self, mock_connect, mock_azure_credential):
        """Test context manager disconnects even on exception."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)

        with pytest.raises(ValueError):
            with client:
                raise ValueError("Test error")

        mock_conn.close.assert_called_once()


class TestPostgreSQLClientExecuteQuery:
    """Test query execution."""

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_query_fetch_all(self, mock_connect, mock_azure_credential):
        """Test execute_query returns all results."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        # Mock RealDictCursor results
        mock_cursor.fetchall.return_value = [
            {"id": 1, "name": "Alice"},
            {"id": 2, "name": "Bob"}
        ]

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        results = client.execute_query(
            "SELECT * FROM users WHERE age > %s",
            (18,)
        )

        mock_cursor.execute.assert_called_once_with(
            "SELECT * FROM users WHERE age > %s",
            (18,)
        )
        assert len(results) == 2
        assert results[0]["name"] == "Alice"
        assert results[1]["name"] == "Bob"
        mock_cursor.close.assert_called_once()

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_query_fetch_one(self, mock_connect, mock_azure_credential):
        """Test execute_query with fetch_one returns single result."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        mock_cursor.fetchone.return_value = {"id": 1, "name": "Alice"}

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        result = client.execute_query(
            "SELECT * FROM users WHERE id = %s",
            (1,),
            fetch_one=True
        )

        mock_cursor.execute.assert_called_once()
        assert result["id"] == 1
        assert result["name"] == "Alice"

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_query_fetch_one_no_results(self, mock_connect, mock_azure_credential):
        """Test execute_query with fetch_one returns None when no results."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        mock_cursor.fetchone.return_value = None

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        result = client.execute_query(
            "SELECT * FROM users WHERE id = %s",
            (999,),
            fetch_one=True
        )

        assert result is None

    def test_execute_query_not_connected(self):
        """Test execute_query raises error when not connected."""
        client = PostgreSQLClient(use_entra_auth=True)

        with pytest.raises(RuntimeError, match="Database connection not established"):
            client.execute_query("SELECT 1")

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_query_database_error(self, mock_connect, mock_azure_credential):
        """Test execute_query handles database errors."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        mock_cursor.execute.side_effect = psycopg2.DatabaseError("Query failed")

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        with pytest.raises(psycopg2.DatabaseError):
            client.execute_query("SELECT * FROM nonexistent")

        # Cursor should still be closed
        mock_cursor.close.assert_called_once()


class TestPostgreSQLClientExecuteWrite:
    """Test write operations."""

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_write_insert(self, mock_connect, mock_azure_credential):
        """Test execute_write for INSERT operation."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 1
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        affected = client.execute_write(
            "INSERT INTO users (name, age) VALUES (%s, %s)",
            ("Alice", 25)
        )

        mock_cursor.execute.assert_called_once()
        mock_conn.commit.assert_called_once()
        assert affected == 1
        mock_cursor.close.assert_called_once()

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_write_delete(self, mock_connect, mock_azure_credential):
        """Test execute_write for DELETE operation."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 3
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        affected = client.execute_write(
            "DELETE FROM users WHERE age < %s",
            (18,)
        )

        assert affected == 3

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_write_no_commit(self, mock_connect, mock_azure_credential):
        """Test execute_write without auto-commit."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 1
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        affected = client.execute_write(
            "INSERT INTO users (name) VALUES (%s)",
            ("Bob",),
            commit=False
        )

        mock_cursor.execute.assert_called_once()
        mock_conn.commit.assert_not_called()
        assert affected == 1

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_write_error_rollback(self, mock_connect, mock_azure_credential):
        """Test execute_write rolls back on error."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        mock_cursor.execute.side_effect = psycopg2.DatabaseError("Write failed")

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        with pytest.raises(psycopg2.DatabaseError):
            client.execute_write("INSERT INTO users (name) VALUES (%s)", ("Alice",))

        mock_conn.rollback.assert_called_once()
        mock_cursor.close.assert_called_once()


class TestPostgreSQLClientExecuteMany:
    """Test batch operations."""

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_many_success(self, mock_connect, mock_azure_credential):
        """Test execute_many for batch insert."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 3
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        params_list = [
            ("Alice", 25),
            ("Bob", 30),
            ("Charlie", 35)
        ]

        affected = client.execute_many(
            "INSERT INTO users (name, age) VALUES (%s, %s)",
            params_list
        )

        mock_cursor.executemany.assert_called_once_with(
            "INSERT INTO users (name, age) VALUES (%s, %s)",
            params_list
        )
        mock_conn.commit.assert_called_once()
        assert affected == 3

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_execute_many_no_commit(self, mock_connect, mock_azure_credential):
        """Test execute_many without auto-commit."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 2
        mock_connect.return_value = mock_conn
        mock_conn.cursor.return_value = mock_cursor

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        affected = client.execute_many(
            "INSERT INTO users (name) VALUES (%s)",
            [("Alice",), ("Bob",)],
            commit=False
        )

        mock_conn.commit.assert_not_called()
        assert affected == 2


class TestPostgreSQLClientTransactions:
    """Test transaction management."""

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_begin_transaction(self, mock_connect, mock_azure_credential):
        """Test begin_transaction."""
        mock_conn = MagicMock()
        mock_conn.autocommit = True
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()
        client.begin_transaction()

        assert mock_conn.autocommit is False

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_commit(self, mock_connect, mock_azure_credential):
        """Test manual commit."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()
        client.commit()

        mock_conn.commit.assert_called_once()

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_rollback(self, mock_connect, mock_azure_credential):
        """Test manual rollback."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()
        client.rollback()

        mock_conn.rollback.assert_called_once()

    def test_transaction_not_connected(self):
        """Test transaction methods raise error when not connected."""
        client = PostgreSQLClient(use_entra_auth=True)

        with pytest.raises(RuntimeError):
            client.begin_transaction()

        with pytest.raises(RuntimeError):
            client.commit()

        with pytest.raises(RuntimeError):
            client.rollback()


class TestPostgreSQLClientIsConnected:
    """Test is_connected property."""

    def test_is_connected_false_initially(self):
        """Test is_connected is False before connection."""
        client = PostgreSQLClient(use_entra_auth=True)
        assert not client.is_connected

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_is_connected_true_after_connect(self, mock_connect, mock_azure_credential):
        """Test is_connected is True after successful connection."""
        mock_conn = MagicMock()
        mock_conn.closed = False
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()

        assert client.is_connected

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_is_connected_false_after_disconnect(self, mock_connect, mock_azure_credential):
        """Test is_connected is False after disconnect."""
        mock_conn = MagicMock()
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client.connect()
        client.disconnect()

        assert not client.is_connected

    @patch("mcp_app.services.postgres_client.psycopg2.connect")
    def test_is_connected_false_when_connection_closed(self, mock_connect, mock_azure_credential):
        """Test is_connected is False when connection is closed."""
        mock_conn = MagicMock()
        mock_conn.closed = True
        mock_connect.return_value = mock_conn

        client = PostgreSQLClient(use_entra_auth=True)
        client._connection = mock_conn

        assert not client.is_connected
