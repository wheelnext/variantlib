"""
High-level API
==============

This module provides a high-level implementations of the algorithms specified in
:pep:`825`. The API is divided into two parts:

1. Functions aimed at software consuming variant wheels, such as installers.
2. Functions aimed at producing variant wheels, such as build backends.

The API is designed under the assumption that the tools in question already support
regular wheels, and provides for integrating the needed variant support into the
existing code. For example, the library does not operate on wheels themselves, but
rather on the contents of variant metadata file that the caller is expected to read and
write from the archive.


Variant provider support
------------------------

The functions defined here may call into :pep:`850` variant providers. The calls are
done in a subprocess, using the Python interpreter passed as ``venv_python_executable``,
or ``sys.executable`` if the parameter is not passed. The caller is responsible for
ensuring that a compatible version of necessary provider plugins were securely installed
in the environment (usually obtaining the requirement list using
:meth:`VariantInfo.get_provider_requires()
<variantlib.models.variant_info.VariantInfo.get_provider_requires>`).

.. note::

   The provider support is subject to change, to account for security requirements of
   :pep:`850`.


Consuming variant wheels
------------------------

There are two primary functions intended for variant wheel consumers:

1. :func:`check_variant_supported()` that is passed the metadata from a single variant
   wheel, and verifies whether said variant is compatible with the current system. For
   example, it can be used when the user specifies a wheel to install directly.

2. :func:`get_variants_by_priority()` that is passed combined wheel variant metadata
   (usually from the index-level metadata) and returns a list of variants that are
   compatible with the system, in order of preference. For example, it can be used when
   the user requests installing a specified package.

Both functions operate on variant metadata only, and are not concerned with other wheel
metadata, such as platform compatibility tags. Both of them return filtered instances of
:class:`~variantlib.models.variant.VariantDescription`. The description for the
ultimately selected variant should be then passed to
:func:`get_variant_environment_dict()`, to obtain the values needed to process
environment markers in the wheel's dependencies.

Reference
'''''''''

.. autofunction:: variantlib.api.check_variant_supported
.. autofunction:: variantlib.api.get_variants_by_priority
.. autofunction:: variantlib.api.get_variant_environment_dict


Producing variant wheels
------------------------

The producer-level API provides functions needed to create variant wheels.

The :func:`validate_variant()` function is used to verify whether the specified
combination of variant properties is valid. Per :pep:`xxx` performing this verification
is not strictly required, but it can be helpful to avoid typos and other errors that
would result in a wheel that can't be installed.

The :func:`make_variant_dist_info()` function is used to prepare the variant metadata.
It returns a string that needs to be written into the ``*.dist-info/variant.json`` file
in the variant wheel.


Reference
'''''''''

.. autofunction:: variantlib.api.validate_variant
.. autofunction:: variantlib.api.make_variant_dist_info


Deprecated helpers
------------------

.. autofunction:: variantlib.api.get_variant_label
"""

from __future__ import annotations

import copy
import itertools
import logging
import pathlib
import warnings
from typing import TYPE_CHECKING

from variantlib._internal.configuration import VariantConfiguration
from variantlib._internal.plugins.loader import PluginLoader
from variantlib._internal.resolver.lib import (
    filter_variants,
    sort_and_filter_supported_variants,
)
from variantlib._internal.utils import (
    aggregate_feature_priorities,
    aggregate_namespace_priorities,
    aggregate_property_priorities,
)
from variantlib.constants import (
    NULL_VARIANT_LABEL,
    VALIDATION_VARIANT_LABEL_REGEX,
)
from variantlib.errors import ValidationError
from variantlib.models.variant import (
    VariantDescription,
    VariantFeature,
    VariantValidationResult,
)
from variantlib.models.variant_info import VariantInfo

if TYPE_CHECKING:
    from variantlib.protocols import VariantLabel, VariantMetadataDict, VariantNamespace

logger = logging.getLogger(__name__)

__all__ = [
    "check_variant_supported",
    "get_variant_environment_dict",
    "get_variant_label",
    "get_variants_by_priority",
    "make_variant_dist_info",
    "validate_variant",
]


