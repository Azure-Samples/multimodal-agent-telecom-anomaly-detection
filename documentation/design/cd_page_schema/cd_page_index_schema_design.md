# Construction Drawing Sheet Index Schema

## Overview

This document describes the JSON schema design for indexing construction drawing (CD) PDF pages.
The schema provides a structured mapping of PDF pages to their corresponding categories and descriptions,
enabling efficient navigation and programmatic access to critical construction drawing information.

## Purpose

Construction drawing PDFs typically contain dozens of pages covering various aspects of site design
and installation details. This indexing:

- Creates a standardized JSON representation of CD page structure
- support MCP tool to generate page indexes with LLM
- Maintains consistency across multiple CD files from different sites

## Schema Design

### Base Structure

```json
{
  "drawing_index": [
    {
      "sheet_number": "C1",
      "page_number": 1,
      "category": "Title Page"
    },
    {
      "sheet_number": "G1",
      "page_number": 2,
      "category": "General Notes"
    },
    {
      "sheet_number": "G2",
      "page_number": 6,
      "category": ["Antenna Plan Page", "Antenna Details Table"]
    },
    ...
  ]
}
```

### Page Object Structure

Each page might be:

```json
{
  "sheet_number": "string",
  "page_number": "number",
  "category": "string | string[]"
}
```

**Properties:**

- `sheet_number`: Sheet identifier as shown in CD (e.g., "T-1", "A-3", "E-2")
- `page_number`: Actual PDF page number (1-indexed)
- `category`: Category of each page, might be string or array of string of categories

**Note:** key `category` may be arrays when a page contains multiple information like antenna plan and table.

## Category Selection Rationale

### General Information Categories

These categories provide foundational project context and are present in virtually all construction drawings:

1. Title Page
   - Contains project identification, project summary, revision history, sheet indexes
   - Typically the first page of any CD PDF
   - Essential for document tracking and get general informations like
     latitude, longtitude, and ground elevation

1. General Notes
   - Construction standards, installation notes, abbreviations
   - Safety guidelines and general specifications

1. Site Plan
   - Also referred to as "parcel page" in many CDs
   - Shows property boundaries, access roads, and site context
   - Critical for understanding physical site constraints and location
   - Often includes latitude and longtitude for GPS localization

1. Equipment Plan
   - Layout of all equipment including shelters, generators, utilities
   - Ground-level equipment placement and spacing, showing in diagram
  
1. Equipment Specifications (Not general)
   - Detailed specifications for site-specific equipment, shows diagrams of specific equipments
   - Includes model numbers, power requirements, and performance characteristics

1. Elevation Plan
   - Vertical representation of tower structure
   - Shows antenna ring mounting heights and positions
   - Essential for RF engineering and structural analysis
   - elevations for specific rings, RAD centers

1. Antenna Plan Diagram
   - Plan view (top-down) of antenna arrangements
   - Azimuth orientations and sector configurations
   - Critical for understanding antenna componenets and mounting positions
   - Typically shown in three sectors - Alpha, Beta, Gamma

1. Antenna Plan Table
   - Technical specifications: frequencies, models, dimensions, positions, band
   - Might contains cable routing and connection details

1. RF Design
   - Radio frequency coverage maps and propagation studies
   - Signal strength predictions and interference analysis
   - Validates antenna placement and orientation decisions

1. Mounting Details
   - Specific hardware and bracket specifications for antenna installation
   - Torque requirements, hardware lists, and assembly sequences
   - Ensures proper and safe antenna mounting procedures

1. Grounding Details
   - Grounding electrode system layout and specifications
   - Bonding requirements for all metallic components
   - Critical for lightning protection and electrical safety compliance

1. Electrical Details
   - Electrical connection diagrams and wire routing
   - Power distribution, circuit protection, and disconnect locations
   - Includes AC and DC power system layouts

1. Electrical Specifications (Not general)
   - Voltage specifications, amperage ratings, and circuit configurations
   - Generator specifications, battery backup systems, and UPS requirements

1. Construction Details (Not general)
   - Erection methods, equipment requirements, and safety protocols during construction
   - Connection details for structural members and component interfaces

1. Supplemental
   - something that adds to, supports like architectures of chip or device
   - to use this category when can not ensure in other categories

### Set of Categories

