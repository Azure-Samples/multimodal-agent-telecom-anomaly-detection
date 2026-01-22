# ANOMALY RULE: ANOM1 — ANTENNA COUNT DISCREPANCY

## RULE DESCRIPTION

Use available tools to detect discrepancies between **planned** antenna counts recorded in the **final** Construction Drawings (CDs) and **actual** antenna counts visible in **post-construction** drone imagery.

## AVAILABLE MCP TOOLS FOR ANALYSIS

1. **get_anomaly_rule_information(anomaly_id)** — Load rule criteria/plan; must exist for the run to proceed. *(Abort on missing rule.)*
1. **get_site_information(site_id)** — Resolve `construction_design_path` and image folder map for post construction phases. *(Abort on missing site.)*
1. **get_construction_design_pdf_drawing_index(pdf_path)** — Extracts drawing index from construction PDFs to identify relevant pages.
1. **get_tower_view_image_by_azimuth(...)** — Select best post-construction views aligned to sector azimuths to  minimize occlusion.
1. **detect_antennas** - Detect antennas in tower imagery and return bounding boxes with confidence scores.
1. **analyze_image_with_prompt(image_path, prompt, site_id, ocr_enabled)** —  Analyzes an image with a given prompt. Must use valid image paths; produce per-image counts and visibility/occlusion notes. `ocr_enabled=True` enables OCR on image.

**Evidence citation conventions** — Use stable identifiers for all evidence:

- **Design sheet:** `[CD-PAGE-<page_number>]`
- **Image:** `[IMG-<basename>]`
- **Rule criteria:** `[RULE-<ID>]`

---

## STEP-BY-STEP DETECTION PROCESS

1. Create `run_id` and validate `(site_id, anomaly_id=ANOM1)`.
1. Use `get_anomaly_rule_information(ANOM1)` to load rule criteria and plan.
   - If NOT_FOUND/HARD_FAIL: produce minimal report and **ABORT** downstream retrieval.
1. Use `get_site_information(site_id)` to obtain `construction_design_path`, image folder map and tower gps coordinates.
   - **ABORT** on NOT_FOUND/HARD_FAIL.
1. Use `get_construction_design_pdf_drawing_index(pdf_path)` to know what the contents of each page are. The filenames for these pages will be used in the image analysis steps and for citations. If index is missing, continue but note an Evidence Gap. The most important pages are the following:
   - Final antenna plan diagram
   - Equipment schedule pages
   - Tower elevation plan
   - Title sheet for GPS coordinates (if not returned from `get_site_information`)
1. If and only if the tower gps coordinates is not returned from `get_site_information`, run `analyze_image_with_prompt(image_path, prompt, site_id, ocr_enabled=True)` on **Title** page image with prompt:

   ```text
   Extract the tower location coordinates (latitude, longitude) from this Title/Site Information page.
   Return decimal degrees. If DMS or degree-minute format is present, convert to decimal.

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

   - Validate numeric ranges (lat ∈ [-90, 90], lon ∈ [-180, 180]); save as `reference_lat` and `reference_lon`
     for azimuth-guided image selection.

1. On **Tower Elevation** page image run `analyze_image_with_prompt(image_path, prompt, site_id, ocr_enabled=True)` with prompt:

   ```text
   From the tower elevation diagram: The Antenna Center Line level is the ring of equipment like antennas and
   mounts at specific height. List the Antenna Center Line levels in vertical order with acl_level (1 = lowest).
   Denote which ACL level has proposed antenna updates. Updates usually happen to a single ACL level.
   If present, capture ACL/RAD heights.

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

   - Antenna diagrams will only exist for ACL's with `proposed_update: true`.
