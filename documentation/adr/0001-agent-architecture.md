# Agent Design Alternatives

- Status: accepted
- Deciders: [Team]
- Date: 2025-10-08

## Context and Problem Statement

We must choose an agent design to generate anomaly detection outputs under a strict report-only policy (no remediation,
no notifications). Three options are available: a baseline two-agent flow (Detector produces the report; Reviewer
verifies completeness), a multi-agent decomposition (Extraction, Detector, Reviewer, Report Generator), and a
deterministic per‑anomaly workflow. The immediate need is to deliver consistent, decision-ready, citation-backed
reports quickly while retaining a clear path to introduce additional structure only when scale, compliance needs, or
performance hotspots justify added complexity.

## Decision Drivers

- Lower orchestration burden with a clear seven-step workflow and a strong governance gate.
- Adaptable use of the planned skills across anomalies without maintaining many bespoke flows.
- Faster path to reliable, report-only outputs with stable contracts and citations.
- Evolvable: You can selectively introduce more structure or additional agents where justified.

## Considered Options

1. Baseline two-agent approach (Detector produces the report; Reviewer verifies completeness
  and enforces the report-only policy)
1. Alternative multi-agent option (Extraction, Detector, Reviewer, Report Generator)
1. Deterministic workflow option (per-anomaly skill-node workflow)

## Decision Outcome

Recommended default: The baseline approach described earlier (Detector produces the report; Reviewer verifies
completeness and enforces the report-only policy).

### Positive Consequences

- Lower orchestration burden with a clear seven-step workflow and a strong governance gate.
- Adaptable use of the planned skills across anomalies without maintaining many bespoke flows.
- Faster path to reliable, report-only outputs with stable contracts and citations.
- Evolvable: You can selectively introduce more structure or additional agents where justified.

### Negative Consequences

- Does not introduce the separation of concerns described under the alternative multi-agent option.
- Does not gain the predictable node-level execution characteristics of the deterministic workflow option.

## Pros and Cons of the Options

## Alternative multi-agent option (Extraction, Detector, Reviewer, Report Generator)

Overview

- This appendix outlines an alternative decomposition into four distinct agents while preserving the strict report-only
  policy (no remediation, no notifications):
  - Extraction Agent: Ingests and normalizes source artifacts (rules, site info, drawings, images) into a consistent,
    citation-ready bundle.
  - Detector Agent: Performs analysis on extracted artifacts to produce evidence-backed findings and a draft report
    body.
  - Reviewer Agent: Validates the draft against the seven-step checklist and report-only policy; requests revisions if
    needed.
  - Report Generator Agent: Compiles the final report and the Report Summary (No Notification) from approved findings
    and citations.

Pros

- Clear separation of concerns: Each agent owns a focused phase, improving maintainability and swap-ability.
- Better parallelism: Extraction can run ahead or in parallel with parts of detection for large evidence sets.
- Stronger compliance: Reviewer gate and a dedicated Report Generator reinforce the report-only contract.
- Easier testing: Per-agent unit tests and fixtures for artifacts/findings reduce integration complexity.
- Scalability: Independently scale Extraction-heavy or Detection-heavy workloads.

Cons

- Orchestration complexity: More hand-offs, state management, and retry logic across agents.
- Latency overhead: Additional hops and review loops can add wall-clock time for a single report.
- More failure points: Each agent introduces its own error modes and observability needs.
- Cost overhead: Multiple agents may increase compute/runtime costs compared to a simpler baseline flow.
- Context sharing: Requires robust artifact IDs and schemas to avoid loss of nuance between stages.

Activity diagram

```mermaid
flowchart TD
  subgraph Extraction
    E1[Start: Receive scope]
    E2[Gather and normalize artifacts]
    E3[Provide normalized bundle]
  end

  subgraph Detector
    D1[Start: Receive artifacts]
    D2[Analyze evidence]
    D3[Draft findings]
    D4[Submit report]
  end

  subgraph Reviewer
    R1[Start: Receive report]
    R2[Validate against checklist]
    R3[Make decision]
  end

  subgraph ReportGenerator
    G1[Start: Receive approved findings]
    G2[Compile final report]
    G3[Produce Report Summary - No Notification]
  end

  E1 --> E2 --> E3
  E3 --> D1
  D1 --> D2 --> D3 --> D4
  D4 --> R1
  R1 --> R2 --> R3
  R3 -->|Revise| D1
  R3 -->|Approved| G1
  G1 --> G2 --> G3
```

## Deterministic workflow option (per-anomaly skill-node workflow)

Overview

- This option defines a deterministic workflow per anomaly code (e.g., ANOM1, ANOM2). Each step is a node mapped to
  one planned skill from the Planned skills & MCP capabilities section (rules retrieval, site info retrieval, document
  utilities, geo/azimuth image selection, image analysis, comparison, synthesis, report assembly). The workflow is a
  predefined DAG or lightweight state machine with explicit error handling and retry semantics.
- Policy: Report-only. No remediation, no notifications. Output remains a structured report with citations and a
  Report Summary - No Notification.

Pros

- Predictable and repeatable execution with known cost/latency envelopes.
- Highly debuggable: node-level inputs/outputs and localized failures.
- Compliance by construction: mandatory checks encoded as nodes.
- Tunable per anomaly: tailor ordering and parameters for domain specifics.

Cons

- Brittle across real-world variance in evidence and document structures; requires frequent updates.
- Maintenance overhead: one flow per anomaly; changes in skills ripple across many flows.
- Reduced adaptivity vs. agent-led reasoning when evidence is missing or noisy.
- Added orchestration complexity: error handling, retries, and data hand-offs must be built and maintained.
- Risk of duplication: common patterns repeated across anomaly-specific DAGs.

Activity diagram

```mermaid
flowchart TD
  subgraph Workflow
    W0[Start: Receive anomaly scope]
    W1[Get governing criteria]
    W2[Retrieve site info and sources]
    W3[Build drawing/sheet index]
    W4[Select images by azimuth and quality]
    W5[Analyze images for observations]
    W6[Compare observations to criteria]
    W7[Synthesize impact and uncertainty]
    W8[Assemble draft report; validate schema and citations]
    W9[End: Report ready - No Notification]
  end

  W0 --> W1 --> W2 --> W3 --> W4 --> W5 --> W6 --> W7 --> W8 --> W9
```
