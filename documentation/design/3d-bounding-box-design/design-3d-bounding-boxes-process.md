# 3D Bounding Box Extraction Pipeline - Design Document

## Overview

This document describes the complete pipeline for detecting antennas in images and extracting 3D bounding boxes with orientation information. The system combines state-of-the-art computer vision models for detection, segmentation, and depth estimation to create accurate 3D representations of antenna arrays.

---

## 3D Bounding Box Detection Process

![3D Bounding Box Detection Process Diagram](../assets/3d-bounding-box-detection-process.drawio.png)

---

## Detection Methodologies

There are **two main methodologies** for obtaining oriented bounding boxes (OBB) from antenna images:

### Methodology 1: Segmentation-Based OBB (Selected for MVE)

**Pipeline**: `Regular Bounding Box Detection → Segmentation → OBB Fitting`

This methodology uses regular (axis-aligned) bounding box detection first, then applies segmentation to get precise object boundaries, and finally fits oriented bounding boxes (parallelograms) to the segmented regions.

**Process**:

1. Detect objects with regular bounding boxes
1. Segment each detected object to get precise pixel-level masks
1. Fit parallelogram (oriented bounding box) to segmentation mask
1. Continue with depth estimation and analysis

### Methodology 2: Direct OBB Detection (Future Option)

**Pipeline**: `Direct OBB Detection → No Segmentation Required`

This methodology uses models trained specifically to detect oriented bounding boxes directly, skipping the segmentation step entirely.

**Process**:

1. Detect objects with oriented bounding boxes directly (using YOLO-OBB)
1. Continue with depth estimation and analysis (same as Methodology 1)

**Note**: After obtaining oriented bounding boxes (via either methodology), the remaining pipeline steps (depth estimation, clustering, ACL assignment, orientation calculation, and 3D visualization) are identical.

### Methodology Decision

**For detailed methodology comparison, pros/cons analysis, and decision rationale, see [ADR 0006: Object Detection Approaches](../../adr/0006-object-detection-approaches.md).**

**Summary**: The MVE adopts **Segmentation-Based OBB (Methodology 1)** due to simpler AABB labeling (AML-native support) and avoidance of complex OBB annotation workflows. Direct OBB may be considered post-MVE if empirical metrics justify the annotation investment.

---

## Implementation Approaches

### For Methodology 1 (Segmentation-Based OBB)

#### Implementation Option 1A: Azure Machine Learning (AML) with Custom Detection Model

##### Option 1A - Pipeline Components

- **Detection**: Train custom model in AML for regular bounding box detection
- **Segmentation**: Host SAM2 or Florence-2 in AML
- **Depth Analysis**: Host Depth Anything V2 in AML

##### Option 1A - Advantages

- ✅ Full control over detection model training
- ✅ Can fine-tune for specific antenna types
- ✅ All components hosted in Azure ecosystem
- ✅ Scalable compute resources

##### Option 1A - Use Case

When you need custom-trained detection models and full Azure integration

---

#### Implementation Option 1B: Azure Custom Vision + AML ⚠️

##### Option 1B - Pipeline Components

- **Detection**: Use Azure Custom Vision for regular bounding box detection
- **Segmentation**: Host SAM2 or Florence-2 in AML
- **Depth Analysis**: Metric depth estimation model (e.g., Depth Anything V2, MiDaS, ZoeDepth)

##### Option 1B - Advantages

- ✅ Easier to train detection models (no-code/low-code)
- ✅ Quick iteration on detection training
- ✅ Managed service for object detection
- ✅ Good for teams without deep ML expertise

##### Option 1B - Disadvantages

- ⚠️ **Scheduled for retirement in 2028** - Not recommended for new implementations
- ⚠️ Limited long-term support and feature development

##### Option 1B - Use Case

Legacy implementations only; not recommended for new projects

---

### For Methodology 2 (Direct OBB Detection)

#### Implementation Option 2A: Azure Machine Learning with YOLO-OBB

##### Option 2A - Pipeline Components