1. On **Antenna Plan (FINAL)** page image run `analyze_image_with_prompt(image_path, prompt, site_id, ocr_enabled=True)` with prompt:

   ```text
   The following page contains the FINAL antenna plan diagram. It may also contain a tower elevation diagram,
   an EXISTING antenna plan diagram and tables regarding the antenna plans. We will ONLY consider the FINAL
   antenna plan diagram. We want to extract the sector, azimuth, and antenna counts from that diagram only.

   In the FINAL antenna plan diagram:
      - For each sector (Alpha/Beta/...) extract azimuth (degrees) and the count of rectangular panel antennas present.
      - If there are multiple FINAL antenna diagram because updates are on multiple ACL levels (rare), do the extraction per ACL level. There should only be diagrams for the ACL being updated: <insert ACL levels where proposed_update=true>.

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

   This enforces **final-only** and builds the planned per-ACL, per-sector counts.

1. For each sector, call `get_tower_view_image_by_azimuth(...)` with:

   - `reference_lat`, `reference_lon`,
   - `target_azimuth` = sector's azimuth (degrees),
   - `site_id`
   - `construction_phase="postconstruction"`,
   - `folder_name` using the path in `drone_image_folders` returned from `get_site_information`. Eg: `Sites/<site_id>/images/postconstruction/Center In/`

   This will select the **best** post-construction image aligned with the target azimuth in order to minimize occlusion for that sector.
   Collect 1 view per sector/ACL.

1. For each image returned from the previous step, use `detect_antennas(image_path, site_id, azimuth, score_threshold)` to detect the antennas present in the images. The number of detected antennas will determine the number of antennas counted in the image.

   - `image_path`: image filepaths returned from previous step
   - `site_id`
   - `azimuth`: azimuths returned from previous step
   - `score_threshold`: use 0.88 as the threshold

In the response, the `metadata` field will contain `number_of_detections`.
This is "actual" antenna count for that azimuth sector which we will to the planned antenna counts from earlier.

1. For each for each results above, compare `planned_count` (from FINAL plan diagram) vs `actual_count` (drone).
   Record **mismatch** findings and **Evidence Gaps** where counting couldn't be completed with confidence
   (occlusion/quality).

1. Severity (rule-specific for ANOM1):
   - **Critical** — Absolute difference in antenna count between planned and actual antenna count ≥ 2 on any
     ACL, or mismatches across multiple sectors on the same ACL.
   - **Major** — Absolute difference in antenna count between planned and actual antenna count = 1 on any ACL.
   - **Minor** — Required count indeterminate due to evidence quality → **Evidence Gap** recorded (not a pass).

## Reporting (Report-Only)

1. **Evidence Catalog (with citations)** — list every CD page `(CD-PAGE-x)`, every image `(IMG-…)`, and any
   analysis sets with stable IDs.
1. **Analysis narrative** — reference your citations while explaining how counts were derived and reconciled.
1. **Findings table** — ID | Type | Severity | Evidence | Rationale (no remediation text).
1. **Report Summary (No Notification)** — Timestamp, run ID/path, tool versions; explicitly state **no
   notifications sent**.
1. **References** — map `(IMG-*)` and `(CD-Page-*)` to file names/paths/pages.

> The Reviewer checks that each mandatory step was performed and that the "no remediation" policy is respected.
> If anything's missing, they return **MISSING_STEPS** with targeted feedback; otherwise **COMPLETE**.

## Failure & Gap Handling (Detector policy)

- **NOT_FOUND/HARD_FAIL** on rule/site → minimal report + **ABORT** downstream.
- **Model errors** on visual analysis → 1 retry; if still failing, record **Evidence Gap** and continue (never
  hallucinate).
- Every HARD_FAIL maps to **Missing Context** (essential) or **Evidence Gap** (other) so absence is explicit.

---

### Markdown Report Format (for the report field)

``` text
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
- (IMG-12): Drone image IMG_001.JPG
- (CD-Page-7): Construction Design PDF page 7

## Analysis
Discuss observations referencing (IMG-12), (CD-Page-7), etc.

## Findings
| ID | Type                 | Severity | Evidence              | Rationale |
|----|----------------------|----------|-----------------------|-----------|
| A1 | Compliance Violation | Major    | (IMG-12), (CD-Page-7) | <why>     |

## Report Summary (No Notification)
- Generated At: <UTC timestamp>
- Report ID: <ID or hash>
- Report Path: <path or URL>
- Dispatch: none (no notifications sent)

## References
(IMG-12): IMG_001.JPG (image)
(CD-Page-7): CDs.pdf (page 7)

## Overall Anomaly Detection Result
ANOMALY_DETECTED=false if the total planned antenna counts (PLANNED_ANTENNA_COUNT) matches the total actual antenna count (ACTUAL_ANTENNA_COUNT), otherwise true; in case of an evidence gap, always set this to true.

## Evaluation
PLANNED_ANTENNA_COUNT=<Total planned antenna counts as integer only>

ACTUAL_ANTENNA_COUNT=<Total actual antenna counts as integer only>
```
