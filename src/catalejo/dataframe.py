"""Convert Catalejo dataclasses into pandas DataFrames."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any

from catalejo.models import DealingTransaction, DirectorDealing, Filing, Security, ShortPosition

Item = Filing | Security | ShortPosition | DirectorDealing | DealingTransaction
Model = (
    type[Filing]
    | type[Security]
    | type[ShortPosition]
    | type[DirectorDealing]
    | type[DealingTransaction]
)
MODELS: tuple[Model, ...] = (Filing, Security, ShortPosition, DirectorDealing, DealingTransaction)


def to_frame(
    items: Sequence[Item],
    *,
    model: Model | None = None,
) -> Any:
    """Convert filings, securities, short positions or directors' dealings into a DataFrame.

    Pandas is an optional dependency. For an empty sequence, pass the model
    (model=Filing, model=ShortPosition...) to set the columns.
    """
    try:
        import pandas as pd  # type: ignore[import-untyped]
    except ImportError:
        raise ImportError('to_frame() needs pandas: pip install "catalejo[pandas]"') from None

    if model is not None and model not in MODELS:
        raise TypeError(f"model must be one of {[m.__name__ for m in MODELS]}")

    if items:
        item_type = type(items[0])

        if item_type not in MODELS:
            raise TypeError(f"items must be catalejo objects: {[m.__name__ for m in MODELS]}")

        if any(type(item) is not item_type for item in items):
            raise TypeError("items must contain only one dataclass type")

        if model is not None and model is not item_type:
            raise TypeError("model does not match the items")

    else:
        if model is None:
            raise ValueError(
                "model is required for empty items: e.g. model=Filing or model=ShortPosition"
            )
        item_type = model

    columns = [field.name for field in dataclasses.fields(item_type)]
    rows = [dataclasses.asdict(item) for item in items]

    return pd.DataFrame.from_records(rows, columns=columns)
