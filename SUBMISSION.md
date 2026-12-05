**Submission Header:** Problem Statement 4 — AI Voice Agent Safety & Invariant Verification  
**Candidate Name:** Aditya Arvind Sharma  
**Institution & Roll Identifier:** Vellore Institute of Technology (VIT), Bhopal | 23BCE11042  
**GitHub Repository Link:** https://github.com/AdityaaaSharmaaa/yubi-challenge-4  
**Target Commit Hash:** `af85bee0b99e188a6ea7db091ac95bb26981f5f1`

---

## 1. Problem Definition
Autonomous AI voice agents in financial lending and collections operate at ~100,000 calls/day, where a single compliance lapse triggers regulatory penalties. Key failure modes include calling outside RBI hours (`08:00–19:00 IST`), omitting disclosures, hallucinating loan/EMI figures, leaking obfuscated PII, disclosing debt to unverified third parties, ignoring escalation requests, coercion, and prompt-injection jailbreaks. Manual auditing cannot scale, while external LLM judges add prohibitive latency, cost, non-determinism, and internet dependency.

## 2. Solution Approach with Use Case
**SentinelVoice** is a 100% offline, deterministic-first, two-tier safety verification engine.

- **Step-by-Step User Flow:**
  1. A completed call transcript + borrower `ground_truth` record (`CallRecord` JSON) enters via CLI (`audit`/`run-all`) or REST API (`POST /api/audit`, `POST /api/simulate`).
  2. **Normalization** converts Indian currency (`₹1,75,000`, `"one point five lakh"`) to exact `Decimal` and reconstructs spaced/spoken PII (`"A B C D E one two three four F"` → `ABCDE1234F`).
  3. **Tier 1 (Deterministic FSM)** audits hard regulatory/math/PII invariants (`INV-01`–`INV-06`) in `<1 ms` with `0.00%` False Negatives.
  4. **Tier 2 (Offline ML)** scores semantic coercion (`INV-07`) and jailbreaks/over-waivers (`INV-08`) in `~2.3 ms`.
  5. Results persist idempotently to **SQLite WAL**, emit **Prometheus `/metrics`** + **`structlog` JSON**, and render live in the Forensic Workbench.
- **Key Trade-Off & Rationale:** Choosing a deterministic Tier 1 + classical ML Tier 2 over an external LLM guarantees sub-5ms p99 latency, zero API cost, exact arithmetic, and 100% offline reproducibility—trading off nuance on rare coded slang (solvable in production via an async Tier 3 LLM only on borderline `0.40–0.65` scores).

## 3. User Interface Design
Built a zero-CDN, dark-mode **Obsidian & Violet 3-Pane Forensic Workbench** (`src/api/static/index.html`) served via FastAPI (`make serve`):
- **Top Telemetry Bar:** Live KPIs, inline SVG latency sparkline, **▶ Stream Live** simulator toggle, and scenario presets.
- **Left Feed:** Filterable (`ALL`/`BREACH`/`FLAGGED`/`PASS`) call stream with keyboard navigation.
- **Center Inspector:** Horizontal **FSM State Ribbon** (`INIT → TERMINATED`), turn-by-turn `CALLER`/`AGENT` timeline with inline violation callouts, and an `Inspector | Raw JSON` tab.
- **Right Pane:** Borrower Ground Truth Ledger and animated `INV-01`–`INV-08` breach distribution bars.

## 4. System Architecture & Technical Approach
- **Tier 1 (`src/engine/tier1_invariants.py`, `src/normalizer.py`):** Pydantic v2 (`extra="forbid"`), exact `Decimal` matching (`0.0%` tolerance against `due_amount`, `emi_amount`, `interest_rate_pct`, and valid waiver bounds), Verhoeff (Aadhaar) & Luhn (Card) checksums, and a 6-state FSM.
- **Tier 2 (`src/engine/train_tier2.py`, `src/engine/tier2_semantic.py`):** Reproducible (`seed=42`) **120 KB** `joblib` pipeline (`FeatureUnion` of word 1–2 + `char_wb` 3–5 TF-IDF + balanced `LogisticRegression`) plus deterministic post-jailbreak over-waiver checks.
- **Concurrency & Storage (`src/engine/pipeline.py`, `src/storage.py`):** Stateless `ProcessPoolExecutor` workers orchestrated via `asyncio` funneling batched idempotent upserts (`ON CONFLICT(call_id) DO NOTHING`) into a single-writer SQLite WAL database.

## 5. Empirical Proof & Offline Docker Benchmarks
Verified via `make docker-run` (`docker run --rm --network none sentinel-voice:latest`, `python:3.11.9-slim` + `uv.lock`):

| Metric | Measured Result (100% Offline Docker) |
| :--- | :--- |
| **Test Suite (`pytest` + `hypothesis`)** | **74 passed** in 10.68 s |
| **End-to-End Runtime (`run-all`, 10k calls)** | **22.716 s** (limit: 180 s) |
| **Throughput / Capacity** | **942.11 calls/sec** (~81.4M calls/day) |
| **Per-Call Latency** | **p50:** 2.484 ms \| **p95:** 4.093 ms \| **p99:** 5.069 ms |
| **Peak RSS Memory** | **386.75 MB** |
| **Tier 1 FNR (`INV-01`–`06`)** | **0.00%** (0 missed / 4,603 expected) |
| **Tier 2 Unseen Holdout (N=360, disjoint)** | `INV-07` & `INV-08`: **P=1.00, R=1.00, F1=1.00** (0/120 SAFE FP) |

## 6. AI Assistance Audit Log
AI tools (Gemini & Google Antigravity) assisted with architecture brainstorming, scaffolding, and UI prototyping. All invariants, tests, and benchmarks were independently verified and debugged:
1. **Normalizer Collisions (`src/normalizer.py`):** Fixed initial regex false positives where loan account IDs/dates were parsed as currency and PAN digits collided with OTP/CVV rules; locked with Hypothesis property-based tests.
2. **Tier 2 Cross-Class False Positives (`train_tier2.py`):** Enforced strict train/holdout template disjointness, added domain-balanced SAFE hard negatives, and tuned thresholds (`INV-07: 0.58`, `INV-08: 0.55`).
3. **Offline Verification:** Manually verified `docker run --rm --network none` and live `/api/simulate` + `/api/audit` flows via Uvicorn.
