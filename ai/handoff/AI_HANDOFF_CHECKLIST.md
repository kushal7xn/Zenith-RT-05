# StorePulse (RT-05) — Backend Integration Checklist (Member 2)

Use this checklist to integrate both the batch AI outputs and the live multimodal AI interface cleanly.

## A. Environment & Smoke Verification
- [ ] Reuse the existing Python virtual environment (`..\.venv` relative to nested project root); do not create duplicate environments.
- [ ] Confirm dependencies from `FULL_CODE_work/handoff/requirements-ai.txt` are available (`pandas`, `numpy`, `scipy`, `joblib`, `torch`, `transformers`, `pillow`).
- [ ] Confirm nested project root (`R5_Voice_of_Store_Engine/R5_Voice_of_Store_Engine`) is on `PYTHONPATH` when running the backend server.
- [ ] Run existing batch pipeline checks: `python .\FULL_CODE_work\test_ai_pipeline.py` (expect `Ran 10 tests ... OK`, including `check_handoff.py` 18/18).
- [ ] Run unified multimodal interface checks: `python .\FULL_CODE_work\ai_engine\test_unified_interface.py` (expect `Ran 11 tests ... OK`).
- [ ] Verify first-run Hugging Face cache access for `openai/clip-vit-base-patch32` (or pre-warm cache in container/server image; optionally set `HF_HOME`).

## B. Live Multimodal Endpoint Integration
- [ ] Import `from FULL_CODE_work.ai_engine import predict_feedback` inside a long-lived backend process (keeps text & CLIP models cached in memory — do NOT run via subprocess per request).
- [ ] Support all 3 submission payloads from Frontend: text-only, image-only, and text + image.
- [ ] Agree final image upload limits with Member 3 (recommended: max file size, MIME validation, allowed formats `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`).
- [ ] Upload received images to Supabase Storage (or agreed object store), pass a temporary local file path to `predict_feedback`, and delete the temporary file in a `finally` block.
- [ ] Never write uploaded images inside `FULL_CODE_work/` or `data/`.
- [ ] Handle all 4 `processing_status` values: `completed`, `review_required`, `completed_with_warnings`, and `failed`.
- [ ] Check `success` boolean and map `error.code` to appropriate HTTP status codes (e.g., `400` for `MISSING_INPUT`/`UNSUPPORTED_FORMAT`/`CORRUPT_IMAGE`, `500`/`503` for `MODEL_LOAD_ERROR`/`TEXT_MODEL_ERROR`).
- [ ] Keep `image_prediction.relative_score` labeled as an uncalibrated relative ranking score when returning/storing it.
- [ ] Route urgent alerts using `final_prediction.escalate`, `final_prediction.priority`, and `final_prediction.safety_flag` (not `actionable == 1` alone).
- [ ] Persist `review_required`, `review_reason`, `text_prediction`, `image_prediction`, `final_prediction`, and image storage URL/key in the database.

## C. Batch Data Import (Historical Dashboard)
- [ ] Follow `FULL_CODE_work/handoff/README_HANDOFF.md` load order (`issue_taxonomy` → `store_master` → `feedback` → `emerging_flags`).
- [ ] Use canonical `FULL_CODE_work/submission/R5_emerging_flags.csv` (40 rows), NOT any stale `output/R5_emerging_flags.csv`.
- [ ] Run `FULL_CODE_work/handoff/checks.sql` after loading and verify expected counts (including `10999` null `store_id` rows displayed as `"Unknown store"`).

## D. Pre-Demo Validation with Real Images
- [ ] Test `predict_feedback(image_path=...)` with real supermarket photos covering each visual category + unrelated photos.
- [ ] Tune `ImageClassifierConfig` thresholds (`min_relative_score`, `min_score_margin`, `min_raw_logit`) if needed based on real photo testing.
- [ ] Confirm no API keys, `HF_TOKEN`, or credentials are committed to Git.
