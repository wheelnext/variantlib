from __future__ import annotations

import copy
import json
import re
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from variantlib.constants import (
    NULL_VARIANT_LABEL,
    VARIANT_INFO_DEFAULT_PRIO_KEY,
    VARIANT_INFO_NAMESPACE_KEY,
    VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY,
    VARIANT_INFO_PROVIDER_DATA_KEY,
    VARIANT_INFO_PROVIDER_PLUGIN_API_KEY,
    VARIANT_INFO_PROVIDER_REQUIRES_KEY,
    VARIANT_INFO_SCHEMA_KEY,
    VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_VARIANT_DATA_KEY,
)
from variantlib.errors import ValidationError
from variantlib.models.variant import VariantDescription, VariantProperty
from variantlib.models.variant_info import ProviderInfo, VariantInfo
from variantlib.pyproject_toml import VariantPyProjectToml
from variantlib.variants_json import VariantsJson

if TYPE_CHECKING:
    from variantlib.protocols import (
        DefaultPrioritiesDict,
        VariantMetadataDict,
        VariantProviderDict,
    )


def variants_json_wrapper(*args, **kwargs):
    with pytest.warns(DeprecationWarning, match="VariantsJson"):
        return VariantsJson(*args, **kwargs)


@pytest.fixture(params=[variants_json_wrapper, VariantInfo.from_json_data])
def variants_json_cls(request: pytest.FixtureRequest):
    return request.param


def test_validate_variants_json(variants_json_cls) -> None:
    json_file = Path(
        "tests/artifacts/variant_json_files/dummy_project-1.0.0-variants.json"
    )
    assert json_file.exists(), "Expected JSON file does not exist"

    # Read the Variants JSON file
    with json_file.open() as f:
        data = json.load(f)

    variants_json = variants_json_cls(data)
    assert variants_json.variants == {
        NULL_VARIANT_LABEL: VariantDescription(),
        "03e04d5e": VariantDescription(
            label="03e04d5e",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="architecture",
                    value="mother",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value="4",
                ),
            ],
        ),
        "36028aca": VariantDescription(
            label="36028aca",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="architecture",
                    value="deepthought",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_accuracy",
                    value="10",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value="10",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="humor",
                    value="0",
                ),
                VariantProperty(
                    namespace="fictional_tech",
                    feature="quantum",
                    value="foam",
                ),
            ],
        ),
        "3f7188c1": VariantDescription(
            label="3f7188c1",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="architecture",
                    value="hal9000",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_accuracy",
                    value="0",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value="6",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="humor",
                    value="2",
                ),
            ],
        ),
        "7db6d39f": VariantDescription(
            label="7db6d39f",
            properties=[
                VariantProperty(
                    namespace="fictional_tech",
                    feature="quantum",
                    value="superposition",
                ),
                VariantProperty(
                    namespace="fictional_tech",
                    feature="risk_exposure",
                    value="25",
                ),
                VariantProperty(
                    namespace="fictional_tech",
                    feature="technology",
                    value="auto_chef",
                ),
            ],
        ),
        "808c7f9d": VariantDescription(
            label="808c7f9d",
            properties=[
                VariantProperty(
                    namespace="fictional_tech",
                    feature="quantum",
                    value="foam",
                ),
                VariantProperty(
                    namespace="fictional_tech",
                    feature="risk_exposure",
                    value="1000000000",
                ),
                VariantProperty(
                    namespace="fictional_tech",
                    feature="technology",
                    value="improb_drive",
                ),
            ],
        ),
        "80fa16ff": VariantDescription(
            label="80fa16ff",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="architecture",
                    value="tars",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_accuracy",
                    value="8",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value="8",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="humor",
                    value="10",
                ),
            ],
        ),
        "3351fc6a": VariantDescription(
            label="3351fc6a",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value=str(value),
                )
                for value in range(4, 6)
            ],
        ),
        "181830db": VariantDescription(
            label="181830db",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value=str(value),
                )
                for value in range(4, 8)
            ],
        ),
        "72c47fce": VariantDescription(
            label="72c47fce",
            properties=[
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value="7",
                ),
                VariantProperty(
                    namespace="fictional_hw",
                    feature="compute_capability",
                    value="8",
                ),
            ],
        ),
    }
    assert variants_json.namespace_priorities == ["fictional_hw", "fictional_tech"]
    assert variants_json.providers == {
        "fictional_hw": ProviderInfo(
            requires=["provider-fictional-hw == 1.0.0"],
            plugin_api="provider_fictional_hw.plugin:FictionalHWPlugin",
        ),
        "fictional_tech": ProviderInfo(
            requires=["provider-fictional-tech == 1.0.0"],
            plugin_api="provider_fictional_tech.plugin:FictionalTechPlugin",
        ),
    }


