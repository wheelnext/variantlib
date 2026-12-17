from __future__ import annotations

import itertools
import tomllib
from typing import TYPE_CHECKING

import pytest

from variantlib.constants import (
    NULL_VARIANT_LABEL,
    PYPROJECT_TOML_TOP_KEY,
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
    VARIANT_INFO_VARIANT_DATA_KEY,
)
from variantlib.errors import ValidationError
from variantlib.models.variant import VariantDescription, VariantProperty
from variantlib.models.variant_info import ProviderInfo, VariantInfo
from variantlib.pyproject_toml import VariantPyProjectToml
from variantlib.variants_json import VariantsJson

if TYPE_CHECKING:
    from typing import Any, Literal


TOML_DATA_MINIMAL = f"""
[project]
name = "frobnicate"
version = "1.2.3"

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_DEFAULT_PRIO_KEY}]
{VARIANT_INFO_NAMESPACE_KEY} = ["ns1", "ns2", "ns3", "ns4"]

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.ns1]
{VARIANT_INFO_PROVIDER_REQUIRES_KEY} = ["ns1-provider >= 1.2.3"]
{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY} = "ns1_provider.plugin:NS1Plugin"

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.ns2]
{VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY} = [
    "ns2_provider; python_version >= '3.11'",
    "old_ns2_provider; python_version < '3.11'",
]
{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY} = "ns2_provider:Plugin"
{VARIANT_INFO_PROVIDER_OPTIONAL_KEY} = true

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.ns3]
{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY} = ["f2", "f1"]

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.ns3.{VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}]
f1 = ["v1", "v2"]
f2 = ["v3", "v4"]

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.ns4]
{VARIANT_INFO_PROVIDER_BUILTIN_KEY} = "example"
"""

TOML_DATA = (
    TOML_DATA_MINIMAL
    + f"""

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_VARIANT_DATA_KEY}.var1]
ns1 = {{f1 = ["v1"]}}
ns2 = {{f2 = ["v2"]}}

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_VARIANT_DATA_KEY}.var2]
ns1 = {{f1 = ["v1", "v2"]}}
"""
)

PYPROJECT_TOML = tomllib.loads(TOML_DATA)


def pyproject_toml_wrapper(*args, **kwargs):
    with pytest.warns(DeprecationWarning, match="VariantPyProjectToml"):
        return VariantPyProjectToml(*args, **kwargs)


@pytest.fixture(params=[pyproject_toml_wrapper, VariantInfo.from_pyproject_toml_data])
def pyproject_toml_cls(request: pytest.FixtureRequest) -> type[VariantPyProjectToml]:
    return request.param


def test_pyproject_toml(pyproject_toml_cls) -> None:
    pyproj = pyproject_toml_cls(PYPROJECT_TOML)
    assert pyproj.namespace_priorities == ["ns1", "ns2", "ns3", "ns4"]
    assert pyproj.providers == {
        "ns1": ProviderInfo(
            requires=["ns1-provider >= 1.2.3"],
            plugin_api="ns1_provider.plugin:NS1Plugin",
        ),
        "ns2": ProviderInfo(
            build_requires=[
                "ns2_provider; python_version >= '3.11'",
                "old_ns2_provider; python_version < '3.11'",
            ],
            optional=True,
            plugin_api="ns2_provider:Plugin",
        ),
        "ns3": ProviderInfo(
            static_properties={"f1": ["v1", "v2"], "f2": ["v3", "v4"]},
            feature_order=["f2", "f1"],
        ),
        "ns4": ProviderInfo(
            builtin="example",
        ),
    }
    assert pyproj.variants == {
        "var1": VariantDescription(
            properties=[
                VariantProperty(namespace="ns1", feature="f1", value="v1"),
                VariantProperty(namespace="ns2", feature="f2", value="v2"),
            ],
            label="var1",
        ),
        "var2": VariantDescription(
            properties=[
                VariantProperty(namespace="ns1", feature="f1", value="v1"),
                VariantProperty(namespace="ns1", feature="f1", value="v2"),
            ],
            label="var2",
        ),
    }


