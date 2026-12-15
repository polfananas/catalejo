"""Convert Catalejo dataclasses into pandas DataFrames."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any

from catalejo.models import Filing, Security, ShortPosition

Model = type[Filing] | type[Security] | type[ShortPosition]
MODELS: tuple[Model, ...] = (Filing, Security, ShortPosition)


def to_frame(
    items: Sequence[Filing] | Sequence[Security] | Sequence[ShortPosition],
    *,
    model: Model | None = None,
) -> Any:
    """Convert filings, securities or short positions into a pandas DataFrame.

    Pandas is an optional dependency. For an empty sequence, pass the model
    (model=Filing, model=Security or model=ShortPosition) to set the columns.
    """
    try:
        import pandas as pd  # type: ignore[import-untyped]
    except ImportError:
        raise ImportError('to_frame() needs pandas: pip install "catalejo[pandas]"') from None

    if model is not None and model not in MODELS:
        raise TypeError("model must be Filing, Security or ShortPosition")

    if items:
        item_type = type(items[0])

        if item_type not in MODELS:
            raise TypeError("items must contain Filing, Security or ShortPosition instances")

        if any(type(item) is not item_type for item in items):
            raise TypeError("items must contain only one dataclass type")

        if model is not None and model is not item_type:
            raise TypeError("model does not match the items")

    else:
        if model is None:
            raise ValueError(
                "model is required for empty items: use model=Filing, Security or ShortPosition"
            )
        item_type = model

    columns = [field.name for field in dataclasses.fields(item_type)]
    rows = [dataclasses.asdict(item) for item in items]

    return pd.DataFrame.from_records(rows, columns=columns)
