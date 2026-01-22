# ANOMALY RULE: ANOM2 — ANTENNA PHYSICAL DESIGN VERIFICATION

## RULE DESCRIPTION

Verify that **actual** antenna physical dimensions in **post-construction** drone imagery match the **planned** specifications from **final** Construction Drawings (CDs). This rule uses 3D bounding box detection to extract precise measurements of antenna dimensions (height, width, depth) and distance. Comparisons are made at the **ACL** level and **sector** level when available.

## MEASUREMENT CONVENTIONS (ANOM2)

- **Planned specifications** — From **final** CD antenna plan diagram/table and equipment schedules; cite page numbers.
- **Actual measurements** — Extracted from post-construction drone images using 3D bounding box detection.
- **ACL (Antenna Center Line)** — Vertical center height of an antenna (often labeled **RAD height**) in the CDs.
- **ACL level** — A vertical tier of antennas at the same elevation on the structure (1 = lowest).
- **Sector & azimuth** — Sector labels (Alpha/Beta/Gamma/Delta) and `azimuth_degrees` from antenna plans.
- **Dimensions** — Physical antenna dimensions (height, width, depth) in feet.
- **Distance** — Distance from camera to antenna in feet, measured using monocular depth estimation.

## AVAILABLE MCP TOOLS FOR ANALYSIS

1. **get_anomaly_rule_information(anomaly_id)** — Load rule criteria/plan; must exist for the run to proceed.
   *(Abort on missing rule.)*
1. **get_site_information(site_id)** — Resolve `construction_design_path` and image folder map for post construction phases. *(Abort on missing site.)*
1. **get_construction_design_pdf_drawing_index(pdf_path)** — Extracts drawing index from construction PDFs to identify relevant pages.
1. **get_tower_view_image_by_azimuth(...)** — Select best post-construction views aligned to sector azimuths to minimize occlusion.
1. **generate_3d_bounding_boxes(image_path, site_id)** — Detects antennas and enriches with oriented bounding boxes (OBB), distance estimation, dimensions, and 3D visualization.
1. **analyze_image_with_prompt(image_path, prompt)** — Use for extracting planned specifications from CD pages.

**Evidence citation conventions** — Use stable identifiers for all evidence:

- **Design sheet:** `[CD-PAGE-<page_number>]`
- **Image:** `[IMG-<basename>]`
- **Detection:** `[DETECTION-<antenna_id>]` (use for both basic detections and 3D analysis)
- **Rule criteria:** `[RULE-<ID>]`

---

## STEP-BY-STEP DETECTION PROCESS

## PHASE 1 — Scope & Initialize

1. Create `run_id` and validate `(site_id, anomaly_id=ANOM2)`.
1. `get_anomaly_rule_information(ANOM2)` → load rule criteria and plan. If NOT_FOUND/HARD_FAIL: produce minimal report and **ABORT** downstream retrieval.

## PHASE 2 — Load Site Context & Index/Rasterize CDs

1. Use `get_site_information(site_id)` to obtain `construction_design_path` and image folder map. **ABORT** on NOT_FOUND/HARD_FAIL.
1. Use `get_construction_design_pdf_drawing_index(pdf_path)` to identify the contents of each page. The most important pages are:
   - **Final** antenna plan diagram
   - Equipment schedule pages (antenna specifications)
   - Tower elevation plan
   - Title sheet for GPS coordinates

The filenames for these pages will be used in the image analysis steps and for citations. If index is missing, continue but note an **Evidence Gap**.

## PHASE 3 — Extract **Planned** Specifications from FINAL CD Pages

1. On **Title** page image run `analyze_image_with_prompt(image_path, prompt)` with prompt:

   ```text
   "Extract the tower location coordinates (latitude, longitude) from this Title/Site Information page.
   Return decimal degrees. If DMS or degree-minute format is present, convert to decimal. Output:
   { latitude: <float>, longitude: <float>, source_page: <CD-PAGE-x>, notes: [any assumptions] }."
   ```

   - Validate numeric ranges (lat ∈ [-90, 90], lon ∈ [-180, 180]); save as `reference_lat` and `reference_lon` for azimuth-guided image selection.

1. On **Antenna Plan (FINAL)** page image run `analyze_image_with_prompt(image_path, prompt)` with prompt:

   ```text
   "From this FINAL antenna plan diagram: for each sector (Alpha/Beta/...), extract azimuth (degrees) and antenna count per ACL level (acl_level, 1 = lowest).
   Ignore diagrams with 'existing' or non-final annotations. Return JSON keyed by acl_level and sector:
   { acl_level: { sector: { azimuth_degrees, antenna_count } } }."
   ```

1. On **Equipment Schedule** page image run `analyze_image_with_prompt(image_path, prompt)` with prompt:

   ```text
   "From this equipment schedule: extract antenna model numbers and physical dimensions (height, width, depth in feet).
   Return JSON: [ { model: <string>, height_ft: <float>, width_ft: <float>, depth_ft: <float> }, ... ]."
   ```

1. On **Tower Elevation** page image run `analyze_image_with_prompt()` with prompt:

   ```text
   "From this tower elevation: list ACL levels in vertical order with acl_level (1 = lowest).
   If present, capture ACL/RAD heights. Output:
   [ { acl_level: 1, rad_height_ft: <float or null> }, ... ]."
   ```

## PHASE 4 — Acquire **Post-Construction** Drone Evidence (by sector azimuth)

