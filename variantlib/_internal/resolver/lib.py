from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from variantlib._internal.resolver.filtering import (
    filter_unsupported_feature_values,
    filter_variants_by_features,
    filter_variants_by_namespaces,
    filter_variants_by_property,
)
from variantlib._internal.resolver.sorting import (
    sort_variant_properties,
    sort_variants_descriptions,
)
from variantlib._internal.validators.base import validate_type
from variantlib.models.variant import (
    VariantDescription,
    VariantFeature,
    VariantProperty,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from variantlib.protocols import (
        VariantFeatureName,
        VariantFeatureValue,
        VariantNamespace,
    )

logger = logging.getLogger(__name__)


def filter_variants(
    vdescs: list[VariantDescription],
    allowed_properties: list[VariantProperty],
    forbidden_namespaces: list[str] | None = None,
    forbidden_features: list[VariantFeature] | None = None,
    forbidden_properties: list[VariantProperty] | None = None,
    filter_values: bool = False,
) -> Generator[VariantDescription]:
    """
    Filters out a `list` of `VariantDescription` with the following filters:
    - Duplicates removed
    - Only allowed `variant properties` kept

    # Optionally:
    - Forbidden `variant namespaces` removed - if `forbidden_namespaces` is not None
    - Forbidden `variant features` removed - if `forbidden_features` is not None
    - Forbidden `variant properties` removed - if `forbidden_properties` is not None
    - Unsupported values filtered out if `filter_values` is True.

    :param vdescs: list of `VariantDescription` to filter.
    :param allowed_properties: List of allowed `VariantProperty`.
    :param forbidden_namespaces: List of forbidden variant namespaces as `str`.
    :param forbidden_features: List of forbidden `VariantFeature`.
    :param forbidden_properties: List of forbidden `VariantProperty`.
    :param filter_values: Should values be filtered?
    :return: Filtered list of `VariantDescription`.
    """

    # Input validation
    validate_type(vdescs, list[VariantDescription])
    validate_type(allowed_properties, list[VariantProperty])

    if forbidden_namespaces is not None:
        validate_type(forbidden_namespaces, list[str])

    if forbidden_features is not None:
        validate_type(forbidden_features, list[VariantFeature])

    if forbidden_properties is not None:
        validate_type(forbidden_properties, list[VariantProperty])

    result = iter(vdescs)

    # Step 1 [Optional]
    # Remove any `VariantDescription` which declares any `VariantProperty` with
    # a variant namespace explicitly forbidden by the user.
    if forbidden_namespaces is not None:
        result = filter_variants_by_namespaces(
            vdescs=result,
            forbidden_namespaces=forbidden_namespaces,
        )

    # Step 2 [Optional]
    # Remove any `VariantDescription` which declares any `VariantProperty` with
    # `namespace :: feature` (aka. `VariantFeature`) explicitly forbidden by the user.
    if forbidden_features is not None:
        result = filter_variants_by_features(
            vdescs=result,
            forbidden_features=forbidden_features,
        )

    # Step 3 [Optional]
    # Remove any `VariantDescription` which declare any `VariantProperty`
    # `namespace :: feature :: value` unsupported on this platform or  explicitly
    #  forbidden by the user.
    if allowed_properties is not None:
        result = filter_variants_by_property(
            vdescs=result,
            allowed_properties=allowed_properties,
            forbidden_properties=forbidden_properties,
        )

    # Step 4 [Optional]
    # Remove unsupported feature values
    if filter_values:
        result = filter_unsupported_feature_values(
            vdescs=result,
            allowed_properties=allowed_properties,
            forbidden_properties=forbidden_properties,
        )

    yield from result


def sort_and_filter_supported_variants(
    vdescs: list[VariantDescription],
    supported_vprops: list[VariantProperty],
    namespace_priorities: list[VariantNamespace],
    feature_priorities: dict[VariantNamespace, list[VariantFeatureName]] | None = None,
    property_priorities: dict[
        VariantNamespace, dict[VariantFeatureName, list[VariantFeatureValue]]
    ]
    | None = None,
    forbidden_namespaces: list[VariantNamespace] | None = None,
    forbidden_features: list[VariantFeature] | None = None,
    forbidden_properties: list[VariantProperty] | None = None,
    filter_values: bool = False,
) -> list[VariantDescription]:
    """
    Sort and filter a list of `VariantDescription` objects based on their
    `VariantProperty`s.

    :param vdescs: List of `VariantDescription` objects.
    :param supported_vprops: List of `VariantProperty` objects supported on the platform
    :param namespace_priorities: Ordered list of `str` objects.
    :param feature_priorities: Ordered list of `VariantFeature` objects.
    :param property_priorities: Ordered list of `VariantProperty` objects.
    :param filter_values: Should values be filtered?
    :return: Sorted and filtered list of `VariantDescription` objects.
    """

    validate_type(vdescs, list[VariantDescription])
    validate_type(supported_vprops, list[VariantProperty])

    if namespace_priorities is None:
        namespace_priorities = []

    # Avoiding modification in place
    namespace_priorities = namespace_priorities.copy()
    supported_vprops = supported_vprops.copy()

    # ======================================================================= #
    #                               NULL VARIANT                              #
    # ======================================================================= #

    # Adding the `null-variant` to the list - always "compatible"
    if (null_variant := VariantDescription()) not in vdescs:
        """Add a null variant description to the list."""
        # This is needed to ensure that we always consider the null variant
        # to fall back on when no other variants are available.
        #
        # This can be used to provide a different default build when using
        # a variant-enabled installer.
        vdescs.append(null_variant)

    if supported_vprops is None:
        """No supported properties provided, return no variants."""
        return []

    # ======================================================================= #
    #                                FILTERING                                #
    # ======================================================================= #

    # Step 1: we remove any duplicate, or unsupported `VariantDescription` on
    #         this platform.
    filtered_vdescs = list(
        filter_variants(
            vdescs=vdescs,
            allowed_properties=supported_vprops,
            forbidden_namespaces=forbidden_namespaces,
            forbidden_features=forbidden_features,
            forbidden_properties=forbidden_properties,
            filter_values=filter_values,
        )
    )

    # ======================================================================= #
    #                                 SORTING                                 #
    # ======================================================================= #

    # Step 2: we sort the supported `VariantProperty`s based on their respective
    #         priority.
    sorted_supported_vprops = sort_variant_properties(
        vprops=supported_vprops,
        property_priorities=property_priorities,
        feature_priorities=feature_priorities,
        namespace_priorities=namespace_priorities,
    )

    # Step 3: we sort the `VariantDescription` based on the sorted supported properties
    #         and their respective priority.
    return sort_variants_descriptions(
        filtered_vdescs,
        property_priorities=sorted_supported_vprops,
    )
