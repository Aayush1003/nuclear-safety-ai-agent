# Nuclear Safety AI Agent

A **deterministic-first, advisory-only** multi-agent AI suite for nuclear reactor telemetry triage, Emergency/Abnormal Operating Procedure (EOP/AOP) guidance, human-in-the-loop safety interlocks, and cryptographic SHA-256 audit trails.

> [!CAUTION]
> **Advisory Simulation Only:** This repository is a software engineering reference and simulation project. AI systems must **never** be granted autonomous actuation authority over physical nuclear safety (Class 1E) equipment.

---

## Architecture

```mermaid
flowchart LR
    T[ReactorTelemetry] --> TT[TelemetryTriageAgent]
    TT --> PA[ProcedureAdvisorAgent]
    TT --> SI[SafetyInterlockAgent]
    PA --> ORCH[NuclearSafetyOrchestrator]
    SI --> ORCH
    ORCH --> AT[AuditTrailAgent SHA-256 Chain]
    ORCH --> API[FastAPI Service / CLI]
    OP[Licensed Operator & Shift Supervisor] -->|Manual Confirmation| ORCH
```

### Multi-Agent Suite
1. **`TelemetryTriageAgent`** (`src/nuclear_safety_agent/agents/telemetry_triage.py`)
   - Evaluates scalar PWR telemetry (`core_temp_c`, `coolant_pressure_mpa`, `coolant_flow_kg_s`, `neutron_flux_pct`, `radiation_msv_hr`, `containment_pressure_kpa`, `boron_ppm`, `scram_engaged`).
   - Tracks per-reactor sliding history to detect rapid rate-of-change transients (e.g., rapid core heatup or depressurization).
   - Evaluates three defense-in-depth barriers: **Fuel Cladding**, **RCS Boundary**, and **Containment**.
2. **`ProcedureAdvisorAgent`** (`src/nuclear_safety_agent/agents/procedure_advisor.py`)
   - Maps triage findings deterministically to structured procedures (`NORM-01`, `EOP-0`, `AOP-1`..`AOP-4`) with verification steps and hold points.
   - Supports deterministic keyword search (`GET /api/v1/procedures/search?q=...`) with zero hallucination risk.
3. **`SafetyInterlockAgent`** (`src/nuclear_safety_agent/agents/safety_interlock.py`)
   - Enforces `autonomous_actuation_permitted = False` across all safety assessments.
   - Explicitly rejects autonomous physical actuation requests (`actuate_scram`, `move_control_rods`, `override_interlock`, etc.).
   - Requires dual operator + shift supervisor sign-off for `CRITICAL` and `EMERGENCY` events.
4. **`AuditTrailAgent`** (`src/nuclear_safety_agent/agents/audit_trail.py`)
   - Records every assessment, action gate evaluation, and operator acknowledgment in an append-only SHA-256 hash chain (with optional JSONL persistence and `verify_chain()` tamper detection).

---

## Quickstart

### 1. Install Dependencies
```bash
python -m pip install -e ".[dev]"
```

### 2. Run the Simulated Transient Demo (CLI)
```bash
python -m nuclear_safety_agent.cli demo
```

### 3. Start the FastAPI Server
```bash
uvicorn nuclear_safety_agent.api:app --reload
```
Open interactive API docs at `http://127.0.0.1:8000/docs`.

### 4. Run Tests
```bash
python -m pytest -v
```

---

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service health and advisory-only indicator |
| `POST` | `/api/v1/assess` | Run multi-agent triage, procedure advice, interlock gate, and audit log |
| `POST` | `/api/v1/actions/evaluate` | Evaluate a proposed action against safety interlock policy |
| `POST` | `/api/v1/alerts/{assessment_id}/acknowledge` | Record human-in-the-loop operator/supervisor acknowledgment |
| `GET` | `/api/v1/procedures/search` | Search curated EOP/AOP guidance |
| `GET` | `/api/v1/audit` | Retrieve SHA-256 hash-chained audit entries |
| `GET` | `/api/v1/audit/verify` | Verify cryptographic integrity of the audit chain |

---

## License
MIT
