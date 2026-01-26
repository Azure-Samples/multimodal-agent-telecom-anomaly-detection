# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Centralized constants for the MCP tool.

This module consolidates common constant values to avoid scattering
string literals and magic values across the codebase.
"""

PDF_DEFAULT_DPI: float = 72.0

# Unit conversion constants
METERS_TO_FEET: float = 3.28084

CD_PAGE_CATEGORIES = [
    {
        "category_name": "Title Page",
        "category_description": """Contains project identification, summary, revision history, and sheet indexes.
        Typically the first page of any CD PDF and essential for document tracking and obtaining general information
        such as latitude, longitude, and ground elevation."""
    },
    {
        "category_name": "General Notes",
        "category_description": """Construction standards, installation notes, and abbreviations.
        Includes safety guidelines and general specifications that apply to the entire construction drawing set."""
    },
    {
        "category_name": "Site Plan",
        "category_description": """Also referred to as parcel page in many CDs. Shows property boundaries, access roads
        and site context. Critical for understanding physical site constraints and location, and often includes
        latitude and longitude coordinates for GPS localization."""
    },
    {
        "category_name": "Equipment Plan",
        "category_description": """Layout of all equipment including shelters, generators, and utilities.
        Shows ground-level equipment placement and spacing in diagram form, illustrating spatial relationships
        between components."""
    },
    {
        "category_name": "Equipment Specifications",
        "category_description": """Detailed specifications for site-specific equipment with diagrams of equipment.
        Includes model numbers, power requirements, and performance characteristics for shelters, generators,
        HVAC systems, and other ground-level components."""
    },
    {
        "category_name": "Elevation Plan",
        "category_description": """Vertical representation of tower structure showing antenna ring mounting heights and
        positions. Essential for RF engineering and structural analysis, including elevations for specific rings
        and RAD centers."""
    },
    {
        "category_name": "Antenna Plan Diagram",
        "category_description": """Plan view (top-down) of antenna arrangements showing azimuth orientations and
        sector configurations. Critical for understanding antenna components and mounting positions,
        typically shown in three sectors: Alpha, Beta, and Gamma."""
    },
    {
        "category_name": "Antenna Plan Table",
        "category_description": """Technical specifications including frequencies, models, dimensions, positions,
        and bands for all antennas. May contain cable routing and connection details in tabular format for easy
        reference."""
    },
    {
        "category_name": "RF Design",
        "category_description": """Radio frequency coverage maps and propagation studies with signal strength
        predictions and interference analysis.
        Validates antenna placement and orientation decisions to ensure optimal network performance."""
    },
    {
        "category_name": "Mounting Details",
        "category_description": """Specific hardware and bracket specifications for antenna installation
        including torque requirements, hardware lists, and assembly sequences.
        Ensures proper and safe antenna mounting procedures with detailed cross-sectional views."""
    },
    {
        "category_name": "Grounding Details",
        "category_description": """Grounding electrode system layout and specifications with bonding requirements
        for all metallic components.
        Critical for lightning protection and electrical safety compliance in telecommunications installations."""
    },
    {
        "category_name": "Electrical Details",
        "category_description": """Electrical connection diagrams and wire routing showing power distribution,
        circuit protection, and disconnect locations.
        Includes both AC and DC power system layouts throughout the site infrastructure."""
    },
    {
        "category_name": "Electrical Specifications",
        "category_description": """Site-specific electrical requirements including voltage specifications,
        amperage ratings, and circuit configurations. Covers generator specifications, battery backup systems,
        and UPS requirements for the telecommunications facility."""
    },
    {
        "category_name": "Construction Details",
        "category_description": """Site-specific construction procedures including erection methods,
        equipment requirements, and safety protocols during tower construction.
        Shows connection details for structural members and component interfaces with installation sequences."""
    },
    {
        "category_name": "Supplemental",
        "category_description": """Supplemental information that adds to or supports other categories,
        such as architectures of chips or devices. Used for content that cannot be confidently classified
        into other predefined categories."""
    }
]

__all__ = [
    "PDF_DEFAULT_DPI",
    "CD_PAGE_CATEGORIES",
]
