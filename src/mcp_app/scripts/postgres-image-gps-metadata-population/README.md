# Image Metadata Ingestion Scripts

This directory contains scripts for extracting GPS metadata from images and ingesting them into a PostGIS database.

## Scripts

### `ingest_image_metadata.py`

Automatically discovers sites and construction phases from directory structure, extracts GPS coordinates from image EXIF data, and stores them in PostgreSQL/PostGIS with Microsoft Entra ID authentication.

**Key Features:**

- Automatic site/phase detection from directory structure
- Microsoft Entra ID (Azure AD) passwordless authentication
- Batch processing of multiple sites and construction phases
- Idempotent operation (deletes existing records before re-inserting)
- Comprehensive error handling and logging
- Dry-run mode for validation

## Prerequisites

### 1. Python Environment

Ensure you have Python 3.10+ installed with the following packages:

```bash
# From the mcp_app directory
pip install -r requirements.txt
```

Required packages:

- `pillow>=10.0.0` - Image processing and EXIF data extraction
- `psycopg2-binary>=2.9.0` - PostgreSQL database adapter
- `azure-identity>=1.17.0` - Microsoft Entra ID authentication

### 2. Azure Authentication

The script uses Microsoft Entra ID for passwordless database authentication. You need one of:

#### Option A: Azure CLI (Recommended for local development)

```bash
# Install Azure CLI
# Windows: winget install -e --id Microsoft.AzureCLI
# macOS: brew install azure-cli
# Linux: See https://docs.microsoft.com/cli/azure/install-azure-cli

# Login to Azure
az login

# Set default subscription (if needed)
az account set --subscription "Your Subscription Name"
```

#### Option B: Managed Identity (For Azure VMs/App Services)

No additional setup needed - the script automatically uses the managed identity.

#### Option C: Service Principal (For automation/CI-CD)

```bash
export AZURE_CLIENT_ID="your-client-id"
export AZURE_TENANT_ID="your-tenant-id"
export AZURE_CLIENT_SECRET="your-client-secret"
```

### 3. PostgreSQL Database Setup

#### Create Database and Enable PostGIS

You can create the database schema using either the Python script (recommended) or manual SQL commands.

##### Option A: Using create_schema.py (Recommended)

The `create_schema.py` script automatically creates the database schema using the same authentication as the ingestion script.

**Prerequisites:**

- Azure CLI login: `az login`
- Environment variables configured (see Configuration section below)

**Usage:**

```bash
# Navigate to scripts directory
cd src/mcp_app/scripts/postgres-image-gps-metadata-population

# Activate virtual environment
source ../../../../.venv/Scripts/activate  # Linux/Mac
# or
source ../../../../.venv/Scripts/activate  # Git Bash on Windows

# Run the schema creation script
python create_schema.py
```

**What it does:**

- ✅ Reads `schema.sql` and executes it
- ✅ Connects using Azure AD authentication
- ✅ Creates `site_images` table with PostGIS geometry
- ✅ Creates indexes, triggers, and constraints
- ✅ Verifies table was created successfully
- ✅ Shows all created columns

**Output:**

```text
2025-11-10 15:54:26 - INFO - Loaded environment variables from: .env
2025-11-10 15:54:26 - INFO - Connecting to PostgreSQL database...
2025-11-10 15:54:33 - INFO - Database connection established
2025-11-10 15:54:33 - INFO - Creating schema...
2025-11-10 15:54:35 - INFO - Schema executed successfully
2025-11-10 15:54:35 - INFO - ✓ Verified: Table 'site_images' exists
2025-11-10 15:54:35 - INFO - ✓ Table has 9 columns:
```

##### Option B: Manual SQL Commands

If you prefer to run SQL commands directly:

```sql
-- Connect to PostgreSQL as admin
psql -h your-server.postgres.database.azure.com -U your-admin-user -d postgres

-- Create database (if not exists)
CREATE DATABASE "site-gis";

-- Connect to the database
\c site-gis

-- Enable PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;
```

#### Create Database Schema

