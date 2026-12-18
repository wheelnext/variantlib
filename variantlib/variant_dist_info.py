"""
``variant.json`` dist-info support
==================================

.. autoclass:: VariantDistInfo
   :members:
   :inherited-members:
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING

from variantlib.constants import VARIANT_DIST_INFO_FILENAME
from variantlib.errors import ValidationError
from variantlib.models.variant_info import VariantInfo
from variantlib.variants_json import VariantsJson

if TYPE_CHECKING:
    from variantlib.protocols import VariantLabel

__all__ = [
    "VariantDistInfo",
]


@dataclass(init=False)
class VariantDistInfo(VariantsJson):
    """
    Processed ``*.dist-info/variant.json`` metadata file.

    This class is a specialization of :class:`variantlib.variants_json.VariantsJson` for
    ``*.dist-info/variant.json`` file. It requires that the JSON metadata specifies only
    a single variant, and adds convenient accessors to that variant information.

    This class implements the :class:`variantlib.models.variant_info.VariantInfo`
    protocol.

    .. deprecated:: 0.2.4
       Use :func:`variantlib.models.variant_info.VariantInfo.from_json_data()`
       or :func:`variantlib.models.variant_info.VariantInfo.from_json_str()`,
       with ``require_one_variant=...`` parameter.
    """

    def __init__(
        self,
        dist_info_file: bytes | str | VariantInfo,
        expected_label: VariantLabel | None = None,
    ) -> None:
        """
        Instantiate from the pre-read ``variant.json`` or a compatible instance.

        The ``dist_info_file`` argument can be either:

        - the contents of a read ``variant.json``, as a byte string or string.
        - an existing instance of :class:`variantlib.variants_json.VariantsJson`,
          :class:`variantlib.pyproject_toml.VariantPyProjectToml` or another object
          implementing the :class:`variantlib.models.variant_info.VariantInfo` protocol.
          In this case, the metadata is copied to the new object.

        :param dist_info_file:
        :param expected_label: Validate that the metadata specifies a variant with the
                               given label. This can be used to verify that the metadata
                               is consistent with the filename.
        :raises:
          - :class:`variantlib.errors.ValidationError` when metadata is invalid, does
            not specify exactly one variant or the label does not match.
        """

        warnings.warn(
            "VariantDistInfo class is deprecated, use variantlib.models."
            "variant_info.from_json*(..., require_one_variant=...) instead",
            stacklevel=2,
            category=DeprecationWarning,
        )

        if isinstance(dist_info_file, VariantInfo):
            # Convert from another related class.
            super().__init__(dist_info_file)
            return

        self._process(json.loads(dist_info_file))

        if len(self.variants) != 1:
            raise ValidationError(
                f"{VARIANT_DIST_INFO_FILENAME} specifies "
                f"{len(self.variants)} variants, expected exactly one"
            )
        if expected_label not in (None, self.variant_label):
            raise ValidationError(
                f"{VARIANT_DIST_INFO_FILENAME} specifies label "
                f"{self.variant_label}, expected {expected_label}"
            )
