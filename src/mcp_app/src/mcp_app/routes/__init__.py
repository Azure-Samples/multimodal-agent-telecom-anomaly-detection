# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Routes package for organizing MCP tool blueprints."""

from .analyze_image_with_prompt_tool import bp as analyze_image_with_prompt_bp
from .anomaly_definition_retrieval_tool import bp as anomaly_rule_bp
from .cd_indexing_tool import bp as cd_indexing_bp
from .site_info_tool import bp as site_info_bp

__all__ = [
    "cd_indexing_bp",
    "site_info_bp",
    "anomaly_rule_bp",
    "analyze_image_with_prompt_bp"
]