def get_variants_by_priority(
    *,
    variants_json: VariantMetadataDict | VariantInfo,
    venv_python_executable: str | pathlib.Path | None = None,
    enable_optional_plugins: bool | list[VariantNamespace] = False,
    filter_variants: list[VariantLabel] | None = None,
) -> list[VariantDescription]:
    """
    Determine compatible variants and return them in order of preference.

    Check all the variants listed in the index-level variant metadata file
    ``variants_json`` for compatibility, and order them by preference using the
    algorithm specified in :pep:`825`. The returned values will be filtered to list only
    the properties that were compatible with the system.

    :param variants_json: A loaded index-level variant metadata file, either as
                          deserialized JSON or a
                          :class:`~variantlib.models.variant_info.VariantInfo` instance.
    :param venv_python_executable: Path to the Python executable used to load provider
                                   plugins. If not specified, ``sys.executable`` will be
                                   used.
    :param enable_optional_plugins: Enable optional plugins. Can either be a boolean to
                                    enable or disable all optional plugins, or a list of
                                    namespaces to enable.
    :param filter_variants: Consider only variant labels in the provided list. If not
                            specified, all variants in the metadata are used.
    :return: The list of compatible variant description, from the most preferable to the
             least preferable. If no variants are compatible, an empty list is returned.
    """

    supported_vprops = []
    if not isinstance(variants_json, VariantInfo):
        variants_json = VariantInfo.from_json_data(variants_json)
    if filter_variants is None:
        filter_variants = list(variants_json.variants)

    assert all(vdesc.label == label for label, vdesc in variants_json.variants.items())

    venv_python_executable = (
        venv_python_executable
        if venv_python_executable is None
        else pathlib.Path(venv_python_executable)
    )

    with PluginLoader(
        variant_info=variants_json,
        venv_python_executable=venv_python_executable,
        enable_optional_plugins=enable_optional_plugins,
        filter_plugins=list(
            {
                vprop.namespace
                for vdesc in variants_json.variants.values()
                if vdesc.label in filter_variants
                for vprop in vdesc.properties
            }
        ),
    ) as plugin_loader:
        supported_vprops = list(
            itertools.chain.from_iterable(
                provider_cfg.to_list_of_properties()
                for provider_cfg in plugin_loader.get_supported_configs().values()
            )
        )

    config = VariantConfiguration.get_config()

    return sort_and_filter_supported_variants(
        [
            vdesc
            for vdesc in variants_json.variants.values()
            if vdesc.label in filter_variants
        ],
        supported_vprops,
        namespace_priorities=aggregate_namespace_priorities(
            config.namespace_priorities,
            variants_json.namespace_priorities,
        ),
        feature_priorities=aggregate_feature_priorities(
            config.feature_priorities,
            {
                namespace: provider.feature_order
                for namespace, provider in variants_json.providers.items()
            },
        ),
        property_priorities=aggregate_property_priorities(
            config.property_priorities,
        ),
        filter_values=True,
    )


def validate_variant(
    variant_desc: VariantDescription,
    variant_info: VariantInfo,
    venv_python_executable: str | pathlib.Path | None = None,
) -> VariantValidationResult:
    """
    Verify the correctness of variant description.

    Check whether the properties found in the specified variant description are valid
    according to the providers. Note that this function does not determine whether the
    properties are compatible with the current system, merely that the providers accept
    them. This is intended to be used while building variant wheels, to protect against
    typos that could result in wheels that cannot be installed.

    :param variant_desc: Variant description to validate.
    :param variant_info: Variant metadata. Used to determine the providers used.
    :param venv_python_executable: Path to the Python executable used to load provider
                                   plugins. If not specified, ``sys.executable`` will be
                                   used.
    :return: A :class:`~variantlib.models.variant.VariantValidationResult` encompassing
             the validation result.
    """

    venv_python_executable = (
        venv_python_executable
        if venv_python_executable is None
        else pathlib.Path(venv_python_executable)
    )

    with PluginLoader(
        variant_info=variant_info,
        venv_python_executable=venv_python_executable,
        enable_optional_plugins=True,
        filter_plugins=list({vprop.namespace for vprop in variant_desc.properties}),
        include_aot_plugins=True,
    ) as plugin_loader:
        configs = {
            namespace: {
                cfeat.name: (cfeat.values, cfeat.multi_value)
                for cfeat in configs.configs
            }
            for namespace, configs in plugin_loader.get_all_configs().items()
        }

    return VariantValidationResult(
        results={
            vprop: None
            if vprop.namespace not in configs
            else (
                vprop.value
                in configs[vprop.namespace].get(vprop.feature, ([], False))[0]
            )
            for vprop in variant_desc.properties
        },
        multi_value_violations=frozenset(
            {
                VariantFeature(namespace, feature)
                for namespace, features in configs.items()
                for feature, (_, multi_value) in features.items()
                if not multi_value
                and len(
                    [
                        True
                        for vprop in variant_desc.properties
                        if vprop.namespace == namespace and vprop.feature == feature
                    ]
                )
                > 1
            }
        ),
    )


