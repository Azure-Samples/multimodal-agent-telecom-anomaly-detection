# Agent Evaluation Plan

Date: 11-18-2025

Final agent response format will determine how end-to-end evaluation will look like.

## Possible formats

1. String only `result` (current implementation, markdown structure)
1. `Dict[str, Any]` as `result` format (semi-structured fields)
1. `Pydantic` format for `result` (structured fields)

## Overview

1. Evaluating the correctness of `result` will require custom evaluators for each anomaly rule
1. Findings corresponding to ground truth will need to be recovered from the `result` field.
   1. Some sort of structured output will be required:
      1. Block delimiters in free text (`SECTION_START` / `SECTION_END`)
      1. Prompted structure (`Dict` + `"Please format in the following:..."`)
      1. Pydantic structured outputs

## Current vs Reference Example

The current implementation has the following format as seen in [`response.py`](../../../src/agent_app/src/agent_app/models/responses.py):

``` python
class AnomalyResponse(BaseModel):
    """Response model for anomaly detection endpoint.

    Attributes:
        site_id: Unique identifier for the site
        anomaly_id: Unique identifier for the anomaly
        result: Analysis result or response from the agent
        agent_interaction: Optional detailed trace of agent communication and tool calls
    """

    site_id: str = Field(description="Unique identifier for the site")
    anomaly_id: str = Field(description="Unique identifier for the anomaly")
    result: str = Field(description="Analysis result or response from the agent")
    agent_interaction: Optional[Any] = Field(
        default=None,
        description="Detailed trace of agent communication and tool calling for evaluation"
    )
```

The `result` field will contain the markdown document of the findings, evidence, etc and possibly other serialized JSON like text.

In `agent-design.md` the format output looks like the following:

``` python
class Response(BaseModel):
    schema_version: str
    run: Dict[str,str]
    criteria: List[Dict[str,str]]   # list of criterion object (rules / standards applied)
    evidence: Dict[str, List]       # list of different kinds of evidence (evidence catalogue)
    findings: List[Dict]            # list of finding object (anomalies)
    gaps: List[Dict] 
    policy: Dict
```

There is a large space of more or less formatted outputs between these two options.

## Decision

Considering all factors, Option 1, using a string field, will be what we implement initially.
The evaluation will primarily focus on the antenna counts that will be
delimited within the text of the markdown report.
Modifications to `ANOM1` could include:

- Explicit delimiters or identifiers for the planned and actual antenna counts
- Additional prompting to adhere to the markdown file format seen in the agent design
- Anomaly rules will have targeted responsibilities
- Each anomaly rule will likely require a custom evaluation metric

The final values for evaluation will be denoted at the bottom of the report in an `Evaluation` header.
Two variables will store the planned and actual antenna count respectively.

In the future, more granular evaluation may be performed on the agent interaction trace.
This would allow evaluating individual steps and tool calls.
Given the flexibility of the agent interactions and possible loops and corrections, care must be given when using
the agent interaction trace directly for evaluation.

---

## Experimentation and Evaluation of Components

Errors and noise in early steps of the agentic framework can propagate and compound during the execution,
resulting in limited understanding of later steps.
We propose the following evaluation approaches for the individual steps of the framework, so we can better
understand and update individual steps as necessary.
In particular, we noticed that incorrect extraction of the gps coordinates in the CD can cause the tower coordinates
to be may meters or even kilometers off the actual center.
This causes poor quality drone images to be selected, which in turn degrades antenna count.

We will leverage the curated ground truth to evaluate the individual components independently of upstream steps.
We list three categories of evaluation, and their corresponding metrics.

1. Extraction from construction drawings
   1. GPS coordinates and antenna count
2. Counting the total number of antennas from curated drone images
3. Retrieving drone images similar to curated drone images

### Extracting GPS from Construction Drawings

The title page is assumed to be on page 1 of each construction drawing.
We can directly pass this page to the image analysis MCP tool with a variety of prompts and model types.

- Variables: 
  - Model: GPT-5, GPT-4o, Mistral Medium, Claude (Opus/Haiku), Llama 4
  - Prompts: 2-4 variations
  - DPI scaling (as needed or in a subsequent experiment)
- Metrics: Equivalence, RMSE/MAE of gps decimal difference and difference in feet

Prompt Format:

``` text
{Instructions} 

Return the result in this exact JSON format:

{
    latitude: <float>, 
    longitude: <float>, 
    source_page: <CD-PAGE-x>, 
    notes: <any assumptions>
}

Example:
{
    latitude: 12.3456,
    longitude: -98.7654,
    source_page: CD-PAGE-1,
    notes: "Converted from DMS to decimal degrees."
}
```

