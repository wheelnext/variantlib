from __future__ import annotations

import copy
import json
import string
from collections.abc import Generator
from contextlib import nullcontext
from typing import TYPE_CHECKING

import pytest
from hypothesis import HealthCheck, assume, example, given, settings
from hypothesis import strategies as st
from trycast import trycast

from tests.test_pyproject_toml import PYPROJECT_TOML
from tests.utils import get_combinations
from variantlib._internal.models import provider as pconfig
from variantlib._internal.models.provider import ProviderConfig, VariantFeatureConfig
from variantlib.api import (
    check_variant_supported,
    get_variant_environment_dict,
    get_variant_label,
    get_variants_by_priority,
    make_variant_dist_info,
    validate_variant,
)
from variantlib.constants import (
    NULL_VARIANT_LABEL,
    PYPROJECT_TOML_TOP_KEY,
    VALIDATION_FEATURE_NAME_REGEX,
    VALIDATION_NAMESPACE_REGEX,
    VALIDATION_VALUE_REGEX,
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
    VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_VARIANT_DATA_KEY,
)
from variantlib.errors import PluginError, ValidationError
from variantlib.models import variant as vconfig
from variantlib.models.variant import (
    VariantDescription,
    VariantFeature,
    VariantProperty,
    VariantValidationResult,
)
from variantlib.models.variant_info import ProviderInfo, VariantInfo
from variantlib.protocols import VariantMetadataDict

if TYPE_CHECKING:
    from collections.abc import Generator

    from pytest_mock import MockerFixture

    from variantlib._internal.plugins.loader import BasePluginLoader


def test_api_accessible() -> None:
    """Test that the API is accessible."""
    assert get_variants_by_priority is not None
    assert pconfig.VariantFeatureConfig is VariantFeatureConfig
    assert pconfig.ProviderConfig is ProviderConfig
    assert vconfig.VariantDescription is VariantDescription
    assert vconfig.VariantProperty is VariantProperty


@pytest.fixture
def configs(
    mocked_plugin_loader: BasePluginLoader,
) -> list[ProviderConfig]:
    return list(mocked_plugin_loader.get_supported_configs().values())


@pytest.mark.parametrize("explicit_null", [False, True])
def test_get_variants_by_priority_roundtrip(
    configs: list[ProviderConfig],
    explicit_null: bool,
) -> None:
    """Test that we can round-trip all combinations via variants.json and get the same
    result."""

    namespace_priorities = ["test_namespace", "second_namespace"]
    plugin_apis = {
        "test_namespace": "tests.mocked_plugins:MockedPluginA",
        "second_namespace": "tests.mocked_plugins:MockedPluginB",
    }

    # The null-variant is always the last one
    combinations: list[VariantDescription] = [
        *list(
            get_combinations(
                configs, namespace_priorities, add_null_variant=explicit_null
            )
        ),
    ]

    variants_json = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: namespace_priorities,
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            namespace: {
                VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: plugin_api,
                VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["variantlib"],
            }
            for namespace, plugin_api in plugin_apis.items()
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            vdesc.label: vdesc.to_dict()
            for vdesc in combinations
            if explicit_null or not vdesc.is_null_variant()
        },
    }

    if (typed_variants_json := trycast(VariantMetadataDict, variants_json)) is None:
        raise ValueError(
            f"Did not conform the `VariantMetadataDict` format: {variants_json}"
        )

    assert get_variants_by_priority(variants_json=typed_variants_json) == combinations


