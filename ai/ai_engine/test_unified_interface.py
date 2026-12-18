"""Comprehensive tests for StorePulse unified AI prediction interface.

Covers all 11 required scenarios, clearly distinguishing REAL model tests
(existing joblib text models + pretrained openai/clip-vit-base-patch32) from
MOCKED tests (used strictly to isolate failure/edge paths).

NOTE ON IMAGES:
    No real supermarket photos exist in this repository. Real-CLIP tests in
    this suite create temporary synthetic solid-color images solely to verify
    pipeline execution, schema, and error handling—NOT real-world visual accuracy.

Run from the nested project root:
    ..\\venv\\Scripts\\python.exe .\\FULL_CODE_work\\ai_engine\\test_unified_interface.py
    (or with .venv activated: python .\\FULL_CODE_work\\ai_engine\\test_unified_interface.py)
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

AI_ENGINE_DIR = Path(__file__).resolve().parent
WORK_DIR = AI_ENGINE_DIR.parent
ROOT_DIR = WORK_DIR.parent

for _p in (str(ROOT_DIR), str(WORK_DIR), str(AI_ENGINE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ai.ai_engine import (  # noqa: E402
    CLIPImageClassifier,
    ImageClassifierConfig,
    ImageClassifierError,
    predict_feedback,
)


def _fake_image_result(
    *,
    visual_category: str,
    mapped_issue_type_id: str | None,
    mapped_category: str | None,
    mapped_department: str | None,
    relative_score: float = 0.72,
    raw_logit: float = 25.0,
    score_margin: float = 0.45,
    is_out_of_domain: bool = False,
    is_rejected: bool = False,
    review_required: bool = False,
    review_reason: str | None = None,
) -> dict:
    return {
        "filename": "mock_image.jpg",
        "model_name": "openai/clip-vit-base-patch32",
        "device": "cpu",
        "visual_category": visual_category,
        "category": visual_category,
        "mapped_issue_type_id": mapped_issue_type_id,
        "mapped_category": mapped_category,
        "mapped_department": mapped_department,
        "relative_score": relative_score,
        "raw_logit": raw_logit,
        "score_margin": score_margin,
        "score_is_calibrated_probability": False,
        "top_predictions": [
            {
                "visual_category": visual_category,
                "mapped_issue_type_id": mapped_issue_type_id,
                "mapped_category": mapped_category,
                "mapped_department": mapped_department,
                "relative_score": relative_score,
                "raw_logit": raw_logit,
                "is_out_of_domain": is_out_of_domain,
            }
        ],
        "is_out_of_domain": is_out_of_domain,
        "is_rejected": is_rejected,
        "review_required": review_required,
        "review_reason": review_reason,
        "visual_caveat": None,
        "score_disclaimer": "Mocked disclaimer for unit test.",
        "thresholds": {
            "min_relative_score": 0.35,
            "min_score_margin": 0.10,
            "min_raw_logit": 20.0,
        },
    }


class TestUnifiedAIPredictor(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmpdir.name)

        # Synthetic test fixtures (NOT real supermarket photos).
        cls.valid_png = cls.tmp / "synthetic_green.png"
        Image.new("RGB", (224, 224), color=(34, 139, 34)).save(cls.valid_png)

        cls.corrupt_jpg = cls.tmp / "corrupt.jpg"
        cls.corrupt_jpg.write_text("not an image payload", encoding="utf-8")

        cls.unsupported_txt = cls.tmp / "notes.txt"
        cls.unsupported_txt.write_text("plain text file", encoding="utf-8")

        cls.shared_clip = CLIPImageClassifier()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def _assert_contract_keys(self, result: dict) -> None:
        expected = {
            "success",
            "feedback_id",
            "input_type",
            "store_resolution",
            "text_prediction",
            "image_prediction",
            "final_prediction",
            "review_required",
            "review_reason",
            "processing_status",
            "warnings",
            "error",
        }
        self.assertEqual(set(result.keys()), expected)
        # Strict JSON serializability check (allow_nan=False rejects NaN/Inf).
        encoded = json.dumps(result, allow_nan=False)
        self.assertIsInstance(encoded, str)

    # 1. Text-only prediction [REAL MODEL]
    def test_01_text_only_real_model(self) -> None:
        res = predict_feedback(
            text="The freezer is not working. All frozen products are melting.",
            metadata={
                "feedback_id": "TEST-TXT-001",
                "channel": "in_app",
                "store_id": "ST-KXEU6",
                "rating": 1.0,
            },
        )
        self._assert_contract_keys(res)
        self.assertTrue(res["success"])
        self.assertEqual(res["feedback_id"], "TEST-TXT-001")
        self.assertEqual(res["input_type"], "text_only")
        self.assertIsNotNone(res["text_prediction"])
        self.assertIsNone(res["image_prediction"])
        self.assertEqual(res["final_prediction"]["issue_type_id"], "IT10")
        self.assertEqual(res["final_prediction"]["department"], "Store Ops")
        self.assertIn(res["final_prediction"]["severity"], {"high", "critical"})
        self.assertTrue(res["final_prediction"]["safety_flag"])
        self.assertTrue(res["final_prediction"]["escalate"])
        self.assertEqual(res["final_prediction"]["priority"], "P0")
        self.assertEqual(res["final_prediction"]["decision_source"], "text_only")

    # 2. Image-only prediction [REAL CLIP MODEL, synthetic image]
    def test_02_image_only_real_clip(self) -> None:
        res = predict_feedback(
            image_path=self.valid_png,
            metadata={"feedback_id": "TEST-IMG-001"},
            image_classifier=self.shared_clip,
        )
        self._assert_contract_keys(res)
        self.assertTrue(res["success"])
        self.assertEqual(res["input_type"], "image_only")
        self.assertIsNone(res["text_prediction"])
        img = res["image_prediction"]
        self.assertIsNotNone(img)
        self.assertEqual(img["model_name"], "openai/clip-vit-base-patch32")
        self.assertEqual(img["device"], "cpu")
        self.assertFalse(img["score_is_calibrated_probability"])
        self.assertEqual(len(img["top_predictions"]), 3)
        self.assertIn(
            res["processing_status"], {"completed", "review_required"}
        )

    # 3. Text + image prediction [REAL TEXT MODEL + REAL CLIP MODEL, synthetic image]
    def test_03_text_and_image_real_models(self) -> None:
        res = predict_feedback(
            text="Very long checkout queue at billing counter, only two tills open.",
            image_path=self.valid_png,
            metadata={
                "feedback_id": "TEST-MM-001",
                "channel": "online_review",
                "rating": 2.0,
            },
            image_classifier=self.shared_clip,
        )
        self._assert_contract_keys(res)
        self.assertTrue(res["success"])
        self.assertEqual(res["input_type"], "text_image")
        self.assertIsNotNone(res["text_prediction"])
        self.assertIsNotNone(res["image_prediction"])
        self.assertEqual(res["final_prediction"]["issue_type_id"], "IT01")
        self.assertEqual(res["final_prediction"]["department"], "Store Ops")
        # Strong text prediction must NOT be silently overridden by CLIP.
        self.assertNotEqual(res["final_prediction"]["decision_source"], "image_only_clip_mapped")

    # 4. Missing text and image [VALIDATION]
    def test_04_missing_text_and_image(self) -> None:
        res = predict_feedback(text="   ", image_path=None, metadata={"feedback_id": "TEST-EMPTY"})
        self._assert_contract_keys(res)
        self.assertFalse(res["success"])
        self.assertEqual(res["input_type"], "none")
        self.assertEqual(res["processing_status"], "failed")
        self.assertEqual(res["error"]["code"], "MISSING_INPUT")
        self.assertIsNone(res["final_prediction"])

    # 5. Invalid / missing image path [REAL VALIDATION]
    def test_05_invalid_image_path(self) -> None:
        res = predict_feedback(image_path=self.tmp / "does_not_exist.jpg")
        self._assert_contract_keys(res)
        self.assertFalse(res["success"])
        self.assertEqual(res["input_type"], "image_only")
        self.assertEqual(res["error"]["code"], "MISSING_IMAGE")

        res_dir = predict_feedback(image_path=self.tmp)
        self._assert_contract_keys(res_dir)
        self.assertFalse(res_dir["success"])
        self.assertEqual(res_dir["error"]["code"], "INVALID_PATH")

    # 6. Corrupt image [REAL PILLOW VALIDATION]
    def test_06_corrupt_image(self) -> None:
        res = predict_feedback(image_path=self.corrupt_jpg, image_classifier=self.shared_clip)
        self._assert_contract_keys(res)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"]["code"], "CORRUPT_IMAGE")

    # 7. Unsupported image format [REAL VALIDATION]
    def test_07_unsupported_image_format(self) -> None:
        res = predict_feedback(image_path=self.unsupported_txt, image_classifier=self.shared_clip)
        self._assert_contract_keys(res)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"]["code"], "UNSUPPORTED_FORMAT")

    # 8. Model-loading failure [MOCKED]
    def test_08_model_loading_failure_mocked(self) -> None:
        failing_clf = CLIPImageClassifier(
            config=ImageClassifierConfig(model_name="invalid/does-not-exist-clip-model")
        )
        with patch.object(
            CLIPImageClassifier,
            "_load_model",
            side_effect=ImageClassifierError("MODEL_LOAD_ERROR", "Simulated HF Hub failure"),
        ):
            res_img = predict_feedback(image_path=self.valid_png, image_classifier=failing_clf)
        self._assert_contract_keys(res_img)
        self.assertFalse(res_img["success"])
        self.assertEqual(res_img["error"]["code"], "MODEL_LOAD_ERROR")
        self.assertEqual(res_img["processing_status"], "failed")

        # Graceful degradation when text succeeds and CLIP load fails.
        with patch.object(
            CLIPImageClassifier,
            "_load_model",
            side_effect=ImageClassifierError("MODEL_LOAD_ERROR", "Simulated HF Hub failure"),
        ):
            res_mm = predict_feedback(
                text="Toor dal is out of stock and shelves are empty.",
                image_path=self.valid_png,
                image_classifier=failing_clf,
            )
        self._assert_contract_keys(res_mm)
        self.assertTrue(res_mm["success"])
        self.assertEqual(res_mm["processing_status"], "completed_with_warnings")
        self.assertTrue(res_mm["review_required"])
        self.assertEqual(res_mm["final_prediction"]["issue_type_id"], "IT14")
        self.assertEqual(len(res_mm["warnings"]), 1)

    # 9. Low-confidence prediction [MOCKED threshold/confidence]
    def test_09_low_confidence_review_flag_mocked(self) -> None:
        # Force text review by setting an unreachable threshold against real text model.
        res_txt = predict_feedback(
            text="The store was okay today.",
            text_review_threshold=0.9999,
        )
        self._assert_contract_keys(res_txt)
        self.assertTrue(res_txt["success"])
        self.assertTrue(res_txt["review_required"])
        self.assertEqual(res_txt["processing_status"], "review_required")
        self.assertIn("low_text_confidence", res_txt["review_reason"])

        # Mocked low-confidence image-only result must be rejected (no final operational assignment).
        low_img = _fake_image_result(
            visual_category="Empty supermarket shelves",
            mapped_issue_type_id="IT14",
            mapped_category="Out of stock / empty shelves",
            mapped_department="Supply Chain",
            relative_score=0.22,
            raw_logit=17.5,
            score_margin=0.03,
            is_rejected=True,
            review_required=True,
            review_reason="weak_image_text_similarity; low_relative_score; ambiguous_top_categories",
        )
        with patch.object(CLIPImageClassifier, "classify_path", return_value=low_img):
            res_img = predict_feedback(image_path=self.valid_png, image_classifier=self.shared_clip)
        self._assert_contract_keys(res_img)
        self.assertTrue(res_img["success"])
        self.assertTrue(res_img["review_required"])
        self.assertIsNone(res_img["final_prediction"])
        self.assertEqual(res_img["processing_status"], "review_required")

    # 10. Text/image disagreement & agreement [REAL TEXT + MOCKED IMAGE]
    def test_10_text_image_disagreement_and_agreement_mocked(self) -> None:
        # Disagreement: text says IT14 (empty shelves), image says IT01 (checkout queue).
        disagree_img = _fake_image_result(
            visual_category="Crowded checkout counter",
            mapped_issue_type_id="IT01",
            mapped_category="Long checkout queue / slow billing",
            mapped_department="Store Ops",
            relative_score=0.81,
            raw_logit=27.2,
            score_margin=0.55,
        )
        with patch.object(CLIPImageClassifier, "classify_path", return_value=disagree_img):
            res_dis = predict_feedback(
                text="Toor dal is completely out of stock, empty shelves everywhere.",
                image_path=self.valid_png,
                image_classifier=self.shared_clip,
            )
        self._assert_contract_keys(res_dis)
        self.assertTrue(res_dis["success"])
        self.assertEqual(res_dis["final_prediction"]["issue_type_id"], "IT14")
        self.assertEqual(res_dis["final_prediction"]["decision_source"], "text_primary_modality_disagreement")
        self.assertTrue(res_dis["review_required"])
        self.assertIn("modality_disagreement", res_dis["review_reason"])

        # Agreement: text says IT14, image says IT14.
        agree_img = _fake_image_result(
            visual_category="Empty supermarket shelves",
            mapped_issue_type_id="IT14",
            mapped_category="Out of stock / empty shelves",
            mapped_department="Supply Chain",
            relative_score=0.84,
            raw_logit=28.1,
            score_margin=0.60,
        )
        with patch.object(CLIPImageClassifier, "classify_path", return_value=agree_img):
            res_agr = predict_feedback(
                text="Toor dal is completely out of stock, empty shelves everywhere.",
                image_path=self.valid_png,
                image_classifier=self.shared_clip,
            )
        self._assert_contract_keys(res_agr)
        self.assertTrue(res_agr["success"])
        self.assertEqual(res_agr["final_prediction"]["issue_type_id"], "IT14")
        self.assertEqual(res_agr["final_prediction"]["decision_source"], "text_and_image_agree")
        self.assertFalse(res_agr["review_required"])
        self.assertEqual(res_agr["processing_status"], "completed")

    # 11. JSON serialization & safety caveat for broken refrigerator [MOCKED IMAGE]
    def test_11_json_serialization_and_safety_caveat(self) -> None:
        fridge_img = _fake_image_result(
            visual_category="Broken refrigerator",
            mapped_issue_type_id="IT10",
            mapped_category="Refrigeration / cold-chain failure",
            mapped_department="Store Ops",
            relative_score=0.78,
            raw_logit=26.4,
            score_margin=0.50,
            review_required=True,
            review_reason="visual_verification_required (Broken refrigerator)",
        )
        with patch.object(CLIPImageClassifier, "classify_path", return_value=fridge_img):
            res = predict_feedback(
                image_path=self.valid_png,
                metadata={"feedback_id": "TEST-SAFE-001"},
                image_classifier=self.shared_clip,
            )
        self._assert_contract_keys(res)
        parsed = json.loads(json.dumps(res, allow_nan=False))
        self.assertEqual(parsed["final_prediction"]["issue_type_id"], "IT10")
        self.assertEqual(parsed["final_prediction"]["severity"], "high")
        self.assertEqual(
            parsed["final_prediction"]["severity_basis"],
            "taxonomy_policy_floor_only_image_cannot_assess_severity",
        )
        self.assertTrue(parsed["review_required"])
        self.assertIn("visual_verification_required", parsed["review_reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
