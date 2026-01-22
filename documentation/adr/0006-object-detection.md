# 0006. Object Detection Approaches for 3D Antenna Bounding Boxes

- Status: accepted
- Date: 2025-10-30
- Deciders: ADS Anomaly Detection Team
- Context: Need a scalable, accurate, and performant method to extract oriented (3D-projected) bounding boxes of cellular panel antennas from tower imagery to drive depth, clustering (ACL), orientation, and downstream analytics.

![Oriented Object Detection Approaches](./assets/oriented-bounding-box-detection-process.drawio.png)

## Context

We must derive oriented bounding boxes (OBB) for panel antennas in tower images and then enrich them with depth,
clustering, ACL, and orientation metadata. Two distinct methodological families emerged:

1. Segmentation-Based OBB Fitting
1. Direct OBB Detection

We need to decide which approach(s) we standardize on, considering accuracy, latency, compute cost, licensing, data
requirements, and Azure integration. The central constraint is the **complexity and cost of oriented bounding box
(OBB) labeling**: corner ordering, rotation angle consistency, dataset size requirements, and QA overhead create a
high friction path for Direct OBB models. Both approaches ultimately require image-labeled data; the distinction is
that AABB labeling is natively supported in Azure ML labeling tools, while OBB requires custom labeling workflows
that Azure ML does not natively provide, increasing annotation effort and operational overhead.

## Decision Drivers

- High accuracy for varied antenna shapes and partial occlusions (research needs)
- Latency and throughput requirements for production / real-time scenarios
- Availability of labeled training data (both need image labels; OBB requires more complex oriented labeling)
- Operational simplicity and maintainability of the pipeline
- GPU memory footprint and cost
- Licensing constraints (AGPL for YOLO-OBB) and internal usage model
- Azure ecosystem integration (AML, Custom Vision, deployment workflows)
- Flexibility to extend to new antenna types with or without training
- Service longevity and long-term support (Custom Vision retiring 2028)

## Methodology for OBB Detection

1. Segmentation-Based OBB: Axis-aligned bounding boxes (AABB) → segmentation (SAM2 / Florence-2) → fit OBB → depth & analysis.
1. Direct OBB Detection: Single model (e.g., YOLO-OBB) predicts oriented boxes → depth & analysis.

## Implementation Options

| Option | Methodology | Detection | Segmentation | Depth | Key Pros | Key Cons |
|--------|-------------|-----------|-------------|-------|----------|----------|
| 1A | Segmentation | Custom AML bbox model | SAM2/Florence-2 | Metric depth model | Domain-specific training, AML-native labeling | Slow, multi-stage |
| 1B ⚠️ | Segmentation | Custom Vision bbox | SAM2/Florence-2 | Metric depth model | Low-code training, AML-native labeling | Retiring 2028, not recommended for new projects |
| 2A | Direct OBB | YOLO-OBB | N/A | Metric depth model | 30–60× faster, simpler | Needs OBB annotations (not AML-native), license (AGPL) |

> **Note**: Azure Custom Vision (Option 1B) is scheduled for retirement in 2028 and is not recommended for new implementations.

## High-Level Comparison

### Segmentation-Based OBB (Methodology 1)

**Pros**:

- More accurate for complex antenna shapes and perspectives
- Better handling of occlusions through pixel-level segmentation
- Provides additional pixel-level masks for further analysis
- Can work with simpler AABB training (AML-native labeling)
- Parallelogram fitting handles perspective distortion well
- Can segment partially visible or occluded antennas

**Cons**:

- Slower (~40-50 seconds per image)
- Higher memory requirements (~8GB GPU)
- More complex pipeline (three major steps before depth)
- Requires larger models (mainly for segmentation)
- OBB accuracy depends on segmentation mask quality
- Not suitable for real-time or video processing

### Direct OBB Detection (Methodology 2)

**Pros**:

- Much faster (~50-100ms per image, 30-60x speedup)
- Lower memory usage (~2-3GB GPU)
- Simpler single-stage pipeline
- Real-time capable (suitable for video streams)
- Direct OBB output (no post-processing needed)
- Smaller model size (~100-200MB)
- Production-ready performance

**Cons**:

- Requires labeled training data with OBB annotations (not AML-native)
- More complex annotation process (corner ordering, rotation angles)
- Less accurate for unusual perspectives or complex shapes
- May struggle with heavy occlusions
- Needs retraining for new antenna types
- Fixed to trained object classes
- AGPL-3.0 license (internal use fine; external distribution requires review)

### Comparison Summary

| Aspect | Segmentation-Based | Direct OBB |
|--------|-------------------|------------|
| **Latency** | ~40-50 s/image | ~50-100 ms/image |
| **GPU Memory** | ~8GB | ~2-3GB |
| **Model Size** | Large (detection + segmentation) | Small (~100-200MB) |
| **Pipeline Stages** | 3 (detection → segmentation → OBB fit) | 1 (direct OBB) |
| **Annotation** | AABB (AML-native) | OBB (custom workflow) |
| **Occlusion Handling** | Excellent (pixel-level) | Moderate (bbox-level) |
| **Perspective Accuracy** | Excellent (parallelogram fit) | Good (depends on training) |
| **Real-time Capable** | No | Yes |
| **Flexibility** | High (works with varied types) | Medium (fixed to trained classes) |
| **Licensing** | Open/permissive | AGPL-3.0 |

## Licensing Notes

YOLO-OBB’s AGPL-3.0 license permits internal usage without open-sourcing the entire codebase. External distribution, embedding in publicly accessible SaaS, or providing public API endpoints including its functionality may trigger obligations (source availability). Track usage scenarios; legal review prior to external exposure.

## Conclusion & MVE Decision

For the Minimum Viable Experiment (MVE) we adopt a **segmentation-based staged approach centered on axis-aligned bounding boxes (AABB) plus selective mask refinement**, prioritizing avoidance of the labeling burden inherent in Direct OBB. This choice is driven by:

- Both scenarios still require labeled images; AABB bounding boxes are simpler and natively supported in Azure ML labeling tools, while OBB labeling lacks native AML support and would delay progress.
- Lack of oriented bounding box annotations (would delay progress and require extensive QA).
- High complexity of OBB labeling (corner ordering, consistent rotation definition, quality control) and lack of native AML tooling.
- Need to validate downstream enrichment (depth, ACL grouping, coarse orientation) without committing to expensive specialized oriented annotations.
- Desire to instrument metrics early (latency, recall, orientation heuristics) before angle optimization.
