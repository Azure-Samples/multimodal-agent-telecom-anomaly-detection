# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
Parallelogram Detection for Antennas
Uses existing OWLv2 detection + Florence-2 segmentation to find parallelograms

This approach:
1. Uses detect_objects() from antenna_detection.py to get initial detections
2. Uses Florence-2 model to get precise segmentation masks
3. Fits a parallelogram (opposite sides parallel) to the mask
4. This represents rectangular antennas viewed at an angle in 3D

Requirements:
    pip install transformers torch pillow opencv-python numpy
"""

import torch
import cv2
import numpy as np
from transformers import AutoProcessor, AutoModelForCausalLM
from PIL import Image
import sys
import os

# Import the existing detect_objects function
sys.path.append(os.path.dirname(__file__))
from antenna_detection import detect_objects as owl_detect_objects

# Import shared color configuration
from detection_config import get_color_for_index, BGR_COLORS


class OrientedBoundingBoxDetector:
    """
    Detects objects and computes parallelogram shapes
    (opposite sides parallel) that represent 3D antennas in 2D images
    """
    
    def __init__(self, segmentation_model="florence-2", model_name=None):
        """
        Initialize segmentation model
        
        Args:
            segmentation_model: Which segmentation model to use
                - "florence-2" (default): Microsoft Florence-2 model
                - "sam": Segment Anything Model (SAM/SAM2)
            model_name: Specific model variant (optional)
                For Florence-2:
                    - "microsoft/Florence-2-large" (default, best quality)
                    - "microsoft/Florence-2-base" (faster, smaller)
                For SAM:
                    - "facebook/sam2-hiera-large" (SAM2, best quality)
                    - "facebook/sam2-hiera-base-plus" (SAM2, faster)
                    - "facebook/sam-vit-huge" (SAM v1, best)
                    - "facebook/sam-vit-large" (SAM v1)
                    - "facebook/sam-vit-base" (SAM v1, fastest)
        """
        self.segmentation_model = segmentation_model.lower()
        
        if self.segmentation_model == "florence-2":
            self._init_florence2(model_name or "microsoft/Florence-2-large")
        elif self.segmentation_model == "sam":
            self._init_sam(model_name or "facebook/sam2-hiera-large")
        else:
            raise ValueError(
                f"Unknown segmentation model: {segmentation_model}. "
                f"Choose 'florence-2' or 'sam'"
            )
    
    def _init_florence2(self, model_name):
        """Initialize Florence-2 model"""
        print(f"Loading Florence-2 model: {model_name}...")
        
        self.processor = AutoProcessor.from_pretrained(
            model_name,
            trust_remote_code=True
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            model_name,
            trust_remote_code=True,
            attn_implementation="eager"
        )
        
        print("Florence-2 model loaded successfully!\n")
    
    def _init_sam(self, model_name):
        """Initialize SAM model"""
        print(f"Loading SAM model: {model_name}...")
        
        # Check if using SAM2
        self.is_sam2 = "sam2" in model_name
        
        if self.is_sam2:
            from transformers import Sam2Processor, Sam2Model
            self.processor = Sam2Processor.from_pretrained(model_name)
            self.model = Sam2Model.from_pretrained(model_name)
        else:
            from transformers import SamProcessor, SamModel
            self.processor = SamProcessor.from_pretrained(model_name)
            self.model = SamModel.from_pretrained(model_name)
        
        print("SAM model loaded successfully!\n")
    
    def detect_with_oriented_boxes(self, image_path, text_queries,
                                   score_threshold=0.18,
                                   min_height_to_width_ratio=2.0,
                                   max_height_to_width_ratio=5,
                                   overlap_threshold=0.6):
        """
        Detect objects and compute parallelogram shapes
        
        Args:
            image_path: Path to the image
            text_queries: List of text descriptions to detect
            score_threshold: Detection confidence threshold
            min_height_to_width_ratio: Minimum aspect ratio filter
            max_height_to_width_ratio: Maximum aspect ratio filter
            overlap_threshold: IoU threshold for removing overlapping OBBs (default: 0.6)
            
        Returns:
            regular_bbox_image: Image with filtered regular bounding boxes
            parallelogram_image: Image with parallelogram shapes
            segmentation_image: Image with segmentation masks overlay
            detections: List of detection dictionaries with parallelogram points
            
        Note:
            Each detection includes an 'id' field (sequential 1, 2, 3...)
            that is assigned during OWL detection and persists throughout
            the entire pipeline for consistent tracking. After overlap
            removal, IDs are renumbered to be continuous.
        """
        
        # Step 1: Use existing OWLv2 detection with filtering
        print("="*70)
        print("STEP 1: Object Detection with OWLv2")
        print("="*70)
        
        # Get regular bounding boxes (with boxes drawn)
        pil_image_with_boxes, initial_detections = owl_detect_objects(
            image_path=image_path,
            text_queries=text_queries,
            score_threshold=score_threshold,
            min_height_to_width_ratio=min_height_to_width_ratio,
            max_height_to_width_ratio=max_height_to_width_ratio
        )
        
        # Note: Don't use pil_image_with_boxes for final output yet
        # because IDs may change after overlap removal
        
        # Load the raw image (without boxes) for oriented bbox drawing
        raw_pil_image = Image.open(image_path)
        raw_image_np = np.array(raw_pil_image.convert('RGB'))
        
        if len(initial_detections) == 0:
            print("\n⚠️  No objects detected. Returning original image.")
            empty_image = cv2.cvtColor(raw_image_np, cv2.COLOR_RGB2BGR)
            return empty_image, empty_image.copy(), empty_image.copy(), []
        
        # Step 2: Segment each detection
        print("\n" + "="*70)
        seg_model_name = "Florence-2" if self.segmentation_model == "florence-2" else "SAM"
        print(f"STEP 2: Segmentation with {seg_model_name}")
        print("="*70)
        
        detections_with_obb = []
        
        for idx, detection in enumerate(initial_detections):
            box = detection['box']
            
            print(f"\nProcessing detection {idx+1}/{len(initial_detections)}: "
                  f"{detection['object']} ({detection['confidence']:.1%})")
            
            # Keep the ID assigned from OWL detection (should already exist)
            # If not present (backward compatibility), generate sequential ID
            if 'id' not in detection:
                detection['id'] = idx + 1
            
            # Get segmentation mask based on selected model
            if self.segmentation_model == "florence-2":
                mask = self._segment_with_florence2(
                    raw_pil_image, raw_image_np, box, detection
                )
            else:  # sam
                mask = self._segment_with_sam(
                    raw_pil_image, raw_image_np, box, detection
                )
            
            # Calculate oriented bounding box
            obb = self._get_oriented_bbox(mask)
            
            # Filter OBB based on aspect ratio (height/width ratio)
            if obb is not None:
                # Calculate edge vectors and lengths
                edge1 = obb[1] - obb[0]
                edge2 = obb[2] - obb[1]
                edge1_len = np.linalg.norm(edge1)
                edge2_len = np.linalg.norm(edge2)
                
                # Determine height and width (longer=height for antennas)
                obb_height = max(edge1_len, edge2_len)
                obb_width = min(edge1_len, edge2_len)
                obb_aspect_ratio = (
                    obb_height / obb_width if obb_width > 0 else 0
                )
                
                # Check if OBB meets aspect ratio criteria
                if obb_aspect_ratio < min_height_to_width_ratio:
                    print(f"  ✗ OBB aspect ratio too low: "
                          f"{obb_aspect_ratio:.2f} "
                          f"(min: {min_height_to_width_ratio:.2f}) "
                          f"- Filtering out")
                    obb = None  # Mark as invalid
                elif obb_aspect_ratio > max_height_to_width_ratio:
                    print(f"  ✗ OBB aspect ratio too high: "
                          f"{obb_aspect_ratio:.2f} "
                          f"(max: {max_height_to_width_ratio:.2f}) "
                          f"- Filtering out")
                    obb = None  # Mark as invalid
                else:
                    print(f"  ✓ Parallelogram calculated: "
                          f"{obb.shape[0]} points "
                          f"(H/W ratio: {obb_aspect_ratio:.2f})")
            
            # Only add detection if OBB is valid (passed aspect ratio filter)
            if obb is not None:
                detection['mask'] = mask
                detection['obb'] = obb
                detections_with_obb.append(detection)
            else:
                if obb is None and mask is not None:
                    print("  ✗ Failed to calculate parallelogram or "
                          "filtered out by aspect ratio")
        
        print("\n📊 Detection Count Summary:")
        print(f"   Initial filtered detections: {len(initial_detections)}")
        print(f"   Detections with valid OBB: {len(detections_with_obb)}")
        print(f"   Filtered out (invalid OBB or aspect ratio): "
              f"{len(initial_detections) - len(detections_with_obb)}")
        
        # Step 3: Remove overlapping detections
        initial_count = len(detections_with_obb)
        detections_with_obb = self._remove_overlapping_detections(
            detections_with_obb,
            raw_image_np.shape,
            overlap_threshold
        )
        
        # Step 3.5: Renumber IDs sequentially ONLY if detections were removed
        # This ensures IDs are continuous (1, 2, 3...) for final output
        if len(detections_with_obb) < initial_count:
            print("\n" + "="*70)
            print("STEP 3.5: Renumbering Antenna IDs (due to overlap removal)")
            print("="*70)
            for new_idx, detection in enumerate(detections_with_obb):
                old_id = detection['id']
                detection['id'] = new_idx + 1
                if old_id != new_idx + 1:
                    print(f"  Antenna #{old_id} → #{new_idx + 1}")
            print(f"✓ Final antenna count: {len(detections_with_obb)}")
        else:
            print(f"\n✓ No overlaps removed, keeping original IDs from detection")
        
        # Step 4: Draw regular bounding boxes with FINAL IDs (after renumbering)
        print("\n" + "="*70)
        print("STEP 4: Drawing Regular Bounding Boxes (with final IDs)")
        print("="*70)
        
        regular_bbox_image = self._draw_regular_boxes(
            raw_image_np,
            detections_with_obb
        )
        
        # Step 5: Draw parallelogram shapes (on raw image)
        print("\n" + "="*70)
        print("STEP 5: Drawing Parallelogram Shapes")
        print("="*70)
        
        oriented_bbox_image = self._draw_oriented_boxes(
            raw_image_np,
            detections_with_obb
        )
        
        # Step 6: Draw segmentation masks
        print("\n" + "="*70)
        print("STEP 6: Drawing Segmentation Masks")
        print("="*70)
        
        segmentation_image = self._draw_segmentation_masks(
            raw_image_np,
            detections_with_obb
        )
        
        return regular_bbox_image, oriented_bbox_image, segmentation_image, detections_with_obb
    
    def _segment_with_florence2(self, pil_image, image_np, box, detection):
        """
        Segment object using Florence-2 model
        
        Args:
            pil_image: PIL Image (full size)
            image_np: Numpy array of image
            box: Bounding box [x1, y1, x2, y2]
            detection: Detection dictionary
            
        Returns:
            mask: Binary segmentation mask (full image size)
        """
        x1, y1, x2, y2 = [int(coord) for coord in box]
        cropped_image = pil_image.crop((x1, y1, x2, y2))
        
        # Use Florence-2 for referring segmentation
        prompt = "<REFERRING_EXPRESSION_SEGMENTATION>"
        
        # Prepare inputs for Florence-2
        inputs = self.processor(
            text=prompt,
            images=cropped_image,
            return_tensors="pt"
        )
        
        # Generate segmentation
        import torch
        with torch.no_grad():
            generated_ids = self.model.generate(
                input_ids=inputs["input_ids"],
                pixel_values=inputs["pixel_values"],
                max_new_tokens=1024,
                num_beams=3,
                early_stopping=False,
                do_sample=False,
                use_cache=False  # Disable KV cache for compatibility
            )
        
        # Decode the output
        generated_text = self.processor.batch_decode(
            generated_ids,
            skip_special_tokens=False
        )[0]
        
        # Post-process to get the segmentation mask
        parsed_answer = self.processor.post_process_generation(
            generated_text,
            task=prompt,
            image_size=(cropped_image.width, cropped_image.height)
        )
        
        # Extract polygons from the parsed answer
        if prompt in parsed_answer and 'polygons' in parsed_answer[prompt]:
            polygons = parsed_answer[prompt]['polygons']
            
            # Create a mask from the polygons
            cropped_mask = np.zeros(
                (cropped_image.height, cropped_image.width),
                dtype=np.float32
            )
            
            # Draw polygons on the mask
            for polygon in polygons:
                # Polygon is a list of [x, y] coordinates
                pts = np.array(polygon, dtype=np.int32).reshape(-1, 1, 2)
                cv2.fillPoly(cropped_mask, [pts], 1.0)
            
            # Create full-size mask and place the cropped mask in it
            original_h, original_w = image_np.shape[:2]
            mask = np.zeros((original_h, original_w), dtype=np.float32)
            mask[y1:y2, x1:x2] = cropped_mask
            
            print("  ✓ Segmentation successful")
        else:
            print("  ⚠️  No segmentation polygons found, using bounding box")
            # Fallback: create mask from bounding box
            original_h, original_w = image_np.shape[:2]
            mask = np.zeros((original_h, original_w), dtype=np.float32)
            mask[y1:y2, x1:x2] = 1.0
        
        return mask
    
    def _segment_with_sam(self, pil_image, image_np, box, detection):
        """
        Segment object using SAM model
        
        Args:
            pil_image: PIL Image (full size)
            image_np: Numpy array of image
            box: Bounding box [x1, y1, x2, y2]
            detection: Detection dictionary
            
        Returns:
            mask: Binary segmentation mask (full image size)
        """
        # Prepare box for SAM
        # SAM v1 expects: [[[box]]] (4 levels)
        # SAM2 expects: [[box]] (3 levels)
        if self.is_sam2:
            input_boxes = [[box]]
        else:
            input_boxes = [[[box]]]
        
        # Get segmentation mask from SAM
        sam_inputs = self.processor(
            pil_image,
            input_boxes=input_boxes,
            return_tensors="pt"
        )
        
        # Run SAM model
        import torch
        with torch.no_grad():
            sam_outputs = self.model(**sam_inputs)
        
        # Post-process masks (different for SAM v1 vs SAM2)
        if self.is_sam2:
            # SAM2 returns masks directly without needing post-processing
            masks = sam_outputs.pred_masks.cpu()
            # SAM2 format: [batch, num_boxes, num_masks, H, W]
            # Get the best mask (first mask) for the first box
            mask = masks[0, 0, 0].numpy()
            
            # Resize mask to original image size using cv2
            original_h, original_w = image_np.shape[:2]
            mask_resized = cv2.resize(
                mask.astype(np.float32),
                (original_w, original_h),
                interpolation=cv2.INTER_LINEAR
            )
            mask = (mask_resized > 0.5).astype(np.float32)
        else:
            # SAM v1 needs post-processing
            masks = self.processor.image_processor.post_process_masks(
                sam_outputs.pred_masks.cpu(),
                sam_inputs["original_sizes"].cpu(),
                sam_inputs["reshaped_input_sizes"].cpu()
            )[0]
            # Get the best mask
            mask = masks[0][0].numpy()
        
        # Constrain mask to original bounding box
        x1, y1, x2, y2 = [int(coord) for coord in box]
        constrained_mask = np.zeros_like(mask)
        constrained_mask[y1:y2, x1:x2] = mask[y1:y2, x1:x2]
        mask = constrained_mask
        
        print("  ✓ Segmentation successful")
        return mask
    
    def _get_oriented_bbox(self, mask):
        """
        Calculate parallelogram (4-sided polygon with opposite sides parallel)
        that best fits the segmentation mask
        
        Args:
            mask: Binary segmentation mask
            
        Returns:
            parallelogram_points: 4 corner points as numpy array, or None
        """
        # Convert to uint8 for contour detection
        mask_uint8 = (mask * 255).astype(np.uint8)
        
        # Find contours
        contours, _ = cv2.findContours(
            mask_uint8,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )
        
        if len(contours) == 0:
            return None
        
        # Get the largest contour
        largest_contour = max(contours, key=cv2.contourArea)
        
        # Get convex hull for better corner detection
        hull = cv2.convexHull(largest_contour)
        
        # Simplify to get main corners
        epsilon = 0.02 * cv2.arcLength(hull, True)
        approx = cv2.approxPolyDP(hull, epsilon, True)
        
        # If we have 4 points, use them as starting points
        # Otherwise, find the best 4 points
        if len(approx) == 4:
            points = approx.reshape(4, 2).astype(np.float32)
        else:
            # Find 4 corner points using extreme point method
            hull_points = hull.reshape(-1, 2).astype(np.float32)
            
            # Find 4 corner points using extreme point method
            # Top-left: minimum x+y
            tl_idx = np.argmin(hull_points.sum(axis=1))
            tl = hull_points[tl_idx]
            
            # Bottom-right: maximum x+y
            br_idx = np.argmax(hull_points.sum(axis=1))
            br = hull_points[br_idx]
            
            # Top-right: maximum x-y
            tr_idx = np.argmax(hull_points[:, 0] - hull_points[:, 1])
            tr = hull_points[tr_idx]
            
            # Bottom-left: minimum x-y
            bl_idx = np.argmin(hull_points[:, 0] - hull_points[:, 1])
            bl = hull_points[bl_idx]
            
            points = np.array([tl, tr, br, bl], dtype=np.float32)
        
        # Calculate current center
        center = points.mean(axis=0)
        
        # Sort points by angle from center to get proper order
        angles = np.arctan2(points[:, 1] - center[1],
                           points[:, 0] - center[0])
        sorted_indices = np.argsort(angles)
        original_points = points[sorted_indices].astype(np.float32)
        
        # Fit parallelogram:
        # In a parallelogram: diagonals bisect each other (p0+p2)/2 = (p1+p3)/2
        # Minimize: sum of squared distances from original points
        
        p0, p1, p2, p3 = original_points
        
        # Current diagonal midpoints
        mid_02 = (p0 + p2) / 2
        mid_13 = (p1 + p3) / 2
        
        # The common center should be the average of both midpoints
        common_center = (mid_02 + mid_13) / 2
        
        # Adjust each point to make diagonals intersect at common center
        # This minimizes total squared displacement
        p0_new = p0 + (common_center - mid_02)
        p1_new = p1 + (common_center - mid_13)
        p2_new = p2 + (common_center - mid_02)
        p3_new = p3 + (common_center - mid_13)
        
        # Create the parallelogram
        parallelogram = np.array([p0_new, p1_new, p2_new, p3_new],
                                dtype=np.int32)
        
        return parallelogram
    
    def _calculate_polygon_iou(self, poly1, poly2, image_shape):
        """
        Calculate IoU (Intersection over Union) between two polygons.
        
        Args:
            poly1: First polygon as numpy array of points
            poly2: Second polygon as numpy array of points
            image_shape: Shape of the image (height, width)
            
        Returns:
            IoU value between 0 and 1
        """
        # Create masks for both polygons
        mask1 = np.zeros(image_shape[:2], dtype=np.uint8)
        mask2 = np.zeros(image_shape[:2], dtype=np.uint8)
        
        # Fill the polygons
        cv2.fillPoly(mask1, [poly1.astype(np.int32)], 1)
        cv2.fillPoly(mask2, [poly2.astype(np.int32)], 1)
        
        # Calculate intersection and union
        intersection = np.logical_and(mask1, mask2).sum()
        union = np.logical_or(mask1, mask2).sum()
        
        if union == 0:
            return 0.0
        
        return intersection / union
    
    def _calculate_obb_mask_overlap(self, obb, mask, image_shape):
        """
        Calculate overlap between an oriented bounding box and its segmentation mask.
        This measures how well the OBB fits the actual segmented antenna.
        
        Args:
            obb: Oriented bounding box as numpy array of points
            mask: Binary segmentation mask
            image_shape: Shape of the image (height, width, channels)
            
        Returns:
            Overlap ratio (intersection / obb_area)
        """
        # Create mask for the OBB polygon
        obb_mask = np.zeros(image_shape[:2], dtype=np.uint8)
        cv2.fillPoly(obb_mask, [obb.astype(np.int32)], 1)
        
        # Convert segmentation mask to binary
        seg_mask = (mask > 0.5).astype(np.uint8)
        
        # Calculate intersection between OBB and segmentation mask
        intersection = np.logical_and(obb_mask, seg_mask).sum()
        
        # Calculate OBB area
        obb_area = obb_mask.sum()
        
        if obb_area == 0:
            return 0.0
        
        # Return intersection over OBB area
        # This tells us what percentage of the OBB contains actual antenna
        return intersection / obb_area
    
    def _remove_overlapping_detections(self, detections, image_shape,
                                       overlap_threshold=0.6):
        """
        Remove overlapping oriented bounding boxes.
        When two OBBs overlap more than the threshold, keep the one
        with higher confidence score.
        
        Args:
            detections: List of detection dictionaries with OBB
            image_shape: Shape of the image (height, width, channels)
            overlap_threshold: IoU threshold for considering overlap (default: 0.6)
            
        Returns:
            Filtered list of detections with overlaps removed
        """
        if len(detections) <= 1:
            return detections
        
        # Track which detections to keep
        keep = [True] * len(detections)
        removed_count = 0
        
        print(f"\n{'='*70}")
        print(f"OVERLAP DETECTION (threshold={overlap_threshold})")
        print(f"{'='*70}")
        
        # Compare each pair of detections
        for i in range(len(detections)):
            if not keep[i]:
                continue
            
            obb_i = detections[i].get('obb')
            if obb_i is None:
                continue
            
            for j in range(i + 1, len(detections)):
                if not keep[j]:
                    continue
                
                obb_j = detections[j].get('obb')
                if obb_j is None:
                    continue
                
                # Calculate IoU between the two OBBs
                iou = self._calculate_polygon_iou(obb_i, obb_j, image_shape)
                
                if iou > overlap_threshold:
                    # Calculate overlap between each OBB and its segmentation mask
                    # The one with better fit to its mask should be kept
                    mask_i = detections[i].get('mask')
                    mask_j = detections[j].get('mask')
                    
                    if mask_i is not None and mask_j is not None:
                        # Calculate how well each OBB fits its segmentation mask
                        overlap_i = self._calculate_obb_mask_overlap(obb_i, mask_i, image_shape)
                        overlap_j = self._calculate_obb_mask_overlap(obb_j, mask_j, image_shape)
                        
                        # Keep the one with better overlap with its mask
                        if overlap_i >= overlap_j:
                            keep[j] = False
                            removed_idx = j
                            kept_idx = i
                            reason = f"mask overlap: {overlap_j:.1%} < {overlap_i:.1%}"
                        else:
                            keep[i] = False
                            removed_idx = i
                            kept_idx = j
                            reason = f"mask overlap: {overlap_i:.1%} < {overlap_j:.1%}"
                    else:
                        # Fallback to confidence if masks not available
                        conf_i = detections[i].get('confidence', 0)
                        conf_j = detections[j].get('confidence', 0)
                        
                        if conf_i >= conf_j:
                            keep[j] = False
                            removed_idx = j
                            kept_idx = i
                            reason = f"confidence: {conf_j:.1%} < {conf_i:.1%}"
                        else:
                            keep[i] = False
                            removed_idx = i
                            kept_idx = j
                            reason = f"confidence: {conf_i:.1%} < {conf_j:.1%}"
                    
                    removed_count += 1
                    print(f"\n⚠️  Overlap detected (IoU: {iou:.2%})")
                    print(f"  Detection #{removed_idx+1}: "
                          f"{detections[removed_idx]['object']} - REMOVED ({reason})")
                    print(f"  Detection #{kept_idx+1}: "
                          f"{detections[kept_idx]['object']} - KEPT")
                    
                    # If detection i was removed, no need to check further
                    if not keep[i]:
                        break
        
        # Filter the detections
        filtered_detections = [det for i, det in enumerate(detections) if keep[i]]
        
        print(f"\n📊 Overlap Removal Summary:")
        print(f"   Original detections: {len(detections)}")
        print(f"   Overlapping pairs removed: {removed_count}")
        print(f"   Final detections: {len(filtered_detections)}")
        
        return filtered_detections
    
    def _draw_regular_boxes(self, image_np, detections):
        """
        Draw regular bounding boxes with final IDs after all processing.
        
        Args:
            image_np: Image as numpy array (RGB format)
            detections: List of detection dictionaries with final IDs
            
        Returns:
            Image with regular bounding boxes drawn (BGR format)
        """
        result_image = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
        
        for idx, detection in enumerate(detections):
            box = detection['box']
            x1, y1, x2, y2 = [int(coord) for coord in box]
            
            # Get final ID
            antenna_id = detection.get('id', idx + 1)
            confidence = detection.get('confidence', 0)
            
            # Calculate height to width ratio
            width = x2 - x1
            height = y2 - y1
            height_to_width_ratio = height / width if width > 0 else 0
            
            print(f"  Drawing regular bbox: ID={antenna_id}, object={detection['object']}")
            
            # Get color from shared configuration (BGR format for OpenCV)
            color = get_color_for_index(antenna_id - 1, color_format='bgr')
            
            # Draw rectangle
            cv2.rectangle(result_image, (x1, y1), (x2, y2), color, 4)
            
            # Add label with ID, confidence, and H/W ratio
            label_text = f"#{antenna_id} {confidence:.1%} {height_to_width_ratio:.2f}"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 1.5
            font_thickness = 4
            
            # Get text size for background
            (text_width, text_height), baseline = cv2.getTextSize(
                label_text, font, font_scale, font_thickness
            )
            
            # Draw text background
            cv2.rectangle(
                result_image,
                (x1, y1 - text_height - baseline - 10),
                (x1 + text_width + 10, y1),
                color,
                -1
            )
            
            # Draw text
            cv2.putText(
                result_image,
                label_text,
                (x1 + 5, y1 - baseline - 5),
                font,
                font_scale,
                (0, 0, 0),  # Black text
                font_thickness
            )
        
        print(f"\n📊 Summary: Drew {len(detections)} regular bounding boxes")
        
        return result_image
    
    def _draw_oriented_boxes(self, image_np, detections):
        """
        Draw parallelogram shapes on the image (no filtering applied)
        
        Args:
            image_np: Numpy array of the image
            detections: List of detections with parallelogram info
            
        Returns:
            Image with drawn parallelograms
        """
        result_image = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
        
        for idx, detection in enumerate(detections):
            quad_points = detection['obb']
            if quad_points is None:
                continue
            
            # Get id (sequential ID from OWL detection start)
            antenna_id = detection.get('id', idx + 1)
            
            print(f"  Drawing oriented bbox: ID={antenna_id}, object={detection['object']}")
            
            # Get color from shared configuration (BGR format for OpenCV)
            color = get_color_for_index(antenna_id - 1, color_format='bgr')
            
            # Ensure points are in the correct format
            if len(quad_points) != 4:
                print(f"  ⚠️  Unexpected number of points: {len(quad_points)}")
                continue
            
            # Calculate dimensions for aspect ratio
            # Use distance between first two points and second two points
            width = np.linalg.norm(quad_points[1] - quad_points[0])
            height = np.linalg.norm(quad_points[2] - quad_points[1])
            
            aspect_ratio = max(height, width) / min(height, width) \
                          if min(height, width) > 0 else 0
            
            # Draw the quadrilateral
            cv2.polylines(result_image, [quad_points], True, color, 4)
            
            # Add index number at the top-left corner of the parallelogram
            # Find the topmost point
            top_point_idx = np.argmin(quad_points[:, 1])
            label_pos = quad_points[top_point_idx]
            
            # Draw index number with background (using antenna_id)
            label_text = f"#{antenna_id}"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 2.0
            font_thickness = 5
            
            # Get text size for background rectangle
            (text_width, text_height), baseline = cv2.getTextSize(
                label_text, font, font_scale, font_thickness
            )
            
            # Convert label position to integers
            label_x = int(label_pos[0])
            label_y = int(label_pos[1])
            
            # Draw background rectangle
            cv2.rectangle(
                result_image,
                (label_x - 5, label_y - text_height - 10),
                (label_x + text_width + 5, label_y + 5),
                color,
                -1  # Filled
            )
            
            # Draw text in black
            cv2.putText(
                result_image,
                label_text,
                (label_x, label_y),
                font,
                font_scale,
                (0, 0, 0),  # Black text
                font_thickness
            )
            
            # Calculate angle from the longest edge
            edge1_len = np.linalg.norm(quad_points[1] - quad_points[0])
            edge2_len = np.linalg.norm(quad_points[2] - quad_points[1])
            
            if edge1_len > edge2_len:
                dx = quad_points[1][0] - quad_points[0][0]
                dy = quad_points[1][1] - quad_points[0][1]
            else:
                dx = quad_points[2][0] - quad_points[1][0]
                dy = quad_points[2][1] - quad_points[1][1]
            
            angle = np.degrees(np.arctan2(dy, dx))
            
            print(f"  ✓ Drew parallelogram for: {detection['object']} "
                  f"(angle: {angle:.1f}°, ratio: {aspect_ratio:.2f})")
        
        # Count how many were actually drawn vs skipped
        drawn_count = sum(1 for d in detections if d.get('obb') is not None)
        skipped_count = len(detections) - drawn_count
        
        print(f"\n📊 Summary: Total detections: {len(detections)}")
        print(f"   Parallelograms drawn: {drawn_count}")
        if skipped_count > 0:
            print(f"   Skipped (OBB failed): {skipped_count}")
        
        return result_image
    
    def _draw_segmentation_masks(self, image_np, detections):
        """
        Draw segmentation masks as colored overlays on the image
        
        Args:
            image_np: Numpy array of the image
            detections: List of detections with mask info
            
        Returns:
            Image with drawn segmentation masks
        """
        result_image = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
        
        # Create an overlay for transparency
        overlay = result_image.copy()
        
        for idx, detection in enumerate(detections):
            if 'mask' not in detection or detection['mask'] is None:
                continue
            
            # Get id for consistent coloring
            antenna_id = detection.get('id', idx + 1)
            
            mask = detection['mask']
            
            # Convert mask to binary
            binary_mask = (mask > 0.5).astype(np.uint8)
            
            # Get color from shared configuration (BGR format for OpenCV)
            color = get_color_for_index(antenna_id - 1, color_format='bgr')
            
            # Apply color to masked region
            overlay[binary_mask == 1] = color
            
            print(f"  ✓ Drew mask for: {detection['object']}")
        
        # Blend the overlay with the original image (30% opacity)
        alpha = 0.3
        result_image = cv2.addWeighted(overlay, alpha, result_image, 1 - alpha, 0)
        
        print(f"\n📊 Summary: Drew {len(detections)} segmentation masks "
              f"with {alpha:.0%} transparency")
        
        return result_image


# Example usage
if __name__ == "__main__":
    # ==================== CONFIGURATION ====================
    
    # Image path
    image_path = "src/vision/output/IMG_002.jpg"
    
    # What to detect
    text_queries = [
        "any pannel antenna mounted to a cellular tower",
    ]
    
    # Detection parameters
    score_threshold = 0.18  # OWLv2 confidence threshold
    min_height_to_width_ratio = 2.0  # Aspect ratio filter
    overlap_threshold = 0.6  # IoU threshold for removing overlaps
    
    # ================= SEGMENTATION MODEL CONFIGURATION =================
    # Choose segmentation backend: "florence-2" or "sam"
    segmentation_model = "sam"  # Options: "florence-2" | "sam"
    
    # Specify model variant (optional, uses default if None)
    # Florence-2 options:
    #   - "microsoft/Florence-2-large" (best quality, default)
    #   - "microsoft/Florence-2-base" (faster, smaller)
    # SAM options:
    #   - "facebook/sam2-hiera-large" (SAM2, best quality, default)
    #   - "facebook/sam2-hiera-base-plus" (SAM2, balanced)
    #   - "facebook/sam-vit-huge" (SAM v1, largest)
    #   - "facebook/sam-vit-large" (SAM v1, balanced)
    #   - "facebook/sam-vit-base" (SAM v1, fastest)
    model_name = None  # Use default for selected segmentation_model
    
    # =======================================================
    
    print("\n" + "="*70)
    print("PARALLELOGRAM ANTENNA DETECTION")
    print("="*70)
    print(f"Image: {image_path}")
    print(f"Queries: {text_queries}")
    print(f"OWLv2 Threshold: {score_threshold}")
    print(f"Min Aspect Ratio: {min_height_to_width_ratio}")
    print(f"Segmentation Model: {segmentation_model}")
    if model_name:
        print(f"Model Variant: {model_name}")
    print("="*70 + "\n")
    
    # Initialize detector with chosen segmentation model
    detector = OrientedBoundingBoxDetector(
        segmentation_model=segmentation_model,
        model_name=model_name
    )
    
    # Detect with parallelogram shapes and segmentation
    regular_bbox_img, parallelogram_img, segmentation_img, detections = \
        detector.detect_with_oriented_boxes(
            image_path=image_path,
            text_queries=text_queries,
            score_threshold=score_threshold,
            min_height_to_width_ratio=min_height_to_width_ratio,
            overlap_threshold=overlap_threshold
        )
    
    # Create output directory if it doesn't exist
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)
    
    # Generate base filename from input image
    input_basename = os.path.splitext(os.path.basename(image_path))[0]
    
    # Save regular bounding boxes
    regular_output_path = os.path.join(
        output_dir, 
        f"{input_basename}_regular_bbox.jpg"
    )
    cv2.imwrite(regular_output_path, regular_bbox_img)
    print(f"\n💾 Regular bbox saved to: {regular_output_path}")
    
    # Save parallelogram image
    oriented_output_path = os.path.join(
        output_dir, f"{input_basename}_oriented_bbox.jpg"
    )
    cv2.imwrite(oriented_output_path, parallelogram_img)
    print(f"💾 Parallelogram image saved to: {oriented_output_path}")
    
    # Save segmentation masks
    segmentation_output_path = os.path.join(
        output_dir, f"{input_basename}_segmentation.jpg"
    )
    cv2.imwrite(segmentation_output_path, segmentation_img)
    print(f"💾 Segmentation image saved to: {segmentation_output_path}")
    
    # Save detection data to JSON
    import json
    json_output_path = os.path.join(
        output_dir, f"{input_basename}_detections.json"
    )
    
    # Prepare detection data for JSON serialization
    detection_data = {
        "image_path": image_path,
        "image_basename": input_basename,
        "detection_parameters": {
            "text_queries": text_queries,
            "score_threshold": score_threshold,
            "min_height_to_width_ratio": min_height_to_width_ratio,
            "segmentation_model": segmentation_model,
            "model_name": model_name
        },
        "detections": []
    }
    
    for i, det in enumerate(detections):
        detection_info = {
            "id": det.get('id', i + 1),
            "object": det['object'],
            "confidence": float(det['confidence']),
            "regular_bbox": {
                "x1": float(det['box'][0]),
                "y1": float(det['box'][1]),
                "x2": float(det['box'][2]),
                "y2": float(det['box'][3])
            }
        }
        
        # Add oriented bounding box (quad) if available
        if det['obb'] is not None:
            quad = det['obb']
            detection_info["oriented_bbox"] = {
                "points": [
                    {"x": float(quad[0][0]), "y": float(quad[0][1])},
                    {"x": float(quad[1][0]), "y": float(quad[1][1])},
                    {"x": float(quad[2][0]), "y": float(quad[2][1])},
                    {"x": float(quad[3][0]), "y": float(quad[3][1])}
                ]
            }
            
            # Calculate dimensions
            w1 = np.linalg.norm(quad[1] - quad[0])
            h1 = np.linalg.norm(quad[2] - quad[1])
            w2 = np.linalg.norm(quad[3] - quad[2])
            h2 = np.linalg.norm(quad[0] - quad[3])
            
            detection_info["dimensions"] = {
                "width_top": float(w1),
                "height_right": float(h1),
                "width_bottom": float(w2),
                "height_left": float(h2),
                "avg_width": float((w1 + w2) / 2),
                "avg_height": float((h1 + h2) / 2),
                "aspect_ratio": float(max(h1, w1) / min(h1, w1)) if min(h1, w1) > 0 else 0
            }
            
            # Calculate angle from the longest edge
            edge1_len = np.linalg.norm(quad[1] - quad[0])
            edge2_len = np.linalg.norm(quad[2] - quad[1])
            
            if edge1_len > edge2_len:
                dx = quad[1][0] - quad[0][0]
                dy = quad[1][1] - quad[0][1]
            else:
                dx = quad[2][0] - quad[1][0]
                dy = quad[2][1] - quad[1][1]
            
            angle = np.degrees(np.arctan2(dy, dx))
            detection_info["orientation_angle_degrees"] = float(angle)
        else:
            detection_info["oriented_bbox"] = None
            detection_info["dimensions"] = None
            detection_info["orientation_angle_degrees"] = None
        
        detection_data["detections"].append(detection_info)
    
    # Write to JSON file
    with open(json_output_path, 'w') as f:
        json.dump(detection_data, f, indent=2)
    
    print(f"💾 Detection data saved to: {json_output_path}")
    
    # Display results
    print("\n📊 Final Results:")

    print(f"   Total antennas detected: {len(detections)}")
    for det in detections:
        antenna_id = det.get('id', 0)
        quad = det['obb']
        if len(quad) == 4:
            # Calculate approximate dimensions
            w1 = np.linalg.norm(quad[1] - quad[0])
            h1 = np.linalg.norm(quad[2] - quad[1])
            aspect = max(h1, w1) / min(h1, w1) if min(h1, w1) > 0 else 0
            print(f"   #{antenna_id} {det['object']}: conf={det['confidence']:.1%}, "
                  f"aspect={aspect:.2f}, points={quad.tolist()}")
    
    # Display both images side by side
    print("\n👁️  Displaying results... Press any key to close the windows.")
    
    # Resize for display if images are too large
    img_height, img_width = regular_bbox_img.shape[:2]
    if img_width > 1920 or img_height > 1080:
        scale = min(1920/img_width, 1080/img_height)
        new_width = int(img_width * scale)
        new_height = int(img_height * scale)
        display_regular = cv2.resize(regular_bbox_img,
                                     (new_width, new_height))
        display_parallelogram = cv2.resize(parallelogram_img,
                                           (new_width, new_height))
        display_segmentation = cv2.resize(segmentation_img,
                                          (new_width, new_height))
    else:
        display_regular = regular_bbox_img
        display_parallelogram = parallelogram_img
        display_segmentation = segmentation_img
    
    # Show all three images
    cv2.imshow("1. Regular Bounding Boxes", display_regular)
    cv2.imshow("2. Parallelogram Shapes", display_parallelogram)
    cv2.imshow("3. Segmentation Masks", display_segmentation)
    cv2.waitKey(0)
    cv2.destroyAllWindows()
    
    print("\n✅ Done!")
