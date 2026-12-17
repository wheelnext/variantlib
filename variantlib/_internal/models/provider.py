"""
Variant provider models
=======================

.. autoclass:: VariantFeatureConfig
   :members:
.. autoclass:: ProviderConfig
   :members:
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from variantlib._internal.models.base import BaseModel
from variantlib._internal.validators.base import (
    validate_list_all_unique,
    validate_list_matches_re,
    validate_list_min_len,
    validate_matches_re,
    validate_type,
)
from variantlib._internal.validators.combining import validate_and
from variantlib.constants import (
    VALIDATION_FEATURE_NAME_REGEX,
    VALIDATION_NAMESPACE_REGEX,
    VALIDATION_VALUE_REGEX,
)
from variantlib.models.variant import VariantProperty
from variantlib.protocols import (
    VariantFeatureName,
    VariantFeatureValue,
    VariantNamespace,
)

if TYPE_CHECKING:
    from collections.abc import Generator

__all__ = [
    "ProviderConfig",
    "VariantFeatureConfig",
]


@dataclass(frozen=True)
class VariantFeatureConfig(BaseModel):
    """
    A feature entry with a list of values.

    A data class implementing the :class:`variantlib.protocols.VariantFeatureConfigType`
    protocol, used internally.
    """

    #: Name of the feature
    name: VariantFeatureName = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantFeatureName),
                    lambda v: validate_matches_re(v, VALIDATION_FEATURE_NAME_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )

    #: The (possibly ordered) list of values.
    #:
    #: Depending on the context, the order of the elements in the list may be
    #: significant or not.
    values: list[VariantFeatureValue] = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, list[VariantFeatureValue]),
                    lambda v: validate_list_matches_re(v, VALIDATION_VALUE_REGEX),  # pyright: ignore[reportArgumentType]
                    lambda v: validate_list_min_len(v, 1),  # pyright: ignore[reportArgumentType]
                    # ruff: noqa: PLW0108 (confuses mypy)
                    lambda v: validate_list_all_unique(v),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )

    #: Does this property allow multiple values per variant?
    #:
    #: When ``True``, the feature is allowed to have multiple corresponding values
    #: within a single entry in the variants dictionary. If it is ``False``, then it is
    #: an error to specify multiple values for the feature.
    multi_value: bool


@dataclass(frozen=True)
class ProviderConfig(BaseModel):
    """
    A complete list of variant properties from a single provider.

    A data class encompassing a list of variant features and their values for a single
    provider.
    """

    #: Namespace used for the provider
    namespace: VariantNamespace = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantNamespace),
                    lambda v: validate_matches_re(v, VALIDATION_NAMESPACE_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )

    #: An ordered list of variant features and their values
    configs: list[VariantFeatureConfig] = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, list[VariantFeatureConfig]),
                    lambda v: validate_list_min_len(v, 1),  # pyright: ignore[reportArgumentType]
                    lambda v: validate_list_all_unique(v, keys=["name"]),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            ),
        }
    )

    def pretty_print(self) -> str:
        result_str = f"\n{'#' * 20} Provider Config: `{self.namespace}` {'#' * 20}"
        header_length = len(result_str) - 1

        for kid, vconfig in enumerate(self.configs):
            result_str += (
                f"\n\t- Variant Config [{kid + 1:03d}]: "
                f"{vconfig.name} :: {vconfig.values}"
            )

        result_str += f"\n{'#' * header_length}\n"
        return result_str

    def to_list_of_properties(self) -> Generator[VariantProperty]:
        """Flatten the config into a list of ordered properties"""
        for feat_cfg in self.configs:
            for value in feat_cfg.values:
                yield VariantProperty(self.namespace, feat_cfg.name, value)
