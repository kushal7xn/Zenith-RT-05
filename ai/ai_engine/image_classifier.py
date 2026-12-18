"""Modular CLIP image classifier for StorePulse (RT-05).

Uses ``openai/clip-vit-base-patch32`` via Hugging Face Transformers and PyTorch.
Designed to integrate cleanly with the existing text classification pipeline
without duplicating or modifying existing taxonomy or departments.

IMPORTANT:
    CLIP softmax scores are *relative ranking scores* across the configured
    candidate prompts (they always sum to 1.0). They are NOT calibrated
    confidence probabilities. An unrelated or ambiguous photo will still
    produce a top-ranked label, so configurable rejection thresholds and an
    explicit out-of-domain anchor category are included.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

try:
    from PIL import Image, UnidentifiedImageError
    import torch
    from transformers import CLIPModel, CLIPProcessor
except ImportError as exc:  # pragma: no cover - verified by environment setup
    Image = None  # type: ignore[assignment]
    UnidentifiedImageError = Exception  # type: ignore[assignment,misc]
    torch = None  # type: ignore[assignment]
    CLIPModel = None  # type: ignore[assignment]
    CLIPProcessor = None  # type: ignore[assignment]
    _IMPORT_ERROR: Exception | None = exc
else:
    _IMPORT_ERROR = None


DEFAULT_MODEL_NAME = "openai/clip-vit-base-patch32"
DEFAULT_ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
)
OUT_OF_DOMAIN_CATEGORY = "Unrelated or non-supermarket image"

SCORE_DISCLAIMER = (
    "CLIP softmax scores are relative ranking scores across the candidate "
    "visual prompts (summing to 1.0) and are NOT calibrated confidence "
    "probabilities. Image predictions alone cannot conclusively confirm "
    "food safety, internal refrigeration temperatures, or operational root causes."
)


class ImageClassifierError(Exception):
    """Structured error raised by the CLIP image classifier."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class VisualCategorySpec:
    """Mapping between a visual CLIP label and the official StorePulse taxonomy."""

    label: str
    prompt: str
    issue_type_id: str | None
    is_out_of_domain: bool = False
    always_review: bool = False
    visual_caveat: str | None = None


