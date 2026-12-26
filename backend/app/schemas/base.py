"""
Building blocks shared by the request and response schemas.
"""
from typing import Annotated, Any, ClassVar, Tuple

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator


def Text(max_length: int, min_length: int = 1):
    """Text with the outer spaces removed, which must not be blank."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Patch(BaseModel):
    """
    A partial update: only the fields that were sent are changed.
    Sending null clears a field listed in `clearable`, and is an error for the rest.
    """
    model_config = ConfigDict(extra="forbid")
    clearable: ClassVar[Tuple[str, ...]] = ()
    
    @model_validator(mode="after")
    def check_nulls(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None and field not in self.clearable:
                raise ValueError(f"{field} cannot be empty")
        return self
    
    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)
