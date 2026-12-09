"""
JSON variant metadata support
=============================

.. autoclass:: VariantsJson
   :members:
   :inherited-members:
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from variantlib._internal.validators.keytracking import KeyTrackingValidator
from variantlib.constants import (
    VARIANT_INFO_DEFAULT_PRIO_KEY,
    VARIANT_INFO_NAMESPACE_KEY,
    VARIANT_INFO_PROVIDER_BUILTIN_KEY,
    VARIANT_INFO_PROVIDER_DATA_KEY,
    VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY,
    VARIANT_INFO_PROVIDER_OPTIONAL_KEY,
    VARIANT_INFO_PROVIDER_PLUGIN_API_KEY,
    VARIANT_INFO_PROVIDER_REQUIRES_KEY,
    VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY,
    VARIANT_INFO_SCHEMA_KEY,
    VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_VARIANT_DATA_KEY,
    VariantsJsonDict,
)
from variantlib.errors import ValidationError
from variantlib.models.variant_info import ProviderInfo, VariantInfo

if TYPE_CHECKING:
    from collections.abc import Generator
    from typing import Any, Self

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
    """

    def __init__(self, variants_json: VariantsJsonDict | VariantInfo) -> None:
        """
        Instantiate from the deserialized JSON metadata or a compatible instance.

        The ``variants_json`` argument can be either:

        - a dictionary of wheel variant metadata, for example obtained via
          ``json.load()``. In this case, the metadata is processed and validated.
        - an existing instance of :class:`VariantsJson`,
          :class:`variantlib.pyproject_toml.VariantPyProjectToml` or another object
          implementing the :class:`variantlib.models.variant_info.VariantInfo` protocol.
          In this case, the metadata is copied to the new object.

        :raises: - :class:`variantlib.errors.ValidationError` when metadata is invalid.
        """

        if isinstance(variants_json, VariantInfo):
            # Convert from another related class.
            super().__init__(**variants_json.copy_as_kwargs())
            self.variants = {}
            return

        self._process(variants_json)

    @staticmethod
    def _provider_info_to_json(
        provider_info: ProviderInfo,
    ) -> Generator[tuple[str, str | list[str] | dict[str, list[str]] | bool]]:
        if provider_info.requires:
            yield (VARIANT_INFO_PROVIDER_REQUIRES_KEY, provider_info.requires)
        if provider_info.optional:
            yield (VARIANT_INFO_PROVIDER_OPTIONAL_KEY, provider_info.optional)
        if provider_info.plugin_api is not None:
            yield (VARIANT_INFO_PROVIDER_PLUGIN_API_KEY, provider_info.plugin_api)
        if provider_info.static_properties:
            yield (
                VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY,
                provider_info.static_properties,
            )
        if provider_info.feature_order:
            yield (
                VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY,
                provider_info.feature_order,
            )
        if provider_info.build_requires:
            raise ValidationError(
                "Providers with build_requires cannot be exported to JSON"
            )
        if provider_info.builtin:
            yield (
                VARIANT_INFO_PROVIDER_BUILTIN_KEY,
                provider_info.builtin,
            )

    def _priorities_to_json(self) -> Generator[tuple[str, Any]]:
        yield (VARIANT_INFO_NAMESPACE_KEY, self.namespace_priorities)

    def _providers_dict(
        self,
    ) -> dict[str, dict[str, str | list[str] | dict[str, list[str]] | bool]]:
        """Get a dictionary of providers in a format suitable for JSON serialization"""
        return {
            namespace: dict(self._provider_info_to_json(provider_info))
            for namespace, provider_info in self.providers.items()
        }

    def to_str(self) -> str:
        """Serialize variants.json as a JSON string"""

        assert all(label == vdesc.label for label, vdesc in self.variants.items())

        data: dict[str, Any] = {
            VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
            VARIANT_INFO_DEFAULT_PRIO_KEY: dict(self._priorities_to_json()),
            VARIANT_INFO_PROVIDER_DATA_KEY: self._providers_dict(),
            VARIANT_INFO_VARIANT_DATA_KEY: {
                vhash: vdesc.to_dict() for vhash, vdesc in self.variants.items()
            },
        }

        return json.dumps(data, indent=4, sort_keys=True)

    def merge(self, variant_dist_info: Self) -> None:
        """
        Merge the variant metadata from another variant wheel.

        Combine the metadata from ``variant_dist_info`` into this object, following the
        algorithm specified in :pep:`850`.

        :param variant_dist_info: Variant metadata to merge.
        :raises: - :class:`variantlib.errors.ValidationError` when metadata is
                   inconsistent (and therefore cannot be merged).
        """

        # Merge the variant properties
        for label, properties in variant_dist_info.variants.items():
            if (old_properties := self.variants.get(label)) is None:
                self.variants[label] = properties
            elif old_properties != properties:
                raise ValidationError(
                    f"Inconsistency in {VARIANT_INFO_VARIANT_DATA_KEY}.{label}. "
                    f"Expected: { {x.to_str() for x in old_properties.properties}!r} , "
                    f"found: { {x.to_str() for x in properties.properties}!r}"
                )
        self.variants.update(variant_dist_info.variants)

        # Merge namespace priorities
        # Both lists should start with the same values, the longer one
        # is the result
        namespace_priorities = sorted(
            (self.namespace_priorities, variant_dist_info.namespace_priorities), key=len
        )
        if (
            namespace_priorities[0]
            != namespace_priorities[1][: len(namespace_priorities[0])]
        ):
            raise ValidationError(
                f"Inconsistency in {VARIANT_INFO_DEFAULT_PRIO_KEY}."
                f"{VARIANT_INFO_NAMESPACE_KEY} when merging variants. "
                f"Unable to merge: {namespace_priorities!r}"
            )
        self.namespace_priorities = namespace_priorities[1]

        for namespace, provider_info in variant_dist_info.providers.items():
            if (old_provider_info := self.providers.get(namespace)) is None:
                # If provider not yet specified, just copy it
                self.providers[namespace] = provider_info
            # Otherwise, verify consistency
            elif provider_info != old_provider_info:
                raise ValidationError(
                    f"Inconsistency in {VARIANT_INFO_PROVIDER_DATA_KEY}.{namespace}. "
                    f"Expected: {old_provider_info!r}, found: {provider_info!r}"
                )

    @property
    def _build_requires_allowed(self) -> bool:
        return False

    def _process(self, variant_table: VariantsJsonDict) -> None:
        validator = KeyTrackingValidator(None, variant_table)
        self._process_common(validator)