def test_pyproject_toml_minimal(pyproject_toml_cls) -> None:
    pyproj = pyproject_toml_cls(tomllib.loads(TOML_DATA_MINIMAL))
    assert pyproj.namespace_priorities == ["ns1", "ns2", "ns3", "ns4"]
    assert pyproj.providers == {
        "ns1": ProviderInfo(
            requires=["ns1-provider >= 1.2.3"],
            plugin_api="ns1_provider.plugin:NS1Plugin",
        ),
        "ns2": ProviderInfo(
            build_requires=[
                "ns2_provider; python_version >= '3.11'",
                "old_ns2_provider; python_version < '3.11'",
            ],
            optional=True,
            plugin_api="ns2_provider:Plugin",
        ),
        "ns3": ProviderInfo(
            static_properties={"f1": ["v1", "v2"], "f2": ["v3", "v4"]},
            feature_order=["f2", "f1"],
        ),
        "ns4": ProviderInfo(
            builtin="example",
        ),
    }
    assert pyproj.variants == {}


def test_invalid_top_type(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\: expected dict\[str, typing\.Any\], "
        r"got <class 'list'>",
    ):
        pyproject_toml_cls({PYPROJECT_TOML_TOP_KEY: [123]})


@pytest.mark.parametrize(
    "table", [VARIANT_INFO_DEFAULT_PRIO_KEY, VARIANT_INFO_PROVIDER_DATA_KEY]
)
def test_invalid_table_type(pyproject_toml_cls, table: str) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{table}: expected dict\[str, "
        r"typing\.Any\], got <class 'list'>",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                    table: [123],
                }
            }
        )


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (VARIANT_INFO_NAMESPACE_KEY, r"list\[str\]"),
    ],
)
def test_invalid_priority_type(pyproject_toml_cls, key: str, expected: str) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_DEFAULT_PRIO_KEY}\."
        rf"{key}: expected {expected}, got <class 'str'>",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {key: "frobnicate"}
                }
            }
        )


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        (
            VARIANT_INFO_NAMESPACE_KEY,
            ["ns", "ns :: feature"],
            r"\[1\]: Value `ns :: feature`",
        ),
    ],
)
def test_invalid_priority_value(
    pyproject_toml_cls, key: str, value: Any, expected: str
) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_DEFAULT_PRIO_KEY}\."
        rf"{key}{expected} must match regex",
    ):
        pyproject_toml_cls(
            {PYPROJECT_TOML_TOP_KEY: {VARIANT_INFO_DEFAULT_PRIO_KEY: {key: value}}}
        )


def test_invalid_provider_namespace(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}"
        r"\[0\]: Value `invalid namespace` must match regex",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {"invalid namespace": {}},
                }
            }
        )


def test_invalid_provider_table_type(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\."
        r"ns: expected dict\[str, typing.Any\], got <class 'list'>",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {"ns": [123]},
                }
            }
        )


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (VARIANT_INFO_PROVIDER_REQUIRES_KEY, r"list\[str\]"),
        (VARIANT_INFO_PROVIDER_PLUGIN_API_KEY, r"<class 'str'>"),
    ],
)
def test_invalid_provider_data_type(
    pyproject_toml_cls, key: str, expected: str
) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns\."
        rf"{key}: expected {expected}, got <class 'int'>",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {"ns": {key: 123}},
                }
            }
        )


def test_invalid_provider_requires(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns\."
        rf"{VARIANT_INFO_PROVIDER_REQUIRES_KEY}\[1\]: Value `` must match regex",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_REQUIRES_KEY: [
                                "frobnicator >= 123",
                                "",
                            ]
                        }
                    },
                }
            }
        )


def test_invalid_provider_plugin_api(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns\."
        rf"{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY}: Value `foo:bar:baz` must match "
        r"regex",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "foo:bar:baz"}
                    },
                }
            }
        )


def test_missing_namespace_priority(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_DEFAULT_PRIO_KEY}\."
        rf"{VARIANT_INFO_NAMESPACE_KEY} must specify the same namespaces as "
        rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY} "
        r"keys; currently: \{'foo'\} vs\.",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["foo"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "foo": {
                            VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["frobnicate"],
                            VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "foo:Plugin",
                        },
                        "bar": {
                            VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["frobnicate"],
                            VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "foo:Plugin",
                        },
                    },
                }
            }
        )


def test_missing_namespace_provider(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_DEFAULT_PRIO_KEY}\."
        rf"{VARIANT_INFO_NAMESPACE_KEY} must specify the same namespaces as "
        rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY} "
        r"keys; currently: \{'ns'\} vs\. set\(\)",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["ns"]}
                }
            }
        )


def test_extra_default_priority_key(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_DEFAULT_PRIO_KEY}: "
        r"unexpected subkeys: \{'foo'\}",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                        "foo": {},
                    }
                }
            }
        )


def test_extra_provider_data_key(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\."
        r"ns: unexpected subkeys: \{'foo'\}",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["ns"]},
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "frobnicate:Plugin",
                            VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["foo"],
                            "foo": {},
                        }
                    },
                }
            }
        )


