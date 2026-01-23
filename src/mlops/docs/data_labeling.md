# Azure ML Data Labeling Project Setup Guide

This guide provides step-by-step instructions for creating and managing data labeling projects in Azure Machine
Learning Studio for the ADS Anomaly Detection project.

## Overview

Azure ML Data Labeling projects enable teams to collaboratively annotate images for machine learning model training.
The projects support:

- **Image Classification** - Multi-class or multi-label categorization
- **Object Detection** - Bounding box annotation
- **Instance Segmentation** - Polygon-based annotation
- **ML-Assisted Labeling** - Automated pre-labeling after initial training

## Prerequisites

- Azure ML Workspace configured
- Dataset registered in Azure ML (use `dataset_registration/register_dataset.py`)
- Access to Azure ML Studio: [https://ml.azure.com](https://ml.azure.com)
- Appropriate permissions (Contributor or Owner role on workspace)

## Project Information

### Current Project Configuration

- **Project Name**: `antenna-label-project`
- **Dataset**: `antenna-pre-label-dataset` (version 1)
- **Task Type**: Object Detection (Bounding Box)
- **Label Categories**: Antenna components

## Step-by-Step Setup Instructions

### 1. Access Azure ML Studio

Navigate to Azure ML Studio data labeling section:

1. Go to [https://ml.azure.com](https://ml.azure.com)
1. Select your workspace
1. Click **Data** in the left navigation
1. Click **Data labeling** tab

### 2. Create New Labeling Project

1. Click **+ Create** button at the top of the page
1. Select **Image** as the media type
1. Click **Next**

### 3. Configure Project Details

#### Basic Information

- **Project name**: `antenna-pre-label-datase`
- **Description** (optional)
- Click **Next**

### 4. Select Dataset

1. Choose **Select existing dataset**
1. Find and select: `antenna-pre-label-dataset`
1. Verify the dataset shows:
   - Version: 1
   - Type: uri_folder
1. Click **Next**

### 5. Configure Labeling Task

#### For Object Detection (Bounding Box)

1. Select **Object Identification (Bounding box)**
1. Click **Next**

#### For Image Classification (Alternative)

1. Select **Image Classification**
1. Choose:
   - **Multi-class** - Single label per image
   - **Multi-label** - Multiple labels per image
1. Click **Next**

### 6. Add Label Categories

Add the following label classes for object detection:

1. Click **+ Add a label class**
1. Enter label names

Click **Next** when complete.

### 7. Add Labeling Instructions

Provide clear instructions for labelers.

### 8. Configure ML-Assisted Labeling (Optional)

ML-assisted labeling can accelerate annotation after initial training:

1. **Enable ML-assisted labeling**: Toggle ON
1. **How it works**:
   - After labeling a subset of images, a model trains automatically
   - Model pre-labels remaining images
   - Labelers review and correct pre-labels
   - Model retrains periodically

Leave **DISABLED** for initial setup. Enable later after manual labeling.

Click **Next**.

### 9. Configure Quality Control Settings

1. **Labelers per item**: 1-2 (higher for consensus)
1. **Enable consensus labeling**: OFF (for quality assurance)

Click **Next**.

### 10. Review and Create

1. Review all project settings
1. Click **Create project**
1. Wait for project initialization (~1-2 minutes)

## Using the Labeling Project

### Access Your Project

1. Go to **Data** > **Data labeling**
1. Find your project
1. Click to open the project dashboard

### Start Labeling

1. Click **Label data** button
1. Instructions will appear on the right panel
1. Use the labeling tools:
   - **Bounding Box**: Click and drag to draw box
   - **Select Label**: Choose category from right panel
   - **Zoom**: Mouse wheel or zoom controls
   - **Pan**: Click and drag (outside objects)
   - **Next/Previous**: Arrow keys or buttons

### Project Management

#### Monitor Progress

1. Go to project dashboard
1. View metrics:
   - Total images
   - Labeled: X/N
   - In progress: Y
   - Remaining: Z

#### Export Labels

1. Click **Export** button in project dashboard
1. Choose format:
   - **COCO format** - For object detection
   - **Azure ML dataset** - For direct training
   - **CSV** - For analysis
1. Download exported annotations

#### Manage Labelers

1. Go to project **Settings**
1. Click **Manage labelers**
1. Add users by email
1. Assign roles:
   - **Labeler** - Can label images
   - **Reviewer** - Can review and approve labels

## Incremental Dataset Updates

As you collect more images, add them to the dataset:

### Register New Dataset Version

```bash
# Update dataset_config.yaml with new images path
python src/mlops/dataset_registration/register_dataset.py \
  --config src/mlops/dataset_registration/config/dataset_config.yaml
```

### Update Labeling Project

1. Go to project **Settings**
1. Click **Add data**
1. Select new dataset version
1. New images will appear in labeling queue

## Best Practices

### Labeling Workflow

1. **Start Small**: Begin with 50-100 images to validate labels
1. **Review Together**: Team review of first batch for consistency
1. **Document Edge Cases**: Create visual examples for ambiguous cases
1. **Regular Breaks**: Maintain accuracy with frequent breaks
1. **Use Consensus**: 2+ labelers for critical images

### Quality Assurance

1. **Spot Check**: Regularly review random labeled images
1. **Inter-Labeler Agreement**: Monitor consensus metrics
1. **Difficult Image Review**: Flag and discuss challenging cases
1. **Update Instructions**: Refine guidelines based on issues

### ML-Assisted Labeling

1. **Initial Manual Phase**: Label 300+ images manually first
1. **Enable ML-Assist**: Let model pre-label remaining images
1. **Review Pre-Labels**: Always verify and correct model predictions
1. **Iterative Training**: Model improves with more corrections

### Performance Tips

1. **Batch Processing**: Label similar images together
1. **Keyboard Shortcuts**: Use shortcuts for faster labeling
1. **Zoom Efficiently**: Use mouse wheel for quick zoom
1. **Save Regularly**: Project auto-saves, but be aware of timeouts

## Advanced Configuration

### Custom Label Instructions

To add custom HTML instructions:

1. Prepare HTML file with formatted instructions
1. Upload to Azure Storage
1. In project settings, add URL to "Instruction URL" field

## Additional Resources

- [Azure ML Data Labeling Documentation](https://learn.microsoft.com/azure/machine-learning/how-to-create-image-labeling-projects)
- [Best Practices for Image Labeling](https://learn.microsoft.com/azure/machine-learning/how-to-label-data)
- [COCO Format Specification](https://cocodataset.org/#format-data)
- [Azure ML Studio](https://ml.azure.com)

## Support

For questions or issues:

1. **Azure ML Documentation**: [docs.microsoft.com/azure/machine-learning](https://docs.microsoft.com/azure/machine-learning)