- Detection: Train YOLO-OBB in AML for direct oriented bounding box detection
- Depth Analysis: Metric depth estimation model (e.g., Depth Anything V2, MiDaS, ZoeDepth)
- No Segmentation Required

##### Option 2A - Advantages

- ✅ Fastest inference (~50-100ms per image)
- ✅ Simpler pipeline (no segmentation step)
- ✅ Real-time capable
- ✅ All components in Azure ecosystem
- ✅ Production-ready deployment

##### Option 2A - Requirements

- ❌ Requires labeled training data with OBB annotations
- ❌ More complex annotation process
- ⚠️ AGPL-3.0 license (only affects external distribution/SaaS; internal use allowed without open-sourcing)
- ❌ Azure ML Data Labeling has limited native OBB support (use free open-source tools: CVAT, LabelImg-OBB, or Labelme)

##### Option 2A - Free OBB Annotation Tools

- **CVAT** (Open-source): Supports rotated boxes, polygon-to-OBB conversion, team collaboration, web-based
- **LabelImg-OBB** (Open-source): Fork of LabelImg specifically for oriented bounding boxes, desktop app
- **Labelme** (Open-source): Polygon annotations that can be converted to OBB, Python-based

##### Option 2A - Use Case

Production deployments requiring fast, real-time processing with Azure infrastructure

---

## Common Pipeline Steps (After OBB Extraction)

Regardless of which methodology or implementation option is used to obtain oriented bounding boxes, the following steps are identical:

### Depth Estimation

**Model**: Metric depth estimation model (e.g., Depth Anything V2, MiDaS, ZoeDepth)

**Purpose**: Estimate distance in meters for each detected antenna

#### Quick Process Overview

1. Run depth model on full image
1. Extract depth values for each OBB region
1. Calculate median depth (robust to outliers)
1. Store depth statistics (mean, min, max, std)

#### Quick Output Summary

Distance in meters for each antenna

---

### Distance-Based Clustering

#### Clustering Purpose

Group antennas at similar distances (likely on same tower face)

#### Clustering Algorithm Overview

1. Extract distance values for all antennas
1. Group antennas with distance difference < 0.5m
1. Identify closest cluster
1. (Optional) Filter to keep only closest cluster

#### Clustering Threshold

0.5m (accounts for typical tower face depth + measurement uncertainty)

---

### ACL (Antenna Center Line) Assignment

#### ACL Purpose

Assign vertical grouping based on height position

#### ACL Algorithm Overview

1. Extract Y-coordinates (vertical positions) of antenna centers
1. Sort antennas top to bottom
1. Group antennas with vertical distance < 200 pixels
1. Assign sequential ACL numbers (0, 1, 2, ...)

#### ACL Output Summary

ACL number for each antenna indicating horizontal mounting level

---

### Orientation, Tilt and Dimension Calculation

#### Orientation Purpose

Calculate antenna orientation angles and dimensions

#### Calculated Values

- **Azimuth**: Horizontal orientation angle (from OBB edge vectors)
- **Tilt**: Deviation from vertical (0° = perfectly vertical)
- **Aspect Ratio**: Height/width ratio
- **Dimensions**: Length, Width and Depth

#### Orientation Output Summary

Orientation metadata for each antenna along with dimensions

---

### 3D Bounding Box Visualization

#### Visualization Purpose

Create visual representation showing 3D perspective

#### Visualization Algorithm Overview

1. Calculate depth-based offset for perspective
1. Create front face (original OBB)
1. Create back face (offset OBB)
1. Draw connecting edges
1. Apply semi-transparent fills
1. Add labels with ID, ACL, distance, and angle

#### Visualization Output Summary

`[image]_3d_boxes.jpg` - Primary visual output

---

## Output Files

All methodologies and implementation options produce the same output files:

### Generated Images

1. **`[image]_detection.jpg`** (Methodology 1 only)
   - Shows regular bounding box detections
   - Before segmentation

