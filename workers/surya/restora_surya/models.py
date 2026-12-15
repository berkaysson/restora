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

from .gpu_env import configure_gpu_env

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
        failed (the error is printed, as before).

    Note:
        First-time execution will download model weights (~2GB).
        This may take several minutes depending on connection speed.
    """
    global foundation_predictor, rec_predictor, det_predictor, layout_predictor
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
    except ImportError:
        print("CRITICAL ERROR: 'surya-ocr' library is outdated or missing modules.")
        print("Please run: pip install -r requirements.txt (surya-ocr==0.17.1)")
        return False

    try:
        print("Loading Surya models...")
        foundation_predictor = FoundationPredictor()
        rec_predictor = RecognitionPredictor(foundation_predictor)
        det_predictor = DetectionPredictor()

        # Load Layout Model (uses a specific checkpoint)
        layout_predictor = LayoutPredictor(
            FoundationPredictor(checkpoint=settings.LAYOUT_MODEL_CHECKPOINT)
        )

        print("Surya models loaded successfully.")
        return True
    except Exception as e:
        print(f"Model loading error (GPU/CPU issue): {e}")
        return False
