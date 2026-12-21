# =============================================================================== #
# IMPORTANT: this file is used in variantlib/plugins/_subprocess.py
#
# This file **MUST NOT** import any other `variantlib` module.
# Must be standalone.
# =============================================================================== #

"""
Protocols for the plugin API
============================

This file provides a number of protocols outlining the design of the plugin API. The
classes serve a dual purpose: they are meant to help plugin authors visualize the plugin
API, and they can also serve as abstract base classes for an actual plugin
implementation. This module is intended to be fully self-contained and standalone, and
it can be easily vendored into a plugin.

Type aliases
------------

These are convenience aliases used to make docstrings more readable. No distinct types
are defined, and the functions accept their underlying types directly.

.. autoclass:: VariantLabel
.. autoclass:: VariantNamespace
.. autoclass:: VariantFeatureName
.. autoclass:: VariantFeatureValue


Typed variant metadata dictionaries
-----------------------------------

These are typed dictionaries that can be used as type hints for variant metadata
dictionaries.

.. autoclass:: VariantMetadataDict
.. autoclass:: DefaultPrioritiesDict
.. autoclass:: VariantProviderDict
.. autoclass:: VariantDescriptionDict


Plugin API protocols
--------------------

.. autoclass:: VariantFeatureConfigType
   :members:
.. autoclass:: PluginType
   :members:
"""

from __future__ import annotations

from abc import abstractmethod
from typing import Protocol, TypeAlias, TypedDict, runtime_checkable

__all__ = [
    "DefaultPrioritiesDict",
    "PluginType",
    "VariantDescriptionDict",
    "VariantFeatureConfigType",
    "VariantFeatureName",
    "VariantFeatureValue",
    "VariantLabel",
    "VariantMetadataDict",
    "VariantNamespace",
    "VariantProviderDict",
]

# Type aliases for readability
VariantLabel: TypeAlias = str
VariantNamespace: TypeAlias = str
VariantFeatureName: TypeAlias = str
VariantFeatureValue: TypeAlias = str


# Typed dictionaries for variant metadata
# ruff: noqa: E501


class DefaultPrioritiesDict(TypedDict, total=False):
    """
    Typed dictionary for ``default-priorities`` key.

    Defined in :pep:`825`.

    :required members:
      ``namespace``: :type:`list` [ :type:`VariantNamespace` ]
        All variant namespaces used in variant wheels for a given package version,
        ordered in decreasing priority.
    """

    namespace: list[VariantNamespace]


#: Typed dictionary for ``providers`` values.
#:
#: Defined in :pep:`850`, with extensions in :pep:`xxx`.
#:
#: :required, mutually exclusive members:
#:   ``requires``: :type:`list` [ :type:`str` ]
#:     A list of one or more dependency specifiers, specifying install-time provider
#:     plugins.
#:   ``build-requires``: :type:`list` [ :type:`str` ]
#:     A list of one or more dependency specifiers, specifying build-time provider
#:     plugins (used to populate ``static-properties`` at build time). Defined in
#:     :pep:`xxx`.
#:   ``static-properties``: :type:`dict` [ :type:`VariantFeatureName`, :type:`list` [ :type:`VariantFeatureValue` ]]
#:     The dictionary of static variant compatibility data.
#:   ``builtin``: :type:`str`
#:     The unique name identifying the builtin provider specified in a PEP.
#:
#: :optional members:
#:   ``optional``: :type:`bool` = ``False``
#:     Whether the provider is optional.
#:   ``plugin-api``: :type:`str` | :type:`None`
#:     The API endpoint for the plugin. Used with ``requires`` or ``build-requires``).
#:     The default is determined from the first dependency string in these lists.
#:   ``feature-order``: :type:`list` [ :type:`VariantFeatureName` ]
#:     The list controlling the order of compatible features. Used with
#:     ``static-properties``, required if more than one feature is specified in that
#:     dictionary.
VariantProviderDict = TypedDict(
    "VariantProviderDict",
    {
        "requires": list[str],
        "build-requires": list[str],
        "static-properties": dict[VariantFeatureName, list[VariantFeatureValue]],
        "builtin": str | None,
        "optional": bool,
        "plugin-api": str | None,
        "feature-order": list[VariantFeatureName],
    },
    total=False,
)