1. **`[image]_segmentation.jpg`** (Methodology 1 only)
   - Semi-transparent colored masks
   - Shows precise antenna boundaries

1. **`[image]_oriented_boxes.jpg`**
   - Oriented bounding boxes (parallelograms)
   - Numbered labels
   - Generated for both methodologies

1. **`[image]_depth.jpg`**
   - Distance labels on each antenna
   - Format: "#ID: XX.Xm"

1. **`[image]_depth_with_acl.jpg`**
   - Distance + ACL labels
   - Format: "#ID ACLX: XX.Xm"

1. **`[image]_3d_boxes.jpg`** ⭐ **PRIMARY OUTPUT**
   - 3D perspective bounding boxes
   - Labels: "#ID ACLX: XX.Xm | YYY°"
   - Same regardless of methodology used

### Example JSON Metadata

```json
{
  "metadata": {
    "total_antennas": 8,
    "source_image": "IMG_001.jpg"
   },
  "antennas": [
    {
      "id": 1,
      "confidence": 0.895,
      "bbox": [1234.5, 567.8, 1345.6, 789.0],
      "oriented_bbox": [
        [1234.5, 567.8],
        [1345.6, 570.2],
        [1343.2, 789.0],
        [1232.1, 786.6]
      ],
      "dimensions": [
         1, 2, 3
      ],
      "orientation": {
        "azimuth_degrees": -12.3,
        "tilt_degrees": 8.5
      },
      "depth": {
        "distance_meters": 16.2
      },
      "acl": 0,
      "sector": 0
    }
  ]
}
```

---

## Conclusion

This pipeline supports oriented bounding box extraction from antenna images and enriches them with depth, clustering, ACL assignment, orientation, and 3D visualization metadata.

**Key Insight**: After oriented bounding boxes are obtained (via either methodology), all subsequent processing (depth, clustering, ACL, orientation, 3D visualization) remains identical, ensuring consistent output quality regardless of the chosen approach.

**Methodology Decision**: See [ADR 0006: Object Detection Approaches](../../adr/0006-object-detection-approaches.md) for detailed comparison and selection rationale.

---

## Pipeline Algorithm Description

The following sections describe the 5-step pipeline for antenna detection and 3D bounding box visualization. This implementation follows the process outlined in [3d-bounding-box-detection-process.drawio.png](../assets/3d-bounding-box-detection-process.drawio.png), though step numbering may differ slightly from the diagram.

**Reference Implementation**: See `src/` directory for sample implementation code that demonstrates each pipeline step.

### Step 1: Object Detection and Oriented Bounding Box Generation

#### Step 1 - Purpose

Detect antennas and compute oriented bounding boxes (parallelograms) that represent 3D rectangular panels viewed in 2D perspective

#### Step 1 - Input

- Tower image (any resolution)
- Confidence threshold (typically 0.5-0.7 for trained models)
- Aspect ratio constraints (2.0 - 6.0 for vertical panels)

#### Step 1 - Process

1. **Initial Detection** (Custom Model Trained in AML)
   - Extract visual features from input image
   - Generate bounding box proposals with confidence scores
   - Apply Non-Maximum Suppression (NMS) to remove duplicate detections
   - Filter by confidence score and aspect ratio constraints
   - Return axis-aligned bounding boxes (AABB)

1. **Segmentation** (SAM2 or Florence-2)
   - For each detected bounding box:
     - Use bbox as spatial prompt for segmentation model
     - Generate precise pixel-level segmentation mask
     - Constrain mask to bounding box region

1. Oriented Bounding Box (OBB) Fitting
   - Extract contours from segmentation mask
   - Compute convex hull for robust corner detection
   - Identify 4 extreme corner points
   - Apply parallelogram constraint (diagonals bisect each other)
   - Adjust points to minimize deviation while maintaining parallel sides
   - Filter by aspect ratio to ensure valid antenna shapes

#### Mathematical Foundation

Parallelogram constraint: In a parallelogram, diagonals bisect each other.
Given 4 corner points, adjust them so that the midpoint of diagonal p0-p2 equals the midpoint of diagonal p1-p3.

