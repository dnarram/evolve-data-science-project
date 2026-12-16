"""Version 3's registered model: one interface, the chosen system's normalization (ADR-017).

ADR-017 keeps one registered model, ``siteforge-pair-classifier``, whose every version takes
two names and returns a probability and a decision. Version 2's ``PairModel`` normalizes with
version 2's normalization. Registry version 3 is the classifier of the system chosen on
development data (ADR-021, point 4), which may read names normalized by version 3 and score
them with the fourth similarity; this model does what ``PairModel`` does with that system's
normalization and classifier. ``registry`` is not touched.
"""

import os
from collections.abc import Callable, Mapping
from typing import Any, Final

import pandas as pd

# MLflow prints hints meant for interactive tools; they are noise in a script's output.
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow  # noqa: E402

from siteforge.entity_resolution.classifier import PairClassifier  # noqa: E402
from siteforge.entity_resolution.normalize import normalize_name  # noqa: E402
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3  # noqa: E402
from siteforge.entity_resolution.registry import INPUT_COLUMNS  # noqa: E402

NORMALIZERS: Final[dict[str, Callable[[str], str]]] = {
    "v2": normalize_name,
    "v3": normalize_name_v3,
}


class PairModelV3(mlflow.pyfunc.PythonModel):  # type: ignore[misc, name-defined]
    """Score pairs of names with version 3's classifier, normalized as its system normalizes.

    The interface is every registered version's: ``name_a`` and ``name_b`` in, as written;
    ``probability`` and ``same_site`` out.
    """

    def __init__(self, classifier: PairClassifier, normalization: str) -> None:
        """Wrap the chosen system's classifier.

        Args:
            classifier: The classifier, version 2's kind or classifier v3.
            normalization: ``v2`` or ``v3``, the chosen system's normalization.

        Raises:
            ValueError: if the normalization is unknown.
        """
        if normalization not in NORMALIZERS:
            raise ValueError(f"unknown normalization {normalization!r}; expected v2 or v3")
        self.classifier = classifier
        self.normalization = normalization

    def predict(
        self, context: Any, model_input: pd.DataFrame, params: Mapping[str, Any] | None = None
    ) -> pd.DataFrame:
        """Return the probability and the decision for each pair of names.

        Args:
            context: MLflow's context; unused.
            model_input: A frame with the columns ``name_a`` and ``name_b``.
            params: MLflow's inference parameters; unused.

        Returns:
            ``probability`` and ``same_site``, one row per input row.
        """
        normalize = NORMALIZERS[self.normalization]
        names = pd.DataFrame(
            {column: model_input[column].astype(str).map(normalize) for column in INPUT_COLUMNS}
        )
        score = self.classifier.predict_proba(names, *INPUT_COLUMNS)
        return pd.DataFrame(
            {
                "probability": score.astype(float).to_numpy(),
                "same_site": (score >= self.classifier.threshold).to_numpy(),
            }
        )
