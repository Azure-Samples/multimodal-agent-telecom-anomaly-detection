# Quick Start Guide - Image Metadata Ingestion

Get up and running in **5 minutes**!

## 1. One-Time Setup

### A. Install Dependencies

```bash
# Activate virtual environment
cd ads_anomaly_detection
source .venv/Scripts/activate  # Git Bash on Windows

# Install packages
cd src/mcp_app
pip install -r requirements.txt
```

### B. Configure Azure & Database

```bash
# 1. Login to Azure
az login

# 2. In Azure Portal:
#    - Go to your PostgreSQL server
#    - Settings → Authentication
#    - Enable "Azure Active Directory authentication"
#    - Set yourself as Azure AD admin
#    ✅ That's all you need!
```

### C. Create Environment File

Create `.env` in the `scripts/postgres-image-gps-metadata-population/` directory with your database details:

```bash
DB_HOST=your-server.postgres.database.azure.com
DB_PORT=5432
DB_NAME=site-gis
DB_USER=your-username@example.com
DB_USE_ENTRA_AUTH=true
```

### D. Create Database Schema

> **Note:** Skip this step if the schema has already been created for your database.

```bash
cd src/mcp_app/scripts/postgres-image-gps-metadata-population
python create_schema.py
```

**Expected output:**

```text
INFO - Loaded environment variables from: .env
INFO - Database connection established
INFO - Schema executed successfully
INFO - ✓ Verified: Table 'site_images' exists
```

## 2. Prepare Your Data

Organize images in this structure:

```text
data/
└── Sites/
    └── {site-id}/
        └── images/
            ├── preconstruction/
            │   └── *.jpg
            └── postconstruction/
                └── *.jpg
```

## 3. Run the Script

```bash
# Still in scripts directory: src/mcp_app/scripts/postgres-image-gps-metadata-population

# Dry run first (see what would happen, no database changes)
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --dry-run

# If dry run looks good, run for real
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --verbose
```

**Expected output:**

```text
INFO - Found 127 image file(s)
INFO - Found 4 unique site/phase combination(s)
INFO - ✓ SITE001/preconstruction/IMG_001.JPG: Lat=30.0, Lon=-118.0
================================================================================
PROCESSING COMPLETE
✓ Successfully ingested: 115
================================================================================
```

## 4. Verify Data

```sql
-- Count images ingested
SELECT site_id, construction_phase, COUNT(*)
FROM site_images
GROUP BY site_id, construction_phase;

-- View sample records
SELECT site_id, image_filename, latitude, longitude, altitude
FROM site_images
LIMIT 10;
```

## Common Commands

```bash
# Process specific directory
python ingest_image_metadata.py --input-dir /path/to/Sites

# Verbose logging
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --verbose

# Dry run (no database changes)
python ingest_image_metadata.py --input-dir ../../src/mcp_app/data --dry-run

# Run from VS Code (F5 with launch config)
# See README.md for launch.json configuration
```

## Troubleshooting Quick Fixes

**Can't connect to database:**

- Check Azure login: `az account show`
- Re-login if needed: `az login`
- Verify you're set as Azure AD admin in Azure Portal

**No images found:**

- Verify directory has `Sites/` folder
- Check structure: `ls -R data/Sites/`
- Ensure images have `.jpg`, `.jpeg`, or `.png` extension

**Schema creation failed:**

- Check environment variables in `.vscode/.env`
- Verify database name exists: `site-gis`
- Check PostGIS extension is available on your server

**Permission denied (shouldn't happen as admin):**

- Verify you're set as Azure AD admin in portal
- Check you're using correct username (not email)

## Need More Help?

See [README.md](README.md) for detailed documentation.
