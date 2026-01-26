# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Logging configuration for structured JSON logging.

This module provides structured JSON logging configuration with correlation
tracking, enabling better observability in Application Insights and log
aggregation systems.
"""

import logging
import os
import sys
from typing import Any, Dict, Optional

from pythonjsonlogger import jsonlogger


class CorrelationJsonFormatter(jsonlogger.JsonFormatter):
    """Custom JSON formatter with correlation tracking.

    This formatter adds correlation context (operation_id, site_id, anomaly_id)
    to all log records, enabling distributed tracing and log correlation.

    Attributes:
        correlation_context: Thread-local context for correlation data.

    Example:
        >>> formatter = CorrelationJsonFormatter()
        >>> handler = logging.StreamHandler()
        >>> handler.setFormatter(formatter)
    """

    # Class-level correlation context (can be overridden with thread-local storage)
    _correlation_context: Dict[str, Any] = {}

    def add_fields(
        self,
        log_record: Dict[str, Any],
        record: logging.LogRecord,
        message_dict: Dict[str, Any]
    ) -> None:
        """Add custom fields to the JSON log record.

        Args:
            log_record: The dictionary that will be logged as JSON.
            record: The original LogRecord object.
            message_dict: Additional message dictionary.
        """
        super().add_fields(log_record, record, message_dict)

        # Add standard fields with ISO 8601 timestamp
        from datetime import datetime
        log_record['timestamp'] = datetime.fromtimestamp(record.created).isoformat() + 'Z'
        log_record['level'] = record.levelname
        log_record['logger'] = record.name
        log_record['module'] = record.module
        log_record['function'] = record.funcName
        log_record['line'] = record.lineno

        # Add correlation context
        for key, value in self._correlation_context.items():
            if value is not None:
                log_record[key] = value

        # Add exception info if present
        if record.exc_info:
            log_record['exception'] = self.formatException(record.exc_info)

    @classmethod
    def set_correlation_context(cls, **kwargs: Any) -> None:
        """Set correlation context for all subsequent log records.

        Args:
            **kwargs: Key-value pairs to add to correlation context
                (e.g., operation_id, site_id, anomaly_id, agent_role).

        Example:
            >>> CorrelationJsonFormatter.set_correlation_context(
            ...     operation_id="abc123",
            ...     site_id="12345"
            ... )
        """
        cls._correlation_context.update(kwargs)

    @classmethod
    def clear_correlation_context(cls) -> None:
        """Clear all correlation context.

        Example:
            >>> CorrelationJsonFormatter.clear_correlation_context()
        """
        cls._correlation_context.clear()

    @classmethod
    def get_correlation_context(cls) -> Dict[str, Any]:
        """Get current correlation context.

        Returns:
            Dictionary containing current correlation context.

        Example:
            >>> context = CorrelationJsonFormatter.get_correlation_context()
            >>> print(context.get('operation_id'))
        """
        return cls._correlation_context.copy()


def configure_logging(
    level: Optional[str] = None,
    use_json_format: bool = True
) -> None:
    """Configure application logging with structured JSON format.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
            Defaults to LOG_LEVEL environment variable or INFO.
        use_json_format: Whether to use JSON formatting. If False, uses
            standard text format. Defaults to True.

    Example:
        >>> configure_logging(level="INFO", use_json_format=True)
        >>> logger = logging.getLogger(__name__)
        >>> logger.info("Application started")
    """
    # Get log level from parameter or environment
    if level is None:
        level = os.getenv("LOG_LEVEL", "INFO").upper()

    log_level = getattr(logging, level, logging.INFO)

    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)

    # Set formatter
    if use_json_format:
        formatter = CorrelationJsonFormatter(
            fmt='%(timestamp)s %(level)s %(logger)s %(message)s'
        )
    else:
        formatter = logging.Formatter(
            fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Log configuration completion
    root_logger.info(
        f"Logging configured with level={level}, json_format={use_json_format}"
    )


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance with the specified name.

    Args:
        name: Logger name (typically __name__ of the module).

    Returns:
        Configured logger instance.

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Processing request")
    """
    return logging.getLogger(name)