# Visual candidate prompts aligned strictly to data/issue_taxonomy.csv.
# No new issue_type_ids or departments are invented here.
DEFAULT_VISUAL_CATEGORIES: tuple[VisualCategorySpec, ...] = (
    VisualCategorySpec(
        label="Spoiled vegetables",
        prompt=(
            "a photo of spoiled, rotting, wilted, moldy, or bruised vegetables "
            "or fruit in a supermarket produce display"
        ),
        issue_type_id="IT15",  # Poor quality fresh produce (Supply Chain)
        always_review=False,
        visual_caveat=(
            "An image alone cannot confirm food safety risk or determine whether "
            "spoilage resulted from cold-chain/refrigeration failure (IT10)."
        ),
    ),
    VisualCategorySpec(
        label="Fresh vegetables",
        prompt=(
            "a photo of fresh, crisp, bright, healthy vegetables neatly arranged "
            "in a supermarket produce section"
        ),
        issue_type_id="NI01",  # Praise / compliment (None (not actionable))
        always_review=False,
        visual_caveat=None,
    ),
    VisualCategorySpec(
        label="Empty supermarket shelves",
        prompt=(
            "a photo of empty, bare, out-of-stock supermarket shelves with "
            "missing products in a grocery store aisle"
        ),
        issue_type_id="IT14",  # Out of stock / empty shelves (Supply Chain)
        always_review=False,
        visual_caveat=None,
    ),
    VisualCategorySpec(
        label="Damaged product packaging",
        prompt=(
            "a photo of damaged, crushed, dented, torn, or leaking product "
            "packaging on a supermarket shelf or floor"
        ),
        issue_type_id="IT25",  # Damaged or leaking items on delivery (Supply Chain)
        always_review=True,
        visual_caveat=(
            "An image alone cannot distinguish shelf damage from delivery damage "
            "(IT25) or verify whether product contents are contaminated (IT17)."
        ),
    ),
    VisualCategorySpec(
        label="Dirty supermarket floor",
        prompt=(
            "a photo of a dirty supermarket floor with spilled liquid, mess, "
            "litter, debris, or clutter in a grocery store aisle"
        ),
        issue_type_id="IT07",  # Store untidy / poor upkeep (Store Ops)
        always_review=True,
        visual_caveat=(
            "An image alone cannot conclusively distinguish general untidiness "
            "(IT07) from a wet-floor slip hazard (IT08) or hygiene/pest lapse (IT06)."
        ),
    ),
    VisualCategorySpec(
        label="Clean supermarket",
        prompt=(
            "a photo of a clean, tidy, well-organized, well-lit supermarket aisle "
            "with neatly stocked shelves and spotless floors"
        ),
        issue_type_id="NI01",  # Praise / compliment (None (not actionable))
        always_review=False,
        visual_caveat=None,
    ),
    VisualCategorySpec(
        label="Broken refrigerator",
        prompt=(
            "a photo of a broken, malfunctioning, iced-over, fogged-up, or "
            "out-of-order refrigerator or freezer display case in a supermarket"
        ),
        issue_type_id="IT10",  # Refrigeration / cold-chain failure (Store Ops)
        always_review=True,
        visual_caveat=(
            "An image alone cannot verify internal unit temperature or conclusively "
            "establish a food-safety compromise; staff must check temperature logs."
        ),
    ),
    VisualCategorySpec(
        label="Crowded checkout counter",
        prompt=(
            "a photo of a crowded supermarket checkout counter with a long queue "
            "of shoppers waiting in line to pay"
        ),
        issue_type_id="IT01",  # Long checkout queue / slow billing (Store Ops)
        always_review=False,
        visual_caveat=None,
    ),
    VisualCategorySpec(
        label=OUT_OF_DOMAIN_CATEGORY,
        prompt=(
            "a photo completely unrelated to a supermarket, grocery store, "
            "retail shelves, shopping, checkout, or food products"
        ),
        issue_type_id=None,
        is_out_of_domain=True,
        always_review=True,
        visual_caveat=(
            "Image appears unrelated to supported supermarket visual categories."
        ),
    ),
)


@dataclass
class ImageClassifierConfig:
    """Configurable thresholds and runtime options for CLIP image classification."""

    model_name: str = DEFAULT_MODEL_NAME
    top_k: int = 3
    # Minimum softmax relative score across candidate prompts.
    min_relative_score: float = 0.35
    # Minimum gap between top-1 and top-2 softmax scores.
    min_score_margin: float = 0.10
    # Minimum raw CLIP logit (approx. 100 * cosine similarity).
    # Uncalibrated heuristic to catch weak absolute matches.
    min_raw_logit: float = 20.0
    allowed_extensions: frozenset[str] = field(
        default_factory=lambda: DEFAULT_ALLOWED_EXTENSIONS
    )
    categories: tuple[VisualCategorySpec, ...] = DEFAULT_VISUAL_CATEGORIES


