from typing import Any


class Predictor:
    """Runs inference on models loaded by ModelLoader."""

    def predict(self, model: Any, features: dict[str, Any]) -> Any:
        raise NotImplementedError("Prediction logic is not implemented yet.")