@pytest.mark.parametrize("cls", [VariantPyProjectToml, VariantsJson])
def test_conversion(pyproject_toml_cls, cls) -> None:
    pyproj = pyproject_toml_cls(PYPROJECT_TOML)
    with pytest.warns(DeprecationWarning, match=cls.__name__):
        converted = cls(pyproj)

    # Mangle the original to ensure everything was copied
    pyproj.namespace_priorities.append("ns9")
    pyproj.providers["ns9"] = ProviderInfo(requires=["foo"], plugin_api="foo:bar")
    pyproj.providers["ns2"].requires.append("frobnicate")

    assert converted.namespace_priorities == ["ns1", "ns2", "ns3", "ns4"]
    assert converted.providers == {
        "ns1": ProviderInfo(
            requires=["ns1-provider >= 1.2.3"],
            plugin_api="ns1_provider.plugin:NS1Plugin",
        ),
        "ns2": ProviderInfo(
            build_requires=[
                "ns2_provider; python_version >= '3.11'",
                "old_ns2_provider; python_version < '3.11'",
            ],
            optional=True,
            plugin_api="ns2_provider:Plugin",
        ),
        "ns3": ProviderInfo(
            static_properties={"f1": ["v1", "v2"], "f2": ["v3", "v4"]},
            feature_order=["f2", "f1"],
        ),
        "ns4": ProviderInfo(
            builtin="example",
        ),
    }

    # Non-common fields should be reset to defaults
    if isinstance(converted, VariantsJson):
        assert converted.variants == {}


def test_get_provider_requires(pyproject_toml_cls) -> None:
    pyproj = pyproject_toml_cls(PYPROJECT_TOML)
    assert pyproj.get_provider_requires() == {
        "ns1-provider >= 1.2.3",
        "ns2_provider; python_version >= '3.11'",
        "old_ns2_provider; python_version < '3.11'",
    }
    assert pyproj.get_provider_requires(include_aot_plugins=False) == {
        "ns1-provider >= 1.2.3",
    }
    assert pyproj.get_provider_requires({"ns1"}) == {
        "ns1-provider >= 1.2.3",
        "ns2_provider; python_version >= '3.11'",
        "old_ns2_provider; python_version < '3.11'",
    }
    assert pyproj.get_provider_requires({"ns1"}, include_aot_plugins=False) == {
        "ns1-provider >= 1.2.3",
    }
    assert pyproj.get_provider_requires({"ns2"}) == {
        "ns2_provider; python_version >= '3.11'",
        "old_ns2_provider; python_version < '3.11'",
    }
    assert pyproj.get_provider_requires({"ns2"}, include_aot_plugins=False) == set()


def test_no_plugin_api(pyproject_toml_cls) -> None:
    pyproject_toml = pyproject_toml_cls(
        {
            PYPROJECT_TOML_TOP_KEY: {
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["ns"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "ns": {
                        "requires": [
                            "my-plugin[foo] >= 1.2.3; python_version >= '3.10'"
                        ],
                    }
                },
            }
        }
    )
    assert pyproject_toml.providers["ns"].plugin_api is None
    assert pyproject_toml.providers["ns"].object_reference == "my_plugin"


def test_static_properties_one_feature(pyproject_toml_cls) -> None:
    pyproject_toml_cls(
        {
            PYPROJECT_TOML_TOP_KEY: {
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["ns"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "ns": {
                        VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {"f": ["v"]},
                    }
                },
            }
        }
    )


def test_static_properties_missing_priorities(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns: "
        rf"{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY} must specify order for all keys "
        rf"used in {VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}; {{f1}} specified "
        r"while {f1, f2} expected",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                                "f1": ["v"],
                                "f2": ["v"],
                            },
                            VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["f1"],
                        }
                    },
                }
            }
        )


PROVIDER_TEST_VALUES: dict[
    Literal["requires", "build-requires", "static-properties", "builtin"], Any
] = {
    VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["test"],
    VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY: ["test"],
    VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {"f": ["v"]},
    VARIANT_INFO_PROVIDER_BUILTIN_KEY: "test",
}