**Why Parallelograms?**

Panel antennas are rectangular in 3D space. Under perspective projection, rectangles become parallelograms (opposite sides remain parallel). This representation accurately captures antenna orientation in 2D images.

#### Step 1 Output

- Regular bounding boxes `[x1, y1, x2, y2]`
- Oriented bounding boxes (4 corner points forming parallelograms)
- Segmentation masks
- Detection confidence scores

**Sample Implementation**: See `src/oriented_bbox_detection.py` for a reference implementation of detection, segmentation, and OBB fitting.

---

### Step 2: Depth Estimation

#### Step 2 - Purpose

Estimate physical distance in meters from camera to each detected antenna

#### Step 2 - Model

Metric depth estimation model (e.g., Depth Anything V2, MiDaS, ZoeDepth)

#### Step 2 - Model Architecture (Depth Anything V2)

- Encoder: Vision Transformer (ViT) with variants: ViT-S (small/fast), ViT-B (base), ViT-L (large/accurate)
- Decoder: Dense Prediction Transformer (DPT)
- Training: Metric depth calibrated on outdoor datasets (KITTI for infrastructure, Hypersim for general scenes)

#### Step 2 - Input

- Original tower image
- Oriented bounding boxes from Step 1

#### Step 2 - Process

1. Full Image Depth Map
   - Resize input image to model input size (typically 518x518)
   - Pass through Vision Transformer encoder to extract multi-scale features
   - DPT decoder fuses features and predicts dense depth map
   - Scale predictions to metric depth (meters) using dataset calibration

1. Per-Antenna Depth Extraction
   - For each oriented bounding box:
     - Extract all depth values within the bounding box region
     - Compute depth statistics (median, mean, min, max, standard deviation)
     - Use **median depth** as primary distance measure (robust to outliers)

#### Step 2 - Depth Statistics Per Antenna

- `distance_meters`: Median depth (primary measure)
- `mean_depth`: Average depth across bbox
- `min_depth`: Closest point in bbox
- `max_depth`: Farthest point in bbox
- `std_depth`: Depth variation (indicates surface flatness)

#### Step 2 Output

- Full scene depth map visualization
- Distance in meters for each antenna
- Depth statistics for quality assessment

**Sample Implementation**: See `src/antenna_depth_estimator.py` for depth estimation and statistics calculation.

---

### Step 3: Distance-Based Clustering

#### Step 3 - Purpose

Group antennas at similar distances from the camera, typically indicating they are mounted on the same tower face or depth plane

#### Step 3 - Input

- Antennas with depth information from Step 2
- Distance threshold (default: 0.4 meters)

#### Step 3 - Clustering Algorithm

1. Sort by Distance
   - Extract distance values for all antennas
   - Sort antennas from closest to farthest

1. Greedy Cluster Formation
   - Start with the first (closest) antenna
   - Add subsequent antennas to current cluster if:
     - Maximum distance difference within cluster stays ≤ threshold
   - When threshold would be exceeded, start a new cluster
   - Continue until all antennas are assigned

1. Identify Closest Cluster
   - Calculate average distance for each cluster
   - Find cluster with minimum average distance

1. Optional Filtering
   - Keep only antennas in the closest cluster
   - Discard antennas on more distant tower faces

#### Step 3 - Distance Threshold Selection

0.4-0.5 meters

- Typical tower face depth: 0.2-0.3m
- Measurement uncertainty buffer: +0.1-0.2m
- Ensures separation between different tower faces while grouping antennas on same face

#### Step 3 Output

- Cluster assignments for all antennas
- Closest cluster identification
- Optionally filtered antenna list (closest cluster only)

**Sample Implementation**: See `src/antenna_clustering.py` for greedy clustering algorithm and cluster filtering.

---

### Step 4: ACL (Antenna Center Line) Assignment

#### Step 4 - Purpose

Assign ACL numbers based on vertical position, grouping antennas mounted at the same height level