```sql
-- Create site_images table
CREATE TABLE IF NOT EXISTS site_images (
    id SERIAL PRIMARY KEY,
    site_id VARCHAR(100) NOT NULL,
    image_filename VARCHAR(255) NOT NULL,
    image_path TEXT NOT NULL,
    construction_phase VARCHAR(50) NOT NULL CHECK (construction_phase IN ('preconstruction', 'postconstruction')),
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    altitude DOUBLE PRECISION,
    geom GEOMETRY(Point, 4326),  -- PostGIS geometry column (WGS 84)
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    -- Constraints
    CONSTRAINT unique_image_per_site_phase UNIQUE (site_id, construction_phase, image_filename),
    CONSTRAINT valid_latitude CHECK (latitude >= -90 AND latitude <= 90),
    CONSTRAINT valid_longitude CHECK (longitude >= -180 AND longitude <= 180)
);

-- Create spatial index on geometry column
CREATE INDEX IF NOT EXISTS idx_site_images_geom ON site_images USING GIST (geom);

-- Create indexes for common queries
CREATE INDEX IF NOT EXISTS idx_site_images_site_id ON site_images (site_id);
CREATE INDEX IF NOT EXISTS idx_site_images_construction_phase ON site_images (construction_phase);
CREATE INDEX IF NOT EXISTS idx_site_images_site_phase ON site_images (site_id, construction_phase);

-- Create trigger to automatically populate geometry from lat/lon
CREATE OR REPLACE FUNCTION update_site_images_geom()
RETURNS TRIGGER AS $$
BEGIN
    NEW.geom = ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326);
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_update_site_images_geom
    BEFORE INSERT OR UPDATE OF latitude, longitude
    ON site_images
    FOR EACH ROW
    EXECUTE FUNCTION update_site_images_geom();

-- Grant permissions to your user (replace 'your-username' with actual username)
GRANT SELECT, INSERT, UPDATE, DELETE ON site_images TO "your-username";
GRANT USAGE, SELECT ON SEQUENCE site_images_id_seq TO "your-username";
```

#### Configure Entra ID Authentication for PostgreSQL

1. **Enable Azure AD authentication on your PostgreSQL server:**
   - In Azure Portal, go to your PostgreSQL server
   - Navigate to "Settings" → "Authentication"
   - Enable "Azure Active Directory authentication"
   - Set yourself as Azure AD admin

**That's it!** As the Azure AD admin, you have full access to create and manage the database.

1. **(Optional) Grant access to other Azure AD users:**

If you need to allow other team members to access the database, create roles for them:

```sql
-- Connect as Azure AD admin
-- Create Azure AD user (replace with their Azure AD username)
CREATE ROLE "other-username" WITH LOGIN IN ROLE azure_ad_user;

-- Grant necessary permissions
GRANT CONNECT ON DATABASE "site-gis" TO "other-username";
\c site-gis
GRANT USAGE ON SCHEMA public TO "other-username";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "other-username";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "other-username";

-- Set default privileges for future tables
ALTER DEFAULT PRIVILEGES IN SCHEMA public
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "other-username";

ALTER DEFAULT PRIVILEGES IN SCHEMA public
GRANT USAGE, SELECT ON SEQUENCES TO "other-username";
```

## Environment Variables

Create a `.env` file in the `scripts/postgres-image-gps-metadata-population/` directory or set these environment variables:

```bash
# Database Configuration
DB_HOST=your-server.postgres.database.azure.com
DB_PORT=5432
DB_NAME=site-gis
DB_USER=your-username  # Just username, not full email
DB_USE_ENTRA_AUTH=true

# Optional: Azure credentials (if not using Azure CLI or managed identity)
# AZURE_CLIENT_ID=your-client-id
# AZURE_TENANT_ID=your-tenant-id
# AZURE_CLIENT_SECRET=your-client-secret
```

## Directory Structure

The script expects the following directory structure:

```text
data/
└── Sites/
    ├── SITE001/                    # Site ID 1
    │   └── images/
    │       ├── preconstruction/
    │       │   ├── Center In/       # Subfolder (optional)
    │       │   │   ├── Image1.JPG
    │       │   │   └── Image2.JPG
    │       │   ├── Tower Flight/    # Subfolder (optional)
    │       │   │   ├── Image1.JPG
    │       │   │   └── Image2.JPG
    │       │   └── additional_images.jpg  # Can be at any level
    │       └── postconstruction/
    │           ├── Center In/
    │           │   └── Image1.JPG
    │           └── Tower Flight/
    │               └── Image1.JPG
    │
    └── SITE002/                    # Site ID 2
        └── images/
            └── preconstruction/
                └── Image1.JPG
```