@settings(deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@example(
    [
        ProviderConfig(
            namespace="a",
            configs=[
                VariantFeatureConfig(name="a1", values=["x"], multi_value=False),
                VariantFeatureConfig(name="a2", values=["x"], multi_value=False),
            ],
        ),
        ProviderConfig(
            namespace="b",
            configs=[
                VariantFeatureConfig(name="b1", values=["x"], multi_value=False),
            ],
        ),
        ProviderConfig(
            namespace="c",
            configs=[
                VariantFeatureConfig(name="c1", values=["x"], multi_value=False),
            ],
        ),
    ]
)
@given(
    st.lists(
        min_size=1,
        max_size=3,
        unique_by=lambda provider_cfg: provider_cfg.namespace,
        elements=st.builds(
            ProviderConfig,
            namespace=st.from_regex(VALIDATION_NAMESPACE_REGEX, fullmatch=True),
            configs=st.lists(
                min_size=1,
                max_size=2,
                unique_by=lambda vfeat_cfg: vfeat_cfg.name,
                elements=st.builds(
                    VariantFeatureConfig,
                    name=st.from_regex(VALIDATION_FEATURE_NAME_REGEX, fullmatch=True),
                    values=st.lists(
                        min_size=1,
                        max_size=3,
                        unique=True,
                        elements=st.from_regex(VALIDATION_VALUE_REGEX, fullmatch=True),
                    ),
                    multi_value=st.booleans(),
                ),
            ),
        ),
    )
)
def test_get_variants_by_priority_roundtrip_fuzz(
    mocker: MockerFixture, configs: list[ProviderConfig]
) -> None:
    namespace_priorities = list({provider_cfg.namespace for provider_cfg in configs})

    def get_or_skip_combinations() -> Generator[VariantDescription]:
        for i, x in enumerate(
            get_combinations(configs, namespace_priorities, add_null_variant=False)
        ):
            assume(i < 65536)
            yield x

    # The null-variant is always the last one and implicitly added
    combinations: list[VariantDescription] = [*list(get_or_skip_combinations())]

    variants_json = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: namespace_priorities,
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            provider_cfg.namespace: {
                VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                    feature_cfg.name: feature_cfg.values
                    for feature_cfg in provider_cfg.configs
                },
                VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: [
                    feature_cfg.name for feature_cfg in provider_cfg.configs
                ],
            }
            for provider_cfg in configs
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            vdesc.label: vdesc.to_dict() for vdesc in combinations
        },
    }

    if (typed_variants_json := trycast(VariantMetadataDict, variants_json)) is None:
        raise ValueError(
            f"Did not conform the `VariantMetadataDict` format: {variants_json}"
        )

    assert get_variants_by_priority(variants_json=typed_variants_json) == combinations


@pytest.mark.parametrize(
    ("bools", "valid", "valid_strict"),
    [
        ((True,), True, True),
        ((None,), True, False),
        ((False,), False, False),
        ((True, True, True), True, True),
        ((True, True, None), True, False),
        ((None, None, None), True, False),
        ((True, True, False), False, False),
        ((True, None, False), False, False),
        ((None, None, False), False, False),
        # corner case: the base variant is also valid
        ((), True, True),
    ],
)
def test_validation_result_is_valid(
    bools: tuple[bool, ...], valid: bool, valid_strict: bool
) -> None:
    res = VariantValidationResult(
        results={
            VariantProperty(
                string.ascii_lowercase[i],
                string.ascii_lowercase[i],
                string.ascii_lowercase[i],
            ): var_res
            for i, var_res in enumerate(bools)
        },
        multi_value_violations=frozenset(),
    )
    assert res.is_valid() == valid
    assert res.is_valid(allow_unknown_plugins=False) == valid_strict


def test_validation_result_properties() -> None:
    res = VariantValidationResult(
        results={
            VariantProperty("blas", PYPROJECT_TOML_TOP_KEY, "mkl"): True,
            VariantProperty("cuda", "runtime", "12.0"): None,
            VariantProperty("blas", "invariant", "lkm"): False,
            VariantProperty("x86_64", "baseline", "v10"): False,
            VariantProperty("orange", "juice", "good"): None,
        },
        multi_value_violations=frozenset(),
    )

    assert res.invalid_properties == [
        VariantProperty("blas", "invariant", "lkm"),
        VariantProperty("x86_64", "baseline", "v10"),
    ]
    assert res.unknown_properties == [
        VariantProperty("cuda", "runtime", "12.0"),
        VariantProperty("orange", "juice", "good"),
    ]