```json
{
  "categories": [
    {
      "category_name": "Title Page",
      "category_description": "Contains project identification, project summary, revision history, and sheet indexes. 
      Typically the first page of any CD PDF and essential for document tracking and obtaining general information
      such as latitude, longitude, and ground elevation."
    },
    {
      "category_name": "General Notes",
      "category_description": "Construction standards, installation notes, and abbreviations. Includes safety guidelines and general specifications that apply to the entire construction drawing set."
    },
    {
      "category_name": "Site Plan",
      "category_description": "Also referred to as parcel page in many CDs. Shows property boundaries, access roads, and site context. 
      Critical for understanding physical site constraints and location, and often includes latitude and longitude coordinates for GPS localization."
    },
    {
      "category_name": "Equipment Plan",
      "category_description": "Layout of all equipment including shelters, generators, and utilities. Shows ground-level equipment placement and spacing in diagram form, illustrating spatial relationships between components."
    },
    {
      "category_name": "Equipment Specifications",
      "category_description": "Detailed specifications for site-specific equipment with diagrams of specific equipment. 
      Includes model numbers, power requirements, and performance characteristics for shelters, generators, HVAC systems, and other ground-level components."
    },
    {
      "category_name": "Elevation Plan",
      "category_description": "Vertical representation of tower structure showing antenna ring mounting heights and positions. Essential for RF engineering and structural analysis, including elevations for specific rings and RAD centers."
    },
    {
      "category_name": "Antenna Plan Diagram",
      "category_description": "Plan view (top-down) of antenna arrangements showing azimuth orientations and sector configurations. 
      Critical for understanding antenna components and mounting positions, typically shown in three sectors: Alpha, Beta, and Gamma."
    },
    {
      "category_name": "Antenna Plan Table",
      "category_description": "Technical specifications including frequencies, models, dimensions, positions, and bands for all antennas. 
      May contain cable routing and connection details in tabular format for easy reference."
    },
    {
      "category_name": "RF Design",
      "category_description": "Radio frequency coverage maps and propagation studies with signal strength predictions and interference analysis. 
      Validates antenna placement and orientation decisions to ensure optimal network performance."
    },
    {
      "category_name": "Mounting Details",
      "category_description": "Specific hardware and bracket specifications for antenna installation including torque requirements, hardware lists, and assembly sequences. 
      Ensures proper and safe antenna mounting procedures with detailed cross-sectional views."
    },
    {
      "category_name": "Grounding Details",
      "category_description": "Grounding electrode system layout and specifications with bonding requirements for all metallic components. 
      Critical for lightning protection and electrical safety compliance in telecommunications installations."
    },
    {
      "category_name": "Electrical Details",
      "category_description": "Electrical connection diagrams and wire routing showing power distribution, circuit protection, and disconnect locations. 
      Includes both AC and DC power system layouts throughout the site infrastructure."
    },
    {
      "category_name": "Electrical Specifications",
      "category_description": "Site-specific electrical requirements including voltage specifications, amperage ratings, and circuit configurations. 
      Covers generator specifications, battery backup systems, and UPS requirements for the telecommunications facility."
    },
    {
      "category_name": "Construction Details",
      "category_description": "Site-specific construction procedures including erection methods, equipment requirements, and safety protocols during tower construction. 
      Shows connection details for structural members and component interfaces with installation sequences."
    },
    {
      "category_name": "Supplemental",
      "category_description": "Supplemental information that adds to or supports other categories, such as architectures of chips or devices. Used for content that cannot be confidently classified into other predefined categories."
    }
  ]
}
```

## JSON Example

This is the example JSON for a CD example document.

```json
{
  "drawing_index": [
    {
      "sheet_number": "G-001",
      "page_number": 1,
      "category": "Title Page"
    },
    {
      "sheet_number": "G-002",
      "page_number": 2,
      "category": "General Notes"
    },
    {
      "sheet_number": "C-101",
      "page_number": 3,
      "category": "Site Plan"
    },
    {
      "sheet_number": "C-102",
      "page_number": 4,
      "category": "Equipment Plan"
    },
    {
      "sheet_number": "C-201",
      "page_number": 5,
      "category": "Elevation Plan"
    },
    {
      "sheet_number": "C-401",
      "page_number": 6,
      "category": ["Antenna Plan Diagram", "Antenna Plan Table"]
    },
    {
      "sheet_number": "C-501",
      "page_number": 7,
      "category": "Mounting Details"
    },
    {
      "sheet_number": "E-501",
      "page_number": 8,
      "category": "Grounding Details"
    },
    {
      "sheet_number": "R-601",
      "page_number": 9,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-602",
      "page_number": 10,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-603",
      "page_number": 11,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-604",
      "page_number": 12,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-605",
      "page_number": 13,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-606",
      "page_number": 14,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-607",
      "page_number": 15,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-608",
      "page_number": 16,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-609",
      "page_number": 17,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-610",
      "page_number": 18,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-611",
      "page_number": 19,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-612",
      "page_number": 20,
      "category": "Supplemental"
    },
    {
      "sheet_number": "R-613",
      "page_number": 21,
      "category": "Supplemental"
    },
  ]
}
```

## Implementation Notes

### Category Assignment

- Use exact category names from the standardized list for consistency
- Assign single category when a sheet has one clear purpose
- Assign multiple categories when a sheet contains separable sections
- Don't create new categories

### Validation

Before deploying an index file, validate:

- Sheet numbers follow project naming conventions
- Categories match standardized names
- JSON syntax is valid
- No duplicate page or sheet numbers exist

## Future Enhancements

Potential extensions to this schema:

- **Additional categories**: index for all pages of construction drawings
- **Exact position of page**: define the exact position of requried information in the page
