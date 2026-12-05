from __future__ import annotations

import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from variantlib._internal.validators.keytracking import KeyTrackingValidator
from variantlib.constants import PYPROJECT_TOML_TOP_KEY, VariantInfoJsonDict
from variantlib.models.variant_info import VariantInfo

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Any, Self

__all__ = [
    "VariantPyProjectToml",
]


@dataclass(init=False)
class VariantPyProjectToml(VariantInfo):
    def __init__(self, toml_data: dict[str, Any] | VariantInfo) -> None:
        """Init from pre-read ``pyproject.toml`` data or another class"""

        if isinstance(toml_data, VariantInfo):
            # Convert from another related class.
            super().__init__(**toml_data.copy_as_kwargs())
            return

        self._process(toml_data.get(PYPROJECT_TOML_TOP_KEY, {}))

    @classmethod
    def from_path(cls, path: Path) -> Self:
        with path.open("rb") as f:
            return cls(tomllib.load(f))

    @property
    def _build_requires_allowed(self) -> bool:
        return True

    def _process(self, variant_table: dict[str, VariantInfoJsonDict]) -> None:
        validator = KeyTrackingValidator(PYPROJECT_TOML_TOP_KEY, variant_table)
        self._process_common(validator)