class CLIPImageClassifier:
    """Lazy-loading, thread-safe wrapper around pretrained OpenAI CLIP."""

    def __init__(self, config: ImageClassifierConfig | None = None) -> None:
        self.config = config or ImageClassifierConfig()
        self._lock = threading.Lock()
        self._model: Any = None
        self._processor: Any = None
        self._device: Any = None
        self._category_by_label: dict[str, VisualCategorySpec] = {
            spec.label: spec for spec in self.config.categories
        }

    def _ensure_dependencies(self) -> None:
        if _IMPORT_ERROR is not None:
            raise ImageClassifierError(
                code="MISSING_DEPENDENCY",
                message=(
                    f"Required CLIP dependency is not installed: {_IMPORT_ERROR}. "
                    "Install requirements-ai.txt inside the project .venv."
                ),
            )

    def _load_model(self) -> None:
        """Load CLIPModel and CLIPProcessor once on first inference call."""
        self._ensure_dependencies()
        with self._lock:
            if self._model is not None and self._processor is not None:
                return
            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            try:
                processor = CLIPProcessor.from_pretrained(self.config.model_name)
                model = CLIPModel.from_pretrained(self.config.model_name)
                model.to(device)
                model.eval()
            except (OSError, ValueError, RuntimeError) as exc:
                raise ImageClassifierError(
                    code="MODEL_LOAD_ERROR",
                    message=(
                        f"Failed to load CLIP model '{self.config.model_name}' "
                        f"on '{device}': {exc}"
                    ),
                ) from exc

            self._processor = processor
            self._model = model
            self._device = device

    def load_image(self, image_path: str | Path) -> tuple[Any, Path]:
        """Validate path/format and decode an image into RGB PIL format."""
        self._ensure_dependencies()
        if not image_path or not str(image_path).strip():
            raise ImageClassifierError(
                code="INVALID_PATH",
                message="Image path must be a non-empty string or Path.",
            )

        path = Path(str(image_path).strip().strip('"').strip("'")).expanduser()
        if not path.exists():
            raise ImageClassifierError(
                code="MISSING_IMAGE",
                message=f"Image file not found: {path}",
            )
        if path.is_dir():
            raise ImageClassifierError(
                code="INVALID_PATH",
                message=f"Expected an image file, got a directory: {path}",
            )
        if path.suffix.lower() not in self.config.allowed_extensions:
            allowed = ", ".join(sorted(self.config.allowed_extensions))
            raise ImageClassifierError(
                code="UNSUPPORTED_FORMAT",
                message=(
                    f"Unsupported image extension '{path.suffix or '(none)'}'. "
                    f"Allowed formats: {allowed}"
                ),
            )

        try:
            with Image.open(path) as raw_img:
                raw_img.load()
                rgb_img = raw_img.convert("RGB")
        except UnidentifiedImageError as exc:
            raise ImageClassifierError(
                code="CORRUPT_IMAGE",
                message=f"File is not a valid or readable image: {path}",
            ) from exc
        except (OSError, ValueError) as exc:
            raise ImageClassifierError(
                code="CORRUPT_IMAGE",
                message=f"Failed to decode image '{path}': {exc}",
            ) from exc

        return rgb_img, path

    def classify_path(
        self,
        image_path: str | Path,
        taxonomy_lookup: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Classify an image file on disk and return a JSON-serializable result."""
        rgb_image, resolved_path = self.load_image(image_path)
        result = self.classify_pil_image(
            rgb_image,
            filename=resolved_path.name,
            taxonomy_lookup=taxonomy_lookup,
        )
        return result

    def classify_pil_image(
        self,
        image: Any,
        filename: str | None = None,
        taxonomy_lookup: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Run CLIP zero-shot ranking on a pre-decoded RGB PIL image."""
        self._load_model()

        specs = self.config.categories
        if not specs:
            raise ImageClassifierError(
                code="INVALID_CONFIG",
                message="At least one candidate visual category is required.",
            )

        labels = [s.label for s in specs]
        prompts = [s.prompt for s in specs]

        try:
            inputs = self._processor(
                text=prompts,
                images=image,
                return_tensors="pt",
                padding=True,
            )
            inputs = {k: v.to(self._device) for k, v in inputs.items()}
            with torch.no_grad():
                outputs = self._model(**inputs)
                logits = outputs.logits_per_image[0]
                rel_scores = torch.softmax(logits, dim=0)
        except Exception as exc:  # noqa: BLE001
            raise ImageClassifierError(
                code="INFERENCE_ERROR",
                message=f"CLIP inference failed: {exc}",
            ) from exc

        ranked: list[dict[str, Any]] = []
        for label, score_t, logit_t in zip(labels, rel_scores, logits):
            spec = self._category_by_label[label]
            mapped_info = (
                taxonomy_lookup.get(spec.issue_type_id, {})
                if (taxonomy_lookup and spec.issue_type_id)
                else {}
            )
            ranked.append(
                {
                    "visual_category": label,
                    "mapped_issue_type_id": spec.issue_type_id,
                    "mapped_category": mapped_info.get("issue_type"),
                    "mapped_department": mapped_info.get("department"),
                    "relative_score": round(float(score_t.item()), 4),
                    "raw_logit": round(float(logit_t.item()), 4),
                    "is_out_of_domain": spec.is_out_of_domain,
                }
            )
        ranked.sort(key=lambda item: item["relative_score"], reverse=True)

        top_1 = ranked[0]
        top_2_score = ranked[1]["relative_score"] if len(ranked) > 1 else 0.0
        margin = round(top_1["relative_score"] - top_2_score, 4)
        top_spec = self._category_by_label[top_1["visual_category"]]
        top_k = max(1, min(self.config.top_k, len(ranked)))

        review_reasons: list[str] = []
        is_rejected = False

        if top_spec.is_out_of_domain:
            is_rejected = True
            review_reasons.append("image_out_of_domain")
        if top_1["raw_logit"] < self.config.min_raw_logit:
            is_rejected = True
            review_reasons.append(
                f"weak_image_text_similarity (logit {top_1['raw_logit']:.2f} < {self.config.min_raw_logit:.2f})"
            )
        if top_1["relative_score"] < self.config.min_relative_score:
            is_rejected = True
            review_reasons.append(
                f"low_relative_score ({top_1['relative_score']:.2f} < {self.config.min_relative_score:.2f})"
            )
        if margin < self.config.min_score_margin:
            is_rejected = True
            review_reasons.append(
                f"ambiguous_top_categories (margin {margin:.2f} < {self.config.min_score_margin:.2f})"
            )
        if top_spec.always_review and not top_spec.is_out_of_domain:
            review_reasons.append(
                f"visual_verification_required ({top_spec.label})"
            )

        return {
            "filename": filename,
            "model_name": self.config.model_name,
            "device": str(self._device),
            "visual_category": top_1["visual_category"],
            "category": top_1["visual_category"],
            "mapped_issue_type_id": None if top_spec.is_out_of_domain else top_1["mapped_issue_type_id"],
            "mapped_category": None if top_spec.is_out_of_domain else top_1["mapped_category"],
            "mapped_department": None if top_spec.is_out_of_domain else top_1["mapped_department"],
            "relative_score": top_1["relative_score"],
            "raw_logit": top_1["raw_logit"],
            "score_margin": margin,
            "score_is_calibrated_probability": False,
            "top_predictions": ranked[:top_k],
            "is_out_of_domain": bool(top_spec.is_out_of_domain),
            "is_rejected": bool(is_rejected),
            "review_required": bool(review_reasons),
            "review_reason": "; ".join(review_reasons) if review_reasons else None,
            "visual_caveat": top_spec.visual_caveat,
            "score_disclaimer": SCORE_DISCLAIMER,
            "thresholds": {
                "min_relative_score": self.config.min_relative_score,
                "min_score_margin": self.config.min_score_margin,
                "min_raw_logit": self.config.min_raw_logit,
            },
        }


_DEFAULT_LOCK = threading.Lock()
_DEFAULT_CLASSIFIER: CLIPImageClassifier | None = None


def get_default_classifier(
    config: ImageClassifierConfig | None = None,
) -> CLIPImageClassifier:
    """Return a cached default classifier instance (or a fresh one for custom config)."""
    if config is not None:
        return CLIPImageClassifier(config=config)
    global _DEFAULT_CLASSIFIER
    with _DEFAULT_LOCK:
        if _DEFAULT_CLASSIFIER is None:
            _DEFAULT_CLASSIFIER = CLIPImageClassifier()
        return _DEFAULT_CLASSIFIER


def classify_image_file(
    image_path: str | Path,
    taxonomy_lookup: Mapping[str, Mapping[str, Any]] | None = None,
    config: ImageClassifierConfig | None = None,
) -> dict[str, Any]:
    """Convenience wrapper to classify a single image file on disk."""
    classifier = get_default_classifier(config=config)
    return classifier.classify_path(image_path, taxonomy_lookup=taxonomy_lookup)
