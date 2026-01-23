# ADS Architecture

This file intentionally uses only the architecture diagram to convey the system design; supplementary prose is minimized per request. For deeper narrative see ADRs or previous revisions in version control.

## Diagram

![ADS architecture and core components and flows](assets/architecture-new.drawio.png)

Color Legend: Skills filled in red in the diagram are in current MVE scope; light orange filled skills are out of scope for the MVE (future expansion).

## 1. High-Level Overview

The system implements a multi agent anomaly detection platform for comparing construction drawings (CDs) and drone imagery to surface antenna related discrepancies. It is organized into three horizontal layers:

- Multi-Agent System (top) – orchestration, ingestion skills, MCP servers and shared Azure services.
- Azure Machine Learning (middle) – data preparation, experiment tracking, training and deployment pipelines.
- Evaluation Framework (bottom) – automated benchmarking, metrics, leaderboards, safety and red teaming.

Human roles interact at different touch points: requester/user, developer / MLOps engineer, data scientist, and evaluator / reviewer.

## 2. Multi-Agent System Layer

### 2.1 Agent Manager

Responsible for lifecycle and communication of higher level AI agents:

- Agent Deployment – registers and initializes agent instances.
- Streaming Endpoint – provides real‑time event / token streaming for interactive tasks (outside scope for Dec release).
- Reasoning Endpoint – delegated structured reasoning or planning operations.
- Design Drone Change Detection – specialized workflow agent for comparing CD designs vs drone imagery (outside scope for Dec release).

### 2.2 Azure AI Agent Service / Foundry

Central orchestration host for multiple tool using agents (LLM + skills). It leverages Azure OpenAI (GPT‑4o) for planning, reasoning, tool selection and response synthesis.

Execution Constraint: Some skills / MCP tools (e.g. large document parsing, multi‑image vision aggregation, construction design index fetching) regularly exceed 30 seconds. Azure AI Foundry agent tool invocation currently enforces a ~30s execution limit. Because of this we do not call long‑running MCP tools directly from Foundry agents. Instead:

- Foundry agents focus on short planning / reasoning / delegation cycles.
- A custom agent service (Agent Framework) invokes MCP tools and ingestion skills asynchronously or with extended timeouts.
- Foundry agent outputs include structured task plans consumed by our agent service for durable execution.

This separation removes timeout risk, enables retries / checkpointing, and preserves interactive responsiveness for user‑facing agent sessions while supporting heavier backend processing.

### 2.3 MCP Server

MCP (Model Context Protocol) servers expose standardized capabilities to agents. Two capability groups:

#### Non-Vision Capabilities

- Site Information including folder description – resolves site_id → construction design PDF path, image folder map (drives evidence scoping; aborts workflow on NOT_FOUND/HARD_FAIL).
- Fetch Anomaly Information from Canonical Anomaly Catalogue – anomaly_id → rule text + structured criteria list (severity hints, required evidence types).
- Fetch Construction Design Index – builds sheet/page mapping for precise citations; empty index triggers Evidence Gap but workflow continues.
- Fetch Equipment Information – extracts structured inventory (antennas, radios, positions, model identifiers) for comparison vs rule criteria.
- Find Matching View Tool – selects best image(s) by azimuth / sector / ring for directional evidence gathering (may return NO_MATCH fallback indicator).
- Vision Analysis and Content Understanding – reads image content (text, layout, visible components) and extracts structured/contextual information based on provided prompts; may be performing detection, but returning descriptive and attribute-level data to ground subsequent anomaly reasoning.

#### Vision Capabilities

- 3D Object Bounding Box Detection – oriented/3D bounding boxes for antenna and related components; enables measurement deviation checks.
- Vision Analysis – single or multi‑image content reading and information extraction (components present, textual markings, count hints, comparative differences) using multimodal LLM prompts; outputs structured descriptors rather than bounding box detections.
- Object Detection and 3D Bounding Box Information – classic 2D detection merged with 3D geometric estimation for cross‑view consistency.
- More ... – extension point for additional specialized skills mapped to the 287 cataloged anomalies (e.g., segmentation, occlusion scoring, image quality assessment, measurement pattern checks) added incrementally without changing core agent contracts.

### 2.4 Ingestion Skills

Functions (Azure Functions) that convert raw documents and images into structured feature sets:

