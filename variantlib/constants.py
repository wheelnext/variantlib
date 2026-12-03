from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from typing import Literal

__all__ = [
    "NULL_VARIANT_LABEL",
    "PYPROJECT_TOML_TOP_KEY",
    "VALIDATION_FEATURE_NAME_REGEX",
    "VALIDATION_FEATURE_REGEX",
    "VALIDATION_NAMESPACE_REGEX",
    "VALIDATION_PROPERTY_REGEX",
    "VALIDATION_PROVIDER_PLUGIN_API_REGEX",
    "VALIDATION_PROVIDER_REQUIRES_REGEX",
    "VALIDATION_PYTHON_PACKAGE_NAME_REGEX",
    "VALIDATION_VALUE_REGEX",
    "VALIDATION_VARIANT_LABEL_REGEX",
    "VALIDATION_WHEEL_NAME_REGEX",
    "VARIANT_DIST_INFO_FILENAME",
    "VARIANT_INFO_DEFAULT_PRIO_KEY",
    "VARIANT_INFO_NAMESPACE_KEY",
    "VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY",
    "VARIANT_INFO_PROVIDER_BUILTIN_KEY",
    "VARIANT_INFO_PROVIDER_DATA_KEY",
    "VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY",
    "VARIANT_INFO_PROVIDER_OPTIONAL_KEY",
    "VARIANT_INFO_PROVIDER_PLUGIN_API_KEY",
    "VARIANT_INFO_PROVIDER_REQUIRES_KEY",
    "VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY",
    "VARIANT_INFO_SCHEMA_KEY",
    "VARIANT_INFO_SCHEMA_URL",
    "VARIANT_INFO_VARIANT_DATA_KEY",
    "PriorityJsonDict",
    "ProviderPluginJsonDict",
    "VariantInfoJsonDict",
    "VariantsJsonDict",
]


NULL_VARIANT_LABEL = "null"
CONFIG_FILENAME = "variants.toml"
VARIANT_DIST_INFO_FILENAME = "variant.json"

# Common variant info keys (used in pyproject.toml and variants.json)
VARIANT_INFO_DEFAULT_PRIO_KEY: Literal["default-priorities"] = "default-priorities"
VARIANT_INFO_NAMESPACE_KEY: Literal["namespace"] = "namespace"
VARIANT_INFO_PROVIDER_DATA_KEY: Literal["providers"] = "providers"
VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY: Literal["build-requires"] = "build-requires"
VARIANT_INFO_PROVIDER_OPTIONAL_KEY: Literal["optional"] = "optional"
VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: Literal["plugin-api"] = "plugin-api"
VARIANT_INFO_PROVIDER_REQUIRES_KEY: Literal["requires"] = "requires"
VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: Literal["static-properties"] = (
    "static-properties"
)
VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: Literal["feature-order"] = "feature-order"
VARIANT_INFO_PROVIDER_BUILTIN_KEY: Literal["builtin"] = "builtin"
VARIANT_INFO_SCHEMA_KEY: Literal["$schema"] = "$schema"
VARIANT_INFO_SCHEMA_URL = "https://variants-schema.wheelnext.dev/v0.2.0.json"
VARIANT_INFO_VARIANT_DATA_KEY: Literal["variants"] = "variants"

PYPROJECT_TOML_TOP_KEY = "variant"

VALIDATION_VARIANT_LABEL_REGEX = re.compile(r"[0-9a-z._]+")

VALIDATION_NAMESPACE_REGEX = re.compile(r"[a-z0-9_]+")
VALIDATION_FEATURE_NAME_REGEX = re.compile(r"[a-z0-9_]+")
VALIDATION_VALUE_REGEX = re.compile(r"[a-z0-9_.]+")

VALIDATION_FEATURE_REGEX = re.compile(
    rf"""
    (?P<namespace>{VALIDATION_NAMESPACE_REGEX.pattern})
    \s* :: \s*
    (?P<feature>{VALIDATION_FEATURE_NAME_REGEX.pattern})
""",
    re.VERBOSE,
)

VALIDATION_PROPERTY_REGEX = re.compile(
    rf"""
    (?P<namespace>{VALIDATION_NAMESPACE_REGEX.pattern})
    \s* :: \s*
    (?P<feature>{VALIDATION_FEATURE_NAME_REGEX.pattern})
    \s* :: \s*
    (?P<value>{VALIDATION_VALUE_REGEX.pattern})
""",
    re.VERBOSE,
)

VALIDATION_PROVIDER_PLUGIN_API_REGEX = re.compile(
    r"""
    (?P<module> [\w.]+)
    (?: \s* : \s*
      (?P<attr> [\w.]+)
    )?
    """,
    re.VERBOSE,
)
VALIDATION_PROVIDER_REQUIRES_REGEX = re.compile(r"[\S ]+")


# VALIDATION_PYTHON_PACKAGE_NAME_REGEX = re.compile(r"[^\s-]+?")
# Per PEP 508: https://peps.python.org/pep-0508/#names
VALIDATION_PYTHON_PACKAGE_NAME_REGEX = re.compile(
    r"[A-Z0-9]|[A-Z0-9][A-Z0-9._-]*[A-Z0-9]", re.IGNORECASE
)
VALIDATION_WHEEL_NAME_REGEX = re.compile(
    r"(?P<base_wheel_name>                "  # <base_wheel_name> group (without variant)
    r"  (?P<namever>                      "  # "namever" group contains <name>-<ver>
    r"    (?P<name>[^\s-]+?)              "  # <name>
    r"    - (?P<ver>[^\s-]*?)             "  # "-" <ver>
    r"  )                                 "  # close "namever" group
    r"  (?: - (?P<build>\d[^-]*?) )?      "  # optional "-" <build>
    r"  - (?P<pyver>[^\s-]+?)             "  # "-" <pyver> tag
    r"  - (?P<abi>[^\s-]+?)               "  # "-" <abi> tag
    r"  - (?P<plat>[^\s-]+?)              "  # "-" <plat> tag
    r")                                   "  # end of <base_wheel_name> group
    r"(?: - (?P<variant_label>            "  # optional <variant_label>
    rf"     {VALIDATION_VARIANT_LABEL_REGEX.pattern}"
    r"    )                               "
    r")?                                  "
    r"\.whl                               "  # ".whl" suffix
    r"                                    ",
    re.VERBOSE,
)


# ======================== Json TypedDict for the JSON format ======================== #

# NOTE: Unfortunately, it is not possible as of today to use variables in the definition
#       of TypedDict. Similarly also impossible to use the normal "class format" if a
#       key uses the characted `-`.
#
#       For all these reasons and easier future maintenance - these classes have been
#       added to this file instead of a more "format definition" file.


class PriorityJsonDict(TypedDict, total=False):
    namespace: list[str]


ProviderPluginJsonDict = TypedDict(
    "ProviderPluginJsonDict",
    {
        "build-requires": list[str],
        "optional": bool,
        "plugin-api": str | None,
        "requires": list[str],
        "static-properties": dict[str, list[str]],
        "feature-order": list[str],
        "builtin": str | None,
    },
    total=False,
)

VariantInfoJsonDict = dict[str, dict[str, list[str]]]


VariantsJsonDict = TypedDict(
    "VariantsJsonDict",
    {
        "$schema": str,
        "default-priorities": PriorityJsonDict,
        "providers": dict[str, ProviderPluginJsonDict],
        "variants": dict[str, VariantInfoJsonDict],
    },
    total=False,
)
