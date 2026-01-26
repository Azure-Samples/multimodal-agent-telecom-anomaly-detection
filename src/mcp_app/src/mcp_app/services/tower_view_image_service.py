# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tower view image retrieval service for azimuth-based image queries."""

import logging
from typing import Optional

from mcp_app.models.tower_view_image import (
    TowerViewImageQuery,
    TowerViewImageResponse,
    TowerViewImageResult,
)
from mcp_app.services.postgres_client import PostgreSQLClient

logger = logging.getLogger(__name__)


class TowerViewImageService:
    """Service for retrieving tower view images by azimuth from PostGIS database.

    This service encapsulates the logic for finding tower view images whose
    azimuth from a reference point most closely matches a target azimuth angle.

    Example:
        >>> service = TowerViewImageService()
        >>> query = TowerViewImageQuery(
        ...     reference_lat=12.3456,
        ...     reference_lon=-98.7654,
        ...     target_azimuth=45.0,
        ...     site_id="SITE001",
        ...     construction_phase="postconstruction",
        ...     folder_name="Sites/SITE001/Images/postconstruction/Center Out"
        ... )
        >>> response = service.get_tower_view_image_by_azimuth(query)
        >>> if response.status == "success":
        ...     print(f"Found image: {response.image.image_path}")
    """

    def __init__(self, db_client: Optional[PostgreSQLClient] = None):
        """Initialize the tower view image service.

        Args:
            db_client: Optional PostgreSQL client instance. If not provided,
                      will create one from environment variables.
        """
        self._db_client = db_client

    def get_tower_view_image_by_azimuth(
        self, query: TowerViewImageQuery
    ) -> TowerViewImageResponse:
        """Retrieve tower view image matching the specified azimuth query.

        This method queries the PostGIS database to find the image whose
        azimuth from the reference point most closely matches the target
        azimuth. The query filters by site_id, construction_phase, and
        folder_name, then calculates azimuth and distance for each matching
        image, returning the closest match.

        Args:
            query: Tower view image query parameters.

        Returns:
            Response containing the matching image (if found) or error details.

        Raises:
            Exception: Database connection or query execution errors are caught
                      and returned in the response object.

        Example:
            >>> service = TowerViewImageService()
            >>> query = TowerViewImageQuery(
            ...     reference_lat=12.3456,
            ...     reference_lon=-98.7654,
            ...     target_azimuth=45.0,
            ...     site_id="SITE001",
            ...     construction_phase="postconstruction",
            ...     folder_name="Sites/SITE001/Images/postconstruction/Center Out"
            ... )
            >>> response = service.get_tower_view_image_by_azimuth(query)
        """
        logger.info(
            "Querying tower view images: site=%s, azimuth=%.1f, phase=%s",
            query.site_id,
            query.target_azimuth,
            query.construction_phase,
        )

        try:
            # Use provided client or create one from environment
            if self._db_client is not None:
                # If client is provided, use it directly without context manager
                result = self._execute_azimuth_query(self._db_client, query)
            else:
                # Create client and use context manager for automatic cleanup
                client = PostgreSQLClient.from_environment()
                logger.info(
                    f"Database connection: host={client.config.get('host')}, "
                    f"port={client.config.get('port')}, "
                    f"database={client.config.get('database')}, "
                    f"user={client.config.get('user')}, "
                    f"use_entra_auth={client.config.get('use_entra_auth')}"
                )
                with client:
                    result = self._execute_azimuth_query(client, query)

            # Result is a list of dictionaries; check if it has any items
            if result and len(result) > 0:
                # Pass the first (and only) result to build the image result
                image_result = self._build_image_result(result[0])
                logger.info(
                    "Found matching image: %s (azimuth=%.2f°, tolerance=%.2f°)",
                    image_result.image_path,
                    image_result.azimuth_degrees,
                    image_result.azimuth_tolerance,
                )
                return TowerViewImageResponse(
                    status="success",
                    image=image_result,
                    query_parameters=query,
                )
            else:
                message = (
                    f"No images found for azimuth {query.target_azimuth} "
                    f"in site {query.site_id} ({query.construction_phase}) "
                    f"folder {query.folder_name}"
                )
                logger.info(message)
                return TowerViewImageResponse(
                    status="no_match",
                    image=None,
                    query_parameters=query,
                    message=message,
                )

        except Exception as exc:
            logger.exception("Failed to execute tower view query")
            return TowerViewImageResponse(
                status="error",
                image=None,
                query_parameters=query,
                error=str(exc),
            )

    def _execute_azimuth_query(
        self, client: PostgreSQLClient, query: TowerViewImageQuery
    ) -> Optional[dict]:
        r"""Execute PostGIS query to find image with closest matching azimuth.

        This method performs a spatial query using PostGIS functions to:
        1. Create a reference point from the provided coordinates (WGS84/EPSG:4326)
        2. Calculate the azimuth angle from the reference point to each image location
        3. Calculate the distance from the reference point to each image location
        4. Filter images by site_id, construction_phase, and folder_name
        5. Find the image whose azimuth most closely matches the target azimuth
        6. Return the closest match with azimuth tolerance (angular difference)

        The query handles path separators by normalizing both single backslashes (\)
        and double backslashes (\\) to forward slashes (/) for cross-platform
        compatibility. Case-insensitive matching (ILIKE) is used for folder paths.

        Args:
            client: Connected PostgreSQL client with PostGIS extension.
            query: Tower view query parameters including reference coordinates,
                  target azimuth, site_id, construction phase, and folder path.

        Returns:
            List containing a single dictionary with image details and computed
            azimuth/distance values, or empty list if no match found.

        Note:
            The query uses ST_Azimuth to calculate bearing angles in degrees
            (0-360, where 0° is North) and ST_Distance for geographic distance
            in meters. Azimuth tolerance represents the smallest angular
            difference accounting for the circular nature of angles (e.g., 359°
            and 1° are only 2° apart).
        """
        # Normalize folder name: replace backslashes with forward slashes
        normalized_folder = query.folder_name.replace("\\", "/")

        # Prepare folder patterns for ILIKE matching
        folder_pattern_exact = normalized_folder
        folder_pattern_with_slash = f"{normalized_folder}/%"

        sql = """
            WITH reference_point AS (
                SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326) AS ref_location
            ),
            computed AS (
                SELECT
                    si.id,
                    si.site_id,
                    si.image_path,
                    si.latitude,
                    si.longitude,
                    degrees(ST_Azimuth(
                        rp.ref_location::geography,
                        si.location::geography
                    )) AS azimuth_deg,
                    ST_Distance(
                        rp.ref_location::geography,
                        si.location::geography
                    ) AS distance_meters
                FROM site_images si
                CROSS JOIN reference_point rp
                WHERE si.location IS NOT NULL
                  AND si.site_id = %s
                  AND si.construction_phase = %s
                  AND (
                    REPLACE(REPLACE(si.image_path, '\\', '/'), '\', '/') ILIKE %s
                    OR REPLACE(REPLACE(si.image_path, '\\', '/'), '\', '/') ILIKE %s
                  )
            )
            SELECT
                id,
                site_id,
                image_path,
                latitude,
                longitude,
                azimuth_deg AS azimuth_degrees,
                distance_meters,
                distance_meters * 3.28084 AS distance_feet,
                LEAST(
                    ABS(azimuth_deg - %s),
                    360 - ABS(azimuth_deg - %s)
                ) AS azimuth_tolerance
            FROM computed
            ORDER BY LEAST(
                ABS(azimuth_deg - %s),
                360 - ABS(azimuth_deg - %s)
            )
            LIMIT 1;
        """

        params = (
            query.reference_lon,  # Longitude first for ST_MakePoint(lon, lat)
            query.reference_lat,
            query.site_id,
            query.construction_phase,
            folder_pattern_exact,        # First ILIKE: exact match
            folder_pattern_with_slash,   # Second ILIKE: match with trailing /%
            query.target_azimuth,
            query.target_azimuth,
            query.target_azimuth,
            query.target_azimuth,
        )

        logger.debug(
            f"Executing azimuth query: lon={query.reference_lon}, "
            f"lat={query.reference_lat}, site={query.site_id}, "
            f"phase={query.construction_phase}, "
            f"folder_exact='{folder_pattern_exact}', "
            f"folder_with_slash='{folder_pattern_with_slash}'"
        )

        result = client.execute_query(sql, params)
        logger.debug(f"Query returned {len(result) if result else 0} result(s)")
        return result

    def _build_image_result(self, db_result: dict) -> TowerViewImageResult:
        """Build a TowerViewImageResult from database query result.

        Args:
            db_result: Dictionary from database query.

        Returns:
            Structured image result model.
        """
        return TowerViewImageResult(
            id=db_result["id"],
            site_id=db_result["site_id"],
            image_path=db_result["image_path"],
            latitude=float(db_result["latitude"]),
            longitude=float(db_result["longitude"]),
            azimuth_degrees=float(db_result["azimuth_degrees"]),
            distance_meters=float(db_result["distance_meters"]),
            distance_feet=float(db_result["distance_feet"]),
            azimuth_tolerance=float(db_result["azimuth_tolerance"]),
        )


__all__ = ["TowerViewImageService"]
