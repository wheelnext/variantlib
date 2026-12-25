"""
Variant metadata models
=======================

.. autoclass:: VariantInfo
   :members:
.. autoclass:: ProviderInfo
   :members:
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from variantlib._internal.utils import plugin_api_from_requires
from variantlib._internal.validators.keytracking import KeyTrackingValidator
from variantlib.constants import (
    NULL_VARIANT_LABEL,
    PYPROJECT_TOML_TOP_KEY,
    VALIDATION_FEATURE_NAME_REGEX,
    VALIDATION_NAMESPACE_REGEX,
    VALIDATION_PROVIDER_PLUGIN_API_REGEX,
    VALIDATION_PROVIDER_REQUIRES_REGEX,
    VALIDATION_VALUE_REGEX,
    VALIDATION_VARIANT_LABEL_REGEX,
    VARIANT_INFO_DEFAULT_PRIO_KEY,
    VARIANT_INFO_NAMESPACE_KEY,
    VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY,
    VARIANT_INFO_PROVIDER_BUILTIN_KEY,
    VARIANT_INFO_PROVIDER_DATA_KEY,
    VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY,
    VARIANT_INFO_PROVIDER_OPTIONAL_KEY,
    VARIANT_INFO_PROVIDER_PLUGIN_API_KEY,
    VARIANT_INFO_PROVIDER_REQUIRES_KEY,
    VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY,
    VARIANT_INFO_SCHEMA_KEY,
    VARIANT_INFO_SCHEMA_SUPPORTED_URLS,
    VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_VARIANT_DATA_KEY,
)
from variantlib.errors import ValidationError
from variantlib.models.variant import VariantDescription
from variantlib.protocols import (
    VariantDescriptionDict,
    VariantFeatureName,
    VariantFeatureValue,
    VariantLabel,
    VariantMetadataDict,
    VariantNamespace,
    VariantProviderDict,
)

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Self


__all__ = [
    "ProviderInfo",
    "VariantInfo",
]


@dataclass
class ProviderInfo:
    """
    A class encapsulating individual provider information.

    As defined in :pep:`850` and :pep:`xxx`, the following four attributes are mutually
    exclusive (i.e. all but one should be at the default ``None`` or empty value):

    1. :attr:`static_properties` if static variant compatibility data is used.
    2. :attr:`requires` when a provider plugin is used at install time.
    3. :attr:`build_requires` when a provider plugin is used at build time.
    4. :attr:`builtin` when a built-in provider is used.
    """

    #: The API endpoint for the plugin, if explicitly specified in the metadata.
    #: Use :meth:`object_reference()` for the effective value.
    plugin_api: str | None = None
    #: Whether the plugin is optional. If ``True``, the provider is disabled by default
    #: and needs to be enabled explicitly.
    optional: bool = False
    # ; List of dependency specifiers for the provider plugin, if the plugin should be
    #: queried at install time.
    requires: list[str] = field(default_factory=list)
    #: The dictionary of static variant compatibility data.
    static_properties: dict[VariantFeatureName, list[VariantFeatureValue]] = field(
        default_factory=dict
    )
    #: Order of compatible features in :attr:`static_properties`.
    feature_order: list[VariantFeatureName] = field(default_factory=list)
    # ; List of dependency specifiers for the provider plugin, if the plugin should be
    #: queried at build time.
    build_requires: list[str] = field(default_factory=list)
    #: The identifier of a built-in provider, if it is one. Otherwise ``None``.
    builtin: str | None = None

    def __post_init__(self) -> None:
        if (
            bool(self.build_requires),
            bool(self.requires),
            bool(self.static_properties),
            self.builtin is not None,
        ).count(True) != 1:
            raise ValidationError(
                "Exactly one of build_requires, builtin, requires or static_properties "
                "must be provided"
            )
        if not self.build_requires and not self.requires and self.plugin_api:
            raise ValidationError(
                "plugin_api is only valid with build_requires or requires"
            )
        if not self.static_properties and self.feature_order:
            raise ValidationError("feature_order is only valid with static_properties")

    @property
    def object_reference(self) -> str:
        """
        Get effective object reference for the provider plugin.

        Returns :attr:`plugin_api` if specified, or infers the default from
        :attr:`requires` or :attr:`build_requires`. It is invalid to query this property
        if neither is set.

        :return: The object reference for provider plugin endpoint.
        """
        requires = self.requires or self.build_requires
        assert requires
        if self.plugin_api is not None:
            return self.plugin_api
        return plugin_api_from_requires(requires)

    def _to_dict(
        self,
        allow_build_requires: bool = True,
    ) -> VariantProviderDict:
        ret: VariantProviderDict = {}
        if self.requires:
            ret[VARIANT_INFO_PROVIDER_REQUIRES_KEY] = self.requires
        if self.optional:
            ret[VARIANT_INFO_PROVIDER_OPTIONAL_KEY] = self.optional
        if self.plugin_api is not None:
            ret[VARIANT_INFO_PROVIDER_PLUGIN_API_KEY] = self.plugin_api
        if self.static_properties:
            ret[VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY] = self.static_properties
        if self.feature_order:
            ret[VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY] = self.feature_order
        if self.build_requires:
            if not allow_build_requires:
                raise ValidationError(
                    "Providers with build_requires cannot be exported to JSON"
                )
            ret[VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY] = self.build_requires
        if self.builtin:
            ret[VARIANT_INFO_PROVIDER_BUILTIN_KEY] = self.builtin
        return ret


@dataclass
class VariantInfo:
    """A class encapsulating variant metadata."""

    #: All variant namespaces used in variant wheels for a given package version,
    #: ordered in decreasing priority.
    namespace_priorities: list[VariantNamespace] = field(default_factory=list)
    #: Mapping from namespaces to the their provider information.
    providers: dict[VariantNamespace, ProviderInfo] = field(default_factory=dict)
    #: Mapping from variant labels to variant properties.
    variants: dict[VariantLabel, VariantDescription] = field(default_factory=dict)

    @classmethod
    def from_pyproject_toml_data(cls: type[Self], toml_data: dict[str, Any]) -> Self:
        """
        Init from ``pyproject.toml`` data.

        :param toml_data: A dictionary of ``pyproject.toml`` contents, as read by
                          :func:`tomllib.load()` or a compatible function.
        """

        validator = KeyTrackingValidator(
            PYPROJECT_TOML_TOP_KEY, toml_data.get(PYPROJECT_TOML_TOP_KEY, {})
        )
        ret = cls()
        ret._process_common(validator, build_requires_allowed=True)
        return ret

    @classmethod
    def from_pyproject_toml_path(cls: type[Self], path: Path) -> Self:
        """
        Initial from ``pyproject.toml`` file path.

        :param path: Path to read.
        """

        with path.open("rb") as f:
            return cls.from_pyproject_toml_data(tomllib.load(f))

    @classmethod
    def from_json_data(
        cls: type[Self],
        json_data: VariantMetadataDict,
        require_one_variant: bool | VariantLabel = False,
    ) -> Self:
        """
        Init from JSON data.

        :param json_data: A dictionary of ``variant.json`` or ``*-variants.json``
                          contents, as read by :func:`json.load()` or a compatible
                          function.
        :param require_one_variant: Whether to require the variant metadata to define
                                    exactly one variant. This is the case when reading
                                    ``*.dist-info/variant.json``. If ``True`` and the
                                    condition does not hold, a
                                    :class:`~variantlib.errors.ValidationError` is
                                    raised. A label can be passed instead, in which case
                                    a specific label is required.
        """

        validator = KeyTrackingValidator(None, json_data)
        ret = cls()
        ret._process_common(
            validator, build_requires_allowed=False, verify_schema_url=True
        )

        if require_one_variant is not False:
            if len(ret.variants) != 1:
                raise ValidationError(
                    f"{len(ret.variants)} variants found, expected exactly one"
                )
            if require_one_variant not in (True, ret.variant_label):
                raise ValidationError(
                    f"Variant label {ret.variant_label} found, "
                    f"expected {require_one_variant}"
                )

        return ret

    @classmethod
    def from_json_str(
        cls: type[Self],
        json_str: bytes | str,
        require_one_variant: bool | VariantLabel = False,
    ) -> Self:
        """
        Init from JSON string.

        :param json_str: JSON data as a string or byte string.
        :param require_one_variant: Whether to require the variant metadata to define
                                    exactly one variant. This is the case when reading
                                    ``*.dist-info/variant.json``. If ``True`` and the
                                    condition does not hold, a
                                    :class:`~variantlib.errors.ValidationError` is
                                    raised. A label can be passed instead, in which case
                                    a specific label is required.
        """

        return cls.from_json_data(
            json.loads(json_str), require_one_variant=require_one_variant
        )

    def to_json_str(self) -> str:
        """Serialize as a JSON string"""
        data = self._to_dict(allow_build_requires=False)
        return json.dumps(data, indent=4, sort_keys=True)

    def copy_as_kwargs(self) -> dict[str, Any]:
        """
        Return a copy of the variant metadata, excluding variants, as a dictionary.

        :return: A dictionary mapping attribute names to deep copies of values.

        .. deprecated:: 0.2.4
           Internal method with surprising result. Use :func:`copy.deepcopy()` instead.
        """

        return {
            "namespace_priorities": list(self.namespace_priorities),
            "providers": {
                namespace: ProviderInfo(
                    optional=provider_data.optional,
                    plugin_api=provider_data.plugin_api,
                    requires=list(provider_data.requires),
                    static_properties={
                        feature: list(values)
                        for feature, values in provider_data.static_properties.items()
                    },
                    feature_order=list(provider_data.feature_order),
                    build_requires=list(provider_data.build_requires),
                    builtin=provider_data.builtin,
                )
                for namespace, provider_data in self.providers.items()
            },
        }

    def get_provider_requires(
        self,
        namespaces: set[VariantNamespace] | None = None,
        include_aot_plugins: bool = True,
    ) -> set[str]:
        """
        Get the list of requirements for provider plugins.

        Return the list of packages required to be installed, in order to use the
        provider plugins specified in the variant metadata. Install-time providers (i.e.
        providers specified via ``requires``) are always returned, but can be filtered
        via ``namespaces``. Build-time providers (``build-requires``) are returned if
        ``include_aot_plugins`` is ``True``, and are not filtered.

        :param namespaces: Return install-time providers for the specified namespaces
                           only. If not specified, all namespaces are used. Build-time
                           providers are always returned for all namespaces.
        :param include_aot_plugins: Whether to include providers specified via
                                    ``build-requires``.
        :return: A set of dependency specifiers to install all required provider
                 plugins.
        """

        if namespaces is None:
            namespaces = set(self.namespace_priorities)

        requirements = set()
        for namespace, provider in self.providers.items():
            # requires and build_requires are mutually exclusive,
            # one of them will always be empty
            if namespace in namespaces:
                requirements.update(provider.requires)
            if include_aot_plugins:
                requirements.update(provider.build_requires)
        return requirements

    def get_variant_desc(self, label: VariantLabel) -> VariantDescription | None:
        """
        Get variant description for given label, or None if not defined.

        Obtains the variant properties from the variant metadata, or the implicit
        default for the ``null`` label.

        :param label: The label to query.
        :return: The description with properties for the given label, or ``None`` if no
                 such label is defined.
        """

        if label == NULL_VARIANT_LABEL:
            return VariantDescription([], label)
        return self.variants.get(label)

    def _process_common(
        self,
        validator: KeyTrackingValidator,
        build_requires_allowed: bool,
        verify_schema_url: bool = False,
    ) -> None:
        if verify_schema_url:
            with validator.get(VARIANT_INFO_SCHEMA_KEY, str) as schema_url:
                if schema_url not in VARIANT_INFO_SCHEMA_SUPPORTED_URLS:
                    raise ValidationError(f"Unknown schema: {schema_url}")

        with (
            validator.get(VARIANT_INFO_DEFAULT_PRIO_KEY, dict[str, Any], {}),
            validator.get(
                VARIANT_INFO_NAMESPACE_KEY, list[VariantNamespace], []
            ) as namespace_priorities,
        ):
            validator.list_matches_re(VALIDATION_NAMESPACE_REGEX, 1)
            self.namespace_priorities = list(namespace_priorities)

        with validator.get(
            VARIANT_INFO_PROVIDER_DATA_KEY, dict[str, Any], {}
        ) as providers:
            validator.list_matches_re(VALIDATION_NAMESPACE_REGEX)
            namespaces = list(providers.keys())
            self.providers = {}
            for namespace in namespaces:
                with validator.get(namespace, dict[str, Any], {}):
                    provider_requires = []
                    provider_build_requires = []
                    provider_feature_order = []
                    provider_static_properties = {}

                    with validator.get(
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY, list[str], None
                    ) as requires_list:
                        if requires_list is not None:
                            validator.list_matches_re(
                                VALIDATION_PROVIDER_REQUIRES_REGEX, 1
                            )
                            provider_requires.extend(requires_list)

                    with validator.get(
                        VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY, list[str], None
                    ) as requires_list:
                        if requires_list is not None:
                            validator.list_matches_re(
                                VALIDATION_PROVIDER_REQUIRES_REGEX, 1
                            )
                            provider_build_requires.extend(requires_list)

                    with validator.get(
                        VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY,
                        list[VariantFeatureName],
                        None,
                    ) as feature_order_list:
                        if feature_order_list is not None:
                            validator.list_matches_re(VALIDATION_FEATURE_NAME_REGEX, 1)
                            provider_feature_order.extend(feature_order_list)

                    with validator.get(
                        VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY,
                        dict[VariantFeatureName, list[VariantFeatureValue]],
                        None,
                    ) as feature_dict:
                        if feature_dict is not None:
                            validator.list_matches_re(VALIDATION_FEATURE_NAME_REGEX, 1)
                            for feature_name in feature_dict:
                                with validator.get(
                                    feature_name, list[VariantFeatureValue]
                                ) as feature_values:
                                    validator.list_matches_re(VALIDATION_VALUE_REGEX, 1)
                                    provider_static_properties[feature_name] = (
                                        feature_values
                                    )

                    with validator.get(
                        VARIANT_INFO_PROVIDER_OPTIONAL_KEY, bool, False
                    ) as provider_optional:
                        pass

                    with validator.get(
                        VARIANT_INFO_PROVIDER_PLUGIN_API_KEY, str, None
                    ) as provider_plugin_api:
                        if provider_plugin_api is not None:
                            validator.matches_re(VALIDATION_PROVIDER_PLUGIN_API_REGEX)

                    with validator.get(
                        VARIANT_INFO_PROVIDER_BUILTIN_KEY, str, None
                    ) as provider_builtin:
                        pass

                    if provider_build_requires and not build_requires_allowed:
                        raise ValidationError(
                            f"{validator.key}: "
                            f"{VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY} is not "
                            f"allowed in this file"
                        )
                    if (
                        bool(provider_build_requires),
                        bool(provider_requires),
                        bool(provider_static_properties),
                        provider_builtin is not None,
                    ).count(True) != 1:
                        raise ValidationError(
                            f"{validator.key}: exactly one of "
                            f"{VARIANT_INFO_PROVIDER_REQUIRES_KEY}, "
                            f"{VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}, "
                            f"{VARIANT_INFO_PROVIDER_BUILTIN_KEY} "
                            f"or {VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY} "
                            "must be specified"
                        )
                    if (
                        not provider_requires
                        and not provider_build_requires
                        and provider_plugin_api is not None
                    ):
                        raise ValidationError(
                            f"{validator.key}: "
                            f"{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY} is valid only "
                            f"with {VARIANT_INFO_PROVIDER_REQUIRES_KEY} or "
                            f"{VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY}"
                        )
                    if feature_dict is None and feature_order_list is not None:
                        raise ValidationError(
                            f"{validator.key}: "
                            f"{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY} is valid "
                            f"only with {VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}"
                        )

                    if len(provider_static_properties) > 1 or provider_feature_order:
                        features_used = set(provider_static_properties)
                        features_with_order = set(provider_feature_order)
                        if features_used != features_with_order:
                            raise ValidationError(
                                f"{validator.key}: "
                                f"{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY} must "
                                "specify order for all keys used in "
                                f"{VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}; "
                                f"{{{', '.join(sorted(features_with_order))}}} "
                                "specified while "
                                f"{{{', '.join(sorted(features_used))}}} expected"
                            )

                    self.providers[namespace] = ProviderInfo(
                        optional=provider_optional,
                        plugin_api=provider_plugin_api,
                        requires=provider_requires,
                        static_properties=provider_static_properties,
                        feature_order=provider_feature_order,
                        build_requires=provider_build_requires,
                        builtin=provider_builtin,
                    )

        all_providers = set(self.providers.keys())
        all_providers_key = ".".join([*validator.keys, VARIANT_INFO_PROVIDER_DATA_KEY])
        namespace_prios_key = ".".join(
            [
                *validator.keys,
                VARIANT_INFO_DEFAULT_PRIO_KEY,
                VARIANT_INFO_NAMESPACE_KEY,
            ]
        )

        if set(self.namespace_priorities) != all_providers:
            raise ValidationError(
                f"{namespace_prios_key} must specify the same namespaces "
                f"as {all_providers_key} keys; currently: "
                f"{set(self.namespace_priorities)} vs. {all_providers}"
            )

        with validator.get(
            VARIANT_INFO_VARIANT_DATA_KEY, dict[str, VariantDescriptionDict], {}
        ) as variants:
            validator.list_matches_re(VALIDATION_VARIANT_LABEL_REGEX)
            variant_labels = list(variants.keys())
            self.variants = {}

            for variant_label in variant_labels:
                with validator.get(
                    variant_label,
                    VariantDescriptionDict,
                    ignore_subkeys=True,
                ) as packed_vdesc:
                    vdesc = VariantDescription.from_dict(
                        packed_vdesc, label=variant_label
                    )
                    if vdesc.is_null_variant() and variant_label != NULL_VARIANT_LABEL:
                        raise ValidationError(
                            f"Null variant must use {NULL_VARIANT_LABEL!r} label"
                        )
                    if (
                        not vdesc.is_null_variant()
                        and variant_label == NULL_VARIANT_LABEL
                    ):
                        raise ValidationError(
                            f"{NULL_VARIANT_LABEL!r} label can only be used for "
                            "the null variant"
                        )
                    self.variants[variant_label] = vdesc

        used_namespaces = {
            vprop.namespace
            for vdesc in self.variants.values()
            for vprop in vdesc.properties
        }
        missing_providers = used_namespaces - set(self.namespace_priorities)
        if missing_providers:
            variant_data_key = ".".join(
                [*validator.keys, VARIANT_INFO_VARIANT_DATA_KEY]
            )
            raise ValidationError(
                f"{all_providers_key} must list providers for all variants "
                f"listed in {variant_data_key}; missing: {missing_providers}"
            )
        assert all(label == vdesc.label for label, vdesc in self.variants.items())

    def _to_dict(
        self,
        allow_build_requires: bool = True,
    ) -> VariantMetadataDict:
        return {
            VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
            VARIANT_INFO_DEFAULT_PRIO_KEY: {
                VARIANT_INFO_NAMESPACE_KEY: self.namespace_priorities
            },
            VARIANT_INFO_PROVIDER_DATA_KEY: {
                namespace: provider_info._to_dict(  # noqa: SLF001
                    allow_build_requires=allow_build_requires
                )
                for namespace, provider_info in self.providers.items()
            },
            VARIANT_INFO_VARIANT_DATA_KEY: {
                vhash: vdesc.to_dict() for vhash, vdesc in self.variants.items()
            },
        }

    def merge(self, variant_dist_info: Self) -> None:
        """
        Merge the variant metadata from another variant wheel.

        Combine the metadata from ``variant_dist_info`` into this object, following the
        algorithm specified in :pep:`850`.

        :param variant_dist_info: Variant metadata to merge.
        :raises:
          - :class:`~variantlib.errors.ValidationError` when metadata is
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
    def variant_label(self) -> VariantLabel:
        """
        The label for the only variant in :attr:`variants`.

        Accessing this property is only valid when there is exactly one variant defined
        in the metadata. Setting it will update the label in :attr:`variant_desc`.
        """

        if len(self.variants) != 1:
            raise ValidationError(
                f"{len(self.variants)} variants found, expected exactly one"
            )
        return next(iter(self.variants.keys()))

    @variant_label.setter
    def variant_label(self, new_label: VariantLabel) -> None:
        self.variants = {
            new_label: VariantDescription(self.variant_desc.properties, label=new_label)
        }

    @property
    def variant_desc(self) -> VariantDescription:
        """
        The description (properties) for the only variant in :attr:`variants`.

        Getting this property is only valid when there is exactly one variant defined
        in the metadata. Setting it will replace the current value of :attr:`variants`.
        """

        if len(self.variants) != 1:
            raise ValidationError(
                f"{len(self.variants)} variants found, expected exactly one"
            )
        return next(iter(self.variants.values()))

    @variant_desc.setter
    def variant_desc(self, new_desc: VariantDescription) -> None:
        self.variants = {new_desc.label: new_desc}
