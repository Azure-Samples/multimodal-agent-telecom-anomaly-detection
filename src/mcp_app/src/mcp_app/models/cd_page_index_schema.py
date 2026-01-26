# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Data models for Construction Design (CD) tool.

This module contains Pydantic models for CD indexing tool,
including schema for page index extraction from PDF documents.
"""

from typing import List, Literal, Union

from pydantic import BaseModel, Field

CDCategory = Literal["Title Page", "General Notes", "Site Plan", "Equipment Plan", "Equipment Specifications",
                     "Elevation Plan", "Antenna Plan Diagram", "Antenna Plan Table", "RF Design", "Mounting Details",
                     "Grounding Details", "Electrical Details", "Electrical Specifications", "Construction Details",
                     "Supplemental"]


class PageIndex(BaseModel):
    """Schema for construction design page index information.

    Attributes:
        sheet_number: Sheet number identifier from the drawing.
        category: One or more categories describing the construction design page.

    Notes:
        The ``category`` field supports either a single category string or a list
        of category strings when a page spans multiple conceptual areas (e.g.,
        a page that includes both antenna mounting details and grounding notes).
    """

    sheet_number: str = Field(description="Sheet number identifier from the drawing (e.g., 'T-1', 'A-1')")
    category: Union[CDCategory, List[CDCategory]] = Field(
        description=(
            "Category (single) or list of categories if the page contains multiple distinct types; "
            "each value must match one of the defined category_name entries."
        )
    )
