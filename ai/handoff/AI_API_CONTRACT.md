# StorePulse (RT-05) — AI ↔ Backend API Contract

> **Scope note:** This document defines the **Python function contract** exposed by the AI module (`FULL_CODE_work/ai_engine/unified_predictor.py`). It is **not** an HTTP/FastAPI endpoint. Member 2 (Backend Engineer) owns wrapping this function in whatever HTTP API route and authentication layer the backend uses.

---

## 1. Function Signature

```python
from FULL_CODE_work.ai_engine import predict_feedback

result = predict_feedback(
    text=None,                  # str | None
    image_path=None,            # str | pathlib.Path | None
    metadata=None,              # dict | None
    *,
    text_review_threshold=0.55, # float (optional, default 0.55)
    image_config=None,          # ImageClassifierConfig | None (optional)
)
```

Also importable directly via:
```python
from FULL_CODE_work.ai_engine.unified_predictor import predict_feedback
```

---

## 2. Input Fields

| Argument | Type | Required | Description |
|---|---|---|---|
| `text` | `str \| None` | Conditional | Raw customer review, ticket, or shift note. At least one of `text` (non-empty) or `image_path` is required. |
| `image_path` | `str \| Path \| None` | Conditional | Temporary local path to a backend-validated image file (`.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`). Must **not** point inside the AI source tree for permanent storage. |
| `metadata` | `dict \| None` | No | Optional context object (fields below). |

### Supported `metadata` Keys

| Key | Type | Required | Description |
|---|---|---|---|
| `feedback_id` | `str` | No | Caller-assigned ID echoed back in the response (`null` if omitted). |
| `channel` | `str` | No | One of `in_app`, `online_review`, `call_centre_ticket`, `staff_shift_note` (defaults to `in_app` inside text pipeline). |
| `store_id` | `str \| None` | No | Store code (e.g., `ST-KXEU6`). When omitted, the AI attempts unambiguous text locality resolution via `store_master.csv`. |
| `rating` | `float \| int \| None` | No | Star rating (`1`–`5`) if available. |
| `created_at` | `str \| None` | No | ISO-8601 timestamp string. |

---

## 3. Output Fields (Always JSON-Serializable)

Every call returns a dictionary with the exact same top-level keys. No raw Python/NumPy/Pandas objects, `NaN`, or `Infinity` values are returned.

| Field | Type | Description |
|---|---|---|
| `success` | `bool` | `true` if at least the requested inference succeeded (including graceful multimodal degradation); `false` on validation/hard failure. |
| `feedback_id` | `str \| None` | Echoed from `metadata.feedback_id`. |
| `input_type` | `str` | `"text_only"`, `"image_only"`, `"text_image"`, or `"none"`. |
| `store_resolution` | `object \| None` | Present when text inference ran: `resolved_store_id`, `store_resolution_source` (`metadata` / `text_locality` / `unknown`), `store_name`, `region`. |
| `text_prediction` | `object \| None` | Present when text succeeded (schema below). |
| `image_prediction` | `object \| None` | Present when CLIP image inference succeeded (schema below). |
| `final_prediction` | `object \| None` | Combined operational decision (schema below). `null` if request failed or if an image-only input was rejected/out-of-domain. |
| `review_required` | `bool` | `true` when human review is required (low text confidence, weak/ambiguous/out-of-domain image, safety/ambiguous visual class, modality disagreement, or partial-modality error). |
| `review_reason` | `str \| None` | Human-readable reason(s) joined with `"; "`, or `null`. |
| `processing_status` | `str` | `"completed"`, `"review_required"`, `"completed_with_warnings"`, or `"failed"`. |
| `warnings` | `list[str]` | Non-fatal warnings (e.g., text succeeded while image failed). |
| `error` | `object \| None` | `null` on success; otherwise `{"code": str, "message": str, "stage": str}`. |

### `text_prediction` Object