def make_variant_dist_info(
    vdesc: VariantDescription,
    variant_info: VariantInfo,
    variant_label: VariantLabel | None = None,
    # TODO: make it always True? Or raise when False and build-requires is found?
    expand_aot_plugin_properties: bool = True,
    venv_python_executable: str | pathlib.Path | None = None,
) -> str:
    """
    Prepare and return the variant metadata as a JSON string.

    Prepare the variant metadata (the ``*.dist-info/variant.json`` file) for a variant
    wheel. Combines the metadata from ``variant_info`` with the variant description in
    ``vdesc``, optionally querying build-time providers to obtain the missing compatible
    property lists.

    :param vdesc: The description for the variant being built.
    :param variant_info: Variant metadata to copy. Used to fill namespace priorities and
                         provider information, and to load build-time plugins.
    :param expand_aot_plugin_properties: Enables querying build-time plugins, and
                                         replacing their declarations with static
                                         properties. If ``False``,
                                         :class:`~variantlib.errors.ValidationError`
                                         will be thrown if ``build-requires``
                                         are used.
    :param variant_label: Overrides the variant label. Deprecated; set the label in
                          ``vdesc`` instead.
    :param venv_python_executable: Path to the Python executable used to load provider
                                   plugins. If not specified, ``sys.executable`` will be
                                   used.
    :return: The generated contents of ``variant.json``, as a string.
    """

    # If we have been parsed VariantInfo, copy it.
    # If not, start with an empty class.
    variant_info = copy.deepcopy(variant_info)
    variant_info.variant_desc = copy.deepcopy(vdesc)
    if variant_label is not None:
        warnings.warn(
            "Passing variant_label is deprecated, provide VariantDescription() "
            "with label instead",
            stacklevel=2,
            category=DeprecationWarning,
        )
        variant_info.variant_label = variant_label

    build_namespaces = {
        ns
        for ns, provider_info in variant_info.providers.items()
        if provider_info.build_requires
    }
    if build_namespaces:
        if not expand_aot_plugin_properties:
            raise ValidationError(
                f"Providers for namespaces {build_namespaces} use `build-requires`, "
                "but called with expand_aot_plugin_properties=False. The resulting "
                "variant metadata would be invalid."
            )
        venv_python_executable = (
            venv_python_executable
            if venv_python_executable is None
            else pathlib.Path(venv_python_executable)
        )

        with PluginLoader(
            variant_info=variant_info,
            venv_python_executable=venv_python_executable,
            enable_optional_plugins=True,
            filter_plugins=list(build_namespaces),
            include_aot_plugins=True,
        ) as plugin_loader:
            configs = plugin_loader.get_supported_configs(require_fixed=True).values()

        for config in configs:
            if config.namespace not in build_namespaces:
                continue
            assert variant_info.providers[config.namespace].build_requires
            variant_info.providers[config.namespace].build_requires = []
            variant_info.providers[config.namespace].plugin_api = None
            variant_info.providers[config.namespace].static_properties = {}
            for vfeat in config.configs:
                if vfeat.multi_value:
                    raise ValidationError(
                        f"Feature '{config.namespace} :: {vfeat.name}' is "
                        "multi-value, which is invalid for ahead-of-time plugins"
                    )
                variant_info.providers[config.namespace].static_properties[
                    vfeat.name
                ] = vfeat.values

            # set feature-order only if at least 2 features defined
            if len(config.configs) > 1:
                variant_info.providers[config.namespace].feature_order = [
                    vfeat.name for vfeat in config.configs
                ]

        # Validate that we did not end up using an unsupported property.
        # This could happen in two cases:
        # 1. validate_variant() was not called.
        # 2. The plugin's get_supported_configs() does not match its
        #    get_all_configs().
        # Both are invalid, therefore we just raise an exception.
        for vprop in vdesc.properties:
            if vprop.namespace not in build_namespaces:
                continue
            if vprop.value not in variant_info.providers[
                vprop.namespace
            ].static_properties.get(vprop.feature, []):
                raise ValidationError(
                    f"Property {vprop.to_str()!r} is not installable according to the "
                    "respective provider plugin, which is invalid for ahead-of-time "
                    "plugins"
                )

    return variant_info.to_json_str()


