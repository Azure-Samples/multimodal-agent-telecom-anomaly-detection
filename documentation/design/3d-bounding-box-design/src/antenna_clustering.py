# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""
Antenna Clustering by Distance

This module clusters detected antennas based on their distance from the camera.
Antennas with similar distances are grouped together, allowing analysis of
antenna arrays at different depths.
"""

import numpy as np
from typing import List, Dict, Tuple
from collections import defaultdict


class AntennaClusterer:
    """
    Clusters antennas based on their distance from the camera.
    
    Groups antennas that are at similar distances, which typically indicates
    they are on the same mounting level or array.
    """
    
    def __init__(self, distance_threshold: float = 2.0):
        """
        Initialize the antenna clusterer.
        
        Args:
            distance_threshold: Maximum distance difference (in meters) 
                              for antennas to be in the same cluster.
                              Default: 2.0 meters
        """
        self.distance_threshold = distance_threshold
    
    def cluster_by_distance(
            self, 
            detections_with_depth: List[Dict]
    ) -> Dict[int, List[Dict]]:
        """
        Cluster antennas based on their distance from camera.
        
        Args:
            detections_with_depth: List of detection dictionaries with depth info
            
        Returns:
            Dictionary mapping cluster_id to list of detections in that cluster
        """
        if not detections_with_depth:
            return {}
        
        # Extract distances
        antennas_with_dist = []
        for detection in detections_with_depth:
            if 'depth' in detection and 'distance_meters' in detection['depth']:
                distance = detection['depth']['distance_meters']
                antennas_with_dist.append({
                    'detection': detection,
                    'distance': distance
                })
        
        if not antennas_with_dist:
            return {}
        
        # Sort by distance
        antennas_with_dist.sort(key=lambda x: x['distance'])
        
        # Greedy clustering: ensure max distance difference within cluster ≤ threshold
        clusters = {}
        current_cluster_id = 0
        current_cluster = []
        current_cluster_distances = []
        
        for item in antennas_with_dist:
            distance = item['distance']
            detection = item['detection']
            
            if not current_cluster:
                # Start first cluster
                current_cluster.append(detection)
                current_cluster_distances.append(distance)
            else:
                # Check if this antenna can be added to current cluster
                # The maximum difference between ANY two antennas in the cluster
                # (including this new one) must be ≤ threshold
                
                # Calculate what the max difference would be if we add this antenna
                potential_distances = current_cluster_distances + [distance]
                max_difference = max(potential_distances) - min(potential_distances)
                
                if max_difference <= self.distance_threshold:
                    # Adding this antenna keeps all pairwise differences ≤ threshold
                    current_cluster.append(detection)
                    current_cluster_distances.append(distance)
                else:
                    # Adding would violate threshold, start new cluster
                    clusters[current_cluster_id] = current_cluster
                    current_cluster_id += 1
                    current_cluster = [detection]
                    current_cluster_distances = [distance]
        
        # Don't forget the last cluster
        if current_cluster:
            clusters[current_cluster_id] = current_cluster
        
        return clusters
    
    def get_closest_cluster(
            self,
            clusters: Dict[int, List[Dict]]
    ) -> Tuple[int, List[Dict]]:
        """
        Get the cluster with antennas closest to the camera.
        
        Args:
            clusters: Dictionary of cluster_id to list of detections
            
        Returns:
            Tuple of (cluster_id, list of detections in closest cluster)
        """
        if not clusters:
            return -1, []
        
        # Calculate average distance for each cluster
        cluster_distances = {}
        for cluster_id, detections in clusters.items():
            distances = [
                d['depth']['distance_meters'] 
                for d in detections 
                if 'depth' in d and 'distance_meters' in d['depth']
            ]
            if distances:
                cluster_distances[cluster_id] = np.mean(distances)
        
        if not cluster_distances:
            return -1, []
        
        # Find cluster with minimum average distance
        closest_cluster_id = min(cluster_distances, key=cluster_distances.get)
        
        return closest_cluster_id, clusters[closest_cluster_id]
    
    def filter_to_closest_cluster(
            self,
            detections_with_depth: List[Dict]
    ) -> List[Dict]:
        """
        Cluster antennas and return only those in the closest cluster.
        
        Args:
            detections_with_depth: List of detection dictionaries with depth info
            
        Returns:
            List of detections in the closest cluster
        """
        # Cluster all detections
        clusters = self.cluster_by_distance(detections_with_depth)
        
        if not clusters:
            return []
        
        # Get the closest cluster
        closest_id, closest_detections = self.get_closest_cluster(clusters)
        
        # Print summary
        print("\n" + "="*70)
        print("ANTENNA CLUSTERING BY DISTANCE")
        print("="*70)
        print(f"Distance threshold: {self.distance_threshold}m")
        print(f"Total clusters found: {len(clusters)}")
        print()
        
        # Print each cluster info
        for cluster_id, detections in clusters.items():
            distances = [
                d['depth']['distance_meters'] 
                for d in detections 
                if 'depth' in d
            ]
            if distances:
                avg_dist = np.mean(distances)
                min_dist = np.min(distances)
                max_dist = np.max(distances)
                marker = "← CLOSEST" if cluster_id == closest_id else ""
                print(f"Cluster {cluster_id}: {len(detections)} antennas")
                print(f"  Distance range: {min_dist:.1f}m - {max_dist:.1f}m")
                print(f"  Average distance: {avg_dist:.1f}m {marker}")
                print()
        
        print(f"📊 Filtering Result:")
        print(f"   Total antennas detected: {len(detections_with_depth)}")
        print(f"   Antennas in closest cluster: {len(closest_detections)}")
        print(f"   Filtered out: {len(detections_with_depth) - len(closest_detections)}")
        print("="*70)
        
        return closest_detections
    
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
            distances = [
                d['depth']['distance_meters'] 
                for d in detections 
                if 'depth' in d and 'distance_meters' in d['depth']
            ]
            
            if distances:
                stats[cluster_id] = {
                    'count': len(detections),
                    'min_distance': float(np.min(distances)),
                    'max_distance': float(np.max(distances)),
                    'mean_distance': float(np.mean(distances)),
                    'median_distance': float(np.median(distances)),
                    'std_distance': float(np.std(distances)),
                    'distance_range': float(np.max(distances) - np.min(distances))
                }
        
        return stats


def cluster_antennas_by_distance(
        detections_with_depth: List[Dict],
        distance_threshold: float = 2.0,
        return_closest_only: bool = True
) -> List[Dict]:
    """
    Convenience function to cluster antennas by distance.
    
    Args:
        detections_with_depth: List of detection dictionaries with depth info
        distance_threshold: Maximum distance difference for same cluster (meters)
        return_closest_only: If True, return only closest cluster; 
                           if False, return all detections with cluster_id added
    
    Returns:
        List of detections (filtered or with cluster_id added)
    """
    clusterer = AntennaClusterer(distance_threshold=distance_threshold)
    
    if return_closest_only:
        return clusterer.filter_to_closest_cluster(detections_with_depth)
    else:
        # Add cluster_id to each detection
        clusters = clusterer.cluster_by_distance(detections_with_depth)
        
        # Create a mapping from detection to cluster_id
        detection_to_cluster = {}
        for cluster_id, detections in clusters.items():
            for detection in detections:
                # Use id if available, otherwise use object identity
                det_id = id(detection)
                detection_to_cluster[det_id] = cluster_id
        
        # Add cluster_id to each detection
        for detection in detections_with_depth:
            det_id = id(detection)
            detection['cluster_id'] = detection_to_cluster.get(det_id, -1)
        
        return detections_with_depth


if __name__ == '__main__':
    # Example usage
    print("Antenna Clustering Module")
    print("=" * 70)
    print()
    print("This module clusters antennas based on their distance from camera.")
    print()
    print("Example usage:")
    print("  clusterer = AntennaClusterer(distance_threshold=2.0)")
    print("  closest_antennas = clusterer.filter_to_closest_cluster(detections)")
    print()
    print("Or use the convenience function:")
    print("  closest = cluster_antennas_by_distance(detections, threshold=2.0)")