#: Dictionary alias for variant description:
#:
#: alias of :type:`dict` [ :type:`VariantNamespace`, :type:`dict` [ :type:`VariantFeatureName`,
#: :type:`list` [ :type:`VariantFeatureValue` ]]]
#:
#: Defined in :pep:`825`.
#:
#: It has two levels. The first level keys are namespaces. The second level keys are
#: feature names, and values are sets of feature values, converted to lists and sorted
#: lexically.
VariantDescriptionDict = dict[
    VariantNamespace, dict[VariantFeatureName, list[VariantFeatureValue]]
]

#: Typed dictionary for complete variant metadata, i.e. the top-level JSON object or
#: the ``variant`` table of ``pyproject.toml``.
#:
#: Defined in :pep:`825` with extensions in :pep:`850` and :pep:`xxx`. All the keys
#: listed here are required in the ``variant.json`` and index-level metadata JSON file.
#: They may be required in ``pyproject.toml`` depending on the build backend.
#:
#: :members:
#:   ``$schema``: :type:`str`
#:     The JSON schema URL. Present only in JSON format.
#:   ``default-priorities``: :type:`DefaultPrioritiesDict`
#:     The dictionary with namespace priorities.
#:   ``providers``: :type:`dict` [ :type:`VariantNamespace`, :type:`VariantProviderDict` ]
#:     The mapping of variant namespaces into provider information.
#:   ``variants``: :type:`dict` [ :type:`VariantLabel`, :type:`VariantDescriptionDict` ]
#:     The mapping of variant labels into variant descriptions.
VariantMetadataDict = TypedDict(
    "VariantMetadataDict",
    {
        "$schema": str,
        "default-priorities": DefaultPrioritiesDict,
        "providers": dict[VariantNamespace, VariantProviderDict],
        "variants": dict[VariantLabel, VariantDescriptionDict],
    },
    total=False,
)


@runtime_checkable
class VariantFeatureConfigType(Protocol):
    """
    The protocol for variant features and their values.

    An object providing these three attributes or properties must be used as a return
    value :meth:`PluginType.get_all_configs()` and
    :meth:`PluginType.get_supported_configs()` methods.
    """

    @property
    @abstractmethod
    def name(self) -> VariantFeatureName:
        """Name of the feature"""
        raise NotImplementedError

    @property
    @abstractmethod
    def multi_value(self) -> bool:
        """
        Does this property allow multiple values per variant?

        When ``True``, the feature is allowed to have multiple corresponding values
        within a single entry in the variants dictionary. If it is ``False``, then it is
        an error to specify multiple values for the feature.
        """
        raise NotImplementedError

    @property
    @abstractmethod
    def values(self) -> list[VariantFeatureValue]:
        """
        The (possibly ordered) list of values.

        When returned by :meth:`PluginType.get_supported_configs()`, the values must be
        ordered from the most preferred to the least preferred. When returned by
        :meth:`PluginType.get_all_configs()`, the order is insignificant.
        """
        raise NotImplementedError


@runtime_checkable
class PluginType(Protocol):
    """
    The protocol for plugin API.

    The class describing the protocol used by plugins. The actual API can be implemented
    as class or static methods (optionally subclassing this class) or top-level
    functions in a module.
    """

    #: Is this plugin valid for use with ``build-requires``?
    #:
    #: If ``True``, then :meth:`get_supported_configs()` must always return the same
    #: values, irrespective of the platform used. This permits the plugin to be used via
    #: ``build-requires``, where the supported properties are recorded at build time.
    #:
    #: If the value of :meth:`get_supported_configs()` may change in any way depending
    #: on the platform used, then it must be ``False``.
    #:
    #: :optional: If not defined, ``False`` is assumed.
    all_properties_compatible: bool = False

    @classmethod
    @abstractmethod
    def get_all_configs(cls) -> list[VariantFeatureConfigType]:
        """
        Get all valid configs for the plugin.

        :return: A list of all valid variant features and their values.
        :required: All plugins must define this function.
        """
        raise NotImplementedError

    @classmethod
    @abstractmethod
    def get_supported_configs(cls) -> list[VariantFeatureConfigType]:
        """
        Get supported configs for the current system.

        :return: A list of variant features with at least one compatible value,
                 along with their compatible values. Both the feature list and
                 the value lists must be ordered from most to least preferred.
        :required: All plugins must define this function.
        """
        raise NotImplementedError
