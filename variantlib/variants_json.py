"""
JSON variant metadata support
=============================

.. autoclass:: VariantsJson
   :members:
   :inherited-members:
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING

from variantlib._internal.validators.keytracking import KeyTrackingValidator
from variantlib.models.variant_info import VariantInfo

if TYPE_CHECKING:
    from variantlib.protocols import (
        VariantMetadataDict,
    )

__all__ = [
    "VariantsJson",
]


@dataclass(init=False)
class VariantsJson(VariantInfo):
    """
    Processed JSON variant metadata file.

    This class encompasses the contents of a JSON variant metadata file, such as the
    index-level metadata file (``*-variants.json``). For wheel-level variant metadata
    file, ``*.dist-info/variant.json``, the
    :class:`variantlib.variant_dist_info.VariantDistInfo` should be used instead.

    This class implements the :class:`variantlib.models.variant_info.VariantInfo`
    protocol.

    .. deprecated:: 0.2.4
       Use :func:`variantlib.models.variant_info.VariantInfo.from_json_data()`
       or :func:`variantlib.models.variant_info.VariantInfo.from_json_str()`.
    """

    def __init__(self, variants_json: VariantMetadataDict | VariantInfo) -> None:
        """
        Instantiate from the deserialized JSON metadata or a compatible instance.

        The ``variants_json`` argument can be either:

        - a dictionary of wheel variant metadata, for example obtained via
          ``json.load()``. In this case, the metadata is processed and validated.
        - an existing instance of :class:`VariantsJson`,
          :class:`variantlib.pyproject_toml.VariantPyProjectToml` or another object
          implementing the :class:`variantlib.models.variant_info.VariantInfo` protocol.
          In this case, the metadata is copied to the new object.

        :raises:
          - :class:`variantlib.errors.ValidationError` when metadata is invalid.
        """

        warnings.warn(
            "VariantsJson class is deprecated, use variantlib.models."
            "variant_info.from_json*() instead",
            stacklevel=2,
            category=DeprecationWarning,
        )

        if isinstance(variants_json, VariantInfo):
            # Convert from another related class.
            super().__init__(**variants_json.copy_as_kwargs())
            self.variants = {}
            return

        self._process(variants_json)

    def to_str(self) -> str:
        """Serialize variants.json as a JSON string"""
        return self.to_json_str()

    def _process(self, variant_table: VariantMetadataDict) -> None:
        validator = KeyTrackingValidator(None, variant_table)
        self._process_common(validator, build_requires_allowed=False)