def check_variant_supported(
    *,
    vdesc: VariantDescription | None = None,
    variant_info: VariantInfo,
    venv_python_executable: str | pathlib.Path | None = None,
    enable_optional_plugins: bool | list[VariantNamespace] = False,
) -> VariantDescription | None:
    """
    Check if variant is compatible and return a filtered description.

    Check whether the variant is compatible with the running system (according to the
    providers), and filter down its description to the properties that were actually
    compatible. A specific variant description can either be provided directly as
    ``vdesc``, or it will be taken from the variant metadata in ``variant_info``.

    :param vdesc: Variant description to check. If not provided, ``variant_info`` must
                  be listing a single variant, and the description is taken from it.
    :param variant_info: Variant metadata. Used to determine the providers used, and
                         optionally provides the default for ``vdesc``.
    :param venv_python_executable: Path to the Python executable used to load provider
                                   plugins. If not specified, ``sys.executable`` will be
                                   used.
    :param enable_optional_plugins: Enable optional plugins. Can either be a boolean to
                                    enable or disable all optional plugins, or a list of
                                    namespaces to enable.
    :return: If the variant is compatible, the variant description filtered to list only
             the properties that were compatible. If it is not compatible, ``None``.
    """

    if vdesc is None:
        if variant_info is None:
            raise TypeError("vdesc or variant_info must be provided")
        if len(variant_info.variants) != 1:
            raise ValueError("variant_info must describe exactly one variant")
        vdesc = next(iter(variant_info.variants.values()))

    venv_python_executable = (
        venv_python_executable
        if venv_python_executable is None
        else pathlib.Path(venv_python_executable)
    )

    with PluginLoader(
        variant_info=variant_info,
        venv_python_executable=venv_python_executable,
        enable_optional_plugins=enable_optional_plugins,
        filter_plugins=list({vprop.namespace for vprop in vdesc.properties}),
    ) as plugin_loader:
        supported_vprops = list(
            itertools.chain.from_iterable(
                provider_cfg.to_list_of_properties()
                for provider_cfg in plugin_loader.get_supported_configs().values()
            )
        )

    VariantConfiguration.get_config()

    filtered = list(
        filter_variants(
            vdescs=[vdesc],
            allowed_properties=supported_vprops,
            filter_values=True,
        )
    )
    return filtered[0] if filtered else None


def get_variant_environment_dict(
    variant_desc: VariantDescription,
) -> dict[str, set[str] | str]:
    """
    Get the dictionary of environment marker values.

    Get the dictionary mapping :pep:`825` variant environment markers to their values,
    for the specified ``variant_desc``. The description must only contain properties
    that are compatible with the system; the values returned by
    :func:`check_variant_supported()` and :func:`get_variants_by_priority()` meet that
    requirement.

    :param variant_desc: Variant description to process. Must only contain properties
                         compatible with the system.
    :return: A dictionary mapping environment marker names to their values, suitable for
             passing to :external:meth:`packaging.markers.Marker.evaluate()`.
    """

    ret: dict[str, set[str] | str] = {
        "variant_namespaces": {vprop.namespace for vprop in variant_desc.properties},
        "variant_features": {
            vprop.feature_object.to_str() for vprop in variant_desc.properties
        },
        "variant_properties": {vprop.to_str() for vprop in variant_desc.properties},
        "variant_label": variant_desc.label,
    }
    return ret


def get_variant_label(
    variant_desc: VariantDescription,
    custom_label: VariantLabel | None = None,
) -> str:
    """
    Get the label for the specified variant.

    .. deprecated:: 0.2.0 query
                    :attr:`VariantDescription.label
                    <variantlib.models.variant.VariantDescription.label>`
                    instead.

    :param variant_desc: The variant description to get the label for.
    :param custom_label: If specified, overrides the return value.
    :return: ``custom_label`` if specified, the label from ``variant_desc`` otherwise.
    """

    warnings.warn(
        "get_variant_label() is deprecated, use VariantDescription.label instead",
        stacklevel=2,
        category=DeprecationWarning,
    )

    if custom_label is None:
        return variant_desc.label

    if variant_desc.is_null_variant():
        if custom_label != NULL_VARIANT_LABEL:
            raise ValidationError(
                f"Null variant must always use {NULL_VARIANT_LABEL!r} label"
            )
    elif custom_label == NULL_VARIANT_LABEL:
        raise ValidationError(
            f"{NULL_VARIANT_LABEL!r} label can be used only for the null variant"
        )
    elif not VALIDATION_VARIANT_LABEL_REGEX.fullmatch(custom_label):
        raise ValidationError(
            f"Invalid variant label: {custom_label!r} "
            f"(must consist only of alphanumeric characters, underscores and dots)"
        )
    return custom_label