| Field | Type | Notes |
|---|---|---|
| `issue_type_id` | `str` | Official taxonomy ID (`IT01`–`IT30`, `NI01`–`NI03`). |
| `category` | `str` | Official `issue_type` name from `data/issue_taxonomy.csv`. |
| `severity` | `str` | `"low"`, `"medium"`, `"high"`, or `"critical"` (taxonomy floor enforced). |
| `department` | `str` | Official `owner_function` from `data/issue_taxonomy.csv`. |
| `actionable` | `int` | `0` or `1`. *(Known behavior: rely on `escalate`/`priority`/`safety_flag` for urgent issues — see Known Limitations in `AI_BACKEND_INTEGRATION.md`.)* |
| `confidence` | `float` | Calibrated linear model confidence in `[0.0, 1.0]`. |
| `confidence_is_calibrated` | `bool` | Always `true` for text predictions. |
| `safety_flag` | `bool` | `true` for `IT04, IT06, IT08, IT10, IT16, IT17, IT18`. |
| `escalate` | `bool` | `true` for safety categories, `IT27` compliance, or `high`/`critical` severity. |
| `escalation_reason` | `str` | `"safety_policy"`, `"critical_severity"`, `"high_severity"`, `"rbi_payment_compliance"`, or `"none"`. |
| `clean_text` | `str` | Normalized text produced by `preprocessing.clean_text()`. |
| `sentiment` | `object` | `label`, `polarity_score`, `intensity`, `urgency`. |
| `priority` | `str` | `"P0"`, `"P1"`, `"P2"`, or `"NONE"`. |
| `sla_hours` | `int \| None` | `4`, `24`, `168`, or `null`. |
| `recommended_action` | `str` | Grounded playbook text from `recommendations.py`. |

### `image_prediction` Object

| Field | Type | Notes |
|---|---|---|
| `filename` | `str \| None` | Base filename only (not full server path). |
| `model_name` | `str` | `"openai/clip-vit-base-patch32"`. |
| `device` | `str` | `"cpu"` or `"cuda"`. |
| `visual_category` | `str` | Top-ranked descriptive visual label. |
| `mapped_issue_type_id` | `str \| None` | Official taxonomy ID, or `null` if out-of-domain. |
| `mapped_category` | `str \| None` | Official `issue_type` name, or `null`. |
| `mapped_department` | `str \| None` | Official `owner_function`, or `null`. |
| `relative_score` | `float` | Softmax relative score across candidate prompts (sums to `1.0`). **NOT a calibrated probability.** |
| `raw_logit` | `float` | Raw CLIP image-text similarity logit. |
| `score_margin` | `float` | `top_1.relative_score - top_2.relative_score`. |
| `score_is_calibrated_probability` | `bool` | Always `false`. |
| `top_predictions` | `list[object]` | Top 3 ranked visual candidates (`visual_category`, `mapped_issue_type_id`, `mapped_category`, `mapped_department`, `relative_score`, `raw_logit`, `is_out_of_domain`). |
| `is_out_of_domain` | `bool` | `true` if `Unrelated or non-supermarket image` ranked #1. |
| `is_rejected` | `bool` | `true` if out-of-domain or below configurable rejection thresholds. |
| `review_required` | `bool` | `true` if rejected or visual class requires manual verification. |
| `review_reason` | `str \| None` | Specific trigger(s), or `null`. |
| `visual_caveat` | `str \| None` | Safety/ambiguity caveat when applicable. |
| `score_disclaimer` | `str` | Plain-English explanation that softmax scores are relative, not calibrated probabilities. |
| `thresholds` | `object` | Active `min_relative_score`, `min_score_margin`, `min_raw_logit`. |

### `final_prediction` Object

| Field | Type | Notes |
|---|---|---|
| `issue_type_id` | `str` | Official taxonomy ID. |
| `category` | `str` | Official `issue_type` name. |
| `severity` | `str` | `"low"`, `"medium"`, `"high"`, or `"critical"`. |
| `severity_basis` | `str` | `"text_model_with_taxonomy_policy_floor"` or `"taxonomy_policy_floor_only_image_cannot_assess_severity"`. |
| `department` | `str` | Official `owner_function`. |
| `actionable` | `int` | `0` or `1`. |
| `priority` | `str` | `"P0"`, `"P1"`, `"P2"`, or `"NONE"`. |
| `sla_hours` | `int \| None` | `4`, `24`, `168`, or `null`. |
| `safety_flag` | `bool` | Whether taxonomy marks it as a safety issue. |
| `escalate` | `bool` | Escalation flag for urgent dashboard/alerting views. |
| `decision_source` | `str` | One of `text_only`, `image_only_clip_mapped`, `text_and_image_agree`, `text_primary_modality_disagreement`, `text_primary_low_conf_and_disagreement`, `text_primary_image_rejected`, `text_primary_image_error`. |
| `recommended_action` | `str` | Recommended operational action text. |

### Error Codes

