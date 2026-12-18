"""StorePulse (RT-05) multimodal AI engine package.

Exposes the unified backend prediction interface and modular CLIP image
classifier while leaving the existing text pipeline in ``FULL_CODE_work/``
untouched.
"""

from .image_classifier import (
    CLIPImageClassifier,
    ImageClassifierConfig,
    ImageClassifierError,
    classify_image_file,
)
from .unified_predictor import predict_feedback

__all__ = [
    "CLIPImageClassifier",
    "ImageClassifierConfig",
    "ImageClassifierError",
    "classify_image_file",
    "predict_feedback",
]
