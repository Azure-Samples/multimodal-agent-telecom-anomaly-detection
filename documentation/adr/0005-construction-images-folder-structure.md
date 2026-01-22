# Standardizing Construction Image Folder Structure

- **Status**: Proposed  
- **Deciders**: Team
- **Date**: 2025-10-30  

## Context and Problem Statement

In our construction image ingestion pipeline, inconsistent folder structure may led to processing errors and manual intervention.
To streamline automation and ensure reliable data handling, we need to define a standard set of folders expected for construction image uploads.

## Decision Drivers

- Reduce validation and error handling
- Enable consistent automation for different Sites.

## Decision Outcome

We have defined a fixed set of expected folders because it is the simplest and most reliable approach for current operational needs.
The folder naming do not have to be identical but they should map to the following set of categorites for any phase:

1. Access Road
1. Cable run
1. Center In
1. Center Out
1. Civil
1. Compound Flights
1. Downlook
1. Overall
1. Tower Flight
1. Uplook
1. TSO
1. BSM
1. CSM
1. Drone Punch Photos
1. WWS

Folder names are configured in `site_information.json` as `folder` field.

As per current scope and implementation, `preconstruction` phase is optional but `postconstruction` phase images are required.