| `error.code` | Stage | Trigger |
|---|---|---|
| `MISSING_INPUT` | `input_validation` | Both `text` (empty/None) and `image_path` (None/empty) missing. |
| `INVALID_TEXT_TYPE` | `input_validation` | `text` is not `str` or `None`. |
| `INVALID_PATH` | `image_inference` | Path is blank or points to a directory. |
| `MISSING_IMAGE` | `image_inference` | Image file does not exist. |
| `UNSUPPORTED_FORMAT` | `image_inference` | Extension not in `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`. |
| `CORRUPT_IMAGE` | `image_inference` | File cannot be decoded by Pillow. |
| `MODEL_LOAD_ERROR` | `image_inference` | Failed to load/download `openai/clip-vit-base-patch32`. |
| `MISSING_DEPENDENCY` | `image_inference` | `torch`, `transformers`, or `pillow` missing. |
| `INFERENCE_ERROR` / `IMAGE_INFERENCE_ERROR` | `image_inference` | Unexpected CLIP runtime error. |
| `TEXT_MODEL_ERROR` | `text_inference` | Existing text pipeline threw an exception. |
| `TAXONOMY_LOAD_ERROR` | `initialization` | Failed to read `data/issue_taxonomy.csv`. |

---

## 4. Verified Request & Response Examples

*(Captured directly from running `FULL_CODE_work.ai_engine.predict_feedback` in the project `.venv`.)*

### Example A — Text-Only Request & Successful Response

**Call:**
```python
predict_feedback(
    text="The freezer is not working. All frozen products are melting.",
    metadata={"feedback_id": "FB-1001", "channel": "in_app", "store_id": "ST-KXEU6", "rating": 1.0},
)
```

**Actual output:**
```json
{
  "success": true,
  "feedback_id": "FB-1001",
  "input_type": "text_only",
  "store_resolution": {
    "resolved_store_id": "ST-KXEU6",
    "store_resolution_source": "metadata",
    "store_name": "Saffron Market RS Puram",
    "region": "South"
  },
  "text_prediction": {
    "issue_type_id": "IT10",
    "category": "Refrigeration / cold-chain failure",
    "severity": "high",
    "department": "Store Ops",
    "actionable": 0,
    "confidence": 0.85,
    "confidence_is_calibrated": true,
    "safety_flag": true,
    "escalate": true,
    "escalation_reason": "safety_policy",
    "clean_text": "the freezer is not working all frozen products are melting",
    "sentiment": {
      "label": "negative",
      "polarity_score": -0.45,
      "intensity": 0.2925,
      "urgency": "medium"
    },
    "priority": "P0",
    "sla_hours": 4,
    "recommended_action": "Inspect freezer/chiller compressor & temperature logs immediately; quarantine thawed dairy/frozen stock and call AMC."
  },
  "image_prediction": null,
  "final_prediction": {
    "issue_type_id": "IT10",
    "category": "Refrigeration / cold-chain failure",
    "severity": "high",
    "severity_basis": "text_model_with_taxonomy_policy_floor",
    "department": "Store Ops",
    "actionable": 0,
    "priority": "P0",
    "sla_hours": 4,
    "safety_flag": true,
    "escalate": true,
    "decision_source": "text_only",
    "recommended_action": "Inspect freezer/chiller compressor & temperature logs immediately; quarantine thawed dairy/frozen stock and call AMC."
  },
  "review_required": false,
  "review_reason": null,
  "processing_status": "completed",
  "warnings": [],
  "error": null
}
```

### Example B — Image-Only Request & Response *(synthetic solid-green PNG used for smoke testing only)*

**Call:**
```python
predict_feedback(
    image_path="tmp/uploaded_image.png",
    metadata={"feedback_id": "FB-1002"},
)
```

**Actual output (from synthetic `smoke_test.png`):**
```json
{
  "success": true,
  "feedback_id": "FB-1002",
  "input_type": "image_only",
  "store_resolution": null,
  "text_prediction": null,
  "image_prediction": {
    "filename": "smoke_test.png",
    "model_name": "openai/clip-vit-base-patch32",
    "device": "cpu",
    "visual_category": "Fresh vegetables",
    "category": "Fresh vegetables",
    "mapped_issue_type_id": "NI01",
    "mapped_category": "Praise / compliment",
    "mapped_department": "None (not actionable)",
    "relative_score": 0.3651,
    "raw_logit": 23.3635,
    "score_margin": 0.1191,
    "score_is_calibrated_probability": false,
    "top_predictions": [
      {
        "visual_category": "Fresh vegetables",
        "mapped_issue_type_id": "NI01",
        "mapped_category": "Praise / compliment",
        "mapped_department": "None (not actionable)",
        "relative_score": 0.3651,
        "raw_logit": 23.3635,
        "is_out_of_domain": false
      },
      {
        "visual_category": "Unrelated or non-supermarket image",
        "mapped_issue_type_id": null,
        "mapped_category": null,
        "mapped_department": null,
        "relative_score": 0.246,
        "raw_logit": 22.9689,
        "is_out_of_domain": true
      },
      {
        "visual_category": "Broken refrigerator",
        "mapped_issue_type_id": "IT10",
        "mapped_category": "Refrigeration / cold-chain failure",
        "mapped_department": "Store Ops",
        "relative_score": 0.1636,
        "raw_logit": 22.5607,
        "is_out_of_domain": false
      }
    ],
    "is_out_of_domain": false,
    "is_rejected": false,
    "review_required": false,
    "review_reason": null,
    "visual_caveat": null,
    "score_disclaimer": "CLIP softmax scores are relative ranking scores across the candidate visual prompts (summing to 1.0) and are NOT calibrated confidence probabilities. Image predictions alone cannot conclusively confirm food safety, internal refrigeration temperatures, or operational root causes.",
    "thresholds": {
      "min_relative_score": 0.35,
      "min_score_margin": 0.1,
      "min_raw_logit": 20.0
    }
  },
  "final_prediction": {
    "issue_type_id": "NI01",
    "category": "Praise / compliment",
    "severity": "low",
    "severity_basis": "taxonomy_policy_floor_only_image_cannot_assess_severity",
    "department": "None (not actionable)",
    "actionable": 0,
    "priority": "NONE",
    "sla_hours": null,
    "safety_flag": false,
    "escalate": false,
    "decision_source": "image_only_clip_mapped",
    "recommended_action": "No operational action required from visual check alone; retain for monitoring."
  },
  "review_required": false,
  "review_reason": null,
  "processing_status": "completed",
  "warnings": [],
  "error": null
}
```

