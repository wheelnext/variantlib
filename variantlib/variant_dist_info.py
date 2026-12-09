"""
``variant.json`` dist-info support
==================================

.. autoclass:: VariantDistInfo
   :members:
   :inherited-members:
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from variantlib.constants import VARIANT_DIST_INFO_FILENAME
from variantlib.errors import ValidationError
from variantlib.models.variant import VariantDescription
from variantlib.models.variant_info import VariantInfo
from variantlib.variants_json import VariantsJson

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
    """

    def __init__(
        self,
        dist_info_file: bytes | str | VariantInfo,
        expected_label: str | None = None,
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
        :raises: - :class:`variantlib.errors.ValidationError` when metadata is invalid,
                   does not specify exactly one variant or the label does not match.
        """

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

    @property
    def variant_label(self) -> str:
        """The label for the wheel variant"""

        assert len(self.variants) == 1
        return next(iter(self.variants.keys()))

    @variant_label.setter
    def variant_label(self, new_label: str) -> None:
        self.variant_desc = VariantDescription(
            self.variant_desc.properties, label=new_label
        )
        self.variants = {new_label: self.variant_desc}

    @property
    def variant_desc(self) -> VariantDescription:
        """The description (properties) for the wheel variant"""

        assert len(self.variants) == 1
        return next(iter(self.variants.values()))

    @variant_desc.setter
    def variant_desc(self, new_desc: VariantDescription) -> None:
        self.variants = {new_desc.label: new_desc}
