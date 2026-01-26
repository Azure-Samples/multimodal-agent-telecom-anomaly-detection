#!/usr/bin/env python3
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Ingest image GPS metadata into PostGIS database.

This script extracts GPS coordinates from image EXIF data and stores them in a
PostgreSQL/PostGIS database. It uses the PostgreSQLClient with Microsoft Entra ID
authentication for secure, passwordless database access.

The script automatically discovers sites and construction phases by traversing
the directory structure: Sites/{site_id}/Images/{construction_phase}/

Usage:
    python ingest_image_metadata.py --input-dir /path/to/Sites

Requirements:
    - Azure credentials configured (Azure CLI, managed identity, or environment variables)
    - PostgreSQL database with PostGIS extension enabled
    - Environment variables set for database connection (see README.md)
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

# Add mcp_app package to path (same approach as conftest.py)
SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_SRC = SCRIPT_DIR.parent.parent / "src"
if PACKAGE_SRC not in [Path(p) for p in sys.path]:
    sys.path.insert(0, str(PACKAGE_SRC))

from mcp_app.services.postgres_client import PostgreSQLClient  # noqa: E402

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)


class ImageMetadataIngestor:
    """Extract GPS metadata from images and ingest into PostGIS database."""

    # Valid construction phases
    VALID_PHASES = {"preconstruction", "postconstruction"}

    # Supported image file extensions
    IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".JPG", ".JPEG", ".png", ".PNG"}

    def __init__(self, input_dir: Path, db_client: PostgreSQLClient):
        """Initialize the metadata ingestor.

        Args:
            input_dir: Root directory containing Sites/ subdirectory
            db_client: PostgreSQL client instance for database operations
        """
        self.input_dir = input_dir
        self.db_client = db_client

        # Statistics
        self.stats = {
            "sites_processed": 0,
            "images_total": 0,
            "images_success": 0,
            "images_no_gps": 0,
            "images_error": 0,
            "records_deleted": 0
        }

        # Track unprocessed images with reasons
        self.unprocessed_images = {
            "no_gps": [],       # Images without GPS data
            "error": [],        # Images that caused errors
            "invalid_path": []  # Images with invalid path structure
        }

        # Track processed images with GPS data
        self.processed_images = []  # List of tuples: (site_id, phase, filename, lat, lon, alt)

    @staticmethod
    def dms_to_decimal(dms_tuple: tuple, direction: str) -> Optional[float]:
        """Convert DMS (Degrees, Minutes, Seconds) to decimal degrees.

        Args:
            dms_tuple: Tuple of (degrees, minutes, seconds)
            direction: 'N', 'S', 'E', or 'W'

        Returns:
            Decimal degrees (negative for South/West), or None if invalid
        """
        if not dms_tuple or len(dms_tuple) != 3:
            return None

        try:
            degrees, minutes, seconds = dms_tuple
            decimal = float(degrees) + float(minutes) / 60 + float(seconds) / 3600

            # Make negative for South and West
            if direction in ["S", "W"]:
                decimal = -decimal

            return decimal
        except (TypeError, ValueError) as e:
            logger.warning(f"Failed to convert DMS to decimal: {e}")
            return None

    def _parse_gps_info(self, gps_info: Dict) -> Optional[Dict[str, float]]:
        """Parse GPS info dictionary into coordinate data.

        Args:
            gps_info: Dictionary of GPS EXIF tags

        Returns:
            Dictionary with 'latitude', 'longitude', and optionally 'altitude',
            or None if coordinates incomplete
        """
        # Check if all required coordinates are present
        required_keys = ["GPSLatitude", "GPSLatitudeRef", "GPSLongitude", "GPSLongitudeRef"]
        if not all(k in gps_info for k in required_keys):
            return None

        # Convert DMS to decimal
        lat = self.dms_to_decimal(gps_info["GPSLatitude"], gps_info["GPSLatitudeRef"])
        lon = self.dms_to_decimal(gps_info["GPSLongitude"], gps_info["GPSLongitudeRef"])

        if lat is None or lon is None:
            return None

        gps_data = {"latitude": lat, "longitude": lon}

        # Extract altitude if available
        if "GPSAltitude" in gps_info:
            try:
                altitude = float(gps_info["GPSAltitude"])
                if gps_info.get("GPSAltitudeRef") == 1:
                    altitude = -altitude  # Below sea level
                gps_data["altitude"] = altitude
            except (TypeError, ValueError):
                pass  # Skip altitude if conversion fails

        return gps_data

    def extract_gps_from_exif(self, image_path: Path) -> Optional[Dict[str, float]]:
        """Extract GPS coordinates from image EXIF data.

        Args:
            image_path: Path to image file

        Returns:
            Dictionary with 'latitude', 'longitude', and optionally 'altitude',
            or None if GPS data not found
        """
        try:
            with Image.open(image_path) as image:
                exif_data = image._getexif()

                if not exif_data:
                    return None

                # Look for GPSInfo tag
                for tag_id, value in exif_data.items():
                    tag = TAGS.get(tag_id, tag_id)

                    if tag == "GPSInfo":
                        # Convert GPS tag IDs to names
                        gps_info = {}
                        for gps_tag_id, gps_value in value.items():
                            gps_tag = GPSTAGS.get(gps_tag_id, gps_tag_id)
                            gps_info[gps_tag] = gps_value

                        # Parse GPS info into coordinates
                        return self._parse_gps_info(gps_info)

                return None

        except Exception as e:
            logger.error(f"Error extracting GPS from {image_path}: {e}")
            return None

    def parse_image_path(self, image_path: Path) -> Optional[Tuple[str, str]]:
        """Parse site_id and construction_phase from image path.

        Expected structure: .../Sites/{site_id}/images/{construction_phase}/...

        Args:
            image_path: Path to image file

        Returns:
            Tuple of (site_id, construction_phase) or None if path doesn't match pattern
        """
        try:
            parts = image_path.parts

            # Find 'Sites' in path
            if "Sites" not in parts:
                return None

            sites_idx = parts.index("Sites")

            # Site ID should be the next part after 'Sites'
            if sites_idx + 1 >= len(parts):
                return None
            site_id = parts[sites_idx + 1]

            # Find 'Images' in remaining path
            if "images" not in parts[sites_idx:]:
                return None

            images_idx = parts.index("images", sites_idx)

            # Construction phase should be the next part after 'Images'
            if images_idx + 1 >= len(parts):
                return None
            construction_phase = parts[images_idx + 1]

            # Validate construction phase
            if construction_phase not in self.VALID_PHASES:
                logger.warning(
                    f"Invalid construction phase '{construction_phase}' in {image_path}. "
                    f"Must be one of: {self.VALID_PHASES}"
                )
                return None

            return (site_id, construction_phase)

        except Exception as e:
            logger.error(f"Error parsing path {image_path}: {e}")
            return None

    def delete_existing_records(self, site_id: str, construction_phase: str) -> int:
        """Delete existing records for a site and construction phase.

        Args:
            site_id: Site identifier
            construction_phase: Construction phase

        Returns:
            Number of records deleted
        """
        try:
            delete_query = """
                DELETE FROM site_images
                WHERE site_id = %s AND construction_phase = %s
            """

            affected = self.db_client.execute_write(
                delete_query,
                (site_id, construction_phase),
                commit=True
            )

            return affected

        except Exception as e:
            logger.error(f"Error deleting records for {site_id}/{construction_phase}: {e}")
            return 0

    def insert_image_record(
        self,
        site_id: str,
        construction_phase: str,
        image_filename: str,
        image_path: Path,
        gps_data: Dict[str, float]
    ) -> bool:
        """Insert image metadata record into database.

        Args:
            site_id: Site identifier
            construction_phase: Construction phase
            image_filename: Name of image file
            image_path: Full path to image file (will be converted to relative path)
            gps_data: GPS coordinates dictionary

        Returns:
            True if successful, False otherwise
        """
        try:
            # Convert absolute path to relative path from input_dir
            try:
                relative_path = image_path.relative_to(self.input_dir)
            except ValueError:
                # If image_path is not relative to input_dir, use absolute path as fallback
                logger.warning(
                    f"Image path {image_path} is not relative to {self.input_dir}, "
                    "using absolute path"
                )
                relative_path = image_path

            insert_query = """
                INSERT INTO site_images
                (site_id, image_filename, image_path, construction_phase,
                 latitude, longitude, altitude)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """

            values = (
                site_id,
                image_filename,
                str(relative_path),
                construction_phase,
                gps_data.get("latitude"),
                gps_data.get("longitude"),
                gps_data.get("altitude")
            )

            self.db_client.execute_write(insert_query, values, commit=True)
            return True

        except Exception as e:
            logger.error(f"Error inserting record for {image_filename}: {e}")
            return False

    def process_image(self, image_path: Path) -> bool:
        """Process a single image file.

        Args:
            image_path: Path to image file

        Returns:
            True if successfully processed, False otherwise
        """
        self.stats["images_total"] += 1

        # Parse site_id and construction_phase from path
        parsed = self.parse_image_path(image_path)
        if not parsed:
            logger.warning(f"Could not parse site/phase from path: {image_path}")
            self.stats["images_error"] += 1
            self.unprocessed_images["invalid_path"].append(str(image_path))
            return False

        site_id, construction_phase = parsed

        # Extract GPS data
        gps_data = self.extract_gps_from_exif(image_path)

        if not gps_data:
            logger.debug(f"No GPS data found in {image_path.name}")
            self.stats["images_no_gps"] += 1
            self.unprocessed_images["no_gps"].append(str(image_path))
            return False

        if "latitude" not in gps_data or "longitude" not in gps_data:
            logger.warning(f"Incomplete GPS coordinates in {image_path.name}")
            self.stats["images_no_gps"] += 1
            self.unprocessed_images["no_gps"].append(str(image_path))
            return False

        # Insert into database
        success = self.insert_image_record(
            site_id,
            construction_phase,
            image_path.name,
            image_path,
            gps_data
        )

        if success:
            altitude_str = f", Alt={gps_data['altitude']:.1f}m" if "altitude" in gps_data else ""
            logger.info(
                f"✓ {site_id}/{construction_phase}/{image_path.name}: "
                f"Lat={gps_data['latitude']:.6f}, Lon={gps_data['longitude']:.6f}{altitude_str}"
            )
            self.stats["images_success"] += 1
            # Track for summary file
            self.processed_images.append((
                site_id,
                construction_phase,
                image_path.name,
                gps_data['latitude'],
                gps_data['longitude'],
                gps_data.get('altitude')
            ))
        else:
            self.stats["images_error"] += 1
            self.unprocessed_images["error"].append(str(image_path))

        return success

    def find_image_files(self) -> List[Path]:
        """Find all image files in the input directory tree.

        Returns:
            List of Path objects for all image files found
        """
        image_files = set()  # Use set to avoid duplicates on case-insensitive filesystems

        if not self.input_dir.exists():
            logger.error(f"Input directory does not exist: {self.input_dir}")
            return []

        # Recursively find all image files
        # Note: On Windows, .jpg and .JPG will match the same files, causing duplicates
        # Using a set prevents this
        for ext in self.IMAGE_EXTENSIONS:
            image_files.update(self.input_dir.rglob(f"*{ext}"))

        return sorted(list(image_files))

    def get_unique_sites(self, image_files: List[Path]) -> List[Tuple[str, str]]:
        """Get unique site_id/construction_phase combinations from image files.

        Args:
            image_files: List of image file paths

        Returns:
            List of unique (site_id, construction_phase) tuples
        """
        sites = set()

        for image_path in image_files:
            parsed = self.parse_image_path(image_path)
            if parsed:
                sites.add(parsed)

        return sorted(list(sites))

    def process_directory(self) -> Dict[str, int]:
        """Process all image files in the input directory tree.

        Returns:
            Statistics dictionary
        """
        logger.info(f"Scanning directory: {self.input_dir}")

        # Find all image files
        image_files = self.find_image_files()

        if not image_files:
            logger.warning(f"No image files found in {self.input_dir}")
            return self.stats

        logger.info(f"Found {len(image_files)} image file(s)")

        # Get unique sites/phases
        sites = self.get_unique_sites(image_files)
        logger.info(f"Found {len(sites)} unique site/phase combination(s)")

        # Delete existing records for each site/phase
        logger.info("Deleting existing records...")
        for site_id, construction_phase in sites:
            deleted = self.delete_existing_records(site_id, construction_phase)
            self.stats["records_deleted"] += deleted
            if deleted > 0:
                logger.info(f"  Deleted {deleted} record(s) for {site_id}/{construction_phase}")

        self.stats["sites_processed"] = len(sites)

        # Process each image
        logger.info("Processing images...")
        logger.info("-" * 80)

        for image_path in image_files:
            self.process_image(image_path)

        return self.stats