### Example C — Text + Image Request Requiring Human Review *(modality disagreement; synthetic PNG)*

**Call:**
```python
predict_feedback(
    text="Long billing queue at checkout counter, only two tills open.",
    image_path="tmp/uploaded_image.png",
    metadata={"feedback_id": "FB-1003", "channel": "online_review", "rating": 2.0},
)
```

**Actual output:**
```json
{
  "success": true,
  "feedback_id": "FB-1003",
  "input_type": "text_image",
  "store_resolution": {
    "resolved_store_id": null,
    "store_resolution_source": "unknown",
    "store_name": null,
    "region": null
  },
  "text_prediction": {
    "issue_type_id": "IT01",
    "category": "Long checkout queue / slow billing",
    "severity": "low",
    "department": "Store Ops",
    "actionable": 1,
    "confidence": 0.977,
    "confidence_is_calibrated": true,
    "safety_flag": false,
    "escalate": false,
    "escalation_reason": "none",
    "clean_text": "long billing queue at checkout counter only two tills open",
    "sentiment": {
      "label": "negative",
      "polarity_score": -0.225,
      "intensity": 0.1463,
      "urgency": "low"
    },
    "priority": "P2",
    "sla_hours": 168,
    "recommended_action": "Open additional billing tills during peak hours; inspect POS scanner latency and deploy floor staff to queue-bust."
  },
  "image_prediction": {
    "filename": "smoke_test.png",
    "model_name": "openai/clip-vit-base-patch32",
    "device": "cpu",
    "visual_category": "Fresh vegetables",
    "mapped_issue_type_id": "NI01",
    "relative_score": 0.3651,
    "raw_logit": 23.3635,
    "score_margin": 0.1191,
    "score_is_calibrated_probability": false,
    "is_rejected": false,
    "review_required": false
  },
  "final_prediction": {
    "issue_type_id": "IT01",
    "category": "Long checkout queue / slow billing",
    "severity": "low",
    "severity_basis": "text_model_with_taxonomy_policy_floor",
    "department": "Store Ops",
    "actionable": 1,
    "priority": "P2",
    "sla_hours": 168,
    "safety_flag": false,
    "escalate": false,
    "decision_source": "text_primary_modality_disagreement",
    "recommended_action": "Open additional billing tills during peak hours; inspect POS scanner latency and deploy floor staff to queue-bust."
  },
  "review_required": true,
  "review_reason": "modality_disagreement (text=IT01 vs image=NI01)",
  "processing_status": "review_required",
  "warnings": [],
  "error": null
}
```
*(In the actual JSON response, `image_prediction` also includes `top_predictions`, `category`, `mapped_category`, `mapped_department`, `is_out_of_domain`, `review_reason`, `visual_caveat`, `score_disclaimer`, and `thresholds` as shown in Example B.)*

### Example D — Error Response

**Call:**
```python
predict_feedback()
```

**Actual output:**
```json
{
  "success": false,
  "feedback_id": null,
  "input_type": "none",
  "store_resolution": null,
  "text_prediction": null,
  "image_prediction": null,
  "final_prediction": null,
  "review_required": false,
  "review_reason": null,
  "processing_status": "failed",
  "warnings": [],
  "error": {
    "code": "MISSING_INPUT",
    "message": "Provide at least one of 'text' (non-empty string) or 'image_path'.",
    "stage": "input_validation"
  }
}
```