@pytest.mark.parametrize(
    "keys",
    [
        (),
        *itertools.combinations(PROVIDER_TEST_VALUES, 2),
        *itertools.combinations(PROVIDER_TEST_VALUES, 3),
        *itertools.combinations(PROVIDER_TEST_VALUES, 4),
    ],
)
def test_mutually_exclusive_keys(
    pyproject_toml_cls,
    keys: tuple[
        Literal["requires", "build-requires", "static-properties", "builtin"], ...
    ],
) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns: "
        rf"exactly one of {VARIANT_INFO_PROVIDER_REQUIRES_KEY}, "
        rf"{VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}, "
        rf"{VARIANT_INFO_PROVIDER_BUILTIN_KEY} or "
        rf"{VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY} must be specified",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {key: PROVIDER_TEST_VALUES[key] for key in keys}
                    },
                }
            }
        )


@pytest.mark.parametrize(
    "key",
    [VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY, VARIANT_INFO_PROVIDER_BUILTIN_KEY],
)
def test_unexpected_plugin_api(
    pyproject_toml_cls,
    key: Literal["requires", "build-requires", "static-properties", "builtin"],
) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns: "
        rf"{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY} is valid only with "
        rf"{VARIANT_INFO_PROVIDER_REQUIRES_KEY} or "
        rf"{VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY}",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "example",
                            key: PROVIDER_TEST_VALUES[key],
                        }
                    },
                }
            }
        )


@pytest.mark.parametrize(
    "requires_key",
    [VARIANT_INFO_PROVIDER_REQUIRES_KEY, VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY],
)
def test_requires_and_feature_order(pyproject_toml_cls, requires_key: str) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns: "
        rf"{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY} is valid only with "
        rf"{VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            requires_key: ["example"],
                            VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["f1", "f2"],
                        }
                    },
                }
            }
        )


def test_no_namespaces(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_DEFAULT_PRIO_KEY}\."
        rf"{VARIANT_INFO_NAMESPACE_KEY}: List must not be empty",
    ):
        pyproject_toml_cls({PYPROJECT_TOML_TOP_KEY: {}})


def test_get_variant_desc(pyproject_toml_cls) -> None:
    pyproj = pyproject_toml_cls(PYPROJECT_TOML)

    assert pyproj.get_variant_desc(NULL_VARIANT_LABEL) == VariantDescription(
        [], NULL_VARIANT_LABEL
    )
    assert pyproj.get_variant_desc("var1") == VariantDescription(
        [
            VariantProperty(namespace="ns1", feature="f1", value="v1"),
            VariantProperty(namespace="ns2", feature="f2", value="v2"),
        ],
        "var1",
    )
    assert pyproj.get_variant_desc("var2") == VariantDescription(
        [
            VariantProperty(namespace="ns1", feature="f1", value="v1"),
            VariantProperty(namespace="ns1", feature="f1", value="v2"),
        ],
        "var2",
    )
    assert pyproj.get_variant_desc("novar") is None


@pytest.mark.parametrize(
    "requires_key",
    [VARIANT_INFO_PROVIDER_REQUIRES_KEY, VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY],
)
def test_empty_requires(pyproject_toml_cls, requires_key: str) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns."
        rf"{requires_key}: List must not be empty",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            requires_key: [],
                        }
                    },
                }
            }
        )


def test_empty_static_properties(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns."
        rf"{VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}: "
        r"List must not be empty",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {},
                        }
                    },
                }
            }
        )


def test_empty_feature_order(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns."
        rf"{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY}: List must not be empty",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                                "foo": ["bar"]
                            },
                            VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: [],
                        }
                    },
                }
            }
        )


def test_invalid_feature_order(pyproject_toml_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{PYPROJECT_TOML_TOP_KEY}\.{VARIANT_INFO_PROVIDER_DATA_KEY}\.ns: "
        rf"{VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY} must specify order for all keys "
        rf"used in {VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY}; {{bar, foo}} "
        r"specified while {foo} expected",
    ):
        pyproject_toml_cls(
            {
                PYPROJECT_TOML_TOP_KEY: {
                    VARIANT_INFO_DEFAULT_PRIO_KEY: {
                        VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                    },
                    VARIANT_INFO_PROVIDER_DATA_KEY: {
                        "ns": {
                            VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                                "foo": ["bar"],
                            },
                            VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["foo", "bar"],
                        }
                    },
                }
            }
        )


def test_redundant_feature_order(pyproject_toml_cls) -> None:
    pyproject_toml_cls(
        {
            PYPROJECT_TOML_TOP_KEY: {
                VARIANT_INFO_DEFAULT_PRIO_KEY: {
                    VARIANT_INFO_NAMESPACE_KEY: ["ns"],
                },
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "ns": {
                        VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                            "foo": ["bar"],
                        },
                        VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["foo"],
                    }
                },
            }
        }
    )