Example instructions:

#### Prompt 1

``` text
Extract the tower location coordinates (latitude, longitude) from this Title/Site Information page. Return in decimal degrees format. If DMS or degree-minute format is present, convert to decimal degrees.
```

#### Prompt 2

``` text
You are given an image of a Title/Site Information page. Your task: 

1. Perform OCR to extract text from the image. 
2. Locate the tower location coordinates (latitude and longitude) in the extracted text. 
3. If coordinates are in DMS (degrees-minutes-seconds) or degree-minute format, convert them to decimal degrees using:
    decimal_degrees = degrees + (minutes / 60) + (seconds / 3600)
    Apply negative sign for South latitudes or West longitudes.
```

### Tower Antenna Centerline

The Tower Elevation page contains data on the ACL height where updates are being performed.

Variables:
    - Model
    - Prompt
Metrics: MAE/RMSE of equivalence/difference of ring number and total ring numbers

Prompt Format:

``` text
{Instructions} 

Return the result in this exact JSON format:
{
  "antenna_levels": [
    { "acl_level": int, "rad_height_ft": int, "proposed_update": bool }
  ]
}
 

Example:
{
    "antenna_levels": [
        { "acl_level": 1, "rad_height_ft": 100, "proposed_update": true },
        { "acl_level": 2, "rad_height_ft": 150, "proposed_update": false },
        { "acl_level": 3, "rad_height_ft": 200, "proposed_update": false }
    ]
}
```

#### Prompt 1

``` text
"From the tower elevation diagram: The Antenna Center Line level is the ring of equipment like antennas and mounts at specific height. List the Antenna Center Line levels in vertical order with acl_level (1 = lowest). Denote which ACL level has proposed antenna updates. Updates usually happen to a single ACL level. If present, capture ACL/RAD heights.
```

#### Prompt 2

``` text
From the provided tower elevation diagram (image), identify all Antenna Center Line (ACL) levels. Each ACL level corresponds to a ring of equipment such as antennas and mounts at a specific height. For each level:
- Extract the RAD height in feet (if labeled as ACL or RAD).
- Assign acl_level starting from 1 for the lowest level, increasing upward.
- Determine which ACL level has proposed antenna updates (usually only one level).
```

### Antenna Count from Diagrams

The antenna diagram page is denoted in the ground truth dataset.
This can be used to directly use the correct page in the image analysis MCP tool.

- Variables: 
  - Model: GPT-5, GPT-4o, Mistral Medium, Claude (Opus/Haiku), Llama 4
  - Prompts: 2-4 variations
- Metrics: Equivalence, RMSE/MAE of total antenna count difference
- 
Prompt Format:

``` text
{Instructions}

Output: 
Return a JSON object structured as: 
{
    "<acl_level>": {
        "<sector_name>": {
            "azimuth_degrees": <number>,       
            "planned_count": <number>
        }
    }
}

Example:
{
  "ACL1": {
    "Alpha": { "azimuth_degrees": 0, "planned_count": 2 },
    "Beta": { "azimuth_degrees": 120, "planned_count": 2 },
    "Gamma": { "azimuth_degrees": 240, "planned_count": 2 }
  },
  "ACL2": {
    "Alpha": { "azimuth_degrees": 130, "planned_count": 1 }
  }
}
```

Example Instructions:

#### Prompt 1

``` text
The following page contains the FINAL antenna plan diagram. It may also contain a tower elevation diagram, an EXISTING antenna plan diagram and tables regarding the antenna plans. We will ONLY consider the FINAL antenna plan diagram. We want to extract the sector, azimuth, and antenna counts from that diagram only.

In the FINAL antenna plan diagram:
   - For each sector (Alpha/Beta/...) extract azimuth (degrees) and the count of rectangular panel antennas present.
   - If there are multiple FINAL antenna diagram because updates are on multiple ACL levels (rare), do the extraction per ACL level. There should be updates to <insert ACL levels where proposed_update=true>.
```

#### Prompt 2

