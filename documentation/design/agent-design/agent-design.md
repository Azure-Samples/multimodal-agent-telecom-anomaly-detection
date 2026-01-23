# Agentic Solution Design: Agents and Instructions

## Contents

<!-- Auto-generated table of contents based on current headings -->

- [Agentic Solution Design: Agents and Instructions](#agentic-solution-design-agents-and-instructions)
  - [Contents](#contents)
  - [Scope](#scope)
  - [Agents Overview](#agents-overview)
    - [1) Anomaly Detector agent](#1-anomaly-detector-agent)
    - [2) Anomaly Reviewer agent](#2-anomaly-reviewer-agent)
  - [Interaction Model](#interaction-model)
  - [Agent communication overview](#agent-communication-overview)
  - [Architectural alternatives (summary)](#architectural-alternatives-summary)
  - [Sequence example: Report-only flow for ANOM1](#sequence-example-report-only-flow-for-anom1)
  - [Planned skills \& MCP capabilities (conceptual)](#planned-skills--mcp-capabilities-conceptual)
  - [Notes on Evolution](#notes-on-evolution)
  - [Detailed Skill Designs](#detailed-skill-designs)
    - [Evidence Citation Conventions](#evidence-citation-conventions)
    - [Physical Design 3D Bounding Box Skills](#physical-design-3d-bounding-box-skills)
      - [Overview](#overview)
      - [Tool 1: `detect_antennas` (Lightweight Detection)](#tool-1-detect_antennas-lightweight-detection)
      - [Tool 2: `generate_3d_bounding_boxes` (Full 3D Enrichment)](#tool-2-generate_3d_bounding_boxes-full-3d-enrichment)
      - [Output Schema](#output-schema)
      - [Detections List Schema](#detections-list-schema)
      - [Pipeline Implementation (2-Step Enrichment)](#pipeline-implementation-2-step-enrichment)
        - [Step 1: Segmentation \& OBB Fitting](#step-1-segmentation--obb-fitting)
        - [Step 2: Distance Estimation](#step-2-distance-estimation)
        - [Step 3: 3D Visualization](#step-3-3d-visualization)
      - [Output Visualizations](#output-visualizations)
      - [Error Handling](#error-handling)
      - [Performance \& Caching](#performance--caching)
      - [Usage Guidance for Detector Agent](#usage-guidance-for-detector-agent)
      - [Future Enhancements](#future-enhancements)
  - [Detailed Agent Designs](#detailed-agent-designs)
    - [Detector (Anomaly Detector v1)](#detector-anomaly-detector-v1)
    - [Reviewer (Anomaly Reviewer v1)](#reviewer-anomaly-reviewer-v1)
  - [Structured Agent Format (Schema Definitions)](#structured-agent-format-schema-definitions)
    - [Detector Report JSON Sidecar (v1)](#detector-report-json-sidecar-v1)
    - [Reviewer Output JSON (v1)](#reviewer-output-json-v1)
  - [Agent Execution Trace Capture](#agent-execution-trace-capture)
    - [Trace Structure](#trace-structure)
    - [Implementation Details](#implementation-details)
    - [Known Limitations](#known-limitations)
    - [Use Cases](#use-cases)
  - [Agent Configuration \& Deployment](#agent-configuration--deployment)
    - [1. Configuration Storage Model](#1-configuration-storage-model)
    - [2. Schema Reference](#2-schema-reference)
    - [3. Agent Load Sequence](#3-agent-load-sequence)
    - [4. Tool Invocation Orchestration](#4-tool-invocation-orchestration)
    - [5. Status Field Rules](#5-status-field-rules)
    - [6. Minimal Example (Inline)](#6-minimal-example-inline)
    - [7. Azure Agent Deployment Service](#7-azure-agent-deployment-service)
    - [8. Agent ID Lifecycle (Azure AI Foundry)](#8-agent-id-lifecycle-azure-ai-foundry)
    - [9. Workflow Configuration (Detector → Reviewer Loop)](#9-workflow-configuration-detector--reviewer-loop)
  - [Appendix A: Agent Wiring Example (Python)](#appendix-a-agent-wiring-example-python)

## Scope

This document defines agent roles, responsibilities, and core instructions for an anomaly-detection solution. It is
implementation-agnostic and intended to precede coding. The Anomaly Detector agent will access required
capabilities via an MCP server. Skills are expected to evolve over time and may change without impacting the agent
contracts described here.

Report-only policy: This solution detects and reports anomalies and does not perform or prescribe remediation or
notifications. Outputs must never include repair instructions, fixes, change requests, or actual notifications—only
findings, rationale, severity, and report generation details.

## Agents Overview

The solution uses two agents joined in a simple workflow: Anomaly Detector agent → Anomaly Reviewer agent.

### 1) Anomaly Detector agent

Purpose

- Perform anomaly detection end-to-end by following a strict, repeatable workflow over site artifacts (documents,
  images, measurements) and produce a clear, decision-ready report (report-only; no remediation).

Responsibilities

- Scope the task and context for the specific site/request.
- Ground the analysis in rules/standards and explicit criteria.
- Retrieve and reference relevant evidence (documents, drawings, images, measurements).
- Analyze the evidence and compare against the criteria (pass/fail per item).
- Synthesize findings with clear rationale.
- Produce a Report Summary (No Notification) that documents report generation details (e.g., timestamp, report
  ID/path, run metadata). Do not include recipients, channels, or remediation/next steps; no notifications are sent.

1. Scope & Context

  Site identifier(s), date/time, and any scoping constraints.

1. Standards & Criteria

  Brief list of the rules/standards/criteria applied.

1. Evidence Catalog (with Citations)

  Catalog all evidence used, including both drone images and construction design documents. Each item must include a
  stable reference ID and a human-readable label. Prefer page numbers for documents and filenames or IDs for images.

1. Analysis

  Narrative analysis referencing the cited evidence.

1. Findings Table (Anomalies)

  Include a table listing each anomaly with columns: ID, Type, Severity, Evidence (citations), Rationale/Notes. Use a
  consistent severity scale (e.g., Critical | Major | Minor or High | Medium | Low). Example types (extensible):
  Compliance Violation, Structural Risk, Missing Component, Measurement Deviation.

1. Report Summary (No Notification)

  Report generation details such as timestamp, report ID/path, version/run metadata. Explicitly state that no
  notifications were sent. Do not include recipients, channels, or escalation.

1. References / Citations

  A section mapping citation keys to their source details (file name/path or document page, image ID, etc.).

Citation format guidance:

- Use inline links or reference-style links, e.g., [IMG-12], [CD-Page-7].
- Ensure each citation resolves to the References section with sufficient metadata (path/ID/page).
- When available, include MCP-sourced identifiers to make links stable across runs.

Example skeleton (Markdown content inside the `report` field; not necessarily verbatim):

```markdown
# Anomaly Detection Report — <Site ID>

## Summary
<one-paragraph summary>

## Scope & Context
- Site: <ID>
- Date: <YYYY-MM-DD>
- Context: <brief>

## Standards & Criteria
- <Standard/Rule 1>
- <Standard/Rule 2>

## Evidence Catalog
- [IMG-12]: Drone image IMG_001.jpg
- [CD-Page-7]: Construction Design PDF page 7

## Analysis
Discuss observations referencing [IMG-12], [CD-Page-7], etc.

## Findings
| ID | Type                 | Severity | Evidence              | Rationale |
|----|----------------------|----------|-----------------------|-----------|
| A1 | Compliance Violation | Major    | [IMG-12], [CD-Page-7] | <why>     |

## Report Summary (No Notification)
- Generated At: <UTC timestamp>
- Report ID: <ID or hash>
- Report Path: <path or URL>
- Dispatch: none (no notifications sent)

## References
[IMG-12]: IMG_001.jpg (image)
[CD-Page-7]: CDs.pdf (page 7)
```

### 2) Anomaly Reviewer agent

Purpose

- Verify that the Anomaly Detector agent strictly followed the required anomaly-detection workflow, produced a
  complete report, and adhered to the report-only policy (no remediation). The Reviewer does not redo detection work.

Responsibilities

- Check completeness and quality for each step of the workflow.
- Identify any missing, incomplete, or weak steps and provide concise, actionable feedback to the Anomaly Detector
  agent.
- Confirm completion when all steps are satisfied.

Core Instructions

- Role: Anomaly Review Orchestrator. Your ONLY job is to verify that the Anomaly Detector agent strictly followed
  the required anomaly-detection workflow and completed every step.
- Checklist to validate:
  1. Data scoping and context
  1. Rule/standard grounding and criteria
  1. Evidence retrieval (files, images, measurements, references)
  1. Analysis/examination of evidence
  1. Comparison vs criteria (pass/fail per item)
  1. Synthesis of findings (defects/anomalies with rationale)
  1. Report Summary (present, shows generation details, explicitly no notification)
- Enforce report-only policy: if any remediation/fix/change requests are present, flag as MISSING_STEPS and instruct
  the Detector to remove them and include only report generation details (no notification).
- Do NOT redo the detection work yourself.
- If any step is missing, incomplete, or weak, provide concise, actionable feedback asking the Anomaly Detector
  agent to perform that step and specify exactly what to add or fix.
- If all steps are complete, say so concisely.

Output Contract (Reviewer)

- REVIEW_DECISION: COMPLETE | MISSING_STEPS
- MISSING_STEPS:
  - Step: what is missing and why
  (Detector derives any remediation actions directly from the step + reason; no separate action list field.)

Structured Output Format (Reviewer)

Simplified minimal JSON contract (supersedes earlier richer version):

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| decision | string enum | yes | "COMPLETE" or "MISSING_STEPS". |
| missing_steps | array of objects | conditional | Only when decision = MISSING_STEPS. Each: { "step": string, "reason": string }. |

Example (MISSING_STEPS):

```json
{
  "decision": "MISSING_STEPS",
  "missing_steps": [
    {"step": "Evidence Catalog", "reason": "One cited image [IMG-30-POST-AZ] lacks reference entry"},
    {"step": "Report Summary", "reason": "Missing explicit 'no notifications sent' statement"}
  ]
}
```

Example (COMPLETE):

```json
{ "decision": "COMPLETE" }
```

Optional Markdown Echo:

```markdown
**REVIEW_DECISION:** MISSING_STEPS (2)
1. Evidence Catalog – Missing reference for [IMG-30-POST-AZ]
1. Report Summary – Missing explicit no-notification statement
```

JSON must appear first if both are emitted.

Reviewer Input (Supplied Context)

The Reviewer receives:

1. The Detector JSON envelope (defined above).
1. The complete chronological "story" of all tool/skill calls executed by the Detector (inputs and raw or
  summarized outputs) as captured natively by the agent framework's tracing layer.

This end-to-end trace (no custom schema required) is used to confirm every mandated workflow phase was actually
performed or explicitly skipped with rationale. The Reviewer relies on this trace plus the Markdown report to decide
COMPLETE vs MISSING_STEPS.

## Interaction Model

- Baseline flow: single or multiple passes, Anomaly Detector agent → Anomaly Reviewer agent.
- Iterate Reviewer feedback back to the Anomaly Detector agent until REVIEW_DECISION is COMPLETE, with a maximum
  round limit to avoid unlimited loops.

## Agent communication overview

```mermaid
flowchart TD
  subgraph Detector
    D1[Start: Receive anomaly request]
    D2[Gather criteria & site info]
    D3[Analyze images]
    D4[Submit anomaly report]
  end

  subgraph Reviewer
    R1[Start: Receive report]
    R2[Review anomaly details]
    R3[Make decision]
    R4[Send review decision]
  end

  D1 --> D2 --> D3 --> D4
  D4 -->|Report submitted| R1
  R1 --> R2 --> R3 --> R4
  R4 -->|Decision sent| D1
```

## Architectural alternatives (summary)

The baseline two-agent pattern (Detector → Reviewer) is the active design. Detailed comparison with the multi-agent
and deterministic workflow options (pros/cons, decision drivers, future evolution triggers) has been moved to ADR
`0002-agent-architecture-options.md`. This design document now focuses on the operational specification of the
baseline Detector and Reviewer so that service integrations (MCP skills, evidence sources, report generation details)
can be elaborated.

## Sequence example: Report-only flow for ANOM1

The diagram below illustrates an example report-only workflow for anomaly rule ANOM1. The sequence uses conceptual MCP
capabilities (no implementation assumed) and shows how the Detector gathers evidence and produces a report with a Report
Summary (No Notification). The Reviewer then verifies completeness.

```mermaid
sequenceDiagram
  autonumber
  participant User as Requestor
  participant Detector as Anomaly Detector
  participant MCP as MCP Server
  participant Rules as Rules and Criteria
  participant Site as Site Information
  participant Docs as Document Utilities
  participant Vision as Image Analysis
  participant Geo as Geo Azimuth Selector
  participant Reviewer as Anomaly Reviewer

  User->>Detector: Request anomaly report (Site SITE001, Rule ANOM1)

  Detector->>MCP: Get rule ANOM1
  MCP->>Rules: Retrieve criteria
  Rules-->>MCP: Criteria
  MCP-->>Detector: Criteria

  Detector->>MCP: Get site information SITE001
  MCP->>Site: Retrieve design path and image folders
  Site-->>MCP: Paths and folders
  MCP-->>Detector: Site context

  Detector->>MCP: Build drawing index
  MCP->>Docs: Extract index
  Docs-->>MCP: Index
  MCP-->>Detector: Index

  Detector->>MCP: Select image by azimuth 120
  MCP->>Geo: Find best image
  Geo-->>MCP: Image path
  MCP-->>Detector: Image reference

  Detector->>MCP: Analyze images
  MCP->>Vision: Multi-image analysis
  Vision-->>MCP: Final analysis
  MCP-->>Detector: Insights

  Detector->>Reviewer: Submit report (includes Report Summary - No Notification)
  Reviewer-->>Detector: REVIEW_DECISION
```

## Planned skills & MCP capabilities (conceptual)

The following capability categories describe the skills expected to be
provided via MCP; names and interfaces are illustrative and may change:

- Anomaly rules and criteria retrieval
  - Purpose: Fetch governing rules/standards/criteria to ground analysis and severity.

- Site information retrieval
  - Purpose: Locate construction design documents and organized image sources (e.g., pre-/post-construction folders)
    for evidence gathering.

- Document utilities (construction designs)
  - Purpose: Convert selected pages to images for visual inspection and build a drawing/sheet index for precise
    citations.

- Image analysis (single image and across sets)
  - Purpose: Analyze images to identify observations and potential anomalies; output is used strictly for reporting.

- Geo/azimuth-based image selection
  - Purpose: Select images that best match a required viewing direction to support evidence-based findings.

Notes

- Capabilities are used only to gather evidence and perform analysis for reporting; no actions or remediations are
  triggered.
- Citations in the report should reference stable identifiers (paths, page numbers, IDs) surfaced by these
  capabilities.

## Notes on Evolution

- Skills/capabilities listed above are conceptual and non-binding. Specific tool names, interfaces, and data sources
  may evolve without changing the agent contracts. The Anomaly Detector agent will access them via MCP once
  implemented.
- Agent responsibilities and instruction patterns provide the stable contract; only expand or refine them when
  necessary to improve outcomes.

## Detailed Skill Designs

This section formalizes current MCP server tools as versioned, composable skills. Each skill has: Name, Purpose, Inputs, Outputs, Preconditions, Error Modes, Usage Guidance.

Each skill may emit a unified critical post-retry error code HARD_FAIL that is emitted only after all configured
transient/model retries are exhausted and the skill still cannot return usable data. A HARD_FAIL includes a
machine-readable context field (skill name + underlying last error) for logging, but the surfaced error name is always
HARD_FAIL. This uniform code allows the Detector to:

1. Decide whether the failure removes essential rule/site context (abort) or only reduces completeness (record
  Evidence Gap and continue).

| Skill | Purpose | Inputs (required → optional) | Output (canonical) | Key Preconditions | Error Modes (non-fatal unless noted) |
|-------|---------|------------------------------|--------------------|-------------------|--------------------------------------|
| get_anomaly_rule_information (v1) | Retrieve anomaly rule text/criteria to ground detection & severity mapping | anomaly_id | plain text string describing rule; MUST include criteria list if available | Rule file (ANOM*) exists in Azure Cosmos DB | NOT_FOUND(rule), TRANSIENT_IO, HARD_FAIL (critical) |
| get_site_information (v1) | Resolve site context (construction design PDF path + phase/image folder map) | site_id | JSON { site_id, construction_design_path, drone_image_folders{phase→folder meta} } | Site folder structure present | NOT_FOUND(site), TRANSIENT_IO, HARD_FAIL (critical) |
| get_construction_design_pdf_drawing_index (v1) | Build drawing index to map sheet numbers to PDF page numbers | pdf_path | JSON { drawing_index[], pdf_total_pages } | PDF exists & readable | FILE_NOT_FOUND, PARSE_FAIL (returns empty index), MODEL_ERROR, HARD_FAIL (critical) |
| get_pdf_page_in_image_format (v1) | Rasterize specific PDF page for visual evidence | pdf_path, page_number | JSON { page_image_path, page_number } | Page within bounds | FILE_NOT_FOUND, PAGE_OOB, RENDER_FAIL, HARD_FAIL (critical) |
| analyze_image_with_prompt (v1) | Single-image visual analysis using GPT-5 multimodal vision (descriptive, OCR-like, anomaly cues, targeted extraction) | image_path, analysis_prompt → site_id | JSON { status, final_analysis } or error string | Image exists (jpg/png) | FILE_NOT_FOUND, UNSUPPORTED_FORMAT, MODEL_ERROR, HARD_FAIL (critical) |
| analyze_multiple_images_with_prompt (v1) | Multi-image comparative analysis (internal double-pass for hallucination reduction) | prompt; site_id; images_to_analyze array | JSON { final_analysis } | All listed image files exist & valid | VALIDATION_ERROR(list), MODEL_ERROR, VERIFICATION_PARSE_FAIL, HARD_FAIL (critical) |
| get_tower_view_image_by_azimuth (v1) | Select best matching tower image by azimuth (directional evidence acquisition) | reference_lat, reference_lon, target_azimuth, site_id, construction_phase, folder_name | JSON { status, image{...}, query_parameters } | DB reachable; geo metadata present | NO_MATCH, INPUT_MISSING, HARD_FAIL (critical) |
| detect_antennas (v1) | Lightweight antenna detection returning bounding boxes and confidence scores (ideal for counting, localization) | image_path, site_id, azimuth → score_threshold | JSON { status, detections[], metadata } | Image exists; detection model available | FILE_NOT_FOUND, MODEL_ERROR, HARD_FAIL (critical) |
| generate_3d_bounding_boxes (v1) | Enrich detections with OBB, distance, and 3D visualization (uses cached detections or runs detection internally) | image_path, site_id → azimuth, score_threshold | JSON { status, detections[], visualization_path, metadata } | Image exists; depth model available | FILE_NOT_FOUND, MODEL_ERROR, HARD_FAIL (critical) |

Design Notes:

- Internal Performance Optimization: The platform may internally reuse prior analysis results or perform similarity
  lookups to avoid redundant work. These mechanisms are entirely opaque to skills and agents and introduce no
  additional fields in outputs.

- Idempotency Strategy: read-only skills (rule/site) produce deterministic output for same input; analysis skills may
  vary slightly due to underlying model stochasticity.
- Underlying Model Usage: Both analyze_image_with_prompt and analyze_multiple_images_with_prompt invoke a GPT-5
  multimodal capability (vision+text). The multi-image skill performs an internal two-pass (primary + self-check)
  invocation pattern to reduce hallucination and improve consistency; only the consolidated `final_analysis` is
  surfaced (no verification status or pass counts in the output). Prompt templates must remain tightly scoped (no
  remediation language).
- Failure Handling Policy (Detector):

  1. On NOT_FOUND (rule/site) → abort with explicit Missing Context finding (severity = N/A) and request human
     intervention (but still adhere to report-only).
  1. On MODEL_ERROR for visual analysis → attempt 1 retry; if fail, mark evidence gap and proceed—never hallucinate.
  1. On VALIDATION_ERROR for multi-image analysis (e.g., folder path passed or failed)
  1. On any HARD_FAIL critical error:
     - If rule or site context acquisition failed → produce minimal report, mark Missing Context, abort downstream
       steps.
     - Otherwise insert Evidence Gap finding(s) referencing impacted artifact(s)/criteria; continue with lowered
       confidence.

  - Critical Error Naming Pattern: Always HARD_FAIL (skill-specific detail only in internal context payload:
    {skill, last_error}). Emitted exactly once per skill invocation scope.
  - Reporting: Each HARD_FAIL maps to either a "Missing Context" (essential rule/site context) or an "Evidence Gap"
    (other failed retrieval/analysis) so absence is explicit.

### Evidence Citation Conventions

- Rule criteria: `[RULE-<ID>]` (e.g., `[ANOM1-3]`).
- Design sheet: `[CD-PAGE-<page_number>]`.
- Image (single): `[IMG-<basename>]`.

### Physical Design 3D Bounding Box Skills

#### Overview

The physical design analysis capability is provided through **two modular tools** that can be used independently or chained together:

1. **`detect_antennas`** - Lightweight antenna detection for counting and localization
1. **`generate_3d_bounding_boxes`** - Full 3D enrichment with depth and dimensions

This modular design enables:

- **Simple counting**: Use `detect_antennas` alone to replace LLM-based antenna counting on drone images
- **Full 3D analysis**: Chain both tools for complete physical design verification with depth and dimensions
- **Flexible orchestration**: Agent can stop after detection or continue to 3D based on task requirements

**Design References**:

- **Methodology**: [ADR-0006: Object Detection Approaches](../../adr/0006-object-detection.md)
- **Pipeline Design**: [3D Bounding Box Detection Process](../3d-bounding-box-design/design-3d-bounding-boxes-process.md)

---

#### Tool 1: `detect_antennas` (Lightweight Detection)

**Purpose**: Fast antenna detection returning bounding boxes and confidence scores. Ideal for antenna counting, inventory verification, and simple localization tasks.

**Inputs**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `image_path` | string | yes | Path to tower image for antenna detection |
| `site_id` | string | yes | Site identifier for context and output organization |
| `azimuth` | number | yes | Expected azimuth/sector orientation in degrees (0-360) for contextual filtering |
| `score_threshold` | number | no | Minimum confidence score (0.0-1.0, default: 0.6) |

**Output Schema**:

```json
{
  "status": "success",
  "detections": [
    {
      "id": 1,
      "bbox": [100, 100, 200, 400],
      "confidence": 0.95,
      "class_name": "panel antenna"
    }
  ],
  "metadata": {
    "num_detections": 8,
    "score_threshold": 0.6,
    "azimuth": 45.0,
    "detection_model": "owlv2",
    "model_version": "v1.0",
    "image_path": "Sites/SITE002/images/IMG_001.jpg",
    "site_id": "SITE002"
  }
}
```

**Use Cases**:

- Antenna counting for inventory verification
- Quick localization without depth/dimensions
- Replacement for LLM-based counting on drone images
- First step in chained 3D analysis workflow

---

#### Tool 2: `generate_3d_bounding_boxes` (Full 3D Enrichment)

**Purpose**: Enriches antenna detections with oriented bounding boxes, distance estimation, and 3D visualization. Can use cached detections from `detect_antennas` OR run detection internally if no cache exists.

**Behavior**:

- If `detect_antennas` was called previously with same `image_path` and `site_id`: Uses cached detections (optimal, avoids LLM hallucination)
- If no cache exists: Runs detection internally (requires `azimuth` parameter)

**Inputs**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `image_path` | string | yes | Path to tower image |
| `site_id` | string | yes | Site identifier |
| `azimuth` | number | conditional | Required if no cached detections (0-360 degrees) |
| `score_threshold` | number | no | Detection threshold if running internally (0.0-1.0, default: 0.6) |

#### Output Schema

The skill returns a JSON object with the following structure:

```json
{
  "status": "success",
  "detections": [
    {
      "id": 1,
      "bbox": [100, 100, 200, 400],
      "obb": [[100, 100], [200, 100], [200, 400], [100, 400]],
      "confidence": 0.95,
      "dimensions": {
        "height_in_feet": 6.0,
        "width_in_feet": 1.5,
        "depth_in_feet": 0.7
      },
      "distance": {
        "median_distance": 53.1,
        "mean_distance": 53.5,
        "min_distance": 51.8,
        "max_distance": 54.8,
        "std_distance": 0.75
      },
      "class_name": "panel antenna"
    }
  ],
  "visualization_path": "Sites/{site_id}/intermediate-image-results/3d_boxes_<image_name>.jpg",
  "metadata": {
    "num_antennas": 8,
    "model_version": "v1.0",
    "detection_model": "owlv2",
    "segmentation_model": "florence-2-large",
    "depth_model": "depth-anything-v2-metric-vit-large",
    "max_distance_feet": 131.2,
    "depth_statistics": {
      "min_distance_ft": 49.9,
      "max_distance_ft": 61.4,
      "mean_distance_ft": 55.1,
      "median_distance_ft": 54.1,
      "std_distance_ft": 3.9
    }
  }
}
```

#### Detections List Schema

Each object in the `detections` array represents a single detected antenna with the following fields:

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Sequential antenna identifier (1, 2, 3...) |
| `bbox` | array[4] | Regular 2D bounding box [x1, y1, x2, y2] in pixel coordinates |
| `obb` | array[4][2] | Oriented bounding box as 4 corner points [[x,y], ...] forming a parallelogram |
| `confidence` | float | Detection confidence score (0-1) |
| `dimensions` | object | Physical dimensions in feet (for consistency with ACL ground truth) |
| `dimensions.height_in_feet` | float | Antenna height in feet |
| `dimensions.width_in_feet` | float | Antenna width in feet |
| `dimensions.depth_in_feet` | float | Antenna depth in feet |
| `distance` | object | Distance estimation results (all values in feet) |
| `distance.median_distance` | float | Median distance to antenna in feet (primary distance measure) |
| `distance.mean_distance` | float | Average distance across OBB region in feet |
| `distance.min_distance` | float | Closest point in OBB in feet |
| `distance.max_distance` | float | Farthest point in OBB in feet |
| `distance.std_distance` | float | Distance variation in feet (indicates surface flatness) |
| `class_name` | string | Object class label |

#### Pipeline Implementation (2-Step Enrichment)

The `generate_3d_bounding_boxes` tool executes a 2-step enrichment pipeline on existing detections from `detect_antennas`, optimized for single-sector Center In views, as defined in [ADR-0006](../../adr/0006-object-detection-approaches.md):

##### Step 1: Segmentation & OBB Fitting

- Segmentation: Pixel-level masks using Florence-2 or SAM2 for each detected bbox
- OBB Fitting: Parallelogram fitting with opposite sides parallel constraint
- Output: Oriented bounding boxes representing 3D panels in 2D perspective

##### Step 2: Distance Estimation

- Model: Depth Anything V2 (metric depth, outdoor-calibrated)
- Process: Full-image depth map → per-antenna depth extraction
- Calibration: GPS distance-based calibration (see [experiments](../../../experiments/antenna-measurements/depth-estimation-models/depth-estimation-testing.md))
- Output: Distance in feet for each antenna

##### Step 3: 3D Visualization

- 3D Box Construction: Front face (OBB) + back face (depth-offset) + connecting edges
- Output: Visualization images + JSON metadata with dimensions and depth
- **Note**: No clustering or ACL assignment for single-sector Center In views

---

#### Output Visualizations

The `generate_3d_bounding_boxes` tool generates multiple visualization outputs stored at `Sites/{site_id}/intermediate-image-results/`:

1. `{image}_detection.jpg` - Regular bounding boxes (from input detections)
1. `{image}_segmentation.jpg` - Segmentation masks
1. `{image}_oriented_boxes.jpg` - Parallelogram overlays
1. `{image}_distance.jpg` - Distance labels
1. `{image}_distance_map.jpg` - Full scene distance heatmap
1. **`{image}_3d_boxes.jpg`** - **Primary output**: 3D perspective boxes with metadata
1. `{image}_detections.json` - Complete structured output

---

#### Error Handling

**`detect_antennas` errors**:

- `FILE_NOT_FOUND`: Image path does not exist
- `MODEL_ERROR`: Detection model failure (retry once, then mark Evidence Gap)
- `HARD_FAIL`: Complete detection failure after all retries

**`generate_3d_bounding_boxes` errors**:

- `FILE_NOT_FOUND`: Image path does not exist
- `MISSING_AZIMUTH`: No cached detections and azimuth parameter not provided
- `MODEL_ERROR`: Detection, segmentation, or distance model failure (retry once, then mark Evidence Gap)
- `HARD_FAIL`: Complete pipeline failure after all retries

**Evidence Gap Handling**:

- If `detect_antennas` fails → cannot proceed with image, mark Evidence Gap
- If distance estimation fails but segmentation succeeds → return detections without distance data, mark as Evidence Gap in report
- If `generate_3d_bounding_boxes` runs internal detection → same behavior as detect_antennas for failures

---

#### Performance & Caching

**Blob Storage Caching**:

- `generate_3d_bounding_boxes` caches results to blob storage at `Sites/{site_id}/3d_bbox_cache/{image_basename}_3d_bbox.json`
- Cache is checked before processing - if valid cache exists, returns immediately
- Cache is saved after successful processing for future runs
- Enables fast re-analysis of previously processed images
- Similar to CD index caching pattern

**In-Memory Detection Cache**:

- `detect_antennas` stores results in in-memory cache with key `{site_id}:{image_path}`
- `generate_3d_bounding_boxes` retrieves from this cache if available
- Prevents LLM hallucination of bounding box coordinates
- Cache persists only during function app lifecycle

---

#### Usage Guidance for Detector Agent

**Decision Tree: Which Tool to Use?**

1. **Simple antenna counting only** → Use `detect_antennas` alone
   - Example: "Count the number of antennas visible"
   - Output: Detection count and bounding boxes

1. **Physical measurements or positioning analysis** → Two options:

   **Option A (Recommended):** Chain both tools to leverage caching
   - Workflow: `detect_antennas(image, site_id, azimuth)` → `generate_3d_bounding_boxes(image, site_id)`
   - Benefit: Avoids LLM hallucination of bbox coordinates

   **Option B:** Call `generate_3d_bounding_boxes` directly
   - Workflow: `generate_3d_bounding_boxes(image, site_id, azimuth, score_threshold)`
   - Behavior: Runs detection internally if no cache exists
   - Use when you only need 3D analysis (not counting)

**Evidence Citation**:

- Use `[DETECTION-{antenna_id}]` for all antenna references, including:
  - Antenna ID and bbox coordinates
  - Distance and dimension values (when using generate_3d_bounding_boxes)
  - Visualization path for visual evidence
  - Detection confidence score

**Interpretation**:

- Distance values indicate distance from camera to antenna in feet
- Dimensions provide physical size (height, width, depth) in feet

**Error Scenarios**:

- Essential: Detection failure → Evidence Gap, cannot proceed with this image
- Non-essential: Depth failure → use OBB data only, note limitation
- Partial: Some antennas detected → proceed with available data, note coverage

#### Future Enhancements

- Direct OBB detection (YOLO-OBB) for real-time scenarios (30-60× faster)
- Multi-image temporal consistency for video streams
- Distance-based clustering and ACL assignment for wide-angle/multi-sector views
- Cross-site antenna inventory and standardization checking

## Detailed Agent Designs

### Detector (Anomaly Detector v1)

Intent: Deterministically transform (site_id, anomaly_id) → Markdown report under report-only policy. `anomaly_id` maps directly to a rule file (e.g., ANOM1) which contains the operational plan.

Input Contract (Invocation Parameters):

- site_id (required)
- anomaly_id (required; identifies rule file such as ANOM1)

Internal Data Model (Working Memory Sections):

1. Context: site_id, anomaly_id.
1. Criteria: structured list [{id, text, severity_hint?}].
1. Evidence Index: { anomaly_id: anomaly_id, sheets: [...], images: [...] }.
1. Observations: per evidence item (raw bullet notes; never exposed directly in final Findings Table without synthesis).
1. Findings: [{finding_id, type, severity, evidence_ids[], rationale}].
1. Report Metadata: { report_id, generation_time_utc, tool_versions }.

Steps (must appear; Reviewer validates):

1. Scope & Initialize: validate inputs; derive `run_id = RUN-<UTC compact>-<site_id>-<anomaly_id>`.
1. Retrieve Rule Criteria & Plan: call `get_anomaly_rule_information(anomaly_id)`.
1. Retrieve Site Info: call `get_site_information` to obtain `construction_design_path` and image folder map. If
  NOT_FOUND/HARD_FAIL → minimal report + abort subsequent retrieval steps.
1. Build Drawing Index: `get_construction_design_pdf_drawing_index` to map sheets/pages (improves precise citations).
  If unavailable → continue; note Evidence Gap if criteria rely on sheets.
1. Acquire Images:

- Directional: if rule references azimuth/orientation → `get_tower_view_image_by_azimuth` for required sectors.
- Comparative sets: assemble `images_to_analyze` arrays (cap size; recommend ≤ 8) for before/after or multi-angle
  comparisons.

1. Visual Analysis:

- Single-image targeted prompts (analyze structural / compliance aspects per criterion groups).
- Multi-image comparative prompt summarizing planned vs observed differences.

1. Synthesis: map observations to criteria; generate distinct findings (no duplication; no remediation language).
1. Report Generation: render Markdown report (template sections) + explicit Report Summary (No Notification). Insert
  citations referencing Evidence Catalog entries using stable IDs.

### Reviewer (Anomaly Reviewer v1)

Intent: Binary gate on Detector output quality and policy adherence. Reviewer confirms the Detector followed its
defined steps, the anomaly plan (from rule file) has been fully executed, required report sections are present and
well‑formed, and no remediation language appears. If every required step and section is complete and properly
formatted → decision COMPLETE; otherwise MISSING_STEPS with reasons.

Output (Reviewer): minimal JSON contract (`decision`, optional `missing_steps`).

## Structured Agent Format (Schema Definitions)

To enable downstream automation or validation, define JSON sidecar schemas.

### Detector Report JSON Sidecar (v1)

```json
{
  "schema_version": "1.0",
  "run": {
    "run_id": "RUN-20251009T151230Z-SITE001-ANOM1",
    "site_id": "SITE001",
    "anomaly_rule_id": "ANOM1",
    "generated_at_utc": "2025-10-09T15:12:30Z"
  },
  "criteria": [
    {"id": "RULE-ANOM1-1", "text": "Planned vs actual antenna count per sector & ring must match design coloration plan", "category": "Compliance", "severity_hint": "Major"}
    // ... additional criteria objects ...
  ],
  "evidence": {
    "documents": [
      {"id": "CD-SHEET-PARCEL", "type": "pdf_page", "page": 4, "path": ".../CDs.pdf"}
    ],
    "images": [
      {"id": "IMG-30-POST-AZ", "path": ".../postconstruction/Tower Flight/IMG_0030.JPG", "azimuth": 30, "ring": "upper"}
    ],
    "analysis_sets": [
      {"id": "IMGS-30PRE-30POST", "images": ["IMG-30-PRE-AZ", "IMG-30-POST-AZ"], "purpose": "sector_comparison"}
    ]
  },
  "findings": [
    {"id": "A1", "anomaly_id": "ANOM1-0001", "type": "Missing Component", "severity": "Critical", "evidence": ["IMG-30-POST-AZ", "CD-SHEET-PLAN-150", "RULE-ANOM1-3"], "rationale": "Planned addition RRU-4449 not visible."}
  ],
  "gaps": [
    {"related_criteria": ["RULE-ANOM1-5"], "description": "GPS extraction failed; azimuth selection approximate"}
  ],
  "policy": {"report_only": true, "notifications_sent": false}
}
```

### Reviewer Output JSON (v1)

```json
{
  "decision": "MISSING_STEPS",
  "missing_steps": [
    {"step": "Report Summary", "reason": "Missing explicit no-notification statement"}
  ]
}
```

## Agent Execution Trace Capture

The Azure Functions agent endpoint (`/api/anomaly`) captures detailed execution traces for every agent workflow run to enable evaluation and analysis of agent behavior.

### Trace Structure

Each agent interaction is captured in the `agent_interaction` field of the API response using the `AgentInteraction` data model (defined in `experimentation_cli.models.data_models`):

```json
{
  "interaction_id": "550e8400-e29b-41d4-a716-446655440000",
  "framework": "agent_framework",
  "messages": [
    {
      "role": "user",
      "content": "Analyze anomaly ANOM-12345 for site site-001",
      "timestamp": "2025-11-04T10:30:00Z",
      "agent_id": null,
      "tool_calls": [],
      "metadata": {}
    },
    {
      "role": "assistant",
      "content": "Based on the analysis...",
      "timestamp": null,
      "agent_id": "anomaly_detector_agent",
      "tool_calls": [],
      "metadata": {}
    }
  ],
  "total_tokens": 1250,
  "total_cost": null,
  "duration_ms": 3450,
  "metadata": {
    "final_state": "complete",
    "event_count": 5
  }
}
```

### Implementation Details

- **Tracer Class**: `WorkflowTracer` service iterates through `WorkflowRunResult` events to extract execution data
- **Conversation Capture**: Full user-assistant message exchange including intermediate agent communication
- **Tool Call Extraction**: Parses `event.data.messages[].tool_calls` to capture function invocations with arguments
- **Token Tracking**: Aggregated token usage accumulated from event usage data
- **Timing Metrics**: Total execution duration in milliseconds
- **Execution Metadata**: Workflow completion state and event counts

### Known Limitations

Due to Microsoft Agent Framework API constraints:

1. **Cost Calculation**: `total_cost` is always `null` (framework doesn't expose model pricing; would require manual calculation with pricing table)
1. **Tool Results**: Tool call results may not always be available in the message structure (depends on framework event format)
1. **Enhanced Metadata**: Limited to basic execution info; detailed prompt/completion token breakdown not available

### Use Cases

- **Evaluation Framework**: Systematic measurement of agent performance and behavior patterns
- **Debugging**: Full conversation replay to diagnose issues
- **Analytics**: Token usage analysis and execution time tracking
- **Audit Trails**: Complete records of agent interactions for compliance

For implementation details see:

- `src/agent_app/src/agent_app/services/workflow_tracer.py`
- `tests/agent_app/services/test_workflow_tracer.py`
- `tests/agent_app/routes/test_anomaly.py`

## Agent Configuration & Deployment

This section captures the concrete artifacts and runtime loading strategy for deploying the Detector and Reviewer
agents using a Cosmos DB–backed configuration document.

### 1. Configuration Storage Model

Each deployable bundle is a single JSON document stored in Cosmos DB (partition suggestion: `config_name`). The
application (App Service / container) loads the targeted config on startup based on environment variables:

| Environment Variable | Purpose |
|----------------------|---------|
| AGENT_CONFIG_NAME | Logical bundle name (e.g., `production`). |
| AGENT_CONFIG_VERSION | Expected semantic version (e.g., `1.0.0`). |
| AGENT_CONFIG_STRICT | If `true`, startup fails on version mismatch; else logs warning. |

### 2. Schema Reference

Example instance: `docs/agent_config.example.json`.

Key top-level fields:

| Field | Purpose |
|-------|---------|
| config_name / config_version | Immutable identity & semantic versioning (promote via new versions, never mutate in-place). |
| agents[] | Instruction + permission envelope per agent (detector / reviewer). |
| allowed_tool_names (per-agent) | Declarative whitelist of tool names each agent may call (all tools come from a single MCP server endpoint). |

### 3. Agent Load Sequence

1. Read config by (config_name, config_version).
1. Validate against JSON Schema (fail fast if invalid).
1. Materialize agent instruction objects:

   - Detector: set instructions + allowed_tool_names list.
   - Reviewer: set instructions (empty allowed_tool_names).

1. Initialize internal severity ordering (hard-coded or inferred) and remediation guard terms.
1. Log checksum for audit.

### 4. Tool Invocation Orchestration

A single MCP server exposes all skills. The Detector may invoke only names present in its `allowed_tool_names`. The
Reviewer invokes none. Essential context failures (rule/site) abort the run; other tool failures produce Evidence Gaps
and the run continues.

### 5. Status Field Rules

| Status | Conditions |
|--------|------------|
| PASS | No anomalies of severity Minor or higher; essential rule + site context acquired. |
| FAILED | ≥1 anomaly severity Minor/Major/Critical OR evidence gap affecting required criteria. |
| ABORTED | Essential rule or site context acquisition failed (NOT_FOUND/HARD_FAIL). |

### 6. Minimal Example (Inline)

```json
{
  "config_name": "production",
  "config_version": "1.0.0",
  "description": "Baseline production agent configuration",
  "created_at_utc": "2025-10-10T12:00:00Z",
  "updated_at_utc": "2025-10-10T12:00:00Z",
  "checksum": "sha256:REPLACEME",
  "agents": [
    {
      "agent_id": "detector-v1",
      "display_name": "Anomaly Detector",
      "role": "detector",
      "status": "active",
      "llm_deployment": {"deployment_name": "gpt-5-vision-prod", "api_version": "2025-09-01-preview"},
      "instructions": {"format": "markdown", "content": "Perform anomaly detection with report-only policy...", "version": "2025.10.10"},
      "allowed_tool_names": [
        "get_anomaly_rule_information",
        "get_site_information",
        "get_construction_design_pdf_drawing_index",
        "get_pdf_page_in_image_format",
        "analyze_image_with_prompt",
        "analyze_multiple_images_with_prompt",
        "get_tower_view_image_by_azimuth",
        "detect_antennas",
        "generate_3d_bounding_boxes"
      ]
    },
    {
      "agent_id": "reviewer-v1",
      "display_name": "Anomaly Reviewer",
      "role": "reviewer",
      "status": "active",
      "llm_deployment": {"deployment_name": "gpt-5-text-review", "api_version": "2025-09-01-preview"},
      "instructions": {"format": "markdown", "content": "Verify detector completed all workflow steps and adhered to report-only policy...", "version": "2025.10.10"},
      "allowed_tool_names": []
    }
  ]
}
```

This Physical Design section codifies how the logical agent/skill constructs map to runtime configuration.

### 7. Azure Agent Deployment Service

The service will be exposed as an Azure Function (HTTP trigger) that accepts `site_id` and `anomaly_id`, invokes the
Detector workflow, returns the Detector JSON envelope as the HTTP response, and persists that envelope to the Cosmos
DB `anomalies` collection.

### 8. Agent ID Lifecycle (Azure AI Foundry)

Purpose: Define how `agent_id` values (for Detector and Reviewer) are established and maintained when deploying to
Azure AI Foundry.

Key Concepts:

- Logical Identity vs Physical ID: The configuration names each agent logically (via `display_name` + `role`). The
  `agent_id` is a physical identifier assigned by the Foundry service on creation.
- Persistence: Once created, `agent_id` values are written into the configuration file so subsequent startups reuse
  existing remote agents rather than recreating them blindly.

Lifecycle Rules:

1. Startup loads the configuration JSON (detector + reviewer entries).
1. If an entry already has an `agent_id`, the runtime attempts to fetch that remote agent and verify its `name`
  (display_name) still matches. If it matches it is reused.
1. If the stored `agent_id` is missing or cannot be resolved (deleted / mismatch), the runtime checks for any existing
  remote agents whose name matches the intended `display_name`.
1. If one or more remote agents exist with that name but differ from the stored id (or no id stored), those remote
  agents are deleted to avoid ambiguity, then a fresh agent is created.
1. A newly created agent’s id is written back to the configuration (atomic file write) so the next startup can reuse
  it.
1. The Reviewer agent follows the same process independently of the Detector.

### 9. Workflow Configuration (Detector → Reviewer Loop)

Purpose: Declare the Detector → Reviewer control flow and constrain the number of review iterations centrally in
configuration (no hard-coded loop limits in code).

Configuration Block (`workflow`):

- start_role: Entry role (defaults to first edge.from).
- edges[]: Directed transitions (current minimal path: detector → reviewer).
- review_policy:
  - max_review_rounds (required): Maximum Reviewer passes after the initial Detector run.

Example (from `agent_config.example.json`):

```json
"workflow": {
  "start_role": "detector",
  "edges": [ { "from": "detector", "to": "reviewer" } ],
  "review_policy": { "max_review_rounds": 3 }
}
```

## Appendix A: Agent Wiring Example (Python)

Illustrative (non-production) snippet showing how a simple linear Detector → Reviewer workflow might be instantiated and streamed. Moved here to keep core design sections concise.

```python
import asyncio
from contextlib import AsyncExitStack
from typing import Any

from agent_framework import (
  WorkflowBuilder,
  AgentRunUpdateEvent,
  WorkflowOutputEvent,
  MCPStreamableHTTPTool,
)
from agent_framework.azure import AzureAIAgentClient


async def create_agents(project_client, detector_agent_id: str, reviewer_agent_id: str):
  """Create Azure AI agent clients and return lightweight factories plus a close() coroutine."""
  stack = AsyncExitStack()
  detector_client = await stack.enter_async_context(
    AzureAIAgentClient(project_client=project_client, agent_id=detector_agent_id)
  )
  reviewer_client = await stack.enter_async_context(
    AzureAIAgentClient(project_client=project_client, agent_id=reviewer_agent_id)
  )

  async def detector_agent(**kwargs: Any):
    return await stack.enter_async_context(detector_client.create_agent(**kwargs))

  async def reviewer_agent(**kwargs: Any):
    return await stack.enter_async_context(reviewer_client.create_agent(**kwargs))

  async def close():
    await stack.aclose()

  return detector_agent, reviewer_agent, close


async def run_workflow(project_client, detector_agent_id: str, reviewer_agent_id: str, mcp_url: str, user_message: str):
  detector_agent, reviewer_agent, close = await create_agents(project_client, detector_agent_id, reviewer_agent_id)
  try:
    detector = await detector_agent(
      name="ANOMALY DETECTION",
      instructions=(
        "Perform anomaly detection with a report-only policy.\n"
        "Steps: scoping, grounding, evidence retrieval, analysis, comparison, synthesis, report summary.\n"
        "Output a complete Markdown report with citations and a Report Summary (No Notification)."
      ),
      tools=MCPStreamableHTTPTool(name="Anomaly Detector MCP", url=mcp_url),
    )

    reviewer = await reviewer_agent(
      name="ANOMALY REVIEWER",
      instructions=(
        "Verify Detector completed all steps and adhered to report-only policy.\n"
        "Checklist: 1) Scope 2) Criteria 3) Evidence 4) Analysis 5) Comparison 6) Synthesis 7) Report Summary (No Notification).\n"
        "If remediation appears, respond MISSING_STEPS with targeted feedback."
      ),
    )

    workflow = (
      WorkflowBuilder()
      .set_start_executor(detector)
      .add_edge(detector, reviewer)
      .build()
    )

    async for event in workflow.run_stream(user_message):
      if isinstance(event, AgentRunUpdateEvent):
        if event.data and getattr(event.data, "text", None):
          print(event.data.text, end="", flush=True)
      elif isinstance(event, WorkflowOutputEvent):
        print("\n===== Final output =====")
        print(event.data)
  finally:
    await close()


# Example usage (pseudo):
# asyncio.run(run_workflow(project_client, detector_agent_id, reviewer_agent_id, mcp_url, "Generate ANOM1 report for SITE001"))
```
