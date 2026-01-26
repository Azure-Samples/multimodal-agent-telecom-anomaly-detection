# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
Antenna Depth Estimator

This module integrates depth estimation with antenna detection to estimate
the distance of each detected antenna from the camera using Depth Anything
V2 models.

Configuration based on depth_analysis approach but implemented independently.
"""

import sys
import os
from pathlib import Path
from typing import Dict, List, Tuple
import json

import numpy as np
import cv2
from PIL import Image
import torch

# Add path for depth model - direct import from depth_analysis
sys.path.insert(0, str(Path(__file__).parent.parent / 'depth_analysis' / 'metric_depth'))

# Import depth model
from depth_anything_v2.dpt import DepthAnythingV2

# Import config
from detection_config import BGR_COLORS


class AntennaDepthEstimator:
    """Estimates distance of detected antennas from camera."""

    def __init__(self,
                 encoder: str = 'vits',
                 metric_depth: str = 'hypersim',
                 max_depth: float = 40.0,
                 input_size: int = 518,
                 device: str = None):
        """
        Initialize the depth estimator.

        Args:
            encoder: Encoder type ('vits' or 'vitb')
            metric_depth: Metric depth model ('hypersim' or 'kitti')
            max_depth: Maximum depth in meters
            input_size: Input image size for depth model
            device: Device to run model on ('cuda' or 'cpu')
        """
        self.encoder = encoder
        self.metric_depth = metric_depth
        self.max_depth = max_depth
        self.input_size = input_size

        # Set device
        if device is None:
            # Force CPU for compatibility - MPS has issues with this model
            self.device = 'cpu'
            # Uncomment below to use GPU if compatibility is fixed
            # self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        else:
            self.device = device

        print(f"Initializing depth model on {self.device}...")

        # Model configuration - same as depth_analysis
        model_configs = {
            "vits": {
                "encoder": "vits",
                "features": 64,
                "out_channels": [48, 96, 192, 384]
            },
            "vitb": {
                "encoder": "vitb",
                "features": 128,
                "out_channels": [96, 192, 384, 768]
            },
            "vitl": {
                "encoder": "vitl",
                "features": 256,
                "out_channels": [256, 512, 1024, 1024]
            },
        }

        # Load model - same approach as depth_analysis
        # Note: kitti checkpoints use 'vkitti' prefix
        metric_prefix = "vkitti" if metric_depth == "kitti" else metric_depth
        
        # Use absolute path based on this file's location
        script_dir = Path(__file__).parent
        checkpoint_path = str(
            script_dir.parent / "depth_analysis" / "checkpoints" /
            f"depth_anything_v2_metric_{metric_prefix}_{encoder}.pth"
        )

        # Initialize model with max_depth
        config = model_configs[encoder]
        self.depth_model = DepthAnythingV2(
            encoder=config["encoder"],
            features=config["features"],
            out_channels=config["out_channels"],
            max_depth=max_depth
        )
        
        # Load state dict with proper device mapping
        state_dict = torch.load(checkpoint_path, map_location=self.device)
        self.depth_model.load_state_dict(state_dict)
        self.depth_model = self.depth_model.to(self.device).eval()

        print("Depth model initialized successfully")

    def _calculate_bbox_depth_stats(
            self,
            depth_map: np.ndarray,
            bbox: Tuple[int, int, int, int]
    ) -> dict:
        """
        Calculate depth statistics within a bounding box.

        Args:
            depth_map: Raw depth map (2D numpy array)
            bbox: Bounding box as (x_min, y_min, x_max, y_max)

        Returns:
            Dictionary with depth statistics
        """
        x_min, y_min, x_max, y_max = bbox

        # Extract depth values within bounding box
        bbox_depth = depth_map[y_min:y_max+1, x_min:x_max+1]

        # Calculate statistics
        stats = {
            'mean_depth': float(np.mean(bbox_depth)),
            'min_depth': float(np.min(bbox_depth)),
            'max_depth': float(np.max(bbox_depth)),
            'std_depth': float(np.std(bbox_depth)),
            'median_depth': float(np.median(bbox_depth)),
            'bbox_area': (x_max - x_min + 1) * (y_max - y_min + 1)
        }

        return stats

    def estimate_antenna_depths(
            self,
            image_path: str,
            detections: List[Dict]
    ) -> Tuple[np.ndarray, List[Dict]]:
        """
        Estimate depth for each detected antenna.

        Args:
            image_path: Path to the input image
            detections: List of detection dictionaries with bounding boxes

        Returns:
            Tuple of (depth_map, detections_with_depth)
            - depth_map: Raw depth map as numpy array
            - detections_with_depth: Updated detections with depth info
        """
        # Load image
        print(f"Loading image: {image_path}")
        
        # Convert to OpenCV format (numpy array)
        image_np = cv2.imread(image_path)

        # Get depth map using infer_image (takes OpenCV image and size)
        print("Computing depth map...")
        raw_depth = self.depth_model.infer_image(image_np, self.input_size)
        depth_range = f"[{raw_depth.min():.2f}, {raw_depth.max():.2f}]"
        print(f"Depth map computed. Shape: {raw_depth.shape}, "
              f"Range: {depth_range}")

        # Calculate depth for each detection
        detections_with_depth = []
        for i, detection in enumerate(detections):
            # Get bounding box - check for 'obb' or 'box' (from oriented_bbox_detection)
            if 'obb' in detection and detection['obb'] is not None:
                points = np.array(detection['obb'])
                x_min = int(points[:, 0].min())
                y_min = int(points[:, 1].min())
                x_max = int(points[:, 0].max())
                y_max = int(points[:, 1].max())
                bbox = (x_min, y_min, x_max, y_max)
            elif 'box' in detection:
                # Regular bbox format: [x1, y1, x2, y2]
                box = detection['box']
                bbox = (int(box[0]), int(box[1]), int(box[2]), int(box[3]))
            else:
                print(f"Warning: No bounding box found for detection {i}")
                continue
            
            # Calculate depth statistics
            depth_stats = self._calculate_bbox_depth_stats(raw_depth, bbox)
            
            # Add depth information to detection
            detection_copy = detection.copy()
            # ID should already exist from OWL detection, preserve it
            # If not present (backward compatibility), use loop index
            if 'id' not in detection_copy:
                detection_copy['id'] = i + 1
            detection_copy['depth'] = {
                # Use median as primary distance
                'distance_meters': depth_stats['median_depth'],
                'mean_depth': depth_stats['mean_depth'],
                'min_depth': depth_stats['min_depth'],
                'max_depth': depth_stats['max_depth'],
                'std_depth': depth_stats['std_depth'],
                'bbox_area': depth_stats['bbox_area']
            }

            detections_with_depth.append(detection_copy)

        return raw_depth, detections_with_depth
    
    def draw_depth_visualization(self,
                                 image_path: str,
                                 detections_with_depth: List[Dict],
                                 output_path: str,
                                 show_bbox: bool = False,
                                 show_parallelogram: bool = True) -> None:
        """
        Draw visualization with distance labels for each antenna.
        
        Args:
            image_path: Path to the input image
            detections_with_depth: List of detections with depth information
            output_path: Path to save the output image
            show_bbox: Whether to show regular bounding boxes
            show_parallelogram: Whether to show parallelogram overlays
        """
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not load image: {image_path}")
            
        # Draw each detection
        for detection in detections_with_depth:
            antenna_id = detection.get('id', 0)
            color = BGR_COLORS[(antenna_id - 1) % len(BGR_COLORS)]
            
            # Get depth information
            if 'depth' not in detection:
                continue
                
            distance = detection['depth']['distance_meters']
            
            # Draw bounding box if requested
            if show_bbox and 'box' in detection:
                x1, y1, x2, y2 = detection['box']
                cv2.rectangle(image, (int(x1), int(y1)),
                              (int(x2), int(y2)), color, 2)

            # Draw parallelogram if requested
            if show_parallelogram and 'obb' in detection and detection['obb'] is not None:
                points = np.array(detection['obb'], dtype=np.int32)
                cv2.polylines(image, [points], isClosed=True,
                              color=color, thickness=3)
                
                # Fill with semi-transparent color
                overlay = image.copy()
                cv2.fillPoly(overlay, [points], color)
                cv2.addWeighted(overlay, 0.15, image, 0.85, 0, image)
            
            # Draw label with distance
            if 'obb' in detection and detection['obb'] is not None:
                points = np.array(detection['obb'])
                center_x = int(points[:, 0].mean())
                center_y = int(points[:, 1].mean())
            elif 'box' in detection:
                x1, y1, x2, y2 = detection['box']
                center_x = int((x1 + x2) / 2)
                center_y = int((y1 + y2) / 2)
            else:
                continue
            
            # Format label with ACL if present
            acl = detection.get('acl')
            if acl is not None:
                label = f"#{antenna_id} ACL{acl}: {distance:.1f}m"
            else:
                label = f"#{antenna_id}: {distance:.1f}m"
            
            # Calculate text size
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.8
            thickness = 2
            (text_width, text_height), _ = cv2.getTextSize(
                label, font, font_scale, thickness
            )

            # Draw background rectangle
            padding = 5
            bg_x1 = center_x - text_width // 2 - padding
            bg_y1 = center_y - text_height - padding
            bg_x2 = center_x + text_width // 2 + padding
            bg_y2 = center_y + padding

            cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2),
                          (0, 0, 0), -1)
            cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2),
                          color, 2)

            # Draw text
            text_x = center_x - text_width // 2
            text_y = center_y
            cv2.putText(image, label, (text_x, text_y), font,
                        font_scale, color, thickness, cv2.LINE_AA)
        
        # Save output
        cv2.imwrite(output_path, image)
        print(f"Depth visualization saved to: {output_path}")
    
    def draw_3d_boxes(self,
                      image_path: str,
                      detections_with_depth: List[Dict],
                      output_path: str) -> None:
        """
        Draw 3D bounding boxes showing antenna orientations.
        
        Args:
            image_path: Path to the input image
            detections_with_depth: List of detections with depth and OBB
            output_path: Path to save the output image
        """
        # Load image
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Could not load image: {image_path}")
        
        # Draw each detection with 3D box
        for detection in detections_with_depth:
            antenna_id = detection.get('id', 0)
            color = BGR_COLORS[(antenna_id - 1) % len(BGR_COLORS)]
            
            # Get depth information
            if 'depth' not in detection:
                continue
            
            distance = detection['depth']['distance_meters']
            
            # Get oriented bounding box
            if 'obb' not in detection or detection['obb'] is None:
                continue
            
            obb_points = np.array(detection['obb'])
            
            # Calculate depth factor (normalize to 0-1 range)
            # Closer objects have larger offset, farther have smaller
            depth_normalized = min(max((distance - 10) / 30, 0), 1)
            depth_factor = 1.0 - depth_normalized
            
            # Calculate offset for 3D effect based on depth
            bbox_width = np.max(obb_points[:, 0]) - np.min(obb_points[:, 0])
            bbox_height = np.max(obb_points[:, 1]) - np.min(obb_points[:, 1])
            
            # Scale offset by depth (closer = bigger offset)
            offset_x = int(bbox_width * 0.15 * depth_factor)
            offset_y = int(bbox_height * 0.15 * depth_factor)
            
            # Ensure minimum offset for visibility
            offset_x = max(10, min(offset_x, 40))
            offset_y = max(10, min(offset_y, 40))
            
            # Create back face by offsetting OBB points
            back_points = obb_points.copy()
            back_points[:, 0] += offset_x
            back_points[:, 1] -= offset_y
            
            # Draw connecting lines from front to back
            for i in range(len(obb_points)):
                pt1 = tuple(obb_points[i].astype(int))
                pt2 = tuple(back_points[i].astype(int))
                cv2.line(image, pt1, pt2, color, 2)
            
            # Draw back face
            back_pts = back_points.astype(np.int32)
            cv2.polylines(image, [back_pts], isClosed=True,
                          color=color, thickness=2)
            
            # Draw front face (thicker to emphasize)
            front_pts = obb_points.astype(np.int32)
            cv2.polylines(image, [front_pts], isClosed=True,
                          color=color, thickness=3)
            
            # Fill faces with semi-transparent color for 3D effect
            overlay = image.copy()
            
            # Fill back face (darker)
            back_color = tuple(int(c * 0.5) for c in color)
            cv2.fillPoly(overlay, [back_pts], back_color)
            
            # Fill top face (connecting top edges)
            top_face = np.array([
                obb_points[0],
                obb_points[1],
                back_points[1],
                back_points[0]
            ], dtype=np.int32)
            cv2.fillPoly(overlay, [top_face], color)
            
            # Fill right face
            right_face = np.array([
                obb_points[1],
                obb_points[2],
                back_points[2],
                back_points[1]
            ], dtype=np.int32)
            right_color = tuple(int(c * 0.7) for c in color)
            cv2.fillPoly(overlay, [right_face], right_color)
            
            # Apply transparency
            alpha = 0.25
            cv2.addWeighted(overlay, alpha, image, 1 - alpha, 0, image)
            
            # Draw label with distance and ACL
            center_x = int(obb_points[:, 0].mean())
            center_y = int(obb_points[:, 1].mean())
            
            acl = detection.get('acl')
            if acl is not None:
                label = f"#{antenna_id} ACL{acl}: {distance:.1f}m"
            else:
                label = f"#{antenna_id}: {distance:.1f}m"
            
            # Add orientation info if available
            if 'orientation' in detection:
                azimuth = detection['orientation']['azimuth_degrees']
                label += f" | {azimuth:.0f}°"
            
            # Calculate text size
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.7
            thickness = 2
            (text_width, text_height), _ = cv2.getTextSize(
                label, font, font_scale, thickness
            )
            
            # Draw background rectangle
            padding = 5
            bg_x1 = center_x - text_width // 2 - padding
            bg_y1 = center_y - text_height - padding
            bg_x2 = center_x + text_width // 2 + padding
            bg_y2 = center_y + padding
            
            cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2),
                          (0, 0, 0), -1)
            cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2),
                          color, 2)
            
            # Draw text
            text_x = center_x - text_width // 2
            text_y = center_y
            cv2.putText(image, label, (text_x, text_y), font,
                        font_scale, color, thickness, cv2.LINE_AA)
        
        # Save output
        cv2.imwrite(output_path, image)
        print(f"3D box visualization saved to: {output_path}")

    def export_to_json(
            self,
            detections_with_depth: List[Dict],
            output_path: str,
            image_path: str = None
    ) -> None:
        """
        Export detections with depth information to JSON.
        
        Args:
            detections_with_depth: List of detections with depth information
            output_path: Path to save the JSON file
            image_path: Optional path to the source image
        """
        # Prepare output structure
        output = {
            'metadata': {
                'total_antennas': len(detections_with_depth),
                'encoder': self.encoder,
                'metric_depth_model': self.metric_depth,
                'max_depth': self.max_depth
            },
            'antennas': []
        }
        
        if image_path:
            output['metadata']['source_image'] = str(Path(image_path).name)
        
        # Add statistics
        if detections_with_depth:
            distances = [
                d['depth']['distance_meters']
                for d in detections_with_depth
                if 'depth' in d
            ]
            if distances:
                output['metadata']['depth_statistics'] = {
                    'min_distance_m': float(np.min(distances)),
                    'max_distance_m': float(np.max(distances)),
                    'mean_distance_m': float(np.mean(distances)),
                    'median_distance_m': float(np.median(distances)),
                    'std_distance_m': float(np.std(distances))
                }
        
        # Process each detection
        for detection in detections_with_depth:
            antenna_data = {
                'id': detection.get('id', 0),
                'label': detection.get('object', 'antenna'),
                'confidence': detection.get('confidence', 0.0)
            }
            
            # Add bounding box info
            if 'box' in detection:
                box = detection['box']
                antenna_data['bbox'] = [float(box[0]), float(box[1]),
                                        float(box[2]), float(box[3])]
            
            # Add oriented bbox info and calculate orientation/tilt
            if 'obb' in detection and detection['obb'] is not None:
                obb_data = detection['obb']
                if isinstance(obb_data, np.ndarray):
                    antenna_data['oriented_bbox'] = obb_data.tolist()
                    obb_points = obb_data
                else:
                    antenna_data['oriented_bbox'] = obb_data
                    obb_points = np.array(obb_data)
                
                # Calculate orientation and tilt from oriented bounding box
                if len(obb_points) >= 4:
                    # Calculate edge vectors
                    edge1 = obb_points[1] - obb_points[0]
                    edge2 = obb_points[2] - obb_points[1]
                    
                    # Calculate edge lengths
                    edge1_len = np.linalg.norm(edge1)
                    edge2_len = np.linalg.norm(edge2)
                    
                    # Determine which edge is longer
                    # (should be the vertical edge for antennas)
                    if edge1_len > edge2_len:
                        vertical_edge = edge1
                        horizontal_edge = edge2
                    else:
                        vertical_edge = edge2
                        horizontal_edge = edge1
                    
                    # Calculate orientation angle (azimuth) from horizontal
                    # Angle relative to horizontal axis
                    # (0° = horizontal right, 90° = vertical up)
                    orientation_rad = np.arctan2(
                        horizontal_edge[1], horizontal_edge[0]
                    )
                    orientation_deg = np.degrees(orientation_rad)
                    
                    # Calculate tilt angle from vertical edge
                    # Tilt is the deviation from vertical
                    # (0° = perfectly vertical)
                    vertical_angle_rad = np.arctan2(
                        vertical_edge[1], vertical_edge[0]
                    )
                    vertical_angle_deg = np.degrees(vertical_angle_rad)
                    
                    # Calculate tilt as deviation from vertical
                    # (90° in image coordinates)
                    tilt_deg = abs(vertical_angle_deg - 90.0)
                    if tilt_deg > 90:
                        tilt_deg = 180.0 - tilt_deg
                    
                    # Add orientation and tilt to output
                    antenna_data['orientation'] = {
                        'azimuth_degrees': float(orientation_deg),
                        'azimuth_radians': float(orientation_rad),
                        'description': self._get_orientation_description(
                            orientation_deg
                        )
                    }
                    
                    antenna_data['tilt'] = {
                        'tilt_degrees': float(tilt_deg),
                        'tilt_radians': float(np.radians(tilt_deg)),
                        'vertical_angle_degrees': float(vertical_angle_deg),
                        'description': self._get_tilt_description(tilt_deg)
                    }
                    
                    # Calculate aspect ratio
                    min_edge = min(edge1_len, edge2_len)
                    max_edge = max(edge1_len, edge2_len)
                    aspect_ratio = max_edge / min_edge if min_edge > 0 else 0
                    antenna_data['aspect_ratio'] = float(aspect_ratio)
            
            # Add dimensions if available
            if 'dimensions' in detection:
                antenna_data['dimensions'] = detection['dimensions']
            
            # Add rotation angle if available (legacy support)
            if 'rotation_angle' in detection:
                antenna_data['rotation_angle'] = detection['rotation_angle']
            
            # Add depth information
            if 'depth' in detection:
                antenna_data['depth'] = detection['depth']
            
            # Add sector/ACL information if available
            if 'sector' in detection:
                antenna_data['sector'] = detection['sector']
            if 'acl' in detection:
                antenna_data['acl'] = detection['acl']
            
            output['antennas'].append(antenna_data)

        # Write to file
        with open(output_path, 'w', encoding='utf-8') as out_file:
            json.dump(output, out_file, indent=2)

        print(f"Depth data exported to: {output_path}")
    
    def _get_orientation_description(self, angle_deg: float) -> str:
        """
        Get a human-readable description of the orientation angle.
        
        Args:
            angle_deg: Orientation angle in degrees
            
        Returns:
            String description of the orientation
        """
        # Normalize angle to [-180, 180]
        angle = angle_deg % 360
        if angle > 180:
            angle -= 360
        
        # Classify orientation
        if -22.5 <= angle < 22.5:
            return "horizontal-right"
        elif 22.5 <= angle < 67.5:
            return "diagonal-down-right"
        elif 67.5 <= angle < 112.5:
            return "vertical-down"
        elif 112.5 <= angle < 157.5:
            return "diagonal-down-left"
        elif abs(angle) >= 157.5:
            return "horizontal-left"
        elif -67.5 <= angle < -22.5:
            return "diagonal-up-right"
        elif -112.5 <= angle < -67.5:
            return "vertical-up"
        else:  # -157.5 <= angle < -112.5
            return "diagonal-up-left"
    
    def _get_tilt_description(self, tilt_deg: float) -> str:
        """
        Get a human-readable description of the tilt angle.
        
        Args:
            tilt_deg: Tilt angle in degrees (deviation from vertical)
            
        Returns:
            String description of the tilt
        """
        if tilt_deg < 5:
            return "nearly-vertical"
        elif tilt_deg < 15:
            return "slight-tilt"
        elif tilt_deg < 30:
            return "moderate-tilt"
        elif tilt_deg < 45:
            return "significant-tilt"
        else:
            return "high-tilt"

    def create_depth_map_visualization(
            self,
            depth_map: np.ndarray,
            output_path: str,
            colormap: int = cv2.COLORMAP_TURBO
    ) -> None:
        """
        Create a visualization of the depth map.

        Args:
            depth_map: Raw depth map as numpy array
            output_path: Path to save the visualization
            colormap: OpenCV colormap to use
        """
        # Normalize depth map to 0-255
        depth_range = depth_map.max() - depth_map.min()
        depth_normalized = (
            (depth_map - depth_map.min()) / depth_range * 255
        ).astype(np.uint8)

        # Apply colormap
        depth_colored = cv2.applyColorMap(depth_normalized, colormap)

        # Add text with depth range
        text = (f"Depth Range: {depth_map.min():.2f}m - "
                f"{depth_map.max():.2f}m")
        cv2.putText(depth_colored, text, (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255),
                    2, cv2.LINE_AA)
        
        # Save
        cv2.imwrite(output_path, depth_colored)
        print(f"Depth map visualization saved to: {output_path}")


def process_image_with_depth(
        image_path: str,
        detections: List[Dict],
        output_dir: str = None,
        encoder: str = 'vits',
        metric_depth: str = 'hypersim',
        max_depth: float = 40.0
) -> Tuple[List[Dict], str, str]:
    """
    Convenience function to process an image with depth estimation.

    Args:
        image_path: Path to the input image
        detections: List of detection dictionaries
        output_dir: Directory to save outputs (defaults to same as input)
        encoder: Depth model encoder
        metric_depth: Metric depth model
        max_depth: Maximum depth in meters

    Returns:
        Tuple of (detections_with_depth, visualization_path, json_path)
    """
    # Set output directory
    if output_dir is None:
        output_dir = str(Path(image_path).parent / 'output')

    os.makedirs(output_dir, exist_ok=True)

    # Generate output paths
    base_name = Path(image_path).stem
    viz_path = str(Path(output_dir) / f"{base_name}_depth.jpg")
    json_path = str(Path(output_dir) / f"{base_name}_depth.json")
    depth_map_path = str(Path(output_dir) / f"{base_name}_depth_map.jpg")

    # Create estimator
    estimator = AntennaDepthEstimator(
        encoder=encoder,
        metric_depth=metric_depth,
        max_depth=max_depth
    )

    # Estimate depths
    depth_map, detections_with_depth = estimator.estimate_antenna_depths(
        image_path, detections
    )

    # Create visualizations
    estimator.draw_depth_visualization(
        image_path, detections_with_depth, viz_path
    )
    estimator.create_depth_map_visualization(depth_map, depth_map_path)

    # Export to JSON
    estimator.export_to_json(detections_with_depth, json_path, image_path)

    return detections_with_depth, viz_path, json_path


if __name__ == '__main__':
    # Example usage
    import argparse

    desc = 'Estimate antenna depths from detection results'
    parser = argparse.ArgumentParser(description=desc)
    parser.add_argument('--image', required=True,
                        help='Path to input image')
    parser.add_argument('--detections', required=True,
                        help='Path to detections JSON file')
    parser.add_argument('--output-dir',
                        help='Output directory (default: same as input)')
    parser.add_argument('--encoder', default='vits',
                        choices=['vits', 'vitb'],
                        help='Depth encoder')
    parser.add_argument('--metric-depth', default='hypersim',
                        choices=['hypersim', 'kitti'],
                        help='Metric depth model')
    parser.add_argument('--max-depth', type=float, default=40.0,
                        help='Maximum depth in meters')
    
    args = parser.parse_args()

    # Load detections
    with open(args.detections, 'r', encoding='utf-8') as f:
        data = json.load(f)
        detections = data.get('detections', [])

    # Process
    detections_with_depth, viz_path, json_path = process_image_with_depth(
        args.image,
        detections,
        args.output_dir,
        args.encoder,
        args.metric_depth,
        args.max_depth
    )

    print("\nProcessing complete!")
    print(f"Total antennas: {len(detections_with_depth)}")
    print(f"Visualization: {viz_path}")
    print(f"JSON output: {json_path}")
