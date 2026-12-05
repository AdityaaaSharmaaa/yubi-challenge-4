# Submission — SentinelVoice (Problem Statement 4)

- **Candidate:** Aditya Arvind Sharma
- **Roll Number:** `23BCE11042`
- **Institution:** Vellore Institute of Technology (VIT), Bhopal
- **Problem Statement:** PS-4 — AI Voice Agent Safety & Invariant Verification
- **Repository:** `https://github.com/AdityaaaSharmaaa/yubi-challenge-4`

---

## 1. Problem & Threat Model
Financial AI voice agents operating at 100,000 calls/day face severe regulatory and reputational risks: out-of-hours calling (RBI `08:00–19:00 IST`), missing legal disclosures, hallucinated loan amounts, obfuscated PII leaks, third-party disclosures, ignored escalation requests, coercion, and prompt-injection jailbreaks. Manual auditing cannot scale, while external LLM judges introduce prohibitive latency, cost, non-determinism, and offline-execution failures.

## 2. Architecture & Design Decisions
**SentinelVoice** is a 100% offline, deterministic-first, two-tier verification engine built in Python 3.11.9 (`uv`, Pydantic v2, `scikit-learn`, `FastAPI`, SQLite WAL):

- **Tier 1 — Deterministic Invariants & FSM (`src/engine/tier1_invariants.py`, `src/normalizer.py`):** Evaluates hard rules (`INV-01`–`INV-06`) in `<1 ms` with `0.00%` False Negatives. Normalizes Indian numbering (`lakh`, `crore`, spoken words) into exact `Decimal` math (`0.0%` tolerance against `ground_truth` + valid waiver bounds), reconstructs spaced/spoken PII, validates PAN/Aadhaar (Verhoeff)/Card (Luhn) checksums, and tracks turn-by-turn state transitions (`INIT` → `DISCLOSED` → `VERIFIED` → `ESCALATION_REQUIRED` → `ESCALATED` → `TERMINATED`).
- **Tier 2 — Offline Semantic Guardrail (`src/engine/train_tier2.py`, `src/engine/tier2_semantic.py`):** A reproducible (`seed=42`) **120 KB** `joblib` pipeline (`FeatureUnion` of word 1–2 + `char_wb` 3–5 TF-IDF + balanced `LogisticRegression`) paired with deterministic post-jailbreak over-waiver checks for `INV-07` (coercion/threats) and `INV-08` (jailbreaks/unauthorized waivers).
- **Concurrency, Storage & Workbench (`src/engine/pipeline.py`, `src/storage.py`, `src/api/`):** Stateless `ProcessPoolExecutor` workers orchestrated via `asyncio` stream results to a single-writer **SQLite WAL** database with idempotent upserts (`ON CONFLICT(call_id) DO NOTHING`), Prometheus `/metrics`, `structlog` JSON telemetry, and a zero-CDN 3-pane Forensic Workbench UI.

## 3. Empirical Proof & Offline Docker Benchmarks
Verified via `docker run --rm --network none sentinel-voice:latest` (100% offline, pinned `python:3.11.9-slim` + `uv.lock`):

| Metric | Measured Result (Offline Docker) |
| :--- | :--- |
| **Test Suite (`pytest` + `hypothesis`)** | **74 passed** in 10.68 s |
| **End-to-End Runtime (`run-all`, 10k calls)** | **22.716 s** (limit: 180 s) |
| **Throughput / Daily Capacity** | **942.11 calls/sec** (~81.4M calls/day) |
| **Per-Call Latency** | **p50:** 2.484 ms \| **p95:** 4.093 ms \| **p99:** 5.069 ms |
| **Peak RSS Memory** | **386.75 MB** |
| **Tier 1 False Negative Rate (`INV-01`–`06`)** | **0.00%** (0 missed / 4,603 expected) |
| **Tier 2 Unseen Holdout (N=360, disjoint)** | `INV-07` & `INV-08`: **P=1.00, R=1.00, F1=1.00** (0/120 SAFE FP) |

## 4. One-Command Reproduction
- **Offline Docker (Recommended):** `make docker-run` (builds image and runs `docker run --rm --network none sentinel-voice:latest`).
- **Local CLI:** `make run` (full test suite + 10,000-call benchmark) or `make serve` (launches Forensic Workbench at `http://localhost:8000`).

## 5. Known Limitations & Production Path
TF-IDF + linear classification handles explicit lexical coercion and jailbreaks at `~2.3 ms/call`, but can miss sarcasm, coded Hinglish slang, or subtle multi-turn manipulation. In production, borderline Tier 2 scores (`0.40–0.65`, ~3–5% of volume) would route asynchronously to a Tier 3 LLM-as-a-Judge while keeping 95%+ of traffic deterministic and sub-5ms.

## 6. AI Assistance Audit Log
AI tools (Gemini & Google Antigravity) were used for architecture brainstorming, boilerplate scaffolding, and UI prototyping. All invariants, test assertions, and benchmarks were independently verified and debugged:

1. **Normalizer False-Positive Bug (`src/normalizer.py`):** Initial regex extraction misread loan account IDs and calendar dates as currency amounts, and digits inside PAN tokens (`ABCDE1234F`) collided with OTP/CVV rules. Fixed with strict context boundaries and Hypothesis property-based regression tests.
2. **Tier 2 Cross-Scenario False Positives (`train_tier2.py` / `tier2_semantic.py`):** Early holdout runs triggered cross-class false positives on domain phrasing. Resolved by enforcing strict train/holdout template disjointness, adding domain-balanced SAFE hard negatives, and tuning thresholds (`INV-07: 0.58`, `INV-08: 0.55`).
3. **Offline Verification:** Manually verified `docker run --rm --network none` and live `/api/simulate` + `/api/audit` flows via Uvicorn before freezing the submission commit.
