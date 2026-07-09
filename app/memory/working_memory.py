from dataclasses import dataclass
from typing import Optional

@dataclass
class WorkingMemory:
    active_company: Optional[str] = None