def print_summary(  # noqa: C901
    stats: Dict[str, int],
    unprocessed_images: Dict[str, List[str]] = None,
    processed_images: List[Tuple] = None,
    output_dir: Path = None,
    is_dry_run: bool = False
) -> None:
    """Print processing summary statistics and write to file.

    Args:
        stats: Statistics dictionary
        unprocessed_images: Dictionary of unprocessed images by reason
        processed_images: List of successfully processed images with GPS data
        output_dir: Directory to write summary file (default: ./output)
        is_dry_run: Whether this was a dry run (affects filename and content)
    """
    # Create output directory if needed
    if output_dir is None:
        output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)

    # Create timestamped output file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_type = "dryrun" if is_dry_run else "ingestion"
    output_file = output_dir / f"{run_type}_summary_{timestamp}.txt"

    # Build summary content
    lines = []
    lines.append("=" * 80)
    lines.append(f"IMAGE METADATA {'DRY RUN' if is_dry_run else 'INGESTION'} SUMMARY")
    lines.append("=" * 80)
    lines.append(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Sites processed:       {stats['sites_processed']}")
    lines.append(f"Records deleted:       {stats['records_deleted']}")
    lines.append(f"Images scanned:        {stats['images_total']}")
    lines.append(f"  ✓ Successfully {'extracted' if is_dry_run else 'ingested'}: {stats['images_success']}")
    lines.append(f"  ⚠ No GPS data:          {stats['images_no_gps']}")
    lines.append(f"  ✗ Errors:                {stats['images_error']}")
    lines.append("=" * 80)

    # Add processed images with GPS data
    if processed_images:
        lines.append("")
        lines.append(f"Images {'that would be inserted' if is_dry_run else 'successfully inserted'}:")
        for site_id, phase, filename, lat, lon, alt in processed_images:
            altitude_str = f", Alt={alt:.1f}m" if alt is not None else ""
            lines.append(
                f"  ✓ {site_id}/{phase}/{filename} - "
                f"Lat={lat:.6f}, Lon={lon:.6f}{altitude_str}"
            )
        lines.append("")

    # Add detailed lists of unprocessed images if provided
    if unprocessed_images:
        if unprocessed_images.get("invalid_path"):
            lines.append("")
            lines.append("Images with invalid path structure:")
            for img_path in unprocessed_images["invalid_path"]:
                lines.append(f"  - {img_path}")

        if unprocessed_images.get("no_gps"):
            lines.append("")
            lines.append("Images without GPS data:")
            for img_path in unprocessed_images["no_gps"]:
                lines.append(f"  - {img_path}")

        if unprocessed_images.get("error"):
            lines.append("")
            lines.append("Images with processing errors:")
            for img_path in unprocessed_images["error"]:
                lines.append(f"  - {img_path}")

        lines.append("=" * 80)

    # Write to file
    summary_text = "\n".join(lines)
    output_file.write_text(summary_text, encoding="utf-8")

    # Print summary to console (without detailed lists)
    logger.info("=" * 80)
    logger.info("PROCESSING COMPLETE")
    logger.info("=" * 80)
    logger.info(f"Sites processed:       {stats['sites_processed']}")
    logger.info(f"Records deleted:       {stats['records_deleted']}")
    logger.info(f"Images scanned:        {stats['images_total']}")
    logger.info(f"  ✓ Successfully {'extracted' if is_dry_run else 'ingested'}: {stats['images_success']}")
    logger.info(f"  ⚠ No GPS data:          {stats['images_no_gps']}")
    logger.info(f"  ✗ Errors:                {stats['images_error']}")
    logger.info("=" * 80)
    logger.info(f"Detailed summary written to: {output_file}")
    logger.info("=" * 80)


def run_dry_run(input_dir: Path, db_client: PostgreSQLClient) -> None:
    """Run dry run mode - extract GPS data without inserting into database.

    Args:
        input_dir: Root directory containing Sites/ subdirectory
        db_client: PostgreSQL client instance (not actually used for connection)
    """
    logger.info("DRY RUN MODE - Extracting GPS data but not inserting into database")
    logger.info("-" * 80)

    # Create ingestor without connecting to database
    ingestor = ImageMetadataIngestor(input_dir, db_client)

    # Find all images and extract GPS data
    image_files = ingestor.find_image_files()
    logger.info(f"Found {len(image_files)} image file(s) in {input_dir}")

    # Process each image to extract GPS data
    for image_path in image_files:
        ingestor.stats["images_total"] += 1

        # Parse site/phase from path
        parsed = ingestor.parse_image_path(image_path)
        if not parsed:
            logger.warning(f"✗ Invalid path structure: {image_path}")
            ingestor.stats["images_error"] += 1
            ingestor.unprocessed_images["invalid_path"].append(str(image_path))
            continue

        site_id, construction_phase = parsed

        # Extract GPS data
        gps_data = ingestor.extract_gps_from_exif(image_path)

        if not gps_data:
            logger.debug(f"⚠ No GPS data: {site_id}/{construction_phase}/{image_path.name}")
            ingestor.stats["images_no_gps"] += 1
            ingestor.unprocessed_images["no_gps"].append(str(image_path))
            continue

        if "latitude" not in gps_data or "longitude" not in gps_data:
            logger.warning(
                f"⚠ Incomplete GPS: {site_id}/{construction_phase}/{image_path.name}"
            )
            ingestor.stats["images_no_gps"] += 1
            ingestor.unprocessed_images["no_gps"].append(str(image_path))
            continue

        # Show what would be inserted
        altitude_str = f", Alt={gps_data['altitude']:.1f}m" if "altitude" in gps_data else ""
        logger.info(
            f"✓ Would insert: {site_id}/{construction_phase}/{image_path.name} - "
            f"Lat={gps_data['latitude']:.6f}, Lon={gps_data['longitude']:.6f}{altitude_str}"
        )
        ingestor.stats["images_success"] += 1
        # Track for summary file
        ingestor.processed_images.append((
            site_id,
            construction_phase,
            image_path.name,
            gps_data['latitude'],
            gps_data['longitude'],
            gps_data.get('altitude')
        ))

    # Get unique sites count
    sites = ingestor.get_unique_sites(image_files)
    ingestor.stats["sites_processed"] = len(sites)

    # Print summary
    logger.info("-" * 80)
    print_summary(
        ingestor.stats,
        ingestor.unprocessed_images,
        ingestor.processed_images,
        is_dry_run=True
    )


def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(
        description="Extract GPS metadata from images and ingest into PostGIS database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment Variables (required):
  DB_HOST              PostgreSQL server hostname
  DB_PORT              PostgreSQL server port (default: 5432)
  DB_NAME              Database name (default: site-gis)
  DB_USER              Database username (for Entra auth, use just username not email)
  DB_USE_ENTRA_AUTH    Use Microsoft Entra ID authentication (default: true)

Directory Structure:
  Input directory should contain a 'Sites' subdirectory with this structure:

  Sites/
    ├── {site-id-1}/
    │   └── Images/
    │       ├── preconstruction/
    │       │   ├── subfolder1/
    │       │   │   ├── image1.jpg
    │       │   │   └── image2.jpg
    │       │   └── subfolder2/
    │       │       └── image3.jpg
    │       └── postconstruction/
    │           └── image4.jpg
    └── {site-id-2}/
        └── Images/
            └── preconstruction/
                └── image5.jpg

Examples:
  # Process all images in default data directory
  python ingest_image_metadata.py --input-dir ../data

  # Process images with verbose logging
  python ingest_image_metadata.py --input-dir /path/to/data --verbose

  # Dry run - show what would be processed without inserting
  python ingest_image_metadata.py --input-dir ../data --dry-run
        """
    )

    parser.add_argument(
        "--input-dir", "-i",
        type=Path,
        required=True,
        help="Root directory containing Sites/ subdirectory"
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging (DEBUG level)"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan and parse images without inserting into database"
    )

    args = parser.parse_args()

    # Load environment variables from .env file in script directory
    env_file = Path(__file__).resolve().parent / ".env"
    if env_file.exists():
        load_dotenv(env_file)

    # Set log level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    # Validate input directory
    if not args.input_dir.exists():
        logger.error(f"Input directory does not exist: {args.input_dir}")
        sys.exit(1)

    if not args.input_dir.is_dir():
        logger.error(f"Input path is not a directory: {args.input_dir}")
        sys.exit(1)

    try:
        # Create database client with Entra auth
        logger.info("Initializing database connection...")
        db_client = PostgreSQLClient.from_environment()

        if args.dry_run:
            run_dry_run(args.input_dir, db_client)
            sys.exit(0)

        # Connect to database
        with db_client:
            logger.info("Database connection established")

            # Create and run ingestor
            ingestor = ImageMetadataIngestor(args.input_dir, db_client)
            stats = ingestor.process_directory()

            # Print summary with processed and unprocessed images details
            print_summary(
                stats,
                ingestor.unprocessed_images,
                ingestor.processed_images,
                is_dry_run=False
            )

            # Exit with error code if any failures
            if stats["images_error"] > 0:
                sys.exit(1)

    except KeyboardInterrupt:
        logger.warning("\nOperation cancelled by user")
        sys.exit(130)
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