@pytest.mark.parametrize("optional", [False, True])
def test_validate_variant(optional: bool) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "test_namespace",
            "second_namespace",
            "incompatible_namespace",
            "private",
        ],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"],
                plugin_api="tests.mocked_plugins:MockedPluginA",
                optional=optional,
            ),
            "second_namespace": ProviderInfo(
                build_requires=["variantlib"],
                plugin_api="tests.mocked_plugins:MockedPluginB",
                optional=optional,
            ),
            "incompatible_namespace": ProviderInfo(
                requires=["variantlib"],
                plugin_api="tests.mocked_plugins:MockedPluginC",
                optional=optional,
            ),
            "private": ProviderInfo(
                optional=optional,
                static_properties={"build_type": ["debug", "release"]},
            ),
        },
    )

    expected = {
        VariantProperty("test_namespace", "name1", "val1d"): True,
        VariantProperty("test_namespace", "name2", "val2d"): False,
        VariantProperty("test_namespace", "name3", "val3a"): False,
        VariantProperty("second_namespace", "name3", "val3a"): True,
        VariantProperty("second_namespace", "name3", "val3z"): False,
        VariantProperty("incompatible_namespace", "flag1", "on"): True,
        VariantProperty("incompatible_namespace", "flag2", "off"): False,
        VariantProperty("incompatible_namespace", "flag5", "on"): False,
        VariantProperty("missing_namespace", "name", "val"): None,
        VariantProperty("private", "build_type", "debug"): True,
        VariantProperty("private", "cow", "moo"): False,
    }

    # Verify whether the variant properties are valid
    res = validate_variant(
        VariantDescription(list(expected.keys()), label="test"),
        variant_info=variant_info,
    )

    assert res == VariantValidationResult(
        expected,
        multi_value_violations=frozenset(
            {
                VariantFeature(
                    namespace="second_namespace",
                    feature="name3",
                ),
            }
        ),
    )
    assert not res.is_valid()


@pytest.mark.parametrize("pyproject_toml", [None, PYPROJECT_TOML])
@pytest.mark.parametrize("label", ["foo", "xy1.2"])
@pytest.mark.parametrize("deprecated_label_param", [False, True])
def test_make_variant_dist_info(
    pyproject_toml: dict[str, VariantMetadataDict] | None,
    label: str,
    deprecated_label_param: bool,
) -> None:
    expected: VariantMetadataDict = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: [],
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {},
        VARIANT_INFO_VARIANT_DATA_KEY: {
            label: {
                "ns1": {
                    "f1": ["p1"],
                    "f2": ["p2"],
                },
                "ns2": {"f1": ["p1"]},
            },
        },
    }

    if pyproject_toml is not None:
        # we can't have build-requires in JSON, change it to requires
        pyproject_toml = copy.deepcopy(pyproject_toml)
        ns2_prov = pyproject_toml[PYPROJECT_TOML_TOP_KEY][
            VARIANT_INFO_PROVIDER_DATA_KEY
        ]["ns2"]
        ns2_prov[VARIANT_INFO_PROVIDER_REQUIRES_KEY] = ns2_prov.pop(
            VARIANT_INFO_PROVIDER_BUILD_REQUIRES_KEY
        )

        expected[VARIANT_INFO_PROVIDER_DATA_KEY].update(
            {
                "ns1": {
                    VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["ns1-provider >= 1.2.3"],
                    VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: (
                        "ns1_provider.plugin:NS1Plugin"
                    ),
                },
                "ns2": {
                    VARIANT_INFO_PROVIDER_REQUIRES_KEY: [
                        "ns2_provider; python_version >= '3.11'",
                        "old_ns2_provider; python_version < '3.11'",
                    ],
                    VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: "ns2_provider:Plugin",
                    VARIANT_INFO_PROVIDER_OPTIONAL_KEY: True,
                },
                "ns3": {
                    VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                        "f1": ["v1", "v2"],
                        "f2": ["v3", "v4"],
                    },
                    VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["f2", "f1"],
                },
                "ns4": {
                    VARIANT_INFO_PROVIDER_BUILTIN_KEY: "example",
                },
            }
        )
        expected[VARIANT_INFO_DEFAULT_PRIO_KEY].update(
            {
                VARIANT_INFO_NAMESPACE_KEY: ["ns1", "ns2", "ns3", "ns4"],
            },
        )

    vdesc = VariantDescription(
        [
            VariantProperty("ns1", "f1", "p1"),
            VariantProperty("ns1", "f2", "p2"),
            VariantProperty("ns2", "f1", "p1"),
        ],
        label=label if not deprecated_label_param else "",
    )
    old_label = vdesc.label

    warn_context = (
        pytest.warns(DeprecationWarning, match="variant_label")
        if deprecated_label_param
        else nullcontext()
    )
    with warn_context:
        assert (
            json.loads(
                make_variant_dist_info(
                    vdesc,
                    variant_info=VariantInfo.from_pyproject_toml_data(pyproject_toml)
                    if pyproject_toml is not None
                    else VariantInfo(),
                    variant_label=label if deprecated_label_param else None,
                    expand_aot_plugin_properties=False,
                )
            )
            == expected
        )

    # make sure we aren't modifying vdesc in place
    assert vdesc.label == old_label


