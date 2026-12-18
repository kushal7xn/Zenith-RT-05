# StorePulse (RT-05) — AI Backend Integration Guide

This guide explains how **Member 2 (Backend Engineer)** integrates the completed AI subsystem (`FULL_CODE_work/`) into the StorePulse backend without modifying or rewriting any AI internals.

> **Two integration paths exist:**
> 1. **Batch DB load (historical 39,769 records & emerging alerts):** See existing [README_HANDOFF.md](./README_HANDOFF.md), `schema.sql`, and `checks.sql`.
> 2. **Live multimodal inference (new submissions — text, image, or text + image):** Use this guide and [AI_API_CONTRACT.md](./AI_API_CONTRACT.md).

---

## 1. What the AI System Does

| Component | Module | Status |
|---|---|---|
| Text preprocessing (Hinglish/Indic script & emoji preservation, PII scrubbing, safety keywords) | `FULL_CODE_work/preprocessing.py` | Verified |
| Issue classification (33 official categories: `IT01`–`IT30`, `NI01`–`NI03`), severity, actionability, calibrated confidence | `FULL_CODE_work/predict.py` + `models/*.joblib` + `models/calibration.json` | Verified |
| Department routing & safety/compliance escalation flags | `FULL_CODE_work/department_router.py` | Verified |
| Store locality resolution (metadata or unambiguous text locality) | `FULL_CODE_work/store_resolver.py` | Verified |
| Sentiment analysis (decoupled from severity) | `FULL_CODE_work/sentiment.py` | Verified |
| Emerging issue detection (causal weekly baseline alerts) | `FULL_CODE_work/detect.py` | Verified |
| Multi-store critical incident detection | `FULL_CODE_work/critical_detector.py` | Verified |
| Cross-channel incident deduplication | `FULL_CODE_work/incident_dedup.py` | Verified |
| Regional analytics & recommendation playbooks | `FULL_CODE_work/regional_analytics.py`, `recommendations.py` | Verified |
| Zero-shot image classification (`openai/clip-vit-base-patch32`) | `FULL_CODE_work/ai_engine/image_classifier.py` | Verified (synthetic smoke test only — no real store photos in repo) |
| **Unified multimodal interface (text / image / text + image)** | **`FULL_CODE_work/ai_engine/unified_predictor.py`** | **Verified (11/11 tests pass)** |

---

## 2. How the Unified Pipeline Works

```
Backend Request (text?, image_path?, metadata?)
        │
        ▼
FULL_CODE_work.ai_engine.predict_feedback(...)
        ├── [if text]  ──► FULL_CODE_work/pipeline.py (lazy-loaded joblib models + calibration.json)
        │                  ├── preprocessing + store_resolver + sentiment
        │                  └── issue_type_id, severity (+ policy floor), department, priority, SLA
        │
        ├── [if image] ──► FULL_CODE_work/ai_engine/image_classifier.py (lazy-loaded CLIP)
        │                  ├── Pillow RGB decode + extension/corruption validation
        │                  └── 9 prompts (8 store visual labels + 1 out-of-domain anchor)
        │                      + configurable thresholds + visual safety caveats
        │
        └── Transparent Conservative Fusion
            ├── Text-only   : text output; flags review if confidence < 0.55
            ├── Image-only  : mapped taxonomy output (severity = taxonomy floor only);
            │                 rejects out-of-domain / low-score / ambiguous images
            └── Text + Image: strong text prediction is NEVER silently overridden;
                              disagreement / low confidence / visual caveat => review_required=true
```

### Visual Category → Official Taxonomy Mapping

No custom issue IDs or departments were invented; every mapped category comes directly from `data/issue_taxonomy.csv`:

| Visual Label | Official `issue_type_id` | Official Category | Department | Always Review? |
|---|---|---|---|---|
| Spoiled vegetables | `IT15` | Poor quality fresh produce | Supply Chain | No *(includes safety/cold-chain caveat)* |
| Fresh vegetables | `NI01` | Praise / compliment | None (not actionable) | No |
| Empty supermarket shelves | `IT14` | Out of stock / empty shelves | Supply Chain | No |
| Damaged product packaging | `IT25` | Damaged or leaking items on delivery | Supply Chain | **Yes** *(cannot distinguish shelf vs delivery or contamination)* |
| Dirty supermarket floor | `IT07` | Store untidy / poor upkeep | Store Ops | **Yes** *(cannot rule out wet-floor hazard `IT08` or hygiene `IT06`)* |
| Clean supermarket | `NI01` | Praise / compliment | None (not actionable) | No |
| Broken refrigerator | `IT10` | Refrigeration / cold-chain failure | Store Ops | **Yes** *(cannot verify internal temp or food safety)* |
| Crowded checkout counter | `IT01` | Long checkout queue / slow billing | Store Ops | No |
| Unrelated or non-supermarket image | `null` | *(Rejected — out of domain)* | `null` | **Yes** |

---

## 3. Quick Start: Import and Call

Ensure the nested project root (`R5_Voice_of_Store_Engine/R5_Voice_of_Store_Engine`) is on `PYTHONPATH` (or is your working directory):

