# Ground Truth Data Curation Plan

## 1. Purpose

Define a standardized method to curate **ground truth datasets** for training, validation, and evaluation of ML/AI models that detect antenna anomalies between **Construction Drawings (CDs)** and **drone imagery**.
This document establishes:

- How "ground truth" is defined
- How it will be curated, validated, and stored
- The structure and schema for both CD-based and image-based ground truth

The purpose of this ground truth data is threefold:

1. It is a prerequisite for model training, validation, and evaluation.
2. It allows a sequential process to be broken into discrete parts.
3. It increases familiarity with the data.

## 2. Scope

This plan applies to **tower sites** with corresponding **post-construction** drone images.
Ground truth will focus on antenna-related attributes — **count, position, azimuth, ring, and equipment configuration** — derived from:

- Antenna Plan **diagrams** in CD PDFs
- Drone imagery (closeout photos)

The scope covers **data curation** for training and evaluation datasets only.
Only record data for tower sites that have post-construction drone images.

## 3. Ground Truth Definition

### 3.1 Equipment Information Ground Truth

Equipment information can be extracted from construction drawings and drone images. From those sources, we need:

- Site information
- Equipment information
- Golden drone images

Site and equipment information will be primarily from construction drawings.
Drone images provide supplemental equipment information and serve as the source for golden drone images.

The **antenna plan diagrams** in the CD are the authoritative source for antenna configuration ground truth labels.
We will only consider the **final** plans in the CD (confirmed with the Subject Matter Expert). These correspond to the post-construction drone images.

There will be two tables for site information ground truth:

- site-ring-level data
- antenna-level data

The site-ring level data will have the following fields:

| Field Name             | Description                                                                 | Source / Extraction Reference                        |
|------------------------|------------------------------------------------------------------------------|------------------------------------------------------|
| filename               | Original construction drawing PDF filename                                  | File metadata                                        |
| site                   | Unique site identifier (e.g., SITE-010)                                      | Filename, title block                                |
| project_type           | Project classification (new build or amendment)                      | Title sheet / title block                            |
| latitude_in_dd         | Site latitude in decimal degrees from title sheet                                             | Title sheet / site information                              |
| longitude_in_dd        | Site longitude in decimal degrees from title sheet                                            | Title sheet / site information                               |
| ground_elevation       | Ground elevation (ft) at site base from title sheet                                           | Title sheet / site information                     |
| tower_elevation_page   | Page number of tower elevation diagram                                      | Sheet index, page number                                        |
| ring_position          | Ring index or RAD height for this record (1 = lowest)                       | Tower elevation diagram                              |
| total_number_of_rings  | Total number of antenna ring levels on structure                          | Tower elevation diagram                              |
| antenna_center_line      | Center line reference for antennas in ring                          | Tower elevation diagram annotation                   |
| antenna_diagram_page   | Page number of final antenna plan diagram                                    | Sheet index, page number                     |
| antenna_table_page     | Page number of antenna plan table (models, bands, tilts)                     | Sheet index, page number                             |
| final_antenna_count    | Count of antennas marked Final (per ring)                               | Antenna plan diagram                                |
| notes_cd               | Curator notes from CD review (ambiguities, assumptions)                      | Manual entry                                         |
| image_folder           | Drone imagery folder name containing site images (center, uplook, downlook) | Drone deliverable folder                            |
| drone_antenna_count    | Number of antenna faces fully visible in drone images           | Curated drone images                                 |
| notes_drone            | Curator notes from drone labeling (occlusions, quality issues)              | Manual entry during labeling                         |

The antenna-level data will have the following fields:

| Field Name      | Description                                                        | Source / Extraction Reference            |
|-----------------|--------------------------------------------------------------------|------------------------------------------|
| site            | Unique site identifier (e.g., SITE-010)                            | Filename, CD title block                 |
| ring_position   | Integer, Ring index (1 = lowest)                                              | Tower elevation diagram                  |
| sector          | String, Sector name (Alpha, Beta, Gamma, Delta)                            | Antenna plan diagram                     |
| azimuth_degrees | Integer, Sector azimuth in degrees                                          | Antenna plan diagram                     |
| antenna_position        | Integer, Antenna position within sector (1, 2, 3, ...); counter-clockwise.   | Antenna plan diagram                     |
| total_positions | Integer, Total number of mount positions on sector | Antenna plan diagram |
| model           | String, Antenna model designation (e.g., FFVV-65C-R3-V1, Nokia AEHC)          | Antenna plan diagram/table              |
| rad_height       | Integer, Radiation center height if different from ring (ACL/RAD height)        | Antenna plan diagram/table            |

## 4. Data Curation Workflow

1. Open relevant CDs
2. Identify relevant pages and begin recording
3. Identify ring (ACL) and related details
4. Count antennas in final diagrams
5. Use ring information to go to correct drone image folder
6. Count antennas in drone images
7. Save golden drone images

Once the site-ring-level table is complete, curate the antenna-level data.
Add antenna-level data to the appropriate view in the same Excel file.
If a specific entry is not available, use "n/a" as the null value.

The bulk of the ground truth curation will be done by domain experts.
Other individual contributors will contribute at least 2 sites.

## 5. Data Splitting Process

Split curated data randomly, stratified by site, into the following datasets:

| Dataset | Purpose |
|---------|----------|
| **Training set** | Labeled data for updating the agentic framework and its components |
| **Evaluation set** | Held-out data for measuring agentic framework performance |
| **Object detection labels** | Images and annotations for training/validation/testing the object detection pipeline |

### Splitting Guidelines

A properly randomized split is required to reliably measure performance. Failure to do so may introduce data biases that cause over- or underestimation of true performance.

Recommended approach:

1. Shuffle all labeled sites randomly.
2. Allocate a portion (e.g., 70%) to training and the remainder to evaluation.
3. Reserve a separate subset of sites exclusively for object detection labeling to prevent data leakage when tuning the agentic framework.
4. Document the split so results are reproducible.

## 6. Object Detection Labels

We want to label images in BOTH the training set and the object detection dataset.

- Labeled images in the training set can be used to evaluate techniques to calculate physical dimensions from drone images
  - Given the ground truth bounding boxes and the antenna models in the training data, we can use depth analysis or photogrammetry methods to determine the best approach
- Labeled images in the object detection dataset will be used exclusively to train the object detection model.
  - This separate dataset is important to prevent data leaking when tuning the agentic framework

In the first case, the antenna model derived from the CDs will be used to
evaluate the techniques for physical measurements.
This assumes that the ground truth bounding boxes can be matched with
the position recorded in the antenna-level ground truth.

## Appendix

### Antenna Position Convention

Antenna position in a sector starts from 1 and goes left to right when looking at the sector from the outside.
Then, for a top down diagram of the antennas, the position increments counter-clockwise, resetting for each sector.
The image below shows proper position convention.

![antenna-position-convention](antenna_position_convention.png)