@pytest.mark.parametrize(
    ("vdesc", "expected"),
    [
        (VariantDescription(), True),
        (
            VariantDescription(
                [
                    VariantProperty("test_namespace", "name2", "val2c"),
                    VariantProperty("second_namespace", "name3", "val3a"),
                ],
                label="test",
            ),
            True,
        ),
        (
            VariantDescription(
                [
                    VariantProperty("test_namespace", "name1", "val1c"),
                ],
                label="test",
            ),
            False,
        ),
    ],
)
def test_check_variant_supported_dist(
    vdesc: VariantDescription, expected: bool
) -> None:
    variant_json = VariantInfo(
        namespace_priorities=["test_namespace", "second_namespace"],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginA"
            ),
            "second_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginB"
            ),
        },
        variants={vdesc.hexdigest: vdesc},
    )
    if expected:
        assert check_variant_supported(variant_info=variant_json) == vdesc
    else:
        assert check_variant_supported(variant_info=variant_json) is None


def test_check_variant_supported_generic() -> None:
    # variant_info should only be used to load plugins
    variant_info = VariantInfo(
        namespace_priorities=["test_namespace", "second_namespace"],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginA"
            ),
            "second_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginB"
            ),
        },
    )

    # test the null variant
    assert check_variant_supported(
        vdesc=VariantDescription(),
        variant_info=variant_info,
    )

    # test a supported variant
    assert check_variant_supported(
        vdesc=VariantDescription(
            [
                VariantProperty("test_namespace", "name2", "val2c"),
                VariantProperty("second_namespace", "name3", "val3a"),
            ],
            label="test",
        ),
        variant_info=variant_info,
    )

    # test an usupported variant
    assert not check_variant_supported(
        vdesc=VariantDescription(
            [VariantProperty("test_namespace", "name1", "val1c")], label="test"
        ),
        variant_info=variant_info,
    )


def test_get_variant_environment_dict() -> None:
    vdesc = VariantDescription(
        [
            VariantProperty("ns1", "feat1", "val1"),
            VariantProperty("ns1", "feat2", "val2"),
            VariantProperty("ns2", "feat1", "val1"),
            VariantProperty("ns3", "feat2", "val2"),
        ],
        label="foo",
    )
    expected: dict[str, set[str] | str] = {
        "variant_features": {
            "ns1 :: feat1",
            "ns1 :: feat2",
            "ns2 :: feat1",
            "ns3 :: feat2",
        },
        "variant_namespaces": {
            "ns1",
            "ns2",
            "ns3",
        },
        "variant_properties": {
            "ns1 :: feat1 :: val1",
            "ns1 :: feat2 :: val2",
            "ns2 :: feat1 :: val1",
            "ns3 :: feat2 :: val2",
        },
        "variant_label": "foo",
    }
    assert get_variant_environment_dict(vdesc) == expected


