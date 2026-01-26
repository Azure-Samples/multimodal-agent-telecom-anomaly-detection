# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
Run antenna detection with depth estimation.

This script integrates the oriented bounding box detection with depth
estimation.
"""

import cv2
from pathlib import Path
from oriented_bbox_detection import OrientedBoundingBoxDetector
from antenna_depth_estimator import AntennaDepthEstimator
from antenna_clustering import AntennaClusterer
from antenna_height_clustering import AntennaHeightClusterer


def main():
    """Main function."""
    # Configuration variables (modify these as needed)
    # ===============================================
    
    # IMPORTANT: All bounding boxes (regular, oriented, 3D) use the same
    # sequential 'id' field (1, 2, 3...) for tracking throughout the
    # entire pipeline. This ID is assigned at the very beginning during
    # OWL detection and persists through all subsequent steps (segmentation,
    # depth, clustering, ACL, visualization).
    
    # Get script directory for absolute paths
    script_dir = Path(__file__).parent
    
    # Input/Output
    image_path = str(script_dir / "output" / "IMG_001.jpg")
    image_path = str(script_dir / "output" / "IMG_002.jpg")
    image_path = str(script_dir / "output" / "IMG_003.jpg")

    output_dir = str(script_dir / "output")  # Output directory
    
    # Detection settings
    text_queries = [
        "any pannel antenna mounted to a cellular tower",
    ]

    score_threshold = 0.18
    max_height_to_width_ratio = 6
    
    # Depth estimation settings
    encoder = 'vitl'  # 'vits' (faster) or 'vitb' or 'vitl' (more accurate)
    metric_depth = 'kitti'  # 'hypersim' (general) or 'kitti' (outdoor)
    max_depth = 40.0  # Maximum depth in meters
    
    # Clustering settings
    distance_threshold = 0.4  # Max distance difference (m) for same cluster
    filter_to_closest = True  # Only keep antennas in closest cluster
    
    height_threshold = 200  # Max vertical pixel difference for same ACL
    assign_acl = True  # Assign ACL (Antenna Center Line) numbers by height
    
    # ===============================================

    # Setup output directory
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    print("=" * 80)
    print("ANTENNA DETECTION WITH DEPTH ESTIMATION")
    print("=" * 80)
    print(f"Input image: {image_path}")
    print(f"Output directory: {output_dir}")
    print()

    # Step 1: Detect antennas and generate oriented bboxes
    print("Step 1/5: Detecting antennas and generating oriented bboxes...")
    detector = OrientedBoundingBoxDetector(
        segmentation_model="sam",
        model_name="facebook/sam2-hiera-large"
    )
    (regular_bbox_img, oriented_bbox_img,
     segmentation_img, detections) = detector.detect_with_oriented_boxes(
        image_path=image_path,
        text_queries=text_queries,
        score_threshold=score_threshold,
        max_height_to_width_ratio=max_height_to_width_ratio
    )

    # Save detection images
    base_name = Path(image_path).stem
    regular_path = Path(output_dir) / f"{base_name}_detection.jpg"
    oriented_path = Path(output_dir) / f"{base_name}_oriented_boxes.jpg"
    seg_path = Path(output_dir) / f"{base_name}_segmentation.jpg"

    # All images are numpy arrays (OpenCV format)
    cv2.imwrite(str(regular_path), regular_bbox_img)
    cv2.imwrite(str(oriented_path), oriented_bbox_img)
    cv2.imwrite(str(seg_path), segmentation_img)

    print(f"  ✓ Detected {len(detections)} antennas")
    print()

    # Step 2: Estimate depth for each antenna
    print("Step 2/5: Estimating antenna distances from camera...")
    depth_estimator = AntennaDepthEstimator(
        encoder=encoder,
        metric_depth=metric_depth,
        max_depth=max_depth
    )

    # Estimate depths
    depth_map, detections_with_depth = (
        depth_estimator.estimate_antenna_depths(
            image_path, detections
        )
    )

    # Generate depth visualization
    depth_viz_path = str(Path(output_dir) / f"{base_name}_depth.jpg")
    depth_map_path = str(Path(output_dir) / f"{base_name}_depth_map.jpg")
    depth_json_path = str(Path(output_dir) / f"{base_name}_depth.json")

    depth_estimator.draw_depth_visualization(
        image_path, detections_with_depth, depth_viz_path
    )
    depth_estimator.create_depth_map_visualization(depth_map, depth_map_path)
    depth_estimator.export_to_json(
        detections_with_depth, depth_json_path, image_path
    )

    # Print depth statistics
    distances = [d['depth']['distance_meters'] for d in detections_with_depth]
    print(f"  ✓ Estimated depths for {len(detections_with_depth)} antennas")
    print(f"    - Min distance: {min(distances):.1f}m")
    print(f"    - Max distance: {max(distances):.1f}m")
    print(f"    - Mean distance: {sum(distances)/len(distances):.1f}m")
    print()

    # Step 3: Cluster antennas by distance and filter to closest
    print("Step 3/5: Clustering antennas by distance...")
    clusterer = AntennaClusterer(distance_threshold=distance_threshold)
    
    if filter_to_closest:
        # Filter to only keep antennas in the closest cluster
        filtered_detections = clusterer.filter_to_closest_cluster(
            detections_with_depth
        )
        
        # Generate filtered visualizations
        filtered_viz_path = str(
            Path(output_dir) / f"{base_name}_depth_closest.jpg"
        )
        filtered_json_path = str(
            Path(output_dir) / f"{base_name}_depth_closest.json"
        )
        
        depth_estimator.draw_depth_visualization(
            image_path, filtered_detections, filtered_viz_path
        )
        depth_estimator.export_to_json(
            filtered_detections, filtered_json_path, image_path
        )
        
        print(f"\n  ✓ Filtered to closest cluster")
        print(f"    - Original antennas: {len(detections_with_depth)}")
        print(f"    - Closest cluster: {len(filtered_detections)}")
        print()
    else:
        filtered_detections = detections_with_depth
    
    # Step 4: Assign ACL numbers based on height position
    print("Step 4/5: Assigning ACL numbers by height position...")
    height_clusterer = AntennaHeightClusterer(height_threshold=height_threshold)
    
    if assign_acl:
        # Assign ACL (Antenna Center Line) numbers to all antennas
        final_detections = height_clusterer.assign_acl_numbers(
            filtered_detections
        )
        
        # Generate final visualization with ACL labels
        final_viz_path = str(
            Path(output_dir) / f"{base_name}_depth_with_acl.jpg"
        )
        final_json_path = str(
            Path(output_dir) / f"{base_name}_depth_with_acl.json"
        )
        
        depth_estimator.draw_depth_visualization(
            image_path, final_detections, final_viz_path
        )
        depth_estimator.export_to_json(
            final_detections, final_json_path, image_path
        )
        
        # Count antennas per ACL
        acl_counts = {}
        for det in final_detections:
            acl = det.get('acl', 0)
            acl_counts[acl] = acl_counts.get(acl, 0) + 1
        
        print(f"\n  ✓ ACL numbers assigned")
        print(f"    - Total antennas: {len(final_detections)}")
        print(f"    - Total ACLs: {len(acl_counts)}")
        for acl in sorted(acl_counts.keys()):
            print(f"      ACL {acl}: {acl_counts[acl]} antennas")
        print()
    else:
        final_detections = filtered_detections
    
    # Step 5: Draw 3D bounding boxes showing antenna orientations
    print("Step 5/5: Drawing 3D bounding boxes with orientations...")
    bbox_3d_path = str(Path(output_dir) / f"{base_name}_3d_boxes.jpg")
    
    depth_estimator.draw_3d_boxes(
        image_path, final_detections, bbox_3d_path
    )
    
    print(f"  ✓ 3D bounding boxes drawn for {len(final_detections)} antennas")
    print()

    # Summary
    print("=" * 80)
    print("PROCESSING COMPLETE")
    print("=" * 80)
    print("Generated files:")
    print("  1. Basic detections:")
    print(f"     - {base_name}_detection.jpg")
    print(f"     - {base_name}_detection.json")
    print("  2. Oriented bboxes (parallelograms):")
    print(f"     - {base_name}_oriented_boxes.jpg")
    print("  3. Segmentation:")
    print(f"     - {base_name}_segmentation.jpg")
    print("  4. Depth estimation:")
    print(f"     - {base_name}_depth.jpg (with distance labels)")
    print(f"     - {base_name}_depth_map.jpg (full depth map)")
    print(f"     - {base_name}_depth.json (with depth data)")
    if filter_to_closest:
        print("  5. Closest cluster (distance-filtered):")
        print(f"     - {base_name}_depth_closest.jpg")
        print(f"     - {base_name}_depth_closest.json")
    if assign_acl:
        print("  6. With ACL assignments:")
        print(f"     - {base_name}_depth_with_acl.jpg")
        print(f"     - {base_name}_depth_with_acl.json")
    print("  7. 3D Bounding Boxes (with orientations):")
    print(f"     - {base_name}_3d_boxes.jpg")
    print()


if __name__ == '__main__':
    main()
