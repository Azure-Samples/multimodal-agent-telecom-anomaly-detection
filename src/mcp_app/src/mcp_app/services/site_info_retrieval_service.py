# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""A service class responsible for retrieving site-specific information."""

import os
import logging
from typing import Optional
from .file_service import create_file_service
from mcp_app.models import SiteInfo, DroneImageFolders, DroneImageSet, ImageCategory
from mcp_app.models import SiteInfoConfig

logger = logging.getLogger(__name__)
file_service = create_file_service()


class SiteInfoRetrievalService:
    """A service class responsible for retrieving site-specific information."""

    def __init__(self):
        """Constructor for InformationRetrievalService."""

    def get_site_information(self, site_id: str) -> SiteInfo:
        """Retrieves site information including construction design path and drone image folders.

        Args:
            site_id (str): The unique identifier for the site.

        Returns:
            SiteInfo: An object containing the site's configuration, construction design path,
                    drone image folder paths, status, and any error messages.
        """
        try:
            # Construct base and config paths
            base_path = os.path.join("Sites", site_id)
            config_path = os.path.join(base_path, "site_information.json")

            # Load Site Configuration
            site_config = self._load_site_config(config_path)
            if not site_config:
                return SiteInfo(
                    site_id=site_id,
                    construction_design_path=None,
                    drone_image_folders=None,
                    status="error",
                    error=f"Site configuration not found or could not be loaded for site_id: '{site_id}'"
                )

            # Check if the construction design file exists
            construction_design_path = os.path.join(base_path, site_config.construction_design_filename)
            if not file_service.exists_at_path(construction_design_path):
                logger.error(f"Construction design not found for site_id: {site_id}")
                return SiteInfo(
                    site_id=site_id,
                    construction_design_path=None,
                    drone_image_folders=None,
                    status="error",
                    error="Construction design not found."
                )

            # Build drone image folder paths and validate their existence
            drone_image_folders = {}
            for phase, phase_model in site_config.drone_image_folders:
                if not phase_model:
                    continue
                phase_dict = {}
                for category, category_model in phase_model:
                    if not category_model:
                        continue
                    folder_path = os.path.join(base_path, site_config.images_folder, phase, category_model.folder)
                    phase_dict[category] = ImageCategory(
                        path=folder_path,
                        explanation=category_model.explanation
                    )
                    if not (file_service.exists_at_path(folder_path)
                            and not file_service.is_folder_empty(folder_path)):
                        logger.error(f"Image Folder '{os.path.join(phase, category_model.folder)}' not found or is "
                                     f"empty for site_id: {site_id}")
                        return SiteInfo(
                            site_id=site_id,
                            construction_design_path=None,
                            drone_image_folders=None,
                            status="error",
                            error=f"Image Folder '{os.path.join(phase, category_model.folder)}' not found or is empty."
                        )
                drone_image_folders[phase] = DroneImageSet(**phase_dict)

            # Return the successfully constructed SiteInfo object
            site_info = SiteInfo(
                site_id=site_id,
                construction_design_path=construction_design_path,
                drone_image_folders=DroneImageFolders(**drone_image_folders),
                status="success",
                error=None
            )

            return site_info
        except Exception as e:
            logger.error(f"Error while retrieving site information for site_id '{site_id}': {str(e)}")
            return SiteInfo(
                site_id=site_id,
                construction_design_path=None,
                drone_image_folders=None,
                status="error",
                error=(f"Error while retrieving site information for site_id '{site_id}': {str(e)}")
            )

    def _load_site_config(self, config_path: str) -> Optional[SiteInfoConfig]:
        """Loads the site configuration from the specified file path.

        Args:
            config_path (str): The path to the configuration file.

        Returns:
            Optional[SiteInfoConfig]: An instance of SiteInfoConfig if the file is successfully loaded,
                otherwise None.
        """
        try:
            config_bytes = file_service.get_file(config_path)
            return SiteInfoConfig.load_from_bytes(config_bytes)
        except Exception as e:
            logger.error(f"Site configuration not found or could not be loaded due to: {str(e)}")
            return None