def test_make_variant_dist_info_invalid_label():
    with (
        pytest.raises(
            ValidationError,
            match=rf"Null variant must always use {NULL_VARIANT_LABEL!r} label",
        ),
        pytest.warns(DeprecationWarning, match="variant_label"),
    ):
        make_variant_dist_info(
            VariantDescription([]), VariantInfo(), variant_label="foo"
        )
    with (
        pytest.raises(
            ValidationError,
            match=rf"{NULL_VARIANT_LABEL!r} label can be used only for the null "
            r"variant",
        ),
        pytest.warns(DeprecationWarning, match="variant_label"),
    ):
        make_variant_dist_info(
            VariantDescription([VariantProperty("a", "b", "c")]),
            VariantInfo(),
            variant_label=NULL_VARIANT_LABEL,
        )
    with (
        pytest.raises(
            ValidationError,
            match=("Value `foo/bar` must match regex"),
        ),
        pytest.warns(DeprecationWarning, match="variant_label"),
    ):
        make_variant_dist_info(
            VariantDescription([VariantProperty("a", "b", "c")]),
            VariantInfo(),
            variant_label="foo/bar",
        )


def test_get_variant_label() -> None:
    warn_ctx = pytest.warns(DeprecationWarning, match="get_variant_label")
    with warn_ctx:
        assert get_variant_label(VariantDescription()) == NULL_VARIANT_LABEL
    with warn_ctx:
        assert (
            get_variant_label(VariantDescription(), NULL_VARIANT_LABEL)
            == NULL_VARIANT_LABEL
        )
    with warn_ctx:
        assert (
            get_variant_label(
                VariantDescription([VariantProperty("a", "b", "c")], label="foo"), "foo"
            )
            == "foo"
        )
    with warn_ctx:
        assert (
            get_variant_label(
                VariantDescription(
                    [VariantProperty("a", "b", "c"), VariantProperty("d", "e", "f")],
                    label="foo",
                ),
                "foo",
            )
            == "foo"
        )

    with (
        pytest.raises(
            ValidationError,
            match=rf"Null variant must always use {NULL_VARIANT_LABEL!r} label",
        ),
        warn_ctx,
    ):
        get_variant_label(VariantDescription([]), "foo")
    with (
        pytest.raises(
            ValidationError,
            match=rf"{NULL_VARIANT_LABEL!r} label can be used only for the null "
            r"variant",
        ),
        warn_ctx,
    ):
        get_variant_label(
            VariantDescription([VariantProperty("a", "b", "c")]),
            NULL_VARIANT_LABEL,
        )
    with (
        pytest.raises(
            ValidationError,
            match=("Invalid variant label: 'foo/bar'"),
        ),
        warn_ctx,
    ):
        get_variant_label(
            VariantDescription([VariantProperty("a", "b", "c")]),
            "foo/bar",
        )


@pytest.mark.parametrize("install_time", [True, False])
def test_make_variant_dist_info_expand_aot_plugin_properties(
    install_time: bool,
) -> None:
    vdesc = VariantDescription(
        [
            VariantProperty("aot_plugin", "name1", "val1a"),
        ],
        label="test",
    )
    plugin_api = "tests.mocked_plugins:MockedAoTPlugin"
    vinfo = VariantInfo(
        namespace_priorities=["aot_plugin"],
        providers={
            "aot_plugin": ProviderInfo(
                optional=True,
                plugin_api=plugin_api,
                requires=["variantlib"] if install_time else [],
                build_requires=["variantlib"] if not install_time else [],
            )
        },
    )

    expected: VariantMetadataDict = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: ["aot_plugin"],
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            "aot_plugin": {
                VARIANT_INFO_PROVIDER_OPTIONAL_KEY: True,
            },
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            "test": {
                "aot_plugin": {
                    "name1": ["val1a"],
                }
            },
        },
    }

    provider_data = expected[VARIANT_INFO_PROVIDER_DATA_KEY]["aot_plugin"]
    if install_time:
        provider_data.update(
            {
                VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["variantlib"],
                VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: (
                    "tests.mocked_plugins:MockedAoTPlugin"
                ),
            }
        )
    else:
        provider_data.update(
            {
                VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                    "name1": ["val1a", "val1b"],
                    "name2": ["val2a", "val2b", "val2c"],
                },
                VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["name1", "name2"],
            }
        )

    assert (
        json.loads(
            make_variant_dist_info(
                vdesc,
                variant_info=vinfo,
                expand_aot_plugin_properties=True,
            )
        )
        == expected
    )

    # make sure the original VariantInfo wasn't modified
    if not install_time:
        assert vinfo.providers["aot_plugin"].build_requires == ["variantlib"]
        assert vinfo.providers["aot_plugin"].plugin_api == plugin_api


