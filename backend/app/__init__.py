"""AegisQuant AI Backend Package.

Initialize OpenMP-backed tree libraries before PyTorch on macOS arm64 and pin
single-threaded OpenMP/PyTorch execution to prevent thread-pool contention/hangs.
"""

import os

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

try:
    import xgboost  # noqa: F401
    import lightgbm  # noqa: F401
    import torch

    torch.set_num_threads(1)
except Exception:
    pass
