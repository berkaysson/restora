"""
Surya OCR Model Management Module.

This module handles the loading and lifecycle management of Surya OCR models.
Models are loaded once, by an explicit ``load_models()`` call at startup, and
kept in memory for fast inference during requests.

Importing this module is cheap: it does not import torch or Surya. That lets
tests, tools and (later) the OCR worker's ``initialize`` command decide when
the ~2 GB of weights are loaded.

Models loaded:
    - FoundationPredictor: Base model for feature extraction
    - RecognitionPredictor: Text recognition from detected regions
    - DetectionPredictor: Text line detection
    - LayoutPredictor: Document layout analysis (headers, tables, etc.)

Note:
    GPU is preferred if available; falls back to CPU otherwise.
"""

import logging
from typing import Optional, Tuple

from .download import download_models
from .gpu_env import configure_gpu_env

log = logging.getLogger(__name__)

#: (bytes done, bytes in total) while the models are being downloaded
download_progress: Optional[Tuple[int, int]] = None

#: Global instance of FoundationPredictor for shared feature extraction
foundation_predictor = None

#: Global instance of RecognitionPredictor for text recognition
rec_predictor = None

#: Global instance of DetectionPredictor for text line detection
det_predictor = None

#: Global instance of LayoutPredictor for document structure analysis
layout_predictor = None


def models_loaded() -> bool:
    """True once detection and recognition are ready (layout is optional)."""
    return bool(foundation_predictor and rec_predictor and det_predictor)


def load_models() -> bool:
    """Load all Surya OCR models into memory, once.

    Initializes the global predictor instances for use throughout the
    application. Calling it again after a successful load does nothing.

    The function attempts to use GPU (CUDA/ROCm) if available. If GPU loading
    fails, it may fall back to CPU depending on PyTorch configuration.

    Side Effects:
        Sets global variables: foundation_predictor, rec_predictor,
        det_predictor, layout_predictor

    Returns:
        True if the models are ready, False if Surya is missing or loading
        failed (the error is logged).

    Note:
        First-time execution will download model weights (~3 GB);
        ``download_progress`` tells how far it is.
    """
    global foundation_predictor, rec_predictor, det_predictor, layout_predictor
    global download_progress
    if models_loaded():
        return True

    # Must run before torch performs its first attention call.
    configure_gpu_env()

    try:
        from surya.foundation import FoundationPredictor
        from surya.recognition import RecognitionPredictor
        from surya.detection import DetectionPredictor
        from surya.layout import LayoutPredictor
        from surya.settings import settings
    except ImportError as e:
        log.error(f"Surya could not be imported ({e}); install requirements.txt")
        return False

    def on_progress(done: int, total: int) -> None:
        global download_progress
        download_progress = (done, total)

    try:
        download_models(
            (
                settings.FOUNDATION_MODEL_CHECKPOINT,
                settings.RECOGNITION_MODEL_CHECKPOINT,
                settings.DETECTOR_MODEL_CHECKPOINT,
                settings.LAYOUT_MODEL_CHECKPOINT,
            ),
            settings.MODEL_CACHE_DIR,
            settings.S3_BASE_URL,
            on_progress,
        )
    except Exception as e:
        log.error(f"OCR models could not be downloaded: {e}")
        return False
    finally:
        download_progress = None

    try:
        log.info("Loading Surya models...")
        foundation_predictor = FoundationPredictor()
        rec_predictor = RecognitionPredictor(foundation_predictor)
        det_predictor = DetectionPredictor()

        # Load Layout Model (uses a specific checkpoint)
        layout_predictor = LayoutPredictor(
            FoundationPredictor(checkpoint=settings.LAYOUT_MODEL_CHECKPOINT)
        )

        log.info("Surya models loaded successfully.")
        return True
    except Exception as e:
        log.error(f"Model loading error (GPU/CPU issue): {e}")
        return False
