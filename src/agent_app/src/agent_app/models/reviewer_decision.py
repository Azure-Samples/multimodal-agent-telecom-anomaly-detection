# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Reviewer agent structured output models.

This module defines the structured output format for the reviewer agent's
decision-making process. The reviewer validates that the detector agent
completed all required workflow steps and adhered to the report-only policy.
"""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field, ConfigDict


class MissingStep(BaseModel):
    """Information about a missing or incomplete workflow step.

    Attributes:
        step: Name of the missing or incomplete step
        reason: Explanation of why the step is missing or incomplete
    """

    step: str = Field(
        description="Name of the missing or incomplete workflow step"
    )
    reason: str = Field(
        description="Explanation of why the step is missing or incomplete"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "step": "Report Summary",
                "reason": "Missing explicit no-notification statement"
            }
        }
    )


class ReviewerDecision(BaseModel):
    """Structured output from the reviewer agent.

    The reviewer validates detector output and returns either COMPLETE
    (all steps satisfied) or MISSING_STEPS (with specific issues to fix).

    Attributes:
        decision: Either "COMPLETE" or "MISSING_STEPS"
        missing_steps: List of missing/incomplete steps (required when decision is MISSING_STEPS)
    """

    decision: Literal["COMPLETE", "MISSING_STEPS"] = Field(
        description='Review decision: "COMPLETE" if all steps satisfied, "MISSING_STEPS" otherwise'
    )
    missing_steps: Optional[List[MissingStep]] = Field(
        default=None,
        description="List of missing or incomplete steps (required when decision is MISSING_STEPS)"
    )

    model_config = ConfigDict(
        extra="forbid",
        json_schema_mode="validation",  # Use validation mode for OpenAI compatibility
        json_schema_extra={
            # Required by Azure OpenAI structured output (response_format parameter)
            "additionalProperties": False,
            "examples": [
                {
                    "decision": "COMPLETE"
                },
                {
                    "decision": "MISSING_STEPS",
                    "missing_steps": [
                        {
                            "step": "Evidence Catalog",
                            "reason": "One cited image [IMG-30-POST-AZ] lacks reference entry"
                        },
                        {
                            "step": "Report Summary",
                            "reason": "Missing explicit 'no notifications sent' statement"
                        }
                    ]
                }
            ]
        }
    )
