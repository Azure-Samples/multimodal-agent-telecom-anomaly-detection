#!/bin/bash
# Setup script for Depth Anything V2 module
# This script clones the Depth Anything V2 repository and extracts only the Python package

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="$SCRIPT_DIR/depth_anything_v2"

echo "=========================================="
echo "Setting up Depth Anything V2 module"
echo "=========================================="

# Check if depth_anything_v2 already exists
if [ -d "$TARGET_DIR" ]; then
    echo "⚠️  depth_anything_v2 directory already exists"
    read -p "Do you want to remove and re-download? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Removing existing directory..."
        rm -rf "$TARGET_DIR"
    else
        echo "Keeping existing directory. Exiting."
        exit 0
    fi
fi

# Clone the repository to temporary location
echo "Cloning Depth Anything V2 repository..."
TEMP_DIR=$(mktemp -d)
git clone --depth 1 https://github.com/DepthAnything/Depth-Anything-V2.git "$TEMP_DIR"

# Copy only the Python package
echo "Extracting Python package..."
cp -r "$TEMP_DIR/metric_depth/depth_anything_v2" "$TARGET_DIR"

# Clean up
echo "Cleaning up temporary files..."
rm -rf "$TEMP_DIR"

echo ""
echo "✓ Depth Anything V2 module setup complete!"
echo "  Location: $TARGET_DIR"
echo ""
echo "Note: The depth_anything_v2 directory is gitignored and will not be committed."