@pytest.mark.parametrize("cls", [VariantPyProjectToml, VariantsJson])
def test_conversion(cls: type[VariantPyProjectToml | VariantsJson]) -> None:
    json_file = Path(
        "tests/artifacts/variant_json_files/dummy_project-1.0.0-variants.json"
    )
    assert json_file.exists(), "Expected JSON file does not exist"

    # Read the Variants JSON file
    with json_file.open() as f:
        data = json.load(f)

    # Convert
    with pytest.warns(DeprecationWarning, match="VariantsJson"):
        variants_json = VariantsJson(data)
    with pytest.warns(DeprecationWarning, match=cls.__name__):
        converted = cls(variants_json)

    # Mangle variants_json to ensure everything was copied
    variants_json.namespace_priorities.append("ns")
    variants_json.providers["ns"] = ProviderInfo(requires=["bar"], plugin_api="foo:bar")
    variants_json.providers["fictional_tech"].requires.append("frobnicate")

    assert converted.namespace_priorities == ["fictional_hw", "fictional_tech"]
    assert converted.providers == {
        "fictional_hw": ProviderInfo(
            requires=["provider-fictional-hw == 1.0.0"],
            plugin_api="provider_fictional_hw.plugin:FictionalHWPlugin",
        ),
        "fictional_tech": ProviderInfo(
            requires=["provider-fictional-tech == 1.0.0"],
            plugin_api="provider_fictional_tech.plugin:FictionalTechPlugin",
        ),
    }

    # Non-common fields should be reset to defaults
    if isinstance(converted, VariantsJson):
        assert converted.variants == {}


def test_to_str(variants_json_cls) -> None:
    variant_info = VariantInfo(
        namespace_priorities=["ns2", "ns1"],
        providers={
            "ns1": ProviderInfo(
                requires=["ns1-pkg >= 1.0.0", "ns1-dep"],
                plugin_api="ns1_pkg:Plugin",
            ),
            "ns2": ProviderInfo(requires=["ns2_pkg"], plugin_api="ns2_pkg:Plugin"),
        },
    )
    variants_json = (
        variants_json_cls(variant_info)
        if variants_json_cls is VariantsJson
        else variant_info
    )
    vdesc1 = VariantDescription(
        [
            VariantProperty("ns1", "f1", "v1"),
            VariantProperty("ns2", "f2", "v1"),
        ],
        label="a",
    )
    vdesc2 = VariantDescription(
        [
            VariantProperty("ns2", "f2", "v2"),
        ],
        label="b",
    )
    variants_json.variants = {
        "a": vdesc1,
        "b": vdesc2,
    }
    assert json.loads(variants_json.to_json_str()) == {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: ["ns2", "ns1"],
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            "ns1": {
                VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["ns1-pkg >= 1.0.0", "ns1-dep"],
                VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "ns1_pkg:Plugin",
            },
            "ns2": {
                VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["ns2_pkg"],
                VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "ns2_pkg:Plugin",
            },
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            "a": {"ns1": {"f1": ["v1"]}, "ns2": {"f2": ["v1"]}},
            "b": {"ns2": {"f2": ["v2"]}},
        },
    }


def test_roundtrip(variants_json_cls) -> None:
    json_file = Path(
        "tests/artifacts/variant_json_files/dummy_project-1.0.0-variants.json"
    )
    data = json_file.read_text()
    variants_json = variants_json_cls(json.loads(data))
    assert json.loads(variants_json.to_json_str()) == json.loads(data)


