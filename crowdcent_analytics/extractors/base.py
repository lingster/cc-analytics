from abc import ABC, abstractmethod
from typing import Generic, List, TypeVar

T = TypeVar("T")


class BaseExtractor(ABC, Generic[T]):
    """
    Contract for all extractors.  Each extractor takes raw HTML and
    returns a typed list of records.  Swap implementations freely as long
    as they honour this interface (Liskov / Dependency-Inversion).
    """

    @abstractmethod
    def extract(self, html: str) -> List[T]:
        """Parse *html* and return zero or more strongly-typed records."""
        ...
