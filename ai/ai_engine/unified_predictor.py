"""Unified multimodal AI prediction facade for StorePulse (RT-05).

Provides a single, clean, JSON-serializable entry point for Member 2 (Backend):

    from FULL_CODE_work.ai_engine.unified_predictor import predict_feedback

Supports:
  - Text-only feedback (delegates to the existing FULL_CODE_work/pipeline.py).
  - Image-only feedback (uses the modular CLIPImageClassifier).
  - Text + image feedback (runs both independently and applies a transparent,
    conservative fusion strategy that never silently overrides a strong text
    prediction and flags disagreements or low confidence for human review).

Does NOT perform database, Supabase, or HTTP server operations.
Does NOT modify existing text models, taxonomy, or department routing rules.
"""

from __future__ import annotations

import math
import sys
import threading
from pathlib import Path
from typing import Any

import pandas as pd

AI_ENGINE_DIR = Path(__file__).resolve().parent
WORK_DIR = AI_ENGINE_DIR.parent
ROOT_DIR = WORK_DIR.parent

for _p in (str(WORK_DIR), str(AI_ENGINE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from department_router import COMPLIANCE_ISSUES, SAFETY_ISSUES, load_router  # noqa: E402
from pipeline import predict_feedback as _text_predict_feedback  # noqa: E402
from recommendations import ACTION_PLAYBOOKS, assign_priority  # noqa: E402

if __package__:
    from .image_classifier import (  # noqa: E402
        CLIPImageClassifier,
        ImageClassifierConfig,
        ImageClassifierError,
        classify_image_file,
    )
else:
    from image_classifier import (  # noqa: E402
        CLIPImageClassifier,
        ImageClassifierConfig,
        ImageClassifierError,
        classify_image_file,
    )

TAXONOMY_PATH = (WORK_DIR / "data" if (WORK_DIR / "data").is_dir() else ROOT_DIR / "data") / "issue_taxonomy.csv"
NON_ISSUE_IDS = frozenset({"NI01", "NI02", "NI03"})
DEFAULT_TEXT_REVIEW_THRESHOLD = 0.55

_TAX_LOCK = threading.Lock()
_TAX_CACHE: dict[str, dict[str, Any]] | None = None


def _get_taxonomy_lookup(taxonomy_path: Path = TAXONOMY_PATH) -> dict[str, dict[str, Any]]:
    """Lazy-load official taxonomy details (issue_type, department, severity floor)."""
    global _TAX_CACHE
    with _TAX_LOCK:
        if _TAX_CACHE is not None and taxonomy_path == TAXONOMY_PATH:
            return _TAX_CACHE
        router = load_router(taxonomy_path)
        tax_df = pd.read_csv(taxonomy_path)
        tax_df.columns = [c.strip() for c in tax_df.columns]
        lookup: dict[str, dict[str, Any]] = {}
        for row in tax_df.itertuples(index=False):
            issue_id = str(row.issue_type_id).strip()
            floor = getattr(row, "policy_severity_floor", "low")
            floor_str = "low" if pd.isna(floor) or not str(floor).strip() else str(floor).strip().lower()
            act_val = getattr(row, "is_actionable_category", 1)
            lookup[issue_id] = {
                "issue_type": router.get(issue_id, {}).get("issue_type", str(row.issue_type)),
                "department": router.get(issue_id, {}).get("department", str(row.owner_function)),
                "policy_severity_floor": floor_str,
                "is_actionable_category": int(0 if pd.isna(act_val) else act_val),
            }
        if taxonomy_path == TAXONOMY_PATH:
            _TAX_CACHE = lookup
        return lookup


def _sanitize_for_json(value: Any) -> Any:
    """Convert nested values to strictly JSON-serializable Python primitives."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize_for_json(v) for v in value]
    # Handle numpy/pandas scalar types without hard-importing numpy here.
    if hasattr(value, "item"):
        try:
            return _sanitize_for_json(value.item())
        except Exception:  # noqa: BLE001
            return str(value)
    return str(value)


def _format_text_prediction(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize existing pipeline.predict_feedback() output for the unified contract."""
    cls_info = raw.get("classification", {})
    flags = raw.get("flags", {})
    rec = raw.get("recommendation", {})
    return {
        "issue_type_id": cls_info.get("issue_type_id"),
        "category": cls_info.get("issue_type"),
        "severity": cls_info.get("severity"),
        "department": cls_info.get("department"),
        "actionable": cls_info.get("actionable"),
        "confidence": cls_info.get("confidence"),
        "confidence_is_calibrated": True,
        "safety_flag": bool(flags.get("safety_flag", False)),
        "escalate": bool(flags.get("escalate", False)),
        "escalation_reason": flags.get("escalation_reason"),
        "clean_text": raw.get("clean_text"),
        "sentiment": raw.get("sentiment"),
        "priority": rec.get("priority"),
        "sla_hours": rec.get("sla_hours"),
        "recommended_action": rec.get("recommended_action"),
    }


def _build_image_only_final(
    img_pred: dict[str, Any],
    tax_lookup: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any] | None, list[str]]:
    """Build final_prediction from an image-only CLIP result without inventing fields."""
    reasons: list[str] = []
    if img_pred.get("review_reason"):
        reasons.append(str(img_pred["review_reason"]))

    # Do not emit an operational issue assignment for out-of-domain or rejected images.
    if img_pred.get("is_out_of_domain") or img_pred.get("is_rejected"):
        return None, reasons

    issue_id = img_pred.get("mapped_issue_type_id")
    if not issue_id or issue_id not in tax_lookup:
        reasons.append("image_category_unmapped")
        return None, reasons

    tax_info = tax_lookup[issue_id]
    severity = tax_info["policy_severity_floor"]
    actionable = 0 if issue_id in NON_ISSUE_IDS else tax_info["is_actionable_category"]
    safety_flag = issue_id in SAFETY_ISSUES
    is_urgent = safety_flag or issue_id in COMPLIANCE_ISSUES or severity in {"high", "critical"}
    escalate = bool(is_urgent and actionable == 1)

    if actionable == 0 and not is_urgent:
        priority: str | None = "NONE"
        sla_hours: int | None = None
        action_text = "No operational action required from visual check alone; retain for monitoring."
    else:
        priority, sla_hours = assign_priority(issue_id, severity)
        action_text = ACTION_PLAYBOOKS.get(
            issue_id,
            "Verify visual report manually at store level before closing.",
        )

    final = {
        "issue_type_id": issue_id,
        "category": tax_info["issue_type"],
        "severity": severity,
        "severity_basis": "taxonomy_policy_floor_only_image_cannot_assess_severity",
        "department": tax_info["department"],
        "actionable": actionable,
        "priority": priority,
        "sla_hours": sla_hours,
        "safety_flag": safety_flag,
        "escalate": escalate,
        "decision_source": "image_only_clip_mapped",
        "recommended_action": action_text,
    }
    return final, reasons


def _build_text_final(
    text_pred: dict[str, Any],
    decision_source: str,
) -> dict[str, Any]:
    """Build final_prediction anchored on the existing text AI pipeline."""
    return {
        "issue_type_id": text_pred.get("issue_type_id"),
        "category": text_pred.get("category"),
        "severity": text_pred.get("severity"),
        "severity_basis": "text_model_with_taxonomy_policy_floor",
        "department": text_pred.get("department"),
        "actionable": text_pred.get("actionable"),
        "priority": text_pred.get("priority"),
        "sla_hours": text_pred.get("sla_hours"),
        "safety_flag": bool(text_pred.get("safety_flag", False)),
        "escalate": bool(text_pred.get("escalate", False)),
        "decision_source": decision_source,
        "recommended_action": text_pred.get("recommended_action"),
    }


def _fuse_text_and_image(
    text_pred: dict[str, Any],
    img_pred: dict[str, Any],
    text_review_threshold: float,
) -> tuple[dict[str, Any], bool, str | None]:
    """Combine text and image predictions transparently and conservatively.

    Fusion rules:
      1. Strong text predictions are NEVER silently overridden by CLIP.
      2. Agreement reinforces the text prediction (decision_source='text_and_image_agree').
      3. Disagreement keeps the text prediction as final_prediction and sets
         review_required=True with an explicit explanation.
      4. Low text confidence, rejected/out-of-domain images, or safety/ambiguous
         visual categories also set review_required=True.
    """
    reasons: list[str] = []
    text_id = str(text_pred.get("issue_type_id") or "")
    text_conf = float(text_pred.get("confidence") or 0.0)
    low_text_conf = text_conf < text_review_threshold

    if low_text_conf:
        reasons.append(
            f"low_text_confidence ({text_conf:.3f} < {text_review_threshold:.2f})"
        )

    img_id = img_pred.get("mapped_issue_type_id")
    img_rejected = bool(img_pred.get("is_rejected", False))
    img_ood = bool(img_pred.get("is_out_of_domain", False))

    if img_ood or img_rejected:
        if img_pred.get("review_reason"):
            reasons.append(str(img_pred["review_reason"]))
        decision_source = "text_primary_image_rejected"
    elif img_id and img_id == text_id:
        decision_source = "text_and_image_agree"
        if img_pred.get("review_reason"):
            reasons.append(str(img_pred["review_reason"]))
    else:
        # Text and image map to different taxonomy issue types.
        reasons.append(
            f"modality_disagreement (text={text_id} vs image={img_id or 'unmapped'})"
        )
        if img_pred.get("review_reason"):
            reasons.append(str(img_pred["review_reason"]))
        if low_text_conf:
            decision_source = "text_primary_low_conf_and_disagreement"
        else:
            decision_source = "text_primary_modality_disagreement"

    final = _build_text_final(text_pred, decision_source=decision_source)
    review_required = len(reasons) > 0
    review_reason = "; ".join(reasons) if reasons else None
    return final, review_required, review_reason


def _error_response(
    *,
    feedback_id: str | None,
    input_type: str,
    code: str,
    message: str,
    stage: str,
    text_prediction: dict[str, Any] | None = None,
    image_prediction: dict[str, Any] | None = None,
    store_resolution: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return _sanitize_for_json(
        {
            "success": False,
            "feedback_id": feedback_id,
            "input_type": input_type,
            "store_resolution": store_resolution,
            "text_prediction": text_prediction,
            "image_prediction": image_prediction,
            "final_prediction": None,
            "review_required": False,
            "review_reason": None,
            "processing_status": "failed",
            "warnings": warnings or [],
            "error": {
                "code": code,
                "message": message,
                "stage": stage,
            },
        }
    )


def predict_feedback(
    text: str | None = None,
    image_path: str | Path | None = None,
    metadata: dict[str, Any] | None = None,
    *,
    text_review_threshold: float = DEFAULT_TEXT_REVIEW_THRESHOLD,
    image_config: ImageClassifierConfig | None = None,
    image_classifier: CLIPImageClassifier | None = None,
) -> dict[str, Any]:
    """Run unified StorePulse AI inference for text, image, or text + image.

    Args:
        text: Optional customer/staff feedback text.
        image_path: Optional local file path to an uploaded image (temporary path
            managed by the backend; never stored inside the AI directory).
        metadata: Optional dict with keys such as ``feedback_id``, ``channel``,
            ``store_id``, ``rating``, ``created_at``.
        text_review_threshold: Calibrated confidence threshold below which text
            predictions are flagged for human review (default: 0.55).
        image_config: Optional ``ImageClassifierConfig`` to override CLIP
            rejection/review thresholds.
        image_classifier: Optional pre-built ``CLIPImageClassifier`` instance
            (useful for custom configuration or unit testing).

    Returns:
        Strictly JSON-serializable standardized prediction dict.
    """
    meta = dict(metadata) if metadata else {}
    feedback_id_raw = meta.get("feedback_id")
    feedback_id = str(feedback_id_raw) if feedback_id_raw is not None and str(feedback_id_raw).strip() else None

    has_text = isinstance(text, str) and bool(text.strip())
    if text is not None and not isinstance(text, str):
        return _error_response(
            feedback_id=feedback_id,
            input_type="none",
            code="INVALID_TEXT_TYPE",
            message="text must be a string or None.",
            stage="input_validation",
        )

    has_image = image_path is not None and bool(str(image_path).strip())

    if has_text and has_image:
        input_type = "text_image"
    elif has_text:
        input_type = "text_only"
    elif has_image:
        input_type = "image_only"
    else:
        return _error_response(
            feedback_id=feedback_id,
            input_type="none",
            code="MISSING_INPUT",
            message="Provide at least one of 'text' (non-empty string) or 'image_path'.",
            stage="input_validation",
        )

    try:
        tax_lookup = _get_taxonomy_lookup()
    except Exception as exc:  # noqa: BLE001
        return _error_response(
            feedback_id=feedback_id,
            input_type=input_type,
            code="TAXONOMY_LOAD_ERROR",
            message=f"Failed to load issue taxonomy: {exc}",
            stage="initialization",
        )

    warnings: list[str] = []
    store_resolution: dict[str, Any] | None = None
    text_pred: dict[str, Any] | None = None
    text_error: tuple[str, str] | None = None
    img_pred: dict[str, Any] | None = None
    img_error: tuple[str, str] | None = None

    # 1. Run text AI pipeline if text was provided.
    if has_text:
        try:
            raw_text = _text_predict_feedback(text=text, metadata=meta)  # type: ignore[arg-type]
            text_pred = _format_text_prediction(raw_text)
            store_resolution = {
                "resolved_store_id": raw_text.get("resolved_store_id"),
                "store_resolution_source": raw_text.get("store_resolution_source"),
                "store_name": raw_text.get("store_name"),
                "region": raw_text.get("region"),
            }
        except Exception as exc:  # noqa: BLE001
            text_error = ("TEXT_MODEL_ERROR", f"Text pipeline inference failed: {exc}")

    # 2. Run CLIP image classifier if image_path was provided.
    if has_image:
        try:
            if image_classifier is not None:
                img_pred = image_classifier.classify_path(
                    image_path, taxonomy_lookup=tax_lookup  # type: ignore[arg-type]
                )
            else:
                img_pred = classify_image_file(
                    image_path,  # type: ignore[arg-type]
                    taxonomy_lookup=tax_lookup,
                    config=image_config,
                )
        except ImageClassifierError as exc:
            img_error = (exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            img_error = ("IMAGE_INFERENCE_ERROR", f"Unexpected image inference error: {exc}")

    # 3. Combine outputs per input case.
    if input_type == "text_only":
        if text_pred is None:
            code, msg = text_error or ("TEXT_MODEL_ERROR", "Text prediction failed.")
            return _error_response(
                feedback_id=feedback_id,
                input_type=input_type,
                code=code,
                message=msg,
                stage="text_inference",
            )
        final = _build_text_final(text_pred, decision_source="text_only")
        conf = float(text_pred.get("confidence") or 0.0)
        review_required = conf < text_review_threshold
        review_reason = (
            f"low_text_confidence ({conf:.3f} < {text_review_threshold:.2f})"
            if review_required
            else None
        )
        status = "review_required" if review_required else "completed"

    elif input_type == "image_only":
        if img_pred is None:
            code, msg = img_error or ("IMAGE_INFERENCE_ERROR", "Image prediction failed.")
            return _error_response(
                feedback_id=feedback_id,
                input_type=input_type,
                code=code,
                message=msg,
                stage="image_inference",
            )
        final, img_reasons = _build_image_only_final(img_pred, tax_lookup)
        review_required = bool(img_pred.get("review_required", False)) or len(img_reasons) > 0
        review_reason = "; ".join(dict.fromkeys(img_reasons)) if img_reasons else None
        status = "review_required" if review_required else "completed"

    else:  # text_image
        if text_pred is None and img_pred is None:
            code, msg = text_error or img_error or ("INFERENCE_ERROR", "Both text and image inference failed.")
            if img_error:
                warnings.append(f"image_error ({img_error[0]}): {img_error[1]}")
            return _error_response(
                feedback_id=feedback_id,
                input_type=input_type,
                code=code,
                message=msg,
                stage="multimodal_inference",
                warnings=warnings,
            )

        if text_pred is not None and img_pred is not None:
            final, review_required, review_reason = _fuse_text_and_image(
                text_pred, img_pred, text_review_threshold=text_review_threshold
            )
            status = "review_required" if review_required else "completed"
        elif text_pred is not None and img_pred is None:
            # Graceful degradation: preserve text result, warn backend about image failure.
            code, msg = img_error or ("IMAGE_INFERENCE_ERROR", "Image inference failed.")
            warnings.append(f"image_error ({code}): {msg}")
            final = _build_text_final(text_pred, decision_source="text_primary_image_error")
            reasons = [f"image_processing_failed ({code})"]
            conf = float(text_pred.get("confidence") or 0.0)
            if conf < text_review_threshold:
                reasons.append(f"low_text_confidence ({conf:.3f} < {text_review_threshold:.2f})")
            review_required = True
            review_reason = "; ".join(reasons)
            status = "completed_with_warnings"
        else:
            # Graceful degradation: text failed, fall back to image-only result with warning.
            code, msg = text_error or ("TEXT_MODEL_ERROR", "Text inference failed.")
            warnings.append(f"text_error ({code}): {msg}")
            final, img_reasons = _build_image_only_final(img_pred, tax_lookup)  # type: ignore[arg-type]
            reasons = [f"text_processing_failed ({code})", *img_reasons]
            review_required = True
            review_reason = "; ".join(dict.fromkeys(reasons))
            status = "completed_with_warnings"

    return _sanitize_for_json(
        {
            "success": True,
            "feedback_id": feedback_id,
            "input_type": input_type,
            "store_resolution": store_resolution,
            "text_prediction": text_pred,
            "image_prediction": img_pred,
            "final_prediction": final,
            "review_required": review_required,
            "review_reason": review_reason,
            "processing_status": status,
            "warnings": warnings,
            "error": None,
        }
    )
