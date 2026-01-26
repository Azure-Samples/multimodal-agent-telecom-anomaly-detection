# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
Antenna Height Clustering

This module clusters detected antennas based on their vertical position (height)
in the image. Antennas at similar heights are grouped together, which typically
indicates they are on the same mounting level or array.
"""

import numpy as np
from typing import List, Dict, Tuple


class AntennaHeightClusterer:
    """
    Clusters antennas based on their vertical position (y-coordinate) in the image.
    
    Groups antennas that are at similar heights in the image, which typically
    indicates they are on the same horizontal mounting level.
    """
    
    def __init__(self, height_threshold: float = 200):
        """
        Initialize the antenna height clusterer.
        
        Args:
            height_threshold: Maximum vertical pixel difference for antennas
                            to be in the same cluster. Default: 200 pixels
        """
        self.height_threshold = height_threshold
    
    def _get_center_y(self, detection: Dict) -> float:
        """
        Get the center Y coordinate (vertical position) of a detection.
        
        Args:
            detection: Detection dictionary with bounding box or OBB
            
        Returns:
            Y coordinate of the detection center
        """
        # Try to get from oriented bounding box first
        if 'obb' in detection and detection['obb'] is not None:
            points = np.array(detection['obb'])
            center_y = points[:, 1].mean()
            return float(center_y)
        
        # Fallback to regular bounding box
        if 'box' in detection:
            box = detection['box']
            center_y = (box[1] + box[3]) / 2  # (y1 + y2) / 2
            return float(center_y)
        
        return 0.0
    
    def cluster_by_height(
            self,
            detections: List[Dict]
    ) -> Dict[int, List[Dict]]:
        """
        Cluster antennas based on their vertical position in the image.
        
        Args:
            detections: List of detection dictionaries
            
        Returns:
            Dictionary mapping cluster_id to list of detections in that cluster
        """
        if not detections:
            return {}
        
        # Extract heights (y-coordinates)
        antennas_with_height = []
        for detection in detections:
            center_y = self._get_center_y(detection)
            antennas_with_height.append({
                'detection': detection,
                'center_y': center_y
            })
        
        if not antennas_with_height:
            return {}
        
        # Sort by vertical position (top to bottom)
        antennas_with_height.sort(key=lambda x: x['center_y'])
        
        # Greedy clustering: ensure max height difference within cluster ≤ threshold
        clusters = {}
        current_cluster_id = 0
        current_cluster = []
        current_cluster_heights = []
        
        for item in antennas_with_height:
            center_y = item['center_y']
            detection = item['detection']
            
            if not current_cluster:
                # Start first cluster
                current_cluster.append(detection)
                current_cluster_heights.append(center_y)
            else:
                # Check if this antenna can be added to current cluster
                # The maximum vertical difference between ANY two antennas
                # in the cluster must be ≤ threshold
                
                # Calculate what the max difference would be if we add this antenna
                potential_heights = current_cluster_heights + [center_y]
                max_difference = max(potential_heights) - min(potential_heights)
                
                if max_difference <= self.height_threshold:
                    # Adding this antenna keeps all pairwise differences ≤ threshold
                    current_cluster.append(detection)
                    current_cluster_heights.append(center_y)
                else:
                    # Adding would violate threshold, start new cluster
                    clusters[current_cluster_id] = current_cluster
                    current_cluster_id += 1
                    current_cluster = [detection]
                    current_cluster_heights = [center_y]
        
        # Don't forget the last cluster
        if current_cluster:
            clusters[current_cluster_id] = current_cluster
        
        return clusters
    
    def get_largest_cluster(
            self,
            clusters: Dict[int, List[Dict]]
    ) -> Tuple[int, List[Dict]]:
        """
        Get the cluster with the most antennas.
        
        Args:
            clusters: Dictionary of cluster_id to list of detections
            
        Returns:
            Tuple of (cluster_id, list of detections in largest cluster)
        """
        if not clusters:
            return -1, []
        
        # Find cluster with maximum count
        largest_cluster_id = max(clusters, key=lambda k: len(clusters[k]))
        
        return largest_cluster_id, clusters[largest_cluster_id]
    
    def assign_acl_numbers(
            self,
            detections: List[Dict]
    ) -> List[Dict]:
        """
        Cluster antennas by height and assign ACL (Antenna Center Line) numbers.
        All antennas at the same vertical position get the same ACL number.
        
        Args:
            detections: List of detection dictionaries
            
        Returns:
            List of detections with 'acl' field added to each
        """
        # Cluster all detections
        clusters = self.cluster_by_height(detections)
        
        if not clusters:
            return detections
        
        # Print summary
        print("\n" + "="*70)
        print("ACL (ANTENNA CENTER LINE) ASSIGNMENT")
        print("="*70)
        print(f"Height threshold: {self.height_threshold} pixels")
        print(f"Total ACLs identified: {len(clusters)}")
        print()
        
        # Assign ACL numbers (sorted by vertical position, top to bottom)
        # Sort clusters by average height
        cluster_heights = {}
        for cluster_id, dets in clusters.items():
            heights = [self._get_center_y(d) for d in dets]
            cluster_heights[cluster_id] = np.mean(heights)
        
        # Sort clusters by height (top = lower Y value = ACL 1)
        sorted_clusters = sorted(cluster_heights.items(), key=lambda x: x[1])
        
        # Create mapping from old cluster_id to ACL number
        cluster_to_acl = {}
        for acl_number, (cluster_id, avg_height) in enumerate(sorted_clusters, start=1):
            cluster_to_acl[cluster_id] = acl_number
        
        # Assign ACL to each detection
        detection_to_cluster = {}
        for cluster_id, dets in clusters.items():
            for detection in dets:
                det_id = id(detection)
                detection_to_cluster[det_id] = cluster_id
        
        # Add ACL field to each detection
        for detection in detections:
            det_id = id(detection)
            cluster_id = detection_to_cluster.get(det_id, -1)
            acl_number = cluster_to_acl.get(cluster_id, 0)
            detection['acl'] = acl_number
        
        # Print ACL summary
        for acl_number, (cluster_id, avg_height) in enumerate(sorted_clusters, start=1):
            dets = clusters[cluster_id]
            heights = [self._get_center_y(d) for d in dets]
            min_height = np.min(heights)
            max_height = np.max(heights)
            height_range = max_height - min_height
            print(f"ACL {acl_number}: {len(dets)} antennas")
            print(f"  Y-position range: {min_height:.0f}px - {max_height:.0f}px "
                  f"(span: {height_range:.0f}px)")
            print(f"  Average Y-position: {avg_height:.0f}px")
            print()
        
        print(f"📊 ACL Assignment Complete:")
        print(f"   Total antennas: {len(detections)}")
        print(f"   ACLs assigned: {len(clusters)}")
        print("="*70)
        
        return detections
    
    def get_cluster_statistics(
            self,
            clusters: Dict[int, List[Dict]]
    ) -> Dict[int, Dict]:
        """
        Calculate statistics for each cluster.
        
        Args:
            clusters: Dictionary of cluster_id to list of detections
            
        Returns:
            Dictionary of cluster_id to statistics dict
        """
        stats = {}
        
        for cluster_id, detections in clusters.items():
            heights = [self._get_center_y(d) for d in detections]
            
            if heights:
                stats[cluster_id] = {
                    'count': len(detections),
                    'min_y': float(np.min(heights)),
                    'max_y': float(np.max(heights)),
                    'mean_y': float(np.mean(heights)),
                    'median_y': float(np.median(heights)),
                    'std_y': float(np.std(heights)),
                    'y_range': float(np.max(heights) - np.min(heights))
                }
        
        return stats


def cluster_antennas_by_height(
        detections: List[Dict],
        height_threshold: float = 200,
        assign_acl: bool = True
) -> List[Dict]:
    """
    Convenience function to cluster antennas by vertical position and assign ACL.
    
    Args:
        detections: List of detection dictionaries
        height_threshold: Maximum vertical pixel difference for same cluster
        assign_acl: If True, assign ACL numbers to all antennas (default)
    
    Returns:
        List of detections with ACL numbers assigned
    """
    clusterer = AntennaHeightClusterer(height_threshold=height_threshold)
    
    if assign_acl:
        return clusterer.assign_acl_numbers(detections)
    else:
        # Just add cluster_id without ACL assignment
        clusters = clusterer.cluster_by_height(detections)
        
        detection_to_cluster = {}
        for cluster_id, dets in clusters.items():
            for detection in dets:
                det_id = id(detection)
                detection_to_cluster[det_id] = cluster_id
        
        for detection in detections:
            det_id = id(detection)
            detection['height_cluster_id'] = detection_to_cluster.get(det_id, -1)
        
        return detections


if __name__ == '__main__':
    # Example usage
    print("Antenna Height Clustering Module")
    print("=" * 70)
    print()
    print("This module clusters antennas by height and assigns ACL numbers.")
    print()
    print("Example usage:")
    print("  clusterer = AntennaHeightClusterer(height_threshold=200)")
    print("  detections_with_acl = clusterer.assign_acl_numbers(detections)")
    print()
    print("Or use the convenience function:")
    print("  detections = cluster_antennas_by_height(detections, threshold=200)")