def test_make_variant_dist_info_invalid_aot_plugin_property() -> None:
    vdesc = VariantDescription(
        [
            VariantProperty("aot_plugin", "name1", "val1d"),
        ],
        label="test",
    )
    plugin_api = "tests.mocked_plugins:MockedAoTPlugin"
    vinfo = VariantInfo(
        namespace_priorities=["aot_plugin"],
        providers={
            "aot_plugin": ProviderInfo(
                build_requires=["variantlib"],
                plugin_api=plugin_api,
                optional=True,
            )
        },
    )

    with pytest.raises(
        ValidationError,
        match=r"Property 'aot_plugin :: name1 :: val1d' is not installable "
        r"according to the respective provider plugin",
    ):
        make_variant_dist_info(
            vdesc,
            variant_info=vinfo,
            expand_aot_plugin_properties=True,
        )


def test_make_variant_dist_info_invalid_aot_plugin_multi_value() -> None:
    vdesc = VariantDescription(
        [
            VariantProperty("aot_plugin", "name1", "val1a"),
        ],
        label="test",
    )
    plugin_api = "tests.mocked_plugins:MultiValueAoTPlugin"
    vinfo = VariantInfo(
        namespace_priorities=["aot_plugin"],
        providers={
            "aot_plugin": ProviderInfo(
                build_requires=["variantlib"],
                plugin_api=plugin_api,
                optional=True,
            )
        },
    )

    with pytest.raises(
        ValidationError,
        match=r"Feature 'aot_plugin :: name1' is multi-value",
    ):
        make_variant_dist_info(
            vdesc,
            variant_info=vinfo,
            expand_aot_plugin_properties=True,
        )


def test_make_variant_dist_info_really_invalid_build_plugin() -> None:
    vdesc = VariantDescription(
        [
            VariantProperty("second_namespace", "name3", "val3a"),
        ],
        label="test",
    )
    plugin_api = "tests.mocked_plugins:MockedPluginB"
    vinfo = VariantInfo(
        namespace_priorities=["second_namespace"],
        providers={
            "second_namespace": ProviderInfo(
                build_requires=["variantlib"],
                plugin_api=plugin_api,
            )
        },
    )

    with pytest.raises(
        PluginError,
        match=r"Plugins identified by API "
        r"\{\'tests.mocked_plugins:MockedPluginB\'} do not declare having all "
        "their valid properties compatible, they cannot be used with build-requires",
    ):
        make_variant_dist_info(
            vdesc,
            variant_info=vinfo,
            expand_aot_plugin_properties=True,
        )


@pytest.mark.parametrize("provider", ["builtin", "static"])
@pytest.mark.parametrize(
    "function",
    [
        "get_variants_by_priority",
        "validate_variant",
        "check_variant_supported",
    ],
)
def test_builtin_provider(provider: str, function: str) -> None:
    variants_json = VariantInfo.from_json_data(
        {
            VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
            VARIANT_INFO_DEFAULT_PRIO_KEY: {
                VARIANT_INFO_NAMESPACE_KEY: ["builtin", "static"],
            },
            VARIANT_INFO_PROVIDER_DATA_KEY: {
                "builtin": {
                    VARIANT_INFO_PROVIDER_BUILTIN_KEY: "test",
                },
                "static": {
                    VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                        "feature": ["value"],
                    },
                },
            },
            VARIANT_INFO_VARIANT_DATA_KEY: {
                "test": {
                    provider: {
                        "feature": ["value"],
                    },
                }
            },
        }
    )

    expected = (
        pytest.raises(RuntimeError, match=r"Builtin providers are not supported")
        if provider == "builtin"
        else nullcontext()
    )
    with expected:
        if function == "get_variants_by_priority":
            assert get_variants_by_priority(variants_json=variants_json) == [
                VariantDescription(
                    label="test",
                    properties=[VariantProperty("static", "feature", "value")],
                ),
            ]
        elif function == "validate_variant":
            assert validate_variant(
                variants_json.variants["test"], variants_json
            ) == VariantValidationResult(
                {
                    VariantProperty(
                        namespace="static", feature="feature", value="value"
                    ): True
                },
                frozenset(),
            )
        elif function == "check_variant_supported":
            assert (
                check_variant_supported(
                    vdesc=variants_json.variants["test"], variant_info=variants_json
                )
                == variants_json.variants["test"]
            )


