<div align="center">
  <img src="docs/branding/telecomops-logo.webp" alt="TelecomOps AI Agent logo" width="600" />

  # TelecomOps AI Agent/NOC Dashboard/Vercel/n8n/Jenkins

  **AI-assisted network incident management · Local LLM diagnostics · Durable automation**

  ![Python](https://img.shields.io/badge/Python-Backend-3776AB?logo=python&logoColor=white)
  ![Flask](https://img.shields.io/badge/Flask-NOC%20Web%20App-155e75?logo=flask&logoColor=white)
  ![SQLite](https://img.shields.io/badge/SQLite-Durable%20Storage-0b7285?logo=sqlite&logoColor=white)
  ![Ollama](https://img.shields.io/badge/Ollama-Local%20Inference-087f75)
  ![n8n](https://img.shields.io/badge/n8n-Notification%20Integration%20WIP-d89b35)
</div>

## Overview

**TelecomOps AI Agent** is a local, human-supervised **AIOps / Network Operations Center (NOC)** prototype built to explore how telecom alarms move from ingestion and severity assessment to persistent incident tracking, queue-based AI diagnostics, and operational dashboards.

The system uses **Python**, **Flask**, **SQLite**, and **Ollama (Qwen3 1.7B)**. A background worker consumes eligible analysis jobs and stores advisory suggestions for review. Planned/ongoing **n8n + Gmail** integration polls the system on a 10-minute schedule for Critical, Major, or failed-analysis alerts.

> **Scope:** A development/laboratory project. Uses simulated incidents and approved data sources. The AI recommends checks; it does **not** execute telecom remediation commands. This repository is not a production telecom monitoring system.

## Dashboard preview — real project screenshot

![Actual TelecomOps NOC overview showing incident metrics and Generate 5 Incidents button](docs/screenshots/noc-dashboard-overview.webp)

*Captured from the running development dashboard and cropped from a user-provided screenshot. Counts reflect that particular test session, not live KPIs or current project status.*

## System architecture

![TelecomOps AI Agent architecture diagram](docs/architecture/telecomops-architecture.svg)

**Flow:** Simulator or approved JSON/CSV/API inputs → validation → severity and incident persistence → durable SQLite job queue → sequential Ollama worker → stored suggestions → authenticated Flask NOC dashboard. A **dashed** branch represents the n8n/Gmail notification integration that still requires final end-to-end verification.

[Editable Mermaid source](docs/architecture/telecomops-architecture.mmd) · [PNG diagram](docs/architecture/telecomops-architecture.png)

## Key capabilities

| Area | Implementation / scope |
| --- | --- |
| **Incident simulation** | Generate batches of five representative telecom incidents; retain simulator for repeatable testing. |
| **Structured ingestion** | JSON/CSV and approved read-only monitoring API integration modules; validate and normalize incoming alarm fields. |
| **Severity & lifecycle** | Track alarms, incident priority and status in SQLite. |
| **Durable AI queue** | Persist AI jobs, manage attempts and worker job state, and avoid duplicated submissions. |
| **Local AI diagnostics** | Ollama with `qwen3:1.7b` produces probable causes, suggested checks, and a human-review flag. |
| **NOC console** | Incident metrics, search/filter, detail inspection, manual generation, and worker-status visibility. |
| **Authentication & appearance** | Local signup/login and protected operations area; customizable light/dark dashboard theme. |
| **Workflow automation** | n8n schedule → authenticated alert API → Gmail digest → delivery acknowledgment (**end-to-end verification pending**). |
| **Account recovery** | Password reset flow/code designed; verify email delivery and session revocation before deployment. |

## Technology stack

- **Backend:** Python, Flask, SQLite, REST-style endpoints
- **AI:** Ollama, Qwen3 1.7B, queue-driven sequential analysis
- **Frontend:** HTML, CSS, JavaScript, responsive NOC workspace
- **Automation:** Python background worker, n8n (self-hosted Community Edition), Gmail SMTP
- **Engineering workflow:** Git, Git Bash on Windows 11, Docker experimentation

## Getting started — local development

The commands below reflect the established development workflow. Verify installed packages and module names against your checked-in source before using this as a clean-machine install guide; no universally tested `requirements.txt` or production deployment is asserted here.

### Prerequisites

- Python and Git; Windows 11 + Git Bash used during development
- Ollama installed with local model `qwen3:1.7b`
- Dependencies used by this repository (including Flask and Werkzeug)
- n8n and Gmail credentials **only if testing notifications**

```bash
# Clone your own published repository
# git clone https://github.com/<YOUR_USERNAME>/TelecomOps-AI-Agent.git
# cd TelecomOps-AI-Agent

# Example local environment setup (adjust Python executable to your machine)
python -m venv .venv
source .venv/Scripts/activate
python -m pip install flask werkzeug

# Confirm the local model is available
ollama list
```

The project should run against an **existing or deliberately initialized local SQLite database**, not a committed production database. Database files, credentials, and runtime state are intentionally excluded from Git.

For an existing development setup, configure the database path used in the project:

```bash
export TELECOM_DB="backups/ai_worker_lab.db"  # local test DB; not shipped in Git
python -m dashboard.web_app
```

Then open:

- **Home:** http://localhost:8088/
- **Sign in:** http://localhost:8088/login
- **NOC dashboard:** http://localhost:8088/operations

> **First-time setup limitation:** The application depends on the actual database schema, account initialization, modules, and any configuration required by the checked-in revision. Because the live repository was not available when this README was assembled, fresh-clone database bootstrapping has **not** been verified. The sample path above refers to the developer's local lab database; it is not included in Git.

### Optional n8n notification workflow

1. Keep the TelecomOps server running and confirm `GET /api/automation/alerts` responds with authenticated JSON.
2. Connect self-hosted n8n's **Schedule Trigger** (10 minutes) to that API through its protected credential.
3. Filter for eligible alerts, build a digest, send through Gmail SMTP, then **acknowledge alerts only after successful delivery**.
4. Test Docker-to-host connectivity if n8n is containerized, and publish only after a successful manual end-to-end test.

Never commit SMTP app passwords, API tokens, account records, signing keys, `.env` files, or incident databases.

## Safety and engineering decisions

- **Human-in-the-loop:** recommendations are informational; no automated production equipment commands.
- **Durability:** incident records, queued jobs, and analysis outputs persist in SQLite.
- **Duplicate protection:** source/alarm deduplication and idempotent queue submission are design goals of the implementation.
- **Least privilege:** the alert API uses a separate machine token; the browser dashboard uses its own login session.
- **Separation of concerns:** simulation, ingestion, severity handling, queue orchestration, AI worker, and presentation live in distinct modules.
- **Local-first:** Ollama inference and the NOC interface run on the developer's computer.

## My contributions

- Designed the end-to-end AIOps incident-processing architecture.
- Built and troubleshot Python alarm simulation, validation, incident persistence, and SQLite queue workflows.
- Integrated a local LLM for fault-analysis suggestions, with durable background processing.
- Developed and iterated on the authenticated NOC dashboard, search/filter interfaces, and light/dark UI.
- Designed machine-to-machine notification APIs and a scheduled n8n/Gmail alert workflow for subsequent verification.
- Tested local job processing, investigated Windows process/SQLite issues, and documented operational safeguards.
- Build CI/CD Pipelines through Jenkins and GitHub Webhook trigger.
- 

## Development and verification status

| Component | Evidence / current status |
| --- | --- |
| Local incident persistence & queue | Lab schema and queue/job operations observed in developer tests. |
| Ollama suggestions | A completed lab analysis was observed and saved in SQLite. |
| NOC overview | Real dashboard screenshot captured during local testing. |
| Automatic worker after login | Integration code provided; verify current checked-in behavior. |
| Analyze Pending UI | Implementation code provided; end-to-end test pending. |
| n8n scheduled Gmail notifications | Integration designed; successful delivery/acknowledgment **not yet confirmed**. |
| Email password reset | Implementation provided; SMTP delivery and security tests **not yet confirmed**. |

## Project roadmap

- [ ] Verify a clean clone and add a reproducible dependency lock/requirements file
- [ ] Verify initial database migrations and account bootstrap in a fresh environment
- [ ] Complete end-to-end notification tests: Critical, Major, FAILED, retry, acknowledgment
- [ ] Add automated integration tests for incident → queue → Ollama → dashboard
- [ ] Add persistent worker supervision, health checks, and telemetry
- [ ] Explore anomaly detection, incident correlation, and SLA-aware escalation

## Media and repository hygiene

- [Dashboard screenshot](docs/screenshots/noc-dashboard-overview.webp) — real UI, cropped from a development screenshot.
- [Architecture source](docs/architecture/telecomops-architecture.mmd) — editable Mermaid diagram.
- [Architecture image](docs/architecture/telecomops-architecture.svg) — GitHub-renderable SVG.
- [Brand assets](docs/branding/) — project logo and mark supplied by the project owner.

**Portfolio focus:** Python · AI Engineering · AIOps · Flask · SQLite · Ollama · n8n · DevOps
