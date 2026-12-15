"""catalejo: Spanish CNMV public data, made usable."""

__version__ = "0.2.0"

from catalejo.dataframe import to_frame
from catalejo.documents import document_text
from catalejo.errors import (
    CNMVParseError,
    CNMVRequestError,
    IncompleteResultsError,
    IncompleteResultsWarning,
)
from catalejo.filings import filings
from catalejo.models import Filing, Security, ShortPosition
from catalejo.securities import securities
from catalejo.shorts import short_positions

__all__ = [
    "CNMVParseError",
    "CNMVRequestError",
    "Filing",
    "IncompleteResultsError",
    "IncompleteResultsWarning",
    "Security",
    "ShortPosition",
    "document_text",
    "filings",
    "securities",
    "short_positions",
    "to_frame",
]
