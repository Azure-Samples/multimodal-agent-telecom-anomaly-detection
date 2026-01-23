-- =====================================================
-- Site Images GPS Information Table Creation Script
-- WITH PostGIS geometry support
-- =====================================================

-- Enable PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;

DROP TABLE IF EXISTS site_images;

-- Create the main table for storing image GPS information
CREATE TABLE IF NOT EXISTS site_images (
    -- Primary key
    id SERIAL PRIMARY KEY,

    -- Site identification
    site_id VARCHAR(100) NOT NULL,

    -- Image information
    image_filename VARCHAR(500) NOT NULL,
    image_path VARCHAR(500) NOT NULL,

    -- Construction phase
    construction_phase VARCHAR(20) NOT NULL DEFAULT 'postconstruction',

    -- GPS coordinates (using PostGIS geometry)
    -- SRID 4326 is WGS84 (standard GPS coordinates)
    location GEOMETRY(POINT, 4326),

    -- Individual GPS components for easy querying
    latitude DECIMAL(10, 8),
    longitude DECIMAL(11, 8),
    altitude DECIMAL(10, 3), -- meters above sea level

    -- Constraints
    CONSTRAINT unique_image_per_site_phase
        UNIQUE (site_id, construction_phase, image_filename),
    CONSTRAINT chk_latitude CHECK (latitude >= -90 AND latitude <= 90),
    CONSTRAINT chk_longitude CHECK (longitude >= -180 AND longitude <= 180),
    CONSTRAINT chk_construction_phase CHECK (construction_phase IN ('preconstruction', 'postconstruction'))
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_site_images_site_id ON site_images(site_id);

-- Spatial index on the location column (PostGIS)
CREATE INDEX IF NOT EXISTS idx_site_images_location ON site_images USING GIST(location);

-- Create a trigger to automatically populate the location geometry from lat/lon
CREATE OR REPLACE FUNCTION update_location_from_lat_lon()
RETURNS TRIGGER AS $$
BEGIN
    -- Only update if both latitude and longitude are provided
    IF NEW.latitude IS NOT NULL AND NEW.longitude IS NOT NULL THEN
        NEW.location = ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326);
    END IF;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_site_images_location
    BEFORE INSERT OR UPDATE ON site_images
    FOR EACH ROW
    EXECUTE FUNCTION update_location_from_lat_lon();

-- Add comments to document the table structure
COMMENT ON TABLE site_images IS 'Stores GPS information and metadata for site images facing towers';
COMMENT ON COLUMN site_images.site_id IS 'Unique identifier for the site';
COMMENT ON COLUMN site_images.latitude IS 'GPS latitude in decimal degrees (-90 to 90)';
COMMENT ON COLUMN site_images.longitude IS 'GPS longitude in decimal degrees (-180 to 180)';
COMMENT ON COLUMN site_images.altitude IS 'Altitude in meters above sea level';
COMMENT ON COLUMN site_images.image_path IS 'Full file system path to the image';

-- Sample INSERT query (commented out - uncomment and modify as needed)
/*
INSERT INTO site_images (
    site_id,
    image_filename,
    image_path,
    latitude,
    longitude,
    altitude
) VALUES (
    'SITE_001',
    'IMG_001.JPG',
    '../path/to/image/IMG_001.JPG',
    12.345,
    -98.765,
    100
);
*/

-- Useful queries for working with the data (without PostGIS):

-- Query to find images within a lat/lon bounding box
/*
SELECT site_id, image_filename, latitude, longitude
FROM site_images
WHERE latitude BETWEEN 12.0 AND 13.0
  AND longitude BETWEEN -99.0 AND -98.0;
*/

-- Query to get all images for a specific site
/*
SELECT site_id, image_filename, latitude, longitude, altitude
FROM site_images
WHERE site_id = 'SITE_001'
ORDER BY id DESC;
*/

-- Query to find images near specific coordinates (approximate distance)
/*
SELECT site_id, image_filename, latitude, longitude,
       ABS(latitude - 12.345) + ABS(longitude - (-98.765)) as rough_distance
FROM site_images
WHERE ABS(latitude - 12.345) < 0.01
  AND ABS(longitude - (-98.765)) < 0.01
ORDER BY rough_distance;
*/

-- Note: As the Azure AD admin, you have full permissions by default.
-- If you need to grant access to other users, use specific GRANT statements:
-- GRANT SELECT, INSERT, UPDATE, DELETE ON site_images TO "username";
-- GRANT USAGE, SELECT ON SEQUENCE site_images_id_seq TO "username";

-- Display success message
SELECT 'Site images table created successfully!' as status;