"""
``pyproject.toml`` variant metadata support
===========================================

.. autoclass:: VariantPyProjectToml
   :members:
   :inherited-members:
"""

from __future__ import annotations

import tomllib
import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING

from variantlib._internal.validators.keytracking import KeyTrackingValidator
from variantlib.constants import PYPROJECT_TOML_TOP_KEY
from variantlib.models.variant_info import VariantInfo

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Any, Self

    from variantlib.protocols import VariantDescriptionDict

__all__ = [
    "VariantPyProjectToml",
]


@dataclass(init=False)
class VariantPyProjectToml(VariantInfo):
    """
    Processed variant metadata from ``pyproject.toml``.

    This class encompasses the contents of the ``variant`` table in a ``pyproject.toml``
    file.

    This class implements the :class:`variantlib.models.variant_info.VariantInfo`
    protocol.

    .. deprecated:: 0.2.4
       Use :func:`variantlib.models.variant_info.VariantInfo.from_pyproject_toml_data()`
       or :func:`variantlib.models.variant_info.VariantInfo.from_pyproject_toml_path()`.
    """

    def __init__(self, toml_data: dict[str, Any] | VariantInfo) -> None:
        """
        Instantiate from the deserialized TOML metadata or a compatible instance.

        The ``toml_data`` argument can be either:

        - a dictionary of ``pyproject.toml`` contents, for example obtained via
          ``tomllib.load()``. In this case, the contents of ``variant`` table are
          processed and validated (if any).
        - an existing instance of :class:`variantlib.variants_json.VariantsJson`,
          :class:`VariantPyProjectToml` or another object implementing the
          :class:`variantlib.models.variant_info.VariantInfo` protocol.  In this case,
          the metadata is copied to the new object.

        :param toml_data:
        :raises:
          - :class:`variantlib.errors.ValidationError` when metadata is invalid.
        """

        warnings.warn(
            "VariantPyProjectToml class is deprecated, use variantlib.models."
            "variant_info.from_pyproject_*() instead",
            stacklevel=2,
            category=DeprecationWarning,
        )

        if isinstance(toml_data, VariantInfo):
            # Convert from another related class.
            super().__init__(**toml_data.copy_as_kwargs())
            return

        self._process(toml_data.get(PYPROJECT_TOML_TOP_KEY, {}))

    @classmethod
    def from_path(cls, path: Path) -> Self:
        """
        Instantiate from a path.

        The specified file will be open and deserialized as TOML.
        """

        with path.open("rb") as f:
            return cls(tomllib.load(f))

    def _process(self, variant_table: dict[str, VariantDescriptionDict]) -> None:
        validator = KeyTrackingValidator(PYPROJECT_TOML_TOP_KEY, variant_table)
        self._process_common(validator, build_requires_allowed=True)
