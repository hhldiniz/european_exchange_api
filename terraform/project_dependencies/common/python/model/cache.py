import datetime
from typing import Optional

from model.base_model import BaseModel


class Cache(BaseModel):
    def __init__(self, is_valid: bool = True, timestamp: Optional[float] = None):
        self.is_valid = is_valid
        # The default must be computed per instance: a default argument would be evaluated only once, at import
        # time, so every cache entry created by a warm Lambda container would share the same stale timestamp.
        self.timestamp = timestamp if timestamp is not None else datetime.datetime.now().timestamp()

    def from_dict(self, data: dict):
        self.is_valid = data["is_valid"]
        self.timestamp = data["timestamp"]
        return self

    def to_dict(self) -> dict:
        return {"is_valid": self.is_valid, "timestamp": self.timestamp}