def test_merge_variants(variants_json_cls) -> None:
    priority_data: DefaultPrioritiesDict = {
        VARIANT_INFO_NAMESPACE_KEY: ["a", "b"],
    }

    provider_data: dict[str, VariantProviderDict] = {
        "a": {
            VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["a"],
            VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "a:A",
        },
        "b": {
            VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["b"],
            VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "b:B",
        },
    }

    json_a: VariantMetadataDict = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: priority_data,
        VARIANT_INFO_PROVIDER_DATA_KEY: provider_data,
        VARIANT_INFO_VARIANT_DATA_KEY: {
            "foo": {
                "a": {
                    "a": ["a"],
                },
                "b": {
                    "b": ["c"],
                },
            }
        },
    }
    json_b: VariantMetadataDict = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: ["a"],
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            "a": provider_data["a"],
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            "bar": {
                "a": {
                    "a": ["c"],
                },
            }
        },
    }
    merged = variants_json_cls(
        {
            VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
            VARIANT_INFO_DEFAULT_PRIO_KEY: priority_data,
            VARIANT_INFO_PROVIDER_DATA_KEY: provider_data,
            VARIANT_INFO_VARIANT_DATA_KEY: {
                "bar": {
                    "a": {
                        "a": ["c"],
                    },
                },
                "foo": {
                    "a": {
                        "a": ["a"],
                    },
                    "b": {
                        "b": ["c"],
                    },
                },
            },
        }
    )

    # Test that merging itself does not change anything.
    v1 = variants_json_cls(json_a)
    v2 = variants_json_cls(json_a)
    v1.merge(v2)
    assert v1 == v2

    # Test merging json_b.
    v2 = variants_json_cls(json_b)
    v1.merge(v2)
    assert v1 == merged

    # Merging stuff again should not change anything.
    v1.merge(v2)
    assert v1 == merged
    v1.merge(v1)
    assert v1 == merged

    # If we merge the other way around, we should get requires reversed.
    merged.providers["a"].requires.reverse()
    v2.merge(v1)
    assert v2 == merged
    v2.merge(v2)
    assert v2 == merged

    # Merging it back to v1 should not affect order.
    merged.providers["a"].requires.reverse()
    v1.merge(v2)
    assert v1 == merged

    # Test for mismatches in default priorities.
    _json_data = copy.deepcopy(json_a)
    _json_data[VARIANT_INFO_DEFAULT_PRIO_KEY][VARIANT_INFO_NAMESPACE_KEY] = ["b", "a"]
    with pytest.raises(
        ValidationError,
        match=rf"Inconsistency in {VARIANT_INFO_DEFAULT_PRIO_KEY}\."
        rf"{VARIANT_INFO_NAMESPACE_KEY}",
    ):
        v1.merge(variants_json_cls(_json_data))

    # Test for mismatches in provider information.
    _json_data = copy.deepcopy(json_b)
    _json_data[VARIANT_INFO_PROVIDER_DATA_KEY]["a"][
        VARIANT_INFO_PROVIDER_PLUGIN_API_KEY
    ] = "test:Test"
    with pytest.raises(
        ValidationError,
        match=rf"Inconsistency in {VARIANT_INFO_PROVIDER_DATA_KEY}\.a",
    ):
        v1.merge(variants_json_cls(_json_data))

    _json_data = copy.deepcopy(json_a)
    _json_data[VARIANT_INFO_VARIANT_DATA_KEY]["foo"] = {
        "a": {
            "a": ["a"],
        },
    }
    with pytest.raises(
        ValidationError,
        match=rf"Inconsistency in {VARIANT_INFO_VARIANT_DATA_KEY}\.foo",
    ):
        v1.merge(variants_json_cls(_json_data))


def test_null_variant_label(variants_json_cls):
    with pytest.raises(
        ValidationError,
        match=rf"{NULL_VARIANT_LABEL!r} label can be used only for the null variant",
    ):
        variants_json_cls(
            {
                VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "x": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["dummy-dep"],
                    }
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {
                    NULL_VARIANT_LABEL: {"x": {"y": ["z"]}}
                },
            }
        )
    with pytest.raises(
        ValidationError,
        match=rf"Null variant must always use {NULL_VARIANT_LABEL!r} label",
    ):
        variants_json_cls(
            {
                VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "x": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["dummy-dep"],
                    }
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {"zuul": {}},
            }
        )


def test_build_requires(variants_json_cls):
    with pytest.raises(
        ValidationError,
        match=rf"{VARIANT_INFO_PROVIDER_DATA_KEY}.x: "
        rf"{VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY} is not allowed in this file",
    ):
        variants_json_cls(
            {
                VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "x": {
                        VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY: ["example"],
                    }
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {"test": {"x": {"y": ["z"]}}},
            }
        )


def test_missing_provider_for_variant(variants_json_cls) -> None:
    with pytest.raises(
        ValidationError,
        match=rf"{VARIANT_INFO_PROVIDER_DATA_KEY} must list providers for all "
        rf"variants listed in {VARIANT_INFO_VARIANT_DATA_KEY}",
    ):
        variants_json_cls(
            {
                VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "x": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["example"],
                    }
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {"test": {"z": {"y": ["x"]}}},
            }
        )


def test_missing_schema() -> None:
    with pytest.raises(
        ValidationError,
        match=re.escape(f"{VARIANT_INFO_SCHEMA_KEY}: required key not found"),
    ):
        VariantInfo.from_json_data(
            {
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "x": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["example"],
                    }
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {"test": {"x": {"y": ["z"]}}},
            }
        )


@pytest.mark.parametrize(
    ("schema_url", "valid"),
    [
        # early versions, not compatible anymore
        ("https://variants-schema.wheelnext.dev/v0.0.3.json", False),
        # PEP 825 schema, does not support providers
        ("https://variants-schema.wheelnext.dev/peps/825/v0.1.0.json", False),
        # PEP 850 schema, legacy/accidental URL
        ("https://variants-schema.wheelnext.dev/v0.2.0.json", True),
        # PEP 850 schema, modern URL
        ("https://variants-schema.wheelnext.dev/peps/850/v0.2.0.json", True),
    ],
)
def test_schema_compat(schema_url: str, valid: bool) -> None:
    expected = (
        nullcontext()
        if valid
        else pytest.raises(
            ValidationError, match=re.escape(f"Unknown schema: {schema_url}")
        )
    )
    with expected:
        VariantInfo.from_json_data(
            {
                VARIANT_INFO_SCHEMA_KEY: schema_url,
                VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["x"]},
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "x": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["example"],
                    }
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {"test": {"x": {"y": ["z"]}}},
            }
        )
