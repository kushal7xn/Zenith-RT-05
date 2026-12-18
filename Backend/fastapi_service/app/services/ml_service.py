import csv
import importlib.util
import json
import logging
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from app.api.dependencies import APIError

logger = logging.getLogger("fastapi_service.ml")
SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
NON_ISSUE = {"NI01", "NI02", "NI03"}


def _default_confidence(model: Any, inputs: Any) -> Any:
    """Best-class confidence between 0 and 1 for uncalibrated sklearn/mock models."""
    import numpy as np

    if hasattr(model, "predict_proba"):
        return model.predict_proba(inputs).max(axis=1)
    margins = model.decision_function(inputs)
    if margins.ndim == 1:
        p = 1.0 / (1.0 + np.exp(-margins))
        return np.maximum(p, 1.0 - p)
    margins = margins - margins.max(axis=1, keepdims=True)
    exp = np.exp(margins)
    return exp.max(axis=1) / exp.sum(axis=1)


class MLService:
    def __init__(self, engine_dir: Path) -> None:
        self.engine_dir = engine_dir
        self.models_dir = engine_dir / "models"
        local_taxonomy = engine_dir / "data" / "issue_taxonomy.csv"
        self.taxonomy_path = (
            local_taxonomy
            if local_taxonomy.is_file()
            else engine_dir.parent / "data" / "issue_taxonomy.csv"
        )
        self._models: dict[str, Any] | None = None
        self._calibration: dict[str, Any] = {}
        self._preprocessing: ModuleType | None = None
        self._department_router: ModuleType | None = None
        self._predict_mod: ModuleType | None = None
        self._taxonomy_router: dict[str, dict[str, str]] | None = None
        self._severity_floors: dict[str, str] = {}

    def readiness(self) -> dict[str, bool | list[str]]:
        required = {
            "preprocessing.py": self.engine_dir / "preprocessing.py",
            "department_router.py": self.engine_dir / "department_router.py",
            "data/issue_taxonomy.csv": self.taxonomy_path,
            "models/issue.joblib": self.models_dir / "issue.joblib",
            "models/severity.joblib": self.models_dir / "severity.joblib",
            "models/actionable.joblib": self.models_dir / "actionable.joblib",
        }
        missing_assets = [
            label for label, path in required.items() if not path.is_file()
        ]
        if (
            not (self.engine_dir / "predict.py").is_file()
            and not (self.engine_dir / "inference.py").is_file()
        ):
            missing_assets.append("predict.py")
        return {"ready": not missing_assets, "missing_assets": missing_assets}

    def classify_feedback(
        self,
        text: str,
        *,
        channel: str | None = None,
        rating: float | None = None,
    ) -> tuple[dict[str, Any], str]:
        prediction = self.predict(text, channel=channel, rating=rating)
        assert self._preprocessing is not None
        return prediction, self._preprocessing.clean_text(text)

    def predict(
        self,
        text: str,
        *,
        channel: str | None = None,
        rating: float | None = None,
    ) -> dict[str, Any]:
        readiness = self.readiness()
        if not readiness["ready"]:
            raise APIError(
                503,
                "ml_unavailable",
                "The ML model is not ready; required model assets are missing.",
            )

        self._load()
        assert self._models is not None
        assert self._preprocessing is not None
        assert self._department_router is not None
        assert self._taxonomy_router is not None

        import pandas as pd

        frame = pd.DataFrame(
            {
                "text": [text],
                "channel": [channel if channel else "unknown"],
                "rating": [rating],
            }
        )
        prepared = self._preprocessing.prepare(frame)

        issue_model = self._models["issue"]
        severity_model = self._models["severity"]
        actionable_model = self._models["actionable"]

        issue_type_id, issue_confidence = self._predict_one(
            issue_model, prepared, "issue"
        )
        severity_raw, severity_confidence = self._predict_one(
            severity_model, prepared, "severity"
        )
        actionable_raw, _ = self._predict_one(
            actionable_model, prepared, "actionable"
        )

        issue_type_id = str(issue_type_id)
        severity = str(severity_raw).lower()
        actionable_value = int(actionable_raw)

        if issue_type_id not in self._taxonomy_router:
            raise APIError(
                502,
                "ml_output_invalid",
                "The ML model returned an issue category outside the taxonomy.",
            )
        if severity not in {"low", "medium", "high", "critical"}:
            raise APIError(
                502,
                "ml_output_invalid",
                "The ML model returned an unsupported severity.",
            )
        if actionable_value not in {0, 1}:
            raise APIError(
                502,
                "ml_output_invalid",
                "The ML model returned an unsupported actionability value.",
            )

        floor = self._severity_floors.get(issue_type_id, "low")
        if floor in SEVERITY_ORDER:
            severity = max(severity, floor, key=SEVERITY_ORDER.__getitem__)
        if issue_type_id in NON_ISSUE:
            actionable_value = 0

        routed = self._department_router.route(
            pd.DataFrame(
                [{"issue_type_id": issue_type_id, "severity": severity}]
            ),
            self._taxonomy_router,
        ).iloc[0]
        return {
            "issue_type_id": issue_type_id,
            "issue_type": str(routed["issue_type"]),
            "department": str(routed["department"]),
            "severity": severity,
            "actionable": bool(actionable_value),
            "issue_confidence": float(issue_confidence),
            "severity_confidence": float(severity_confidence),
            "confidence": float((issue_confidence + severity_confidence) / 2),
            "safety_flag": bool(routed["safety_flag"]),
            "escalate": bool(routed["escalate"]),
        }

    def _predict_one(
        self, model: Any, prepared: Any, name: str
    ) -> tuple[Any, float]:
        predict_mod = self._predict_mod
        if predict_mod is not None and hasattr(predict_mod, "_model_input"):
            x_in = predict_mod._model_input(model, prepared)
            cal_temp = (self._calibration.get(name) or {}).get("temperature")
            if cal_temp is not None and hasattr(predict_mod, "_predict_with_conf"):
                preds, confs = predict_mod._predict_with_conf(
                    model, x_in, temperature=float(cal_temp)
                )
                return preds[0], float(confs[0])
            pred = model.predict(x_in)[0]
            conf = float(_default_confidence(model, x_in)[0])
            return pred, conf

        model_text = prepared["model_text"]
        pred = model.predict(model_text)[0]
        conf_fn = (
            predict_mod.confidence
            if predict_mod is not None and hasattr(predict_mod, "confidence")
            else _default_confidence
        )
        conf = float(conf_fn(model, model_text)[0])
        return pred, conf

    def _load(self) -> None:
        if self._models is not None:
            return

        try:
            import joblib
        except ImportError as error:
            logger.exception("ML runtime dependencies are unavailable.")
            raise APIError(
                503,
                "ml_unavailable",
                "The ML runtime dependencies are not installed.",
            ) from error

        engine_str = str(self.engine_dir.resolve())
        if engine_str not in sys.path:
            sys.path.insert(0, engine_str)

        self._preprocessing = self._load_module(
            "zenith_ml_preprocessing",
            self.engine_dir / "preprocessing.py",
        )
        self._department_router = self._load_module(
            "zenith_ml_department_router",
            self.engine_dir / "department_router.py",
        )
        predict_path = self.engine_dir / "predict.py"
        if not predict_path.is_file():
            predict_path = self.engine_dir / "inference.py"
        self._predict_mod = self._load_module("zenith_ml_predict", predict_path)

        self._taxonomy_router = self._department_router.load_router(
            str(self.taxonomy_path)
        )
        self._severity_floors = self._load_severity_floors(self.taxonomy_path)

        calibration_path = self.models_dir / "calibration.json"
        if calibration_path.is_file():
            try:
                self._calibration = json.loads(
                    calibration_path.read_text(encoding="utf-8")
                )
            except (OSError, ValueError):
                self._calibration = {}

        paths = {
            name: self.models_dir / f"{name}.joblib"
            for name in ("issue", "severity", "actionable")
        }
        try:
            self._models = {name: joblib.load(path) for name, path in paths.items()}
        except ImportError:
            # Use the NumPy fallback if the training runtime is unavailable.
            from app.services.linear_pipeline import LinearPipeline

            self._models = {
                name: LinearPipeline(path) for name, path in paths.items()
            }

    @staticmethod
    def _load_severity_floors(taxonomy_path: Path) -> dict[str, str]:
        floors: dict[str, str] = {}
        with taxonomy_path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                issue_id = (row.get("issue_type_id") or "").strip()
                raw_floor = (row.get("policy_severity_floor") or "").strip().lower()
                if issue_id and raw_floor in SEVERITY_ORDER:
                    floors[issue_id] = raw_floor
        return floors

    @staticmethod
    def _load_module(name: str, path: Path) -> ModuleType:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Unable to load the configured ML module.")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