Complementary Role: Ingestion skills run only when required data is absent or stale (cache miss).
They acquire and normalize sources (download, parse, transform) and persist artifacts
(documents, page images, structured JSON inventories, EXIF, spatial indices) into the
Storage Account and/or Cosmos DB. Retrieval‑oriented skills (Site Information,
Construction Design Index, Vision Analysis) then read from these cached artifacts rather
than re‑ingesting upstream sources. This deferred, on‑demand pattern minimizes latency for
common reads while pushing heavy operations (PDF rasterization, multi‑image metadata
extraction) to miss paths only.

#### Document Skills

- Extracting Anomaly Rules – ingest canonical anomaly definition PDFs (rule catalogue) and parse rule IDs, criteria lists, severity hints; cache structured rule metadata for fast retrieval.
- Extracting Site Information (CD and COP folders) – ingest construction drawings and close‑out/photo (COP) folder structures; derive site manifest (PDF path, image folder map, phase mapping) and persist normalized site context.
- Extracting Equipment Inventory Information – ingest equipment specification tables (antennas, radios, model identifiers, bands, tilts) from equipment inventory;
- Extracting Drawing Index Information from Construction Drawings – build sheet/page index (sheet number ↔ PDF page, title, category); rasterize pages where needed and cache index + page image paths.

#### Spatial View Skills

- Extracting EXIF and XML Information – read image EXIF & supplemental XML to capture GPS coordinates, orientation, timestamp, camera parameters; persist normalized metadata records in PostgreSQL.
- Extracting Spatial Max Samples – apply GPS clustering (e.g., DBSCAN / grid cluster) to select representative “max coverage” image samples, ensuring adequate azimuth / elevation diversity while limiting set size.
- Reducing Redundancy – identify and remove overlapping or near‑duplicate images (perceptual hash + spatial proximity) to minimize needless vision processing cost; cache pruned image set manifest.

## 3. Azure Machine Learning Layer

### 3.1 MLOps Development Process

Pipeline stages represented as validate → prepare → experiment → deploy/inference (continuous loop). Developers submit jobs, review run history, and iterate on model / data improvements.

### 3.2 Data & Experiment Facilities

- Data Catalog & Feature Registry – versioned features for antenna attributes.
- AML Job History – reproducibility and provenance.
- Experiment Logs – metrics, hyperparameters.
- Model Registry – versioned models (antenna and telecom equipment detectors).

### 3.3 ML Pipeline Components

- Data Prep – drone image preprocessing & dataset setup: ingest raw drone imagery, apply initial filtering/normalization, align annotations, and generate/persist train/validation/test splits used by later Preprocess and Train stages.
- Preprocess – vision transforms (resize, augment, orientation fix).
- Train (per modality) – antenna & telecom equipment detection on tower imagery (panel antennas, radios, related components) only.
- Post‑Train – evaluation, model score aggregation, explainability artifacts.
- Registration – persist trained detection model version into the Model Registry for reproducible deployment and evaluation.

### 3.4 Model Deployment Workflow

Ordered job submission → pipeline orchestration → model registration → endpoint provisioning → monitoring hooks.

## 4. Evaluation Framework Layer

### 4.1 Orchestrator

Automates evaluation life cycle:

- Load Dataset.
- Execute Endpoint (run inference across curated sets).
- Run Evaluation (apply metrics / comparators).
- Ingest Results (store raw + summarized outcomes).
- Push to Leaderboard (ranking across models / agents).

### 4.2 Azure Foundry Integration

Provides evaluator agent, leaderboard service and AI Red Teaming Agent for robustness / safety stress tests.

### 4.3 Metrics Categories

Component Performance:

- Experiment vs Ground Truth (alignment of pipeline outputs to curated labels).
- Retrieval Metrics (tool results and tool selection).

Agent Capability:

- Memory and Context Retention.
- Task Time & Latency.
- Reliability and Robustness.

Agent Behavior:

- Cost & Latency tradeoffs.
- Task Completion ratio.
- Output Quality (accuracy, clarity, actionable content).

Risk and Safety:

- AI Red Teaming Attack Surface metrics.
- Safety and Security measures (prompt injection resistance, secret leakage checks).

## 8. ADR References

Key decisions recorded in ADRs:

[0001 – Agent Architecture Design](../adr/0001-agent-architecture.md)
[0002 – Azure Functions for MCP Server](../adr/0002-azure-functions-mcp.md)
[0003 – Microsoft Agent Framework](../adr/0003-microsoft-agent-framework.md)
[0004 – Pydantic for Data Validation](../adr/0004-pydantic-data-validation.md)
[0005 – Construction Images Folder Structure](../adr/0005-construction-images-folder-structure.md)
[0006 – Object Detection Approaches](../adr/0006-object-detection.md)
[0007 – Agent Execution Trace Capture](../adr/0007-trace-capture.md)