def test_make_variant_dist_info_expand_aot_plugin_properties_when_not_used() -> None:
    vdesc = VariantDescription(
        [
            VariantProperty("static_provider", "name7", "val7z"),
        ],
        label="test",
    )
    plugin_api = "tests.mocked_plugins:MockedAoTPlugin"
    vinfo = VariantInfo(
        namespace_priorities=["aot_plugin", "static_provider"],
        providers={
            "aot_plugin": ProviderInfo(
                optional=True,
                plugin_api=plugin_api,
                build_requires=["variantlib"],
            ),
            "static_provider": ProviderInfo(
                static_properties={
                    "name7": ["val7z"],
                }
            ),
        },
    )

    expected: VariantMetadataDict = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: ["aot_plugin", "static_provider"],
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            "aot_plugin": {
                VARIANT_INFO_PROVIDER_OPTIONAL_KEY: True,
                VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {
                    "name1": ["val1a", "val1b"],
                    "name2": ["val2a", "val2b", "val2c"],
                },
                VARIANT_INFO_PROVIDER_FEATURE_ORDER_KEY: ["name1", "name2"],
            },
            "static_provider": {
                VARIANT_INFO_PROVIDER_STATIC_PROPERTIES_KEY: {"name7": ["val7z"]}
            },
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            "test": {
                "static_provider": {
                    "name7": ["val7z"],
                }
            },
        },
    }

    assert (
        json.loads(
            make_variant_dist_info(
                vdesc,
                variant_info=vinfo,
                expand_aot_plugin_properties=True,
            )
        )
        == expected
    )


def test_make_variant_dist_info_aot_plugin_disabled() -> None:
    with pytest.raises(
        ValidationError, match=r"Providers for namespaces {'ns2'} use `build-requires`"
    ):
        make_variant_dist_info(
            VariantDescription([]),
            variant_info=VariantInfo.from_pyproject_toml_data(PYPROJECT_TOML),
            expand_aot_plugin_properties=False,
        )


def test_get_variants_by_priority_filter(
    configs: list[ProviderConfig],
) -> None:
    namespace_priorities = ["test_namespace", "second_namespace"]
    plugin_apis = {
        "test_namespace": "tests.mocked_plugins:MockedPluginA",
        "second_namespace": "tests.mocked_plugins:NonExistingPlugin",
    }

    # The null-variant is always the last one
    combinations: list[VariantDescription] = [
        VariantDescription(
            [VariantProperty("test_namespace", "name1", "val1a")], label="foo"
        ),
        VariantDescription(
            [VariantProperty("second_namespace", "name3", "val3a")], label="bar"
        ),
        VariantDescription([], label="null"),
    ]

    variants_json = {
        VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
        VARIANT_INFO_DEFAULT_PRIO_KEY: {
            VARIANT_INFO_NAMESPACE_KEY: namespace_priorities,
        },
        VARIANT_INFO_PROVIDER_DATA_KEY: {
            namespace: {
                VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: plugin_api,
                VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["variantlib"],
            }
            for namespace, plugin_api in plugin_apis.items()
        },
        VARIANT_INFO_VARIANT_DATA_KEY: {
            vdesc.label: vdesc.to_dict() for vdesc in combinations
        },
    }

    if (typed_variants_json := trycast(VariantMetadataDict, variants_json)) is None:
        raise ValueError(
            f"Did not conform the `VariantMetadataDict` format: {variants_json}"
        )

    assert (
        get_variants_by_priority(variants_json=typed_variants_json, filter_variants=[])
        == []
    )
    assert (
        get_variants_by_priority(
            variants_json=typed_variants_json, filter_variants=["null"]
        )
        == combinations[-1:]
    )
    assert (
        get_variants_by_priority(
            variants_json=typed_variants_json, filter_variants=["foo"]
        )
        == combinations[:1]
    )
