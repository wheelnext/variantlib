from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from variantlib.constants import (
    VARIANT_INFO_DEFAULT_PRIO_KEY,
    VARIANT_INFO_NAMESPACE_KEY,
    VARIANT_INFO_PROVIDER_DATA_KEY,
    VARIANT_INFO_PROVIDER_REQUIRES_KEY,
    VARIANT_INFO_SCHEMA_KEY,
    VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_VARIANT_DATA_KEY,
)
from variantlib.errors import ValidationError
from variantlib.models.variant import VariantDescription, VariantProperty
from variantlib.models.variant_info import ProviderInfo, VariantInfo
from variantlib.variant_dist_info import VariantDistInfo

if TYPE_CHECKING:
    from pathlib import Path

VARIANT_JSON = {
    VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_DEFAULT_PRIO_KEY: {VARIANT_INFO_NAMESPACE_KEY: ["ns"]},
    VARIANT_INFO_PROVIDER_DATA_KEY: {
        "ns": {VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["ns-pkg"]}
    },
    VARIANT_INFO_VARIANT_DATA_KEY: {"test": {"ns": {"f": ["v"]}}},
}


def variant_dist_info_wrapper(*args, **kwargs):
    with pytest.warns(DeprecationWarning, match="VariantDistInfo"):
        return VariantDistInfo(*args, **kwargs)


def variant_info_wrapper(
    json_str: str | bytes, expected_label: str | None = None
) -> VariantInfo:
    return VariantInfo.from_json_str(
        json_str, require_one_variant=True if expected_label is None else expected_label
    )


@pytest.fixture(
    params=[
        variant_dist_info_wrapper,
        variant_info_wrapper,
    ]
)
def variant_json_cls(request):
    return request.param


@pytest.mark.parametrize("json_type", [str, bytes])
@pytest.mark.parametrize("expected_label", [None, "test"])
def test_variant_dist_info(
    variant_json_cls, json_type: type, expected_label: str | None
) -> None:
    vjson_str = (
        json.dumps(VARIANT_JSON)
        if json_type is str
        else json.dumps(VARIANT_JSON).encode()
    )
    variant_dist_info = variant_json_cls(vjson_str, expected_label=expected_label)
    assert variant_dist_info.namespace_priorities == ["ns"]
    assert variant_dist_info.providers == {"ns": ProviderInfo(requires=["ns-pkg"])}
    vdesc = VariantDescription([VariantProperty("ns", "f", "v")], label="test")
    assert variant_dist_info.variants == {"test": vdesc}
    assert variant_dist_info.variant_desc == vdesc
    assert variant_dist_info.variant_label == "test"


@pytest.mark.parametrize("expected_label", [None, "fancy1"])
def test_variant_dist_info_custom_label(
    variant_json_cls, expected_label: str | None
) -> None:
    vjson_str = json.dumps(VARIANT_JSON).replace("test", "fancy1")
    variant_dist_info = variant_json_cls(vjson_str, expected_label=expected_label)
    assert variant_dist_info.namespace_priorities == ["ns"]
    assert variant_dist_info.providers == {"ns": ProviderInfo(requires=["ns-pkg"])}
    vdesc = VariantDescription([VariantProperty("ns", "f", "v")], label="fancy1")
    assert variant_dist_info.variants == {"fancy1": vdesc}
    assert variant_dist_info.variant_desc == vdesc
    assert variant_dist_info.variant_label == "fancy1"


def test_variant_dist_info_multiple_variants(
    variant_json_cls, test_artifact_path: Path
) -> None:
    json_file = (
        test_artifact_path / "variant_json_files/dummy_project-1.0.0-variants.json"
    )

    if not json_file.exists() or not json_file.is_file():
        raise FileNotFoundError(f"Expected JSON file does not exist: {json_file}")

    with pytest.raises(ValidationError, match=r"10 variants.*expected exactly one"):
        variant_json_cls(json_file.read_text())


def test_new_variant_dist_info(variant_json_cls) -> None:
    variant_info = VariantInfo(
        namespace_priorities=["ns"], providers={"ns": ProviderInfo(requires=["ns-pkg"])}
    )
    variant_dist_info = (
        VariantDistInfo(variant_info)
        if variant_json_cls is VariantDistInfo
        else variant_info
    )
    vdesc = VariantDescription([VariantProperty("ns", "f", "v")], label="a")
    variant_dist_info.variant_desc = vdesc
    assert variant_dist_info.namespace_priorities == variant_info.namespace_priorities
    assert variant_dist_info.providers == variant_info.providers
    assert variant_dist_info.variant_label == "a"
    assert variant_dist_info.variant_desc == vdesc

    # changing vdesc should update the label
    vdesc2 = VariantDescription([VariantProperty("ns2", "f2", "v2")], label="b")
    variant_dist_info.variant_desc = vdesc2
    assert variant_dist_info.variant_label == "b"
    assert variant_dist_info.variant_desc == vdesc2

    # set a custom label
    variant_dist_info.variant_label = "fancy2"
    assert variant_dist_info.variant_label == "fancy2"
    assert variant_dist_info.variant_desc == VariantDescription(
        vdesc2.properties, label="fancy2"
    )

    # changing vdesc should reset the label
    variant_dist_info.variant_desc = vdesc2
    assert variant_dist_info.variant_label == "b"
    assert variant_dist_info.variant_desc == vdesc2
