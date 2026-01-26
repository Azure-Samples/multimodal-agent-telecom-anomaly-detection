# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Constants for agent configuration and workflow management.

This module defines constants used throughout the agent application to avoid
magic strings and ensure consistency across the codebase.
"""


class AgentRole:
    """Standard agent role identifiers.

    These constants define the canonical role names used in agent configurations
    and workflow definitions. Use these instead of hardcoded strings to ensure
    consistency and enable refactoring.
    """

    DETECTOR = "detector"
    """Detector agent role - performs anomaly detection and generates reports."""

    REVIEWER = "reviewer"
    """Reviewer agent role - validates detector output and enforces policy."""


# Export all constants
__all__ = [
    "AgentRole",
]