**Key Requirements:**

1. **Sites Directory:** Root must contain a `Sites/` directory
1. **Site ID:** Each site has its own directory (e.g., `SITE001`)
1. **Images Directory:** Each site must have an `images/` subdirectory
1. **Construction Phase:** Under `images/`, must have `preconstruction/` and/or `postconstruction/`
1. **Subfolders:** Any number of subfolders under construction phase (script scans recursively)
1. **Image Files:** Supported extensions: `.jpg`, `.jpeg`, `.JPG`, `.JPEG`

## Usage

### Basic Usage

```bash
# From the scripts directory
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data

# Or with full path
python ingest_image_metadata.py --input-dir /path/to/data
```

### Advanced Options

```bash
# Dry run - see what would be processed without database operations
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --dry-run

# Verbose logging (DEBUG level)
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --verbose

# Combine options
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --dry-run --verbose
```

### VS Code Launch Configuration

Add this to `.vscode/launch.json`:

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "Ingest Image Metadata",
            "type": "debugpy",
            "request": "launch",
            "program": "${workspaceFolder}/src/mcp_app/scripts/postgres-image-gps-metadata-population/ingest_image_metadata.py",
            "args": [
                "--input-dir",
                "${workspaceFolder}/data",
                "--verbose"
            ],
            "console": "integratedTerminal",
            "envFile": "${workspaceFolder}/src/mcp_app/scripts/postgres-image-gps-metadata-population/.env",
            "cwd": "${workspaceFolder}/src/mcp_app/scripts/postgres-image-gps-metadata-population"
        },
        {
            "name": "Ingest Image Metadata (Dry Run)",
            "type": "debugpy",
            "request": "launch",
            "program": "${workspaceFolder}/src/mcp_app/scripts/postgres-image-gps-metadata-population/ingest_image_metadata.py",
            "args": [
                "--input-dir",
                "${workspaceFolder}/data",
                "--dry-run",
                "--verbose"
            ],
            "console": "integratedTerminal",
            "envFile": "${workspaceFolder}/src/mcp_app/scripts/postgres-image-gps-metadata-population/.env",
            "cwd": "${workspaceFolder}/src/mcp_app/scripts/postgres-image-gps-metadata-population"
        }
    ]
}
```

### Task Configuration

Add this to `Taskfile.yml` or create a task:

```yaml
tasks:
  ingest:image-metadata:
    desc: "Ingest image GPS metadata into PostGIS database"
    dir: src/mcp_app/scripts/postgres-image-gps-metadata-population
    cmds:
      - python ingest_image_metadata.py --input-dir ../../src/mcp_app/data
    env:
      DB_HOST: your-server.postgres.database.azure.com
      DB_PORT: "5432"
      DB_NAME: site-gis
      DB_USER: your-username
      DB_USE_ENTRA_AUTH: "true"

  ingest:image-metadata:dry-run:
    desc: "Dry run of image metadata ingestion (no database changes)"
    dir: src/mcp_app/scripts/postgres-image-gps-metadata-population
    cmds:
      - python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --dry-run --verbose
```

Then run:

```bash
task ingest:image-metadata
task ingest:image-metadata:dry-run
```

## Output

### Success Example

```text
2025-11-10 14:30:15 - INFO - Scanning directory: ../../src/mcp_app/data
2025-11-10 14:30:15 - INFO - Found 127 image file(s)
2025-11-10 14:30:15 - INFO - Found 4 unique site/phase combination(s)
2025-11-10 14:30:15 - INFO - Deleting existing records...
2025-11-10 14:30:15 - INFO -   Deleted 85 record(s) for SITE001/preconstruction
2025-11-10 14:30:15 - INFO -   Deleted 42 record(s) for SITE001/postconstruction
2025-11-10 14:30:15 - INFO - Processing images...
--------------------------------------------------------------------------------
2025-11-10 14:30:16 - INFO - ✓ SITE001/preconstruction/Image1.JPG: Lat=12.345600, Lon=-98.765400, Alt=125.4m
2025-11-10 14:30:16 - INFO - ✓ SITE001/preconstruction/Image2.JPG: Lat=12.345610, Lon=-98.765410, Alt=125.8m
...
================================================================================
PROCESSING COMPLETE
================================================================================
Sites processed:       4
Records deleted:       127
Images scanned:        127
  ✓ Successfully ingested: 115
  ⚠ No GPS data:          10
  ✗ Errors:                2
