from abc import ABC, abstractmethod
from jobradar.core.schemas import RawJob

class SourceAdapter(ABC):
    name: str
    @abstractmethod
    async def fetch(self) -> list[RawJob]: ...