#### Step 4 - ACL Definition

A horizontal mounting line where multiple antennas are aligned vertically in the image

#### Step 4 - Input

- Antennas from Step 3 (optionally filtered to closest cluster)
- Vertical proximity threshold (default: 200 pixels)

#### Step 4 - Clustering Algorithm

1. Extract Vertical Positions
   - Get Y-coordinate of each antenna center from OBB points
   - Y increases downward in image coordinates

1. Sort Top to Bottom
   - Sort all antennas by Y-coordinate (ascending)
   - First antenna gets ACL number 0

1. Assign ACL Numbers
   - For each antenna (after the first):
     - Measure vertical distance from previous antenna
     - If distance > threshold: increment ACL number (new mounting level)
     - If distance ≤ threshold: use same ACL number (same mounting level)
   - Result: Sequential ACL numbers (0, 1, 2, ...) from top to bottom

#### Step 4 - Threshold Selection

200 pixels

- Typical image height: 3000-4000 pixels
- Typical antenna height in image: 200-400 pixels
- Threshold ensures antennas at same level are grouped while separating different levels

#### Step 4 Output

- ACL number (0, 1, 2, ...) for each antenna
- ACL statistics (number of antennas per ACL level)

**Sample Implementation**: See `src/antenna_height_clustering.py` for vertical position clustering and ACL assignment.

---

### Step 5: 3D Bounding Box Visualization and Orientation

#### Step 5 - Purpose

Create visual representation showing antenna position in 3D space, orientation angles, and physical relationships

#### Step 5 - Input

- Antennas with depth and ACL from Steps 2-4
- Oriented bounding boxes from Step 1

#### Step 5 - Visualization Process

1. Depth-Based 3D Offset Calculation
   - Normalize depth to [0, 1] range
   - Calculate depth factor: closer objects = larger offset (stronger perspective)
   - Scale offset by antenna bounding box dimensions
   - Clamp offset to visible range (10-40 pixels)

1. 3D Box Construction
   - Front face: Original OBB parallelogram (4 corner points)
   - Back face: Offset OBB points (+X right, -Y up to simulate perspective)
   - Connecting edges: Lines from each front corner to corresponding back corner
   - Face fills: Semi-transparent colors (back face darker, top/right faces medium)

1. Orientation Angle Calculation
   - Extract edge vectors from OBB corners
   - Identify vertical edge (longer) and horizontal edge (shorter)
   - Calculate azimuth: angle of horizontal edge relative to image X-axis
   - Calculate tilt: deviation of vertical edge from true vertical (90°)
   - Compute aspect ratio: height/width of OBB

1. Label Rendering
   - Construct label: "#ID ACLX: distance | azimuth°"
   - Position at antenna center
   - Draw with contrasting background for visibility

#### Step 5 - Orientation Metrics

- **Azimuth** (-180° to +180°): Horizontal rotation angle
  - 0°: Pointing right
  - 90°: Pointing down
  - ±180°: Pointing left
  - -90°: Pointing up
- **Tilt** (0° to 90°): Vertical alignment deviation
  - 0°: Perfectly vertical
  - < 5°: Nearly vertical
  - 5-15°: Slight tilt
  - > 45°: Significant tilt/horizontal
- **Aspect Ratio**: Height/width (typical antennas: 2.0-4.5)

#### Step 5 - Output Visualizations

1. `[image]_detection.jpg` - Initial bounding boxes
1. `[image]_segmentation.jpg` - Segmentation masks
1. `[image]_oriented_boxes.jpg` - Parallelogram overlays
1. `[image]_depth.jpg` - Distance labels
1. `[image]_depth_map.jpg` - Full depth visualization
1. `[image]_depth_closest.jpg` - Filtered to closest cluster (optional)
1. `[image]_depth_with_acl.jpg` - Distance + ACL labels
1. **`[image]_3d_boxes.jpg`** ⭐ **PRIMARY OUTPUT** - 3D perspective boxes with full metadata