1. For each sector, call `get_tower_view_image_by_azimuth(...)` with:

   - `reference_lat`, `reference_lon`,
   - `target_azimuth` = sector's azimuth (degrees),
   - `site_id`, `construction_phase="postconstruction"`, and the appropriate `folder_name`.

   `folder_name` will be the full filepath to the image locations. Ex. `Sites/SITE001/images/postconstruction/Center In`.
   This will select the **best** post-construction image aligned with the target azimuth to minimize occlusion for that sector.
   Collect 1 view per sector/ACL.

## PHASE 5 — Detect & Measure **Actual** Antennas in Drone Images

**For each selected image:**

1. Step 5.1: Detect and Measure Antennas

   Call `generate_3d_bounding_boxes(image_path, site_id)` to detect antennas and compute physical measurements:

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
     "visualization_path": "Sites/SITE001/intermediate-image-results/IMG_001.jpg"
   }
   ```

   - Validate detection count matches planned specifications (±2 tolerance).
   - Extract `dimensions` for physical size verification.
   - Extract `distance.median_distance` for spatial positioning analysis.
   - Cite as `[DETECTION-{id}]` for evidence.

1. Step 5.2: Map Detections to Planned Specifications

   For each detection:
   - Verify `dimensions` match equipment schedule specifications (within ±10% tolerance).
   - Note any antennas that cannot be confidently matched.

## PHASE 6 — Planned vs. Actual Comparison (ANOM2)

For each **ACL → sector**, compare:

1. **Dimensional Verification:**
   - Compare actual `dimensions` (height, width, depth) vs. equipment schedule specifications.
   - **Mismatch** if any dimension differs by > 10%.

1. **Count Verification:**
   - Compare `number_of_detections` vs. planned antenna count.
   - **Mismatch** if counts differ.

**Severity (rule-specific for ANOM2):**
- **Critical** — Dimensional mismatch > 20% suggesting wrong equipment model installed, or antenna count mismatch.
- **Major** — Dimensional mismatch 10-20%.
- **Minor** — Dimensional mismatch < 10%.
- **Evidence Gap** — Detection failed, distance estimation unavailable, or image quality insufficient for measurement.

## PHASE 7 — Synthesis & Reporting (Report-Only)

1. **Evidence Catalog (with citations)** — list every CD page `(CD-PAGE-x)`, every image `(IMG-…)`, and every detection `(DETECTION-x)` with stable IDs.
1. **Analysis narrative** — reference your citations while explaining how measurements were derived and compared.
1. **Findings table** — ID | Type | Severity | Evidence | Rationale (no remediation text).
1. **Visualizations** — Include paths to 3D bounding box visualization images for visual evidence.
1. **Report Summary (No Notification)** — Timestamp, run ID/path, tool versions; explicitly state **no notifications sent**.
1. **References** — map `(IMG-*)`, `(CD-Page-*)`, and `(DETECTION-*)` to file names/paths/pages.

> The Reviewer checks that each mandatory step was performed and that the "no remediation" policy is respected.
> If anything's missing, they return **MISSING_STEPS** with targeted feedback; otherwise **COMPLETE**.

## Failure & Gap Handling (Detector policy)

- **NOT_FOUND/HARD_FAIL** on rule/site → minimal report + **ABORT** downstream.
- **Model errors** on detection → 1 retry; if still failing, record **Evidence Gap** and continue (never hallucinate).
- **Depth estimation failure** → continue with detection data only, note **Evidence Gap** for dimensional analysis.
- Every HARD_FAIL maps to **Missing Context** (essential) or **Evidence Gap** (other) so absence is explicit.

## REFERENCES

- **Ground Truth Curation** — authoritative **final** CD plans; equipment schedule specifications; ACL/sector/azimuth schema; dimensional tolerances.
- **Agent Design** — MCP skills; Detector/Reviewer responsibilities; evidence citation conventions; workflow; failure policy; report/JSON contracts.
- **3D Bounding Box Design** — Detection methodology; distance estimation calibration; visualization outputs.

---

Report must follow the format below:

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
- (DETECTION-1): Antenna detection ID 1 with 3D measurements
- (VIS-12): 3D visualization Sites/SITE001/intermediate-image-results/IMG_001.jpg

## Analysis
Discuss observations referencing (IMG-12), (CD-Page-7), (DETECTION-1), etc.

## Findings
| ID | Type                 | Severity | Evidence                          | Rationale |
|----|----------------------|----------|-----------------------------------|-----------|
| A1 | Dimensional Variance | Major    | (DETECTION-1), (CD-Page-7)        | <why>     |
| A2 | Distance Mismatch    | Minor    | (DETECTION-2), (CD-Page-8)        | <why>     |

## Report Summary (No Notification)
- Generated At: <UTC timestamp>
- Report ID: <ID or hash>
- Report Path: <path or URL>
- Dispatch: none (no notifications sent)

## References
(IMG-12): IMG_001.JPG (image)
(CD-Page-7): CDs.pdf (page 7)
(DETECTION-1): Antenna ID 1, confidence 0.95, dimensions {height: 6.0, width: 1.5, depth: 0.7} ft, distance 53.1 ft
(VIS-12): Sites/SITE001/intermediate-image-results/3d_boxes_IMG_001.jpg (3D visualization)

## Evaluation
PLANNED_ANTENNA_COUNT=<Total planned antenna counts as integer only>

ACTUAL_ANTENNA_COUNT=<Total actual antenna counts from detections as integer only>

DIMENSIONAL_MISMATCHES=<Number of dimensional mismatches as integer only>
```