``` text
Goal:
Extract structured data from the FINAL antenna plan diagram(s) on the provided page.

Context:
- The page may contain multiple diagrams (e.g., tower elevation, EXISTING antenna plan, tables).
- Ignore all diagrams and tables except the FINAL antenna plan diagram.
- In rare cases, there may be multiple FINAL diagrams for different ACL levels.

Instructions:
1. Identify all FINAL antenna plan diagrams.
2. For each ACL level where `proposed_update=true`, process its FINAL antenna plan diagram. In most cases, there will be one FINAL antenna plan for the single ACL being updated.
3. For every sector (e.g., Alpha, Beta, etc.) in the diagram:
   - Extract the azimuth in degrees (numeric).
   - Count the number of rectangular panel antennas present.
4. If a sector has no antennas, include it with `"planned_count": 0`.
```

### Counting antennas in curated drone images

The curated set of drone images in noted in the ground truth.
This can be leveraged to directly measure how well each method can count the antennas in the image.
The total number of antennas from the drone images is known for each site.
We can then compare the known total count to the predicted total count for the site.

- Variables: 
  - Model: GPT-5, GPT-4o, Mistral Medium, Claude (Opus/Haiku), Llama 4
  - Prompts: 2-4 variations
- Metrics: Equivalence, RMSE/MAE of total antenna count difference

Prompt Format:

``` text
{Instructions}

Return the result strictly in this JSON format:
{
    acl_level: <int>,
    sector: <name>,
    antenna_count: <int>,
    notes: [occlusions or image issues]
}
```

#### Prompt 1

``` text
Focus ONLY on the [SECTOR name, AZIMUTH=<deg>] antennas at acl_level=<n>.
Count the number of rectangular cellular antenna faces that are directly facing the camera (exclude partially occluded/edge-on).
Ignore dishes/drums.
```

#### Prompt 2

``` text
You are analyzing a cell tower image containing multiple antennas.

Focus ONLY on antennas belonging to the sector that is directly facing the camera. This sector will be identified as [<SECTOR name>, AZIMUTH=<deg>] at acl_level=<n>. 

Task:
1. Identify rectangular cellular antenna faces that are fully visible and directly facing the camera (exclude any that are partially occluded or edge-on).
2. Ignore all dishes or drum-shaped antennas.
3. If visibility is unclear, note the issue.
```

### Azimuth-based Drone Image retrieval

The current process uses the gps extracted from the title page of the CD to determine the tower center.
However, there may be errors in extraction as well as errors in the gps coordinates saved in the CD itself.
We want to compare this approach against using the center of the drone flight as the tower center.

- Variables:
  - Approach 1: Curated GPS coordinate in GT
  - Approach 2: Extracted GPS coordinate from result of previous experiment
  - Approach 3: Center of drone flight (Geometric mean, Arithmetic Mean, Box-center)
- Metric: index image distance to curated images, GPS coordinate distance to curated images

### 2nd Step Image Verification

Another way to try to improve image analysis is to introduce a second LLM call to validate the initial response.
This step may correct any errors introduced into the result and improve the final answer.

- Variables:
  - With/without 2nd step image verification
  - 1-3 prompt variations for verification prompt
- Metric: based on which analysis is occurring, see above experiments

Example verification prompt:

``` python
verification_system_prompt = (
    "You are an expert reviewer validating a single-image analysis. "
    "Check for hallucinations, unsupported claims, omissions relevant "
    "to the user request, and internal inconsistencies. "
    "Provide a corrected or confirmed version of the analysis."
)

verification_user_prompt = (
    f"Original user request: {analysis_prompt}\n\n"
    f"Initial analysis result:\n{analysis_response}\n\n"
    "Please verify this analysis against the provided image. "
    "Identify any errors, hallucinations, or missing information. "
    "Provide the final verified analysis."
)
```

## Appendix

## Option 1: Free-Text String `result`

### Option 1 Description

Agent returns a single string containing narrative + (optionally) an embedded JSON block delimited by markers (e.g., `EVIDENCE_JSON_BEGIN` / `EVIDENCE_JSON_END`) or specific variable name (`PLANNED_ANTENNA_COUNT`). Parsing is heuristic.

### Option 1 Pros

- Easiest to prototype (minimal code changes).
- Flexible for rapid prompt iteration.
- Human readable without post-processing.

### Option 1 Cons & Risks

- Fragile parsing (delimiter omission, malformed JSON).
- Harder to enforce schema evolution/versioning.
- Mixed responsibilities (counts, rationale, evidence) in same untyped blob.
- Increased risk of silent hallucinations (LLM may invent fields).

### Option 1 Evaluation Feasibility

1. Extract JSON block (regex / delimiter search). Fail fast if missing.
1. Validate minimal required keys (e.g., `findings`, `evidence_catalog`).
1. Deterministic checks (counts, deltas, severity) once parsed.
1. Groundedness: verify all evidence IDs cited in findings exist in catalog; compute `citation_coverage`.
1. LLM-as-judge (optional) to rate narrative alignment after deterministic pass.