================================================================================
```

## Querying the Data

### Basic Queries

```sql
-- Count images by site and phase
SELECT site_id, construction_phase, COUNT(*) as image_count
FROM site_images
GROUP BY site_id, construction_phase
ORDER BY site_id, construction_phase;

-- Get all images for a specific site
SELECT image_filename, latitude, longitude, altitude, created_at
FROM site_images
WHERE site_id = 'SITE001'
ORDER BY construction_phase, image_filename;

-- Find images within a bounding box
SELECT site_id, image_filename, latitude, longitude
FROM site_images
WHERE latitude BETWEEN 35 AND 35.1
  AND longitude BETWEEN -120 AND -120.2;
```

### Spatial Queries (PostGIS)

```sql
-- Find images within 100 meters of a point
SELECT site_id, image_filename,
       ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(-120, 35), 4326)::geography) as distance_meters
FROM site_images
WHERE ST_DWithin(
    geom::geography,
    ST_SetSRID(ST_MakePoint(-120, 35), 4326)::geography,
    100
)
ORDER BY distance_meters;

-- Calculate distance between pre and post construction image centers
WITH pre AS (
    SELECT site_id, ST_Centroid(ST_Collect(geom)) as center
    FROM site_images
    WHERE construction_phase = 'preconstruction'
    GROUP BY site_id
),
post AS (
    SELECT site_id, ST_Centroid(ST_Collect(geom)) as center
    FROM site_images
    WHERE construction_phase = 'postconstruction'
    GROUP BY site_id
)
SELECT pre.site_id,
       ST_Distance(pre.center::geography, post.center::geography) as distance_meters
FROM pre
JOIN post ON pre.site_id = post.site_id;

-- Create convex hull around all images for a site
SELECT site_id, construction_phase,
       ST_AsGeoJSON(ST_ConvexHull(ST_Collect(geom))) as coverage_area
FROM site_images
WHERE site_id = 'SITE001'
GROUP BY site_id, construction_phase;
```

## Troubleshooting

### Authentication Issues

**Problem:** `Error connecting to database: FATAL: Azure AD authentication failed`

**Solutions:**

1. Verify Azure CLI is logged in: `az account show`
1. Check you're using correct subscription: `az account list --output table`
1. Verify database user exists: Use Azure AD username only (not email)
1. Check Entra ID is enabled on PostgreSQL server

### No Images Found

**Problem:** `No image files found in {directory}`

**Solutions:**

1. Verify directory structure matches expected format
1. Check `Sites/` directory exists in input path
1. Ensure image files have supported extensions (`.jpg`, `.jpeg`)
1. Try with `--verbose` flag to see detailed scanning info

### GPS Data Not Found

**Problem:** `No GPS data found in image.jpg`

**Solutions:**

1. Verify images actually contain GPS EXIF data:

   ```python
   from PIL import Image
   img = Image.open("image.jpg")
   print(img._getexif())
   ```

1. Some cameras don't record GPS data - check camera settings
1. GPS data may have been stripped during image processing/editing

### Database Permission Errors

**Problem:** `ERROR: permission denied for table site_images`

**Solutions:**

1. Grant permissions (see database setup section)
1. Verify you're connecting as correct user
1. Check user has `azure_ad_user` role:

   ```sql
   SELECT * FROM pg_roles WHERE rolname = 'your-username';
   ```

## Performance Considerations

- **Batch Size:** Script processes images one at a time - suitable for up to ~10,000 images
- **Connection:** Uses single connection with transaction per image (can be optimized for large batches)
- **Idempotency:** Deletes existing records before inserting - safe to re-run
- **Network:** Each image processed requires database round-trip

For very large datasets (>50,000 images), consider:

1. Using `execute_many()` for batch inserts
1. Implementing connection pooling
1. Processing sites in parallel

## Additional Resources

- [PostGIS Documentation](https://postgis.net/documentation/)
- [Azure Database for PostgreSQL - Entra ID](https://learn.microsoft.com/azure/postgresql/flexible-server/how-to-configure-sign-in-azure-ad-authentication)
- [PIL/Pillow EXIF Documentation](https://pillow.readthedocs.io/en/stable/reference/ExifTags.html)
- [Azure Identity Python SDK](https://learn.microsoft.com/python/api/overview/azure/identity-readme)
