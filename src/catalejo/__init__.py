"""catalejo: Spanish CNMV public data, made usable."""

__version__ = "0.2.0"

from catalejo.dataframe import to_frame
from catalejo.dealings import dealing_details, director_dealings
from catalejo.documents import document_text
from catalejo.errors import (
    CNMVParseError,
    CNMVRequestError,
    IncompleteResultsError,
    IncompleteResultsWarning,
)
from catalejo.filings import filings
from catalejo.models import (
    DealingDetails,
    DealingTransaction,
    DirectorDealing,
    Filing,
    Security,
    ShortPosition,
)
from catalejo.securities import securities
from catalejo.shorts import short_positions

__all__ = [
    "CNMVParseError",
    "CNMVRequestError",
    "DealingDetails",
    "DealingTransaction",
    "DirectorDealing",
    "Filing",
    "IncompleteResultsError",
    "IncompleteResultsWarning",
    "Security",
    "ShortPosition",
    "dealing_details",
    "director_dealings",
    "document_text",
    "filings",
    "securities",
    "short_positions",
    "to_frame",
]
