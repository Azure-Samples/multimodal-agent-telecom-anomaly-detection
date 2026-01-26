# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
OWLv2 (Open-World Localization Vision 2) - Zero-Shot Object Detection

This model can detect ANY object you describe in text, without needing training!
Just provide text descriptions of what you want to find in the image.

Example usage:
    from antenna_detection import AntennaDetector
    
    detector = AntennaDetector()
    image, detections = detector.detect_objects(
        image_path="path/to/image.jpg",
        text_queries=["antenna", "panel"],
        score_threshold=0.18
    )
"""

import torch
from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
from PIL import Image, ImageDraw, ImageFont
import sys

# Import shared color configuration
from detection_config import get_color_for_index
import cv2
import numpy as np
import os


class AntennaDetector:
    """
    Zero-shot object detector using OWLv2 model
    """
    
    def __init__(self, model_name="google/owlv2-base-patch16-ensemble"):
        """
        Initialize OWLv2 model for zero-shot object detection
        
        Args:
            model_name: Hugging Face model identifier
                - "google/owlv2-base-patch16-ensemble" (default)
                - "google/owlv2-large-patch14-ensemble" (larger, better quality)
        """
        print(f"Loading OWLv2 model: {model_name}...")
        self.processor = AutoProcessor.from_pretrained(model_name)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(model_name)
        print("OWLv2 model loaded successfully!\n")
    
    def detect_objects(self, image_path, text_queries, score_threshold=0.18,
                      min_height_to_width_ratio=2, max_height_to_width_ratio=4.5):
        """
        Detect objects in an image using text descriptions.
        
        Args:
            image_path: Path to the image file
            text_queries: List of text descriptions of objects to find
                         Example: ["a person", "a car", "a dog"]
            score_threshold: Minimum confidence score (0-1) to consider a detection
            min_height_to_width_ratio: Minimum height/width ratio (default: 2)
                                       Boxes with ratio below this will be filtered
            max_height_to_width_ratio: Maximum height/width ratio (default: 4.5)
                                       Boxes with ratio above this will be filtered
            
        Returns:
            image: PIL Image with drawn bounding boxes
            detections: List of detection dictionaries
        """
        # Load the image
        image = Image.open(image_path)
        
        # Process inputs
        inputs = self.processor(text=text_queries, images=image, return_tensors="pt")
        
        # Run inference
        print(f"\nSearching for: {text_queries}")
        with torch.no_grad():
            outputs = self.model(**inputs)
        
        # Post-process results
        target_sizes = torch.Tensor([image.size[::-1]])
        results = self.processor.post_process_object_detection(
            outputs=outputs,
            threshold=score_threshold,
            target_sizes=target_sizes
        )[0]
        
        # Process and print results
        detections = self._process_detections(
            results, text_queries, score_threshold,
            min_height_to_width_ratio, max_height_to_width_ratio
        )
        
        # Draw bounding boxes on the image (using already filtered detections)
        image_with_boxes = self._draw_bounding_boxes(
            image, detections, text_queries
        )
        
        return image_with_boxes, detections
    
    def _process_detections(self, results, text_queries, score_threshold,
                            min_height_to_width_ratio,
                            max_height_to_width_ratio):
        """Process detection results, apply filtering, and print summary"""
        print(f"\n{'='*60}")
        print(f"DETECTION RESULTS (threshold={score_threshold})")
        print(f"{'='*60}")
        
        detections = []
        filtered_count = 0
        detection_id = 1  # Start sequential ID from 1
        
        for score, label_id, box in zip(
            results["scores"], results["labels"], results["boxes"]
        ):
            box_coords = [round(i, 2) for i in box.tolist()]
            detected_object = text_queries[label_id.item()]
            confidence = round(score.item(), 3)
            
            # Calculate bounding box dimensions
            x1, y1, x2, y2 = box_coords
            width = x2 - x1
            height = y2 - y1
            
            # Apply aspect ratio filter
            height_to_width_ratio = height / width if width > 0 else 0
            if height_to_width_ratio < min_height_to_width_ratio:
                filtered_count += 1
                print(f"\n✗ Filtered out: {detected_object}")
                print(f"  Confidence: {confidence:.1%}")
                print(f"  H/W ratio: {height_to_width_ratio:.2f} < "
                      f"{min_height_to_width_ratio:.2f}")
                continue  # Skip this detection
            
            if height_to_width_ratio > max_height_to_width_ratio:
                filtered_count += 1
                print(f"\n✗ Filtered out: {detected_object}")
                print(f"  Confidence: {confidence:.1%}")
                print(f"  H/W ratio: {height_to_width_ratio:.2f} > "
                      f"{max_height_to_width_ratio:.2f}")
                continue  # Skip this detection
            
            print(f"\n✓ Found: {detected_object}")
            print(f"  ID: {detection_id}")
            print(f"  Confidence: {confidence:.1%}")
            print(f"  Bounding Box: {box_coords}")
            print(f"  H/W ratio: {height_to_width_ratio:.2f}")
            
            detections.append({
                'id': detection_id,  # Assign sequential ID starting from 1
                'object': detected_object,
                'confidence': confidence,
                'box': box_coords
            })
            detection_id += 1  # Increment for next detection
        
        if len(detections) == 0:
            print("\n✗ No objects found with the given threshold.")
            print("  Try lowering the score_threshold or using different queries.")
        
        if filtered_count > 0:
            print(f"\n📊 Filtering Summary:")
            print(f"   {filtered_count} detection(s) filtered out "
                  f"(H/W ratio < {min_height_to_width_ratio:.2f})")
        
        print(f"\n{'='*60}")
        print(f"Total detections kept: {len(detections)}")
        print(f"{'='*60}\n")
        
        return detections
    
    def _draw_bounding_boxes(self, image, detections, text_queries):
        """Draw bounding boxes on the image for already-filtered detections"""
        draw = ImageDraw.Draw(image)
        
        # Draw all detections (already filtered)
        for detection_idx, detection in enumerate(detections):
            box_coords = detection['box']
            detected_object = detection['object']
            confidence = detection['confidence']
            antenna_id = detection.get('id', detection_idx + 1)
            
            print(f"  Drawing detection: ID={antenna_id}, object={detected_object}")
            
            # Calculate bounding box dimensions
            x1, y1, x2, y2 = box_coords
            width = x2 - x1
            height = y2 - y1
            height_to_width_ratio = height / width if width > 0 else 0
            
            # Get color from shared configuration using antenna ID (RGB format for PIL)
            color = get_color_for_index(antenna_id - 1, color_format='rgb')
            
            # Draw bounding box with thicker lines for visibility
            draw.rectangle([x1, y1, x2, y2], outline=color, width=4)
            
            # Prepare label text with antenna ID
            label_text = (f"#{antenna_id} {detected_object}: "
                         f"{confidence:.2%} {height_to_width_ratio:.2%}")
            
            # Try to get font, fallback to default if not available
            try:
                font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 48)
            except Exception:
                font = ImageFont.load_default()
            
            # Get text size for background
            text_bbox = draw.textbbox((x1, y1 - 30), label_text, font=font)
            text_width = text_bbox[2] - text_bbox[0]
            text_height = text_bbox[3] - text_bbox[1]
            
            # Draw text background rectangle
            background_box = [x1, y1 - text_height - 10,
                            x1 + text_width + 10, y1]
            draw.rectangle(background_box, fill=color)
            
            # Draw text
            draw.text(
                (x1 + 5, y1 - text_height - 5),
                label_text,
                fill="black",
                font=font
            )
        
        return image


# Legacy function for backward compatibility
def detect_objects(image_path, text_queries, score_threshold=0.1,
                   min_height_to_width_ratio=0.3,
                   max_height_to_width_ratio=4.5):
    """
    Legacy function for backward compatibility.
    Use AntennaDetector class for new code.
    """
    detector = AntennaDetector()
    return detector.detect_objects(
        image_path=image_path,
        text_queries=text_queries,
        score_threshold=score_threshold,
        min_height_to_width_ratio=min_height_to_width_ratio,
        max_height_to_width_ratio=max_height_to_width_ratio
    )


# Example usage
if __name__ == "__main__":
    # ==================== CONFIGURATION ====================
    # Change these values to use your own image and queries
    
    # Image path - CHANGE THIS to your image
    image_path = ("./data/Sites/SITE001/Images/"
                  "postconstruction/Tower Flight/IMG_001.jpg")
    
    # What objects to look for - CHANGE THIS to what you want to detect
    text_queries = [
        "any pannel antenna mounted to a cellular tower",
    ]
    
    # Detection sensitivity (0.0 to 1.0)
    # Lower = more detections but less confident
    # Higher = fewer detections but more confident
    score_threshold = 0.18
    
    # Height to width ratio filter
    # For antennas: use 2.0-3.0 (antennas are typically tall)
    # For general objects: use 0.3-1.0
    min_height_to_width_ratio = 2
    
    # =======================================================
    
    print("="*70)
    print("ANTENNA DETECTION WITH OWLv2")
    print("="*70)
    print(f"Image: {image_path}")
    print(f"Looking for: {text_queries}")
    print(f"Threshold: {score_threshold}")
    print(f"Min H/W Ratio: {min_height_to_width_ratio}")
    print("="*70 + "\n")
    
    # Initialize detector
    detector = AntennaDetector()
    
    # Detect objects
    result_image, detections = detector.detect_objects(
        image_path=image_path,
        text_queries=text_queries,
        score_threshold=score_threshold,
        min_height_to_width_ratio=min_height_to_width_ratio
    )
    
    # Create output directory
    output_dir = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(output_dir, exist_ok=True)
    
    # Save result
    input_basename = os.path.splitext(os.path.basename(image_path))[0]
    output_path = os.path.join(output_dir, f"{input_basename}_detected.jpg")
    
    # Convert PIL image to OpenCV format
    img_cv = cv2.cvtColor(np.array(result_image), cv2.COLOR_RGB2BGR)
    cv2.imwrite(output_path, img_cv)
    print(f"\n💾 Result saved to: {output_path}")
    
    # Display results summary
    print(f"\n📊 Final Results:")
    print(f"   Total antennas detected: {len(detections)}")
    for det in detections:
        antenna_id = det.get('id', 0)
        print(f"   #{antenna_id} {det['object']}: {det['confidence']:.1%}")
    
    # Display with OpenCV (better compatibility)
    print("\n👁️  Displaying result... Press any key to close the window.")
    
    # Resize for display if too large
    height, width = img_cv.shape[:2]
    if width > 1920 or height > 1080:
        scale = min(1920/width, 1080/height)
        new_width = int(width * scale)
        new_height = int(height * scale)
        display_img = cv2.resize(img_cv, (new_width, new_height))
    else:
        display_img = img_cv
    
    cv2.imshow("OWLv2 Detection Results", display_img)
    cv2.waitKey(0)
    cv2.destroyAllWindows()
    
    print("\n✅ Done!")
