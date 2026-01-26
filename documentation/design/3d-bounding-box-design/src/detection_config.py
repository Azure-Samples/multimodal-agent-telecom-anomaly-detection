# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
Shared configuration for antenna detection and oriented bounding box detection.
This ensures consistent colors and settings across both detection methods.
"""

# BGR color palette (used by OpenCV)
# Both detection classes will use these same colors
BGR_COLORS = [
    (0, 255, 255),   # Yellow
    (0, 255, 0),     # Green
    (255, 0, 0),     # Blue
    (0, 0, 255),     # Red
    (255, 0, 255),   # Magenta
    (255, 255, 0),   # Cyan
]


def get_color_for_index(index, color_format='bgr'):
    """
    Get a color for a given detection index.
    
    Args:
        index: Detection index (0-based)
        color_format: 'bgr' for OpenCV, 'rgb' for PIL
        
    Returns:
        Color tuple in the requested format
    """
    color_bgr = BGR_COLORS[index % len(BGR_COLORS)]
    
    if color_format == 'rgb':
        # Convert BGR to RGB for PIL
        return (color_bgr[2], color_bgr[1], color_bgr[0])
    else:
        return color_bgr