```python
from FULL_CODE_work.ai_engine import predict_feedback

# Case A: Text-only
res_text = predict_feedback(
    text="The freezer is not working. All frozen products are melting.",
    metadata={"feedback_id": "FB-1001", "channel": "in_app", "store_id": "ST-KXEU6", "rating": 1},
)

# Case B: Image-only (temporary path managed by backend)
res_img = predict_feedback(
    image_path="/tmp/storepulse_upload_abc123.jpg",
    metadata={"feedback_id": "FB-1002"},
)

# Case C: Text + image
res_both = predict_feedback(
    text="Very long checkout queue at billing counter.",
    image_path="/tmp/storepulse_upload_xyz789.jpg",
    metadata={"feedback_id": "FB-1003", "channel": "online_review", "rating": 2},
)
```

For exact request/response schemas and error codes, see [AI_API_CONTRACT.md](./AI_API_CONTRACT.md).

---

## 4. Model & Dataset Paths and Configuration

All paths resolve automatically relative to `FULL_CODE_work/` and require **no manual path editing** when the repository layout is preserved:

- **Datasets & Taxonomy:** `data/issue_taxonomy.csv`, `data/store_master.csv`, `data/feedback.csv`
- **Trained Text Models:** `FULL_CODE_work/models/issue.joblib`, `severity.joblib`, `actionable.joblib`, `calibration.json`
- **CLIP Model:** `openai/clip-vit-base-patch32` — downloaded once by Hugging Face Hub and cached under `%USERPROFILE%\.cache\huggingface\hub` (Windows) or `~/.cache/huggingface/hub` (Linux/macOS).
- **Canonical Batch Outputs:** `FULL_CODE_work/submission/R5_predictions.csv` (39,769 rows) and `FULL_CODE_work/submission/R5_emerging_flags.csv` (40 rows). *(Note: ignore any stale `FULL_CODE_work/output/R5_emerging_flags.csv` if present on disk; `FULL_CODE_work/output/README_OUTPUT.txt` explains it is an outdated locked copy.)*

### Optional Environment Variables

None are required to run locally. Optional Hugging Face variables:
- `HF_HOME`: Override model cache directory (useful in Docker/CI).
- `HF_TOKEN`: Optional token to avoid Hub unauthenticated rate-limit warnings.
- `HF_HUB_DISABLE_SYMLINKS_WARNING=1`: Suppresses the harmless Windows symlink cache warning.

### Customizing Thresholds (Optional)

```python
from FULL_CODE_work.ai_engine import ImageClassifierConfig, predict_feedback

cfg = ImageClassifierConfig(
    min_relative_score=0.40,
    min_score_margin=0.12,
    min_raw_logit=21.0,
)
result = predict_feedback(image_path="temp/photo.jpg", image_config=cfg)
```

---

## 5. Dependencies & Local Setup

Reuse the existing virtual environment at `..\.venv` (relative to the nested project root):

```powershell
# From R5_Voice_of_Store_Engine\R5_Voice_of_Store_Engine
..\.venv\Scripts\Activate.ps1
pip install -r .\FULL_CODE_work\handoff\requirements-ai.txt   # only if missing
```

Verify both test suites:
```powershell
python .\FULL_CODE_work\test_ai_pipeline.py
python .\FULL_CODE_work\ai_engine\test_unified_interface.py
```

---

## 6. Image Storage & Backend Responsibilities

The AI module **never** connects to Supabase, databases, or cloud buckets, and must **never** store uploaded images inside `FULL_CODE_work/`.

Recommended backend workflow:
1. Frontend uploads feedback text and/or image to the Backend API.
2. Backend validates authentication, rate limits, file extension/MIME type, and maximum file size. *(Agree final max file size and allowed formats with the team — current AI validator accepts `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`.)*
3. Backend stores the original image in **Supabase Storage** (or the agreed object store) and records its storage key/URL.
4. Backend writes a temporary local copy (e.g., `tempfile.NamedTemporaryFile`), passes that path to `predict_feedback(..., image_path=tmp_path)`, and **deletes the temporary file in a `finally` block**.
5. Backend persists the JSON prediction fields (`final_prediction`, `review_required`, `review_reason`, `processing_status`, image storage reference, and raw predictions if desired) to PostgreSQL/Supabase.
6. Backend exposes `review_required` items in the staff/admin review queue.

---

## 7. Known Limitations (Important for Backend & Demo)

1. **No real supermarket images in repo:** CLIP has been smoke-tested on synthetic images only. Real-world accuracy and threshold calibration (`min_relative_score=0.35`, `min_score_margin=0.10`, `min_raw_logit=20.0`) must be evaluated on real store photos before relying on image-only automation.
2. **CLIP scores are relative, not probabilities:** Always display `image_prediction.relative_score` as a relative ranking score, never as "X% confident".
3. **CPU-only PyTorch in local `.venv`:** First CLIP call loads weights from disk (~2–3s warm); subsequent calls reuse the in-process cached singleton. Avoid spawning a fresh Python process per image request.
4. **Known `actionable` edge case on `IT10`:** In live testing, `"The freezer is not working. All frozen products are melting."` was classified correctly as `IT10` (`severity="high"`, `safety_flag=True`, `escalate=True`, `priority="P0"`, `sla_hours=4`) by the existing trained model, but `actionable.joblib` returned `0`. Backend alerting/filtering must use `escalate`, `priority`, and `safety_flag` — not `actionable == 1` alone — for urgent items.
5. **Images cannot prove food safety or temperature:** Safety/ambiguous visual classes (`IT10`, dirty floor, damaged packaging) always return `review_required=true`.
6. **Batch `test_ai_pipeline.py` vs live `predict_feedback`:** Keep `FULL_CODE_work/pipeline.py` for batch 6-engine analytics (`run_all_engines`) and `FULL_CODE_work/ai_engine.predict_feedback` for live single-record multimodal submissions.
