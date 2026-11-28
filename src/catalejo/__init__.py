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
from catalejo.models import Filing, Security
from catalejo.securities import securities

__all__ = [
    "CNMVParseError",
    "CNMVRequestError",
    "Filing",
    "IncompleteResultsError",
    "IncompleteResultsWarning",
    "Security",
    "document_text",
    "filings",
    "securities",
    "to_frame",
]