#### Step 5 - JSON Metadata Export

Complete structured data including:

- Detection metadata (model versions, parameters)
- Per-antenna data (bbox, OBB, depth, orientation, ACL, cluster)
- Depth statistics (min/max/mean/median distances)

**Sample Implementation**: See `src/antenna_depth_estimator.py` for 3D box rendering, orientation calculation, and JSON export logic. The main orchestration is demonstrated in `src/run_with_depth.py`.

---

## Data Flow Summary

**Pipeline Flow**:

```text
Input Image
    ↓
[Step 1] Detection → Segmentation → OBB Fitting
    ↓ (detections with OBB)
[Step 2] Depth Estimation
    ↓ (detections + depth)
[Step 3] Distance Clustering
    ↓ (detections + depth + cluster)
[Step 4] ACL Assignment
    ↓ (detections + depth + cluster + ACL)
[Step 5] 3D Visualization + Orientation
    ↓
Output: 3D Boxes + JSON Metadata
```

**Data Structure Evolution**:

```text
Detection → +OBB → +Depth → +Cluster → +ACL → +Orientation
```

Each step enriches the detection object with additional metadata while preserving all previous information.

---

## Final Output Files

### Visualizations (8 Images)

1. **`[image]_detection.jpg`**
   - Regular 2D bounding boxes from initial detection
   - Color-coded by antenna ID

1. **`[image]_segmentation.jpg`**
   - Semi-transparent colored segmentation masks
   - Shows precise antenna boundaries

1. **`[image]_oriented_boxes.jpg`**
   - Parallelogram overlays representing 2D antenna orientation
   - Numbered labels

1. **`[image]_depth.jpg`**
   - Parallelograms with distance labels
   - Format: "#ID: XX.Xm"

1. **`[image]_depth_map.jpg`**
   - Full scene depth visualization
   - Color-coded heatmap (TURBO colormap)

1. **`[image]_depth_closest.jpg`** (if filtering enabled)
   - Only antennas in closest distance cluster
   - Same format as depth.jpg

1. **`[image]_depth_with_acl.jpg`**
   - Distance + ACL labels
   - Format: "#ID ACLX: XX.Xm"

1. **`[image]_3d_boxes.jpg`** ⭐ **PRIMARY OUTPUT**
   - 3D perspective bounding boxes
   - Front/back faces with semi-transparent fills
   - Connecting edges showing depth
   - Labels: "#ID ACLX: XX.Xm | YYY°"

### JSON Metadata

Complete structured output with:

```json
{
  "metadata": {
    "total_antennas": 8,
    "source_image": "IMG_001.jpg",
    "encoder": "vitl",
    "metric_depth_model": "kitti",
    "max_depth": 40.0,
    "depth_statistics": {
      "min_distance_m": 15.2,
      "max_distance_m": 18.7,
      "mean_distance_m": 16.8,
      "median_distance_m": 16.5,
      "std_distance_m": 1.2
    }
  },
  "antennas": [
    {
      "id": 0,
      "label": "any panel antenna mounted to a cellular tower",
      "confidence": 0.895,
      "bbox": [1234.5, 567.8, 1345.6, 789.0],
      "oriented_bbox": [
        [1234.5, 567.8],
        [1345.6, 570.2],
        [1343.2, 789.0],
        [1232.1, 786.6]
      ],
      "orientation": {
        "azimuth_degrees": -12.3,
        "azimuth_radians": -0.215,
        "description": "diagonal-up-right"
      },
      "tilt": {
        "tilt_degrees": 8.5,
        "tilt_radians": 0.148,
        "vertical_angle_degrees": 81.5,
        "description": "slight-tilt"
      },
      "aspect_ratio": 3.24,
      "depth": {
        "distance_meters": 16.2,
        "mean_depth": 16.3,
        "min_depth": 15.8,
        "max_depth": 16.7,
        "std_depth": 0.23,
        "bbox_area": 24356
      },
      "acl": 0,
      "cluster": 0
    }
  ]
}
```