### Option 1 Metrics

Ground truth evaluation:

- `planned_count_accuracy`
- `actual_count_accuracy`
- `severity_accuracy`

Other evaluation (groundedness based metrics):

- `gap_precision`
- `citation_coverage`
- `narrative_supported_ratio` (LLM)

---

## Option 2: `Dict[str, Any]` Result Envelope

### Option 2 Description

Agent returns a top-level dictionary (JSON object) with agreed keys (envelope) but values may remain loosely typed.

### Option 2 Pros

- Structured without full model rigidity.
- Easy to add new fields (backward compatible if consumers ignore unknown keys).
- Deterministic evaluation (simple key access, no regex).

### Option 2 Cons & Risks

- No automatic validation; mistakes caught late.
- Inconsistent field naming across anomalies possible.
- Harder to enforce required fields per anomaly at generation time.

### Option 2 Example Envelope

``` json
{
   "run_id": str,
   "anomaly_id": str,
   "site_id": str,
   "status": str,                // COMPLETE | PARTIAL | ERROR | MISSING_RULE | MISSING_SITE
   "timestamp_utc": str,          // ISO8601
   "summary": { critical_count, major_count, ok_count, gap_count, notifications_sent },
    "policy": ...,
    "evidence_catalog": { pages: {id: path}, images: {id: path}, rule_ref: str },
   "findings": [ { sector?, acl_level?, planned?, actual?, delta?, severity, evidence: [ids], rationale } ],
   "schema": { id: str, version: int },
   "gaps": ...,
}
```

### Option 2 Evaluation Feasibility

1. Structural presence checks (required envelope keys).
1. Deterministic numeric validation (counts vs ground truth tables).
1. Severity recomputation and comparison.
1. Groundedness: each finding’s evidence IDs must resolve in catalog; compute usage map.
1. Optional LLM judge on narrative fragments inside `summary` or `report`.

### Option 2 Metrics

- `schema_field_presence_ratio`
- `unexpected_field_count`

---

## Option 3: Pydantic Model Result

### Option 3 Description

Agent returns a fully typed Pydantic envelope with anomaly-specific payload models (e.g., `ANOM1Payload`, `ANOM2Payload`). Validation occurs at generation time.

### Option 3 Pros

- Early failure for malformed outputs (tight feedback loop).
- Clear versioning (`schema.version`).
- Enables static/deterministic evaluators; fewer hallucination risks.
- Supports IDE/type-aided development & contract evolution.

### Option 3 Cons & Risks

- Requires model updates for schema changes (development overhead).
- Need migration/versioning strategy when fields deprecated.
- Slightly more up-front design cost.

### Option 3 Example Core Models

- `Finding`
- `EvidenceCatalog`
- `Summary`
- `BaseAnomalyPayload` (marker)
- `AnomalyResultEnvelope[PayloadType]`

### Option 3 Evaluation Feasibility

1. Pydantic validation (fail fast) → converted to domain object.
1. Deterministic numeric/evidence evaluation identical but simpler (no presence uncertainty).
1. Auto-generated JSON Schema enables contract tests in CI (diff detection).
1. Groundedness: deterministic first, optional LLM second.

### Option 3 Extended Metrics

- All metrics in Options 1 & 2
- `schema_validation_pass` (boolean)
- `deprecated_field_usage_count`

## Groundedness Example (Cross-Option)

Groundedness Score = (# findings whose evidence IDs all resolve AND whose rationale references ONLY those IDs / # total findings)

Additional Checks:

- Evidence Exclusivity: No finding cites evidence not in catalog.
- No Orphan Evidence: Catalog entries referenced ≥1 time OR explicitly marked as unused.
- Gap Validation: Findings with `severity == Gap` must lack `actual` and include `rationale` explaining absence.

Optional LLM Layer:
Prompt: "Given finding JSON and evidence catalog entries, does the rationale claim observations not supported by cited evidence IDs? Return { grounded: bool, unsupported_claims: [] }."
Run only after deterministic check passes to reduce noise.

## Comparative Summary

| Aspect | String | Dict Envelope | Pydantic |
|--------|--------|---------------|----------|
| Implementation Speed | High | Medium | Low |
| Parse Robustness | Low | Medium | High |
| Schema Evolution | Weak | Moderate | Strong |
| Evaluation Complexity | High | Medium | Low |
| Hallucination Risk | Higher | Medium | Lower |
