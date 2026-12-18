"""Experimental zero-shot image classifier for StorePulse using OpenAI CLIP.

This standalone script is the initial prototype for evaluating whether
``openai/clip-vit-base-patch32`` can distinguish common supermarket visual
issues. It is intentionally NOT integrated into the production pipeline yet.

Usage examples (from the nested project root, with ``.venv`` activated):
    python .\\FULL_CODE_work\\ai_engine\\test_clip.py
    python .\\FULL_CODE_work\\ai_engine\\test_clip.py path\\to\\image.jpg
    python .\\FULL_CODE_work\\ai_engine\\test_clip.py --image path\\to\\image.jpg
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Mapping, Sequence

try:
    from PIL import Image, UnidentifiedImageError
    import torch
    from transformers import CLIPModel, CLIPProcessor
except ImportError as exc:
    print(
        f"[ERROR] Missing required dependency: {exc}\n"
        "Please activate the existing .venv and ensure torch, transformers, "
        "and pillow are installed.",
        file=sys.stderr,
    )
    sys.exit(1)


# Pretrained CLIP checkpoint to evaluate
DEFAULT_MODEL_NAME = "openai/clip-vit-base-patch32"

# Candidate StorePulse visual categories mapped to descriptive text prompts.
# Descriptive prompts give CLIP richer visual context than single-word labels.
STORE_PULSE_CATEGORIES: dict[str, str] = {
    "Spoiled vegetables": (
        "a photo of spoiled, rotting, wilted, moldy, or bruised vegetables "
        "in a supermarket produce display"
    ),
    "Fresh vegetables": (
        "a photo of fresh, crisp, bright, healthy vegetables neatly arranged "
        "in a supermarket produce section"
    ),
    "Empty supermarket shelves": (
        "a photo of empty, bare, out-of-stock supermarket shelves with missing "
        "products in a grocery store aisle"
    ),
    "Damaged product packaging": (
        "a photo of damaged, crushed, dented, torn, or leaking product "
        "packaging on a supermarket shelf"
    ),
    "Dirty supermarket floor": (
        "a photo of a dirty supermarket floor with spilled liquid, mess, "
        "litter, or scattered debris in a grocery store aisle"
    ),
    "Clean supermarket": (
        "a photo of a clean, tidy, well-organized, well-lit supermarket aisle "
        "with neatly stocked shelves and spotless floors"
    ),
    "Broken refrigerator": (
        "a photo of a broken, malfunctioning, iced-over, fogged-up, or "
        "out-of-order refrigerator or freezer display case in a supermarket"
    ),
    "Crowded checkout counter": (
        "a photo of a crowded supermarket checkout counter with a long queue "
        "of shoppers waiting in line to pay"
    ),
}


def get_device() -> torch.device:
    """Select CUDA when available; otherwise fall back to CPU."""
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_clip_model(
    model_name: str = DEFAULT_MODEL_NAME,
    device: torch.device | None = None,
) -> tuple[CLIPModel, CLIPProcessor, torch.device]:
    """Load the pretrained CLIP model and processor onto the target device.

    Raises:
        RuntimeError: If downloading, initializing, or moving the model fails.
    """
    target_device = device if device is not None else get_device()
    print(f"Selected execution device: {target_device}")
    print(f"Loading CLIP model and processor: {model_name} ...")

    try:
        processor = CLIPProcessor.from_pretrained(model_name)
        model = CLIPModel.from_pretrained(model_name)
        model.to(target_device)
        model.eval()
    except (OSError, ValueError, RuntimeError) as exc:
        raise RuntimeError(
            f"Failed to load CLIP model '{model_name}' on '{target_device}'. "
            "Check your internet connection (for first-time download), "
            f"Hugging Face cache permissions, and model name. Details: {exc}"
        ) from exc

    print("CLIP model loaded successfully.\n")
    return model, processor, target_device


def load_image(image_path: Path) -> Image.Image:
    """Open an image file with Pillow and convert it to RGB mode.

    Raises:
        FileNotFoundError: If the path does not exist.
        IsADirectoryError: If the path points to a directory.
        ValueError: If the file is corrupted, unreadable, or an unsupported format.
    """
    if not image_path.exists():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    if image_path.is_dir():
        raise IsADirectoryError(
            f"Expected an image file path, but got a directory: {image_path}"
        )

    try:
        with Image.open(image_path) as raw_image:
            # load() forces Pillow to decode the image immediately so corrupt
            # or unsupported files fail here rather than during preprocessing.
            raw_image.load()
            rgb_image = raw_image.convert("RGB")
    except UnidentifiedImageError as exc:
        raise ValueError(
            f"Unsupported or invalid image format: {image_path}"
        ) from exc
    except (OSError, ValueError) as exc:
        raise ValueError(
            f"Could not read or decode image '{image_path}': {exc}"
        ) from exc

    return rgb_image


def classify_image(
    image: Image.Image,
    model: CLIPModel,
    processor: CLIPProcessor,
    device: torch.device,
    categories: Mapping[str, str] = STORE_PULSE_CATEGORIES,
) -> list[tuple[str, float, float]]:
    """Rank candidate categories against an image using CLIP similarity.

    Returns:
        A list of ``(category_name, softmax_score, raw_logit)`` tuples sorted
        in descending order of ``softmax_score``.
    """
    if not categories:
        raise ValueError("Candidate categories dictionary must not be empty.")

    labels: list[str] = list(categories.keys())
    prompts: list[str] = list(categories.values())

    inputs = processor(
        text=prompts,
        images=image,
        return_tensors="pt",
        padding=True,
    )
    inputs = {key: value.to(device) for key, value in inputs.items()}

    with torch.no_grad():
        outputs = model(**inputs)
        # logits_per_image has shape (batch_size=1, num_prompts)
        logits = outputs.logits_per_image[0]
        # Softmax turns raw scaled cosine similarities into relative weights
        # across the candidate prompts only (always summing to 1.0).
        relative_scores = torch.softmax(logits, dim=0)

    results = [
        (label, float(score.item()), float(logit.item()))
        for label, score, logit in zip(labels, relative_scores, logits)
    ]
    results.sort(key=lambda item: item[1], reverse=True)
    return results


def display_results(
    image_path: Path,
    device: torch.device,
    results: Sequence[tuple[str, float, float]],
) -> None:
    """Print CLIP ranking results and an explanation of score interpretation."""
    if not results:
        print("No classification results to display.")
        return

    top_category, top_score, _ = results[0]

    print("=" * 72)
    print("StorePulse — Experimental CLIP Classification Results")
    print("=" * 72)
    print(f"Image file : {image_path.name}")
    print(f"Device     : {device}")
    print("-" * 72)
    print(f"{'Rank':<6}{'Category':<30}{'Relative Score':<18}{'Logit':>8}")
    print("-" * 72)
    for rank, (category, score, logit) in enumerate(results, start=1):
        print(f"{rank:<6}{category:<30}{score * 100:>6.2f}% ({score:.4f})  {logit:>8.2f}")
    print("-" * 72)
    print(f"Highest-ranked category: {top_category} ({top_score * 100:.2f}%)")
    print("=" * 72)
    print(
        "\nNOTE ON SCORES:\n"
        "The softmax scores shown above are RELATIVE ranking scores computed "
        "across\n"
        "only the listed candidate categories (they always sum to 100%). They "
        "are NOT\n"
        "calibrated confidence probabilities—an unrelated or ambiguous image "
        "will still\n"
        "produce a highest-ranked category and scores summing to 100%."
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse optional CLI arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Experimental StorePulse image classification using OpenAI CLIP "
            f"({DEFAULT_MODEL_NAME})."
        )
    )
    parser.add_argument(
        "image_positional",
        nargs="?",
        help="Optional path to a supermarket image file.",
    )
    parser.add_argument(
        "-i",
        "--image",
        dest="image_flag",
        help="Optional path to a supermarket image file (alternative to positional arg).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL_NAME,
        help=f"Hugging Face CLIP model identifier (default: {DEFAULT_MODEL_NAME}).",
    )
    return parser.parse_args(argv)


def resolve_image_path(args: argparse.Namespace) -> Path | None:
    """Obtain an image path from CLI arguments or interactive user input."""
    raw_path = args.image_flag or args.image_positional
    if not raw_path:
        try:
            raw_path = input("Enter the path to an image file: ")
        except EOFError:
            print("[ERROR] No image path provided.", file=sys.stderr)
            return None

    # Strip whitespace and surrounding quotes (common when dragging files on Windows).
    cleaned = raw_path.strip().strip('"').strip("'")
    if not cleaned:
        print("[ERROR] Image path cannot be empty.", file=sys.stderr)
        return None

    return Path(cleaned).expanduser()


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for running the standalone CLIP experiment."""
    args = parse_args(argv)

    image_path = resolve_image_path(args)
    if image_path is None:
        return 1

    try:
        image = load_image(image_path)
    except (FileNotFoundError, IsADirectoryError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    try:
        model, processor, device = load_clip_model(model_name=args.model)
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    try:
        results = classify_image(
            image=image,
            model=model,
            processor=processor,
            device=device,
            categories=STORE_PULSE_CATEGORIES,
        )
    except Exception as exc:
        print(
            f"[ERROR] CLIP inference failed for '{image_path.name}': {exc}",
            file=sys.stderr,
        )
        return 1

    display_results(image_path=image_path, device=device, results=results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
