from pathlib import Path
from typing import Any


class ModelLoader:
    """Loads pre-trained model artifacts for API inference usage."""

    def load(self, model_path: str | Path) -> Any:
        raise NotImplementedError("Model loading is not implemented yet.")
