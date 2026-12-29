from __future__ import annotations

import re
import tomllib
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from build.env import DefaultIsolatedEnv

from variantlib._internal.models.provider import ProviderConfig, VariantFeatureConfig
from variantlib._internal.plugins.loader import (
    BasePluginLoader,
    DictPluginLoader,
    EntryPointPluginLoader,
    PluginLoader,
)
from variantlib.constants import (
    PYPROJECT_TOML_TOP_KEY,
    VARIANT_INFO_DEFAULT_PRIO_KEY,
    VARIANT_INFO_NAMESPACE_KEY,
    VARIANT_INFO_PROVIDER_DATA_KEY,
    VARIANT_INFO_PROVIDER_PLUGIN_API_KEY,
    VARIANT_INFO_PROVIDER_REQUIRES_KEY,
    VARIANT_INFO_SCHEMA_KEY,
    VARIANT_INFO_SCHEMA_URL,
    VARIANT_INFO_VARIANT_DATA_KEY,
)
from variantlib.errors import PluginError, ValidationError
from variantlib.models.variant_info import ProviderInfo, VariantInfo
from variantlib.protocols import PluginType, VariantFeatureConfigType, VariantNamespace

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import ClassVar


GET_CONFIG_METHODS = ["get_all_configs", "get_supported_configs"]
RANDOM_STUFF = 123


class ClashingPlugin(PluginType):
    @classmethod
    def get_all_configs(cls) -> list[VariantFeatureConfigType]:
        return [
            VariantFeatureConfig(
                "name1", ["val1a", "val1b", "val1c", "val1d"], multi_value=False
            ),
        ]

    @classmethod
    def get_supported_configs(cls) -> list[VariantFeatureConfigType]:
        return []


class ExceptionPluginBase(PluginType):
    returned_value: ClassVar[list[VariantFeatureConfigType]]

    @classmethod
    def get_all_configs(cls) -> list[VariantFeatureConfigType]:
        return cls.returned_value

    @classmethod
    def get_supported_configs(cls) -> list[VariantFeatureConfigType]:
        return cls.returned_value


def test_get_all_configs(
    mocked_plugin_loader: BasePluginLoader,
) -> None:
    assert mocked_plugin_loader.get_all_configs() == {
        "incompatible_namespace": ProviderConfig(
            namespace="incompatible_namespace",
            configs=[
                VariantFeatureConfig(
                    name="flag1",
                    values=[
                        "on",
                    ],
                    multi_value=False,
                ),
                VariantFeatureConfig(
                    name="flag2",
                    values=[
                        "on",
                    ],
                    multi_value=False,
                ),
                VariantFeatureConfig(
                    name="flag3",
                    values=[
                        "on",
                    ],
                    multi_value=False,
                ),
                VariantFeatureConfig(
                    name="flag4",
                    values=[
                        "on",
                    ],
                    multi_value=False,
                ),
            ],
        ),
        "second_namespace": ProviderConfig(
            namespace="second_namespace",
            configs=[
                VariantFeatureConfig(
                    "name3", ["val3a", "val3b", "val3c"], multi_value=False
                ),
            ],
        ),
        "test_namespace": ProviderConfig(
            namespace="test_namespace",
            configs=[
                VariantFeatureConfig(
                    "name1", ["val1a", "val1b", "val1c", "val1d"], multi_value=False
                ),
                VariantFeatureConfig(
                    "name2", ["val2a", "val2b", "val2c"], multi_value=True
                ),
            ],
        ),
    }


def test_get_supported_configs(
    mocked_plugin_loader: BasePluginLoader,
) -> None:
    assert mocked_plugin_loader.get_supported_configs() == {
        "second_namespace": ProviderConfig(
            namespace="second_namespace",
            configs=[
                VariantFeatureConfig("name3", ["val3a"], multi_value=False),
            ],
        ),
        "test_namespace": ProviderConfig(
            namespace="test_namespace",
            configs=[
                VariantFeatureConfig("name1", ["val1a", "val1b"], multi_value=False),
                VariantFeatureConfig(
                    "name2", ["val2a", "val2b", "val2c"], multi_value=True
                ),
            ],
        ),
    }


class IncorrectListTypePlugin(ExceptionPluginBase):
    returned_value = (
        VariantFeatureConfig("k1", ["v1"], multi_value=False),
        VariantFeatureConfig("k2", ["v2"], multi_value=False),
    )  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize("method", GET_CONFIG_METHODS)
def test_get_supported_configs_incorrect_list_type(method: str) -> None:
    with (
        DictPluginLoader(
            {"test": "tests.plugins.test_loader:IncorrectListTypePlugin"}
        ) as loader,
        pytest.raises(
            PluginError,
            match=r".*"
            + re.escape(
                f"IncorrectListTypePlugin, {method}() method returned "
                "incorrect type. Expected "
                "list[_variantlib_protocols.VariantFeatureConfigType], "
                "got <class 'tuple'>"
            ),
        ),
    ):
        getattr(loader, method)()


class IncorrectListLengthPlugin(ExceptionPluginBase):
    returned_value: ClassVar[list[VariantFeatureConfigType]] = []


def test_get_configs_empty_list() -> None:
    with (
        DictPluginLoader(
            {"exception_test": "tests.plugins.test_loader:IncorrectListLengthPlugin"}
        ) as loader,
        pytest.raises(
            PluginError,
            match=r".*"
            + re.escape(
                "Provider exception_test, get_all_configs() returned no valid configs!"
            ),
        ),
    ):
        loader.get_all_configs()


class IncorrectListMemberTypePlugin(ExceptionPluginBase):
    returned_value: ClassVar[list[VariantFeatureConfigType]] = [
        {"k1": ["v1"], "k2": ["v2"]},
        1,
    ]  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize("method", GET_CONFIG_METHODS)
def test_get_configs_incorrect_list_member_type(method: str) -> None:
    with (
        DictPluginLoader(
            {"test": "tests.plugins.test_loader:IncorrectListMemberTypePlugin"}
        ) as loader,
        pytest.raises(
            PluginError,
            match=r".*"
            + re.escape(
                f"IncorrectListMemberTypePlugin, {method}() method returned "
                "incorrect type. Expected "
                "list[_variantlib_protocols.VariantFeatureConfigType], "
                "got list["
            )
            + r"(?:typing\.Union\[_variantlib_protocols\.VariantFeatureConfigType, "
            + r"(?:dict, int|int, dict)\]"
            + r"|_variantlib_protocols\.VariantFeatureConfigType \| "
            + r"(?:dict \| int|int \| dict))\]",
        ),
    ):
        getattr(loader, method)()


def test_namespace_missing_module() -> None:
    with (
        pytest.raises(
            PluginError,
            match=(
                r"Loading the plugin from 'tests.no_such_module:foo' failed: "
                r"No module named 'tests.no_such_module'"
            ),
        ),
        DictPluginLoader({"test": "tests.no_such_module:foo"}),
    ):
        pass


def test_namespace_incorrect_name() -> None:
    with (
        pytest.raises(
            PluginError,
            match=(
                r"Loading the plugin from 'tests.plugins.test_loader:no_such_name' "
                r"failed: module 'tests.plugins.test_loader' has no attribute "
                "'no_such_name'"
            ),
        ),
        DictPluginLoader({"test": "tests.plugins.test_loader:no_such_name"}),
    ):
        pass


class IncompletePlugin:
    @classmethod
    def get_supported_configs(cls) -> list[VariantFeatureConfigType]:
        return []


def test_namespace_incorrect_type() -> None:
    with (
        pytest.raises(
            PluginError,
            match=r"'tests.plugins.test_loader:RANDOM_STUFF' does not meet "
            r"the PluginType prototype: 123 \(missing attributes: "
            r"get_all_configs, get_supported_configs\)",
        ),
        DictPluginLoader({"test": "tests.plugins.test_loader:RANDOM_STUFF"}),
    ):
        pass


@pytest.mark.parametrize("cls", ["IncompletePlugin"])
def test_namespace_instantiation_returns_incorrect_type(
    cls: type,
) -> None:
    with (
        pytest.raises(
            PluginError,
            match=re.escape(
                f"'tests.plugins.test_loader:{cls}' does not meet the PluginType "
                "prototype: <class 'tests.plugins.test_loader.IncompletePlugin'> "
                "(missing attributes: get_all_configs)"
            ),
        ),
        DictPluginLoader({"test": f"tests.plugins.test_loader:{cls}"}),
    ):
        pass


def test_namespaces(
    mocked_plugin_loader: BasePluginLoader,
) -> None:
    assert mocked_plugin_loader.namespaces == {
        "test_namespace",
        "second_namespace",
        "incompatible_namespace",
    }


def test_non_callable_plugin() -> None:
    plugins = {
        "test_namespace": "tests.mocked_plugins:IndirectPath.MoreIndirection.object_a",
        "second_namespace": "tests.mocked_plugins:OBJECT_B",
    }
    with DictPluginLoader(plugins) as loader:
        assert loader.namespaces == {"test_namespace", "second_namespace"}


def test_plugin_module() -> None:
    with DictPluginLoader(
        {
            "module_namespace": "tests.mocked_plugin_as_module",
        }
    ) as loader:
        assert loader.namespaces == {"module_namespace"}


def test_load_plugin_invalid_arg() -> None:
    with (
        pytest.raises(ValidationError),
        DictPluginLoader({"test": "tests.mocked_plugins:foo:bar"}),
    ):
        pass


@pytest.mark.parametrize(
    "variant_info",
    [
        VariantInfo(
            namespace_priorities=[
                "test_namespace",
                "second_namespace",
                "incompatible_namespace",
                "one_more",
            ],
            providers={
                "test_namespace": ProviderInfo(
                    requires=["variantlib"],
                    plugin_api="tests.mocked_plugins:MockedPluginA",
                ),
                "second_namespace": ProviderInfo(
                    requires=["variantlib"],
                    plugin_api="tests.mocked_plugins:MockedPluginB",
                ),
                "one_more": ProviderInfo(
                    requires=["variantlib"],
                    plugin_api="tests.mocked_plugins:NoSuchClass",
                    optional=True,
                ),
            },
        ),
        VariantInfo.from_pyproject_toml_data(
            tomllib.loads(f"""
[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_DEFAULT_PRIO_KEY}]
{VARIANT_INFO_NAMESPACE_KEY} = ["test_namespace", "second_namespace"]

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.test_namespace]
{VARIANT_INFO_PROVIDER_REQUIRES_KEY} = ["variantlib"]
{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY} = "tests.mocked_plugins:MockedPluginA"

[{PYPROJECT_TOML_TOP_KEY}.{VARIANT_INFO_PROVIDER_DATA_KEY}.second_namespace]
{VARIANT_INFO_PROVIDER_REQUIRES_KEY} = ["variantlib"]
{VARIANT_INFO_PROVIDER_PLUGIN_API_KEY} = "tests.mocked_plugins:MockedPluginB"
""")
        ),
        VariantInfo.from_json_data(
            {
                VARIANT_INFO_SCHEMA_KEY: VARIANT_INFO_SCHEMA_URL,
                VARIANT_INFO_DEFAULT_PRIO_KEY: {
                    VARIANT_INFO_NAMESPACE_KEY: ["test_namespace", "second_namespace"]
                },
                VARIANT_INFO_PROVIDER_DATA_KEY: {
                    "test_namespace": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["variantlib"],
                        VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: (
                            "tests.mocked_plugins:MockedPluginA"
                        ),
                    },
                    "second_namespace": {
                        VARIANT_INFO_PROVIDER_REQUIRES_KEY: ["variantlib"],
                        VARIANT_INFO_PROVIDER_PLUGIN_API_KEY: (
                            "tests.mocked_plugins:MockedPluginB"
                        ),
                    },
                },
                VARIANT_INFO_VARIANT_DATA_KEY: {},
            }
        ),
    ],
)
def test_load_plugins_from_variant_info(variant_info: VariantInfo) -> None:
    with PluginLoader(variant_info) as loader:
        assert set(loader.namespaces) == {"test_namespace", "second_namespace"}


def test_load_plugins_from_entry_points(mocked_entry_points: None) -> None:
    with EntryPointPluginLoader() as loader:
        assert set(loader.namespaces) == {
            "test_namespace",
            "second_namespace",
            "incompatible_namespace",
        }


def test_plugin_in_venv(test_plugin_package_req: str) -> None:
    variant_info = VariantInfo(
        namespace_priorities=["installable_plugin"],
        providers={
            "installable_plugin": ProviderInfo(
                plugin_api="test_plugin_package",
                requires=[test_plugin_package_req],
            ),
        },
    )

    with DefaultIsolatedEnv() as venv:
        venv.install([test_plugin_package_req])
        with PluginLoader(
            variant_info, venv_python_executable=Path(venv.python_executable)
        ) as loader:
            assert set(loader.namespaces) == {"installable_plugin"}


def test_no_plugin_api(
    test_artifact_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    test_plugin_package_req: str,
) -> None:
    monkeypatch.setenv("PYTHONPATH", str(test_artifact_path / "test-plugin-package"))

    variant_info = VariantInfo(
        namespace_priorities=["installable_plugin"],
        providers={
            "installable_plugin": ProviderInfo(
                requires=[test_plugin_package_req],
            ),
        },
    )

    with PluginLoader(variant_info) as loader:
        assert set(loader.namespaces) == {"installable_plugin"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (False, False),
        (True, True),
        ([], False),
        (["test_namespace"], False),
        (["second_namespace"], True),
        (["second_namespace", "test_namespace"], True),
        (["frobnicate"], False),
        (["frobnicate", "second_namespace"], True),
    ],
)
def test_optional_plugins(value: bool | list[VariantNamespace], expected: bool) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "test_namespace",
            "second_namespace",
        ],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginA"
            ),
            "second_namespace": ProviderInfo(
                requires=["variantlib"],
                plugin_api="tests.mocked_plugins:MockedPluginB",
                optional=True,
            ),
        },
    )

    expected_namespaces = {"test_namespace"}
    if expected:
        expected_namespaces.add("second_namespace")
    with PluginLoader(variant_info, enable_optional_plugins=value) as loader:
        assert set(loader.namespaces) == expected_namespaces


@pytest.mark.parametrize(
    "loader_call",
    [
        partial(PluginLoader, VariantInfo(), include_aot_plugins=True),
        partial(DictPluginLoader, {}),
    ],
)
def test_empty_plugin_list(loader_call: Callable[[], BasePluginLoader]) -> None:
    with loader_call() as loader:
        assert loader.namespaces == set()
        assert loader.get_all_configs() == {}
        assert loader.get_supported_configs() == {}


@pytest.mark.parametrize(
    "value",
    [
        [],
        ["test_namespace"],
        ["second_namespace"],
        ["second_namespace", "test_namespace"],
        ["frobnicate"],
        ["frobnicate", "second_namespace"],
    ],
)
def test_filter_plugins(value: list[VariantNamespace]) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "test_namespace",
            "second_namespace",
        ],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginA"
            ),
            "second_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginB"
            ),
        },
    )

    expected_namespaces = set(value)
    expected_namespaces.discard("frobnicate")
    with PluginLoader(variant_info, filter_plugins=value) as loader:
        assert set(loader.namespaces) == expected_namespaces


@pytest.mark.parametrize("include_aot_plugins", [False, True])
def test_package_defined_properties(include_aot_plugins: bool) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "test_namespace",
            "second_namespace",
            "private",
        ],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginA"
            ),
            "second_namespace": ProviderInfo(
                build_requires=["variantlib"],
                plugin_api="tests.mocked_plugins:MockedPluginB",
            ),
            "private": ProviderInfo(
                static_properties={
                    "baz": ["v5", "v6"],
                },
            ),
        },
    )

    namespaces = {"test_namespace", "private"}
    configs = {
        "test_namespace": ProviderConfig(
            namespace="test_namespace",
            configs=[
                VariantFeatureConfig(
                    name="name1",
                    values=[
                        "val1a",
                        "val1b",
                    ],
                    multi_value=False,
                ),
                VariantFeatureConfig(
                    name="name2",
                    values=[
                        "val2a",
                        "val2b",
                        "val2c",
                    ],
                    multi_value=True,
                ),
            ],
        ),
        "private": ProviderConfig(
            namespace="private",
            configs=[
                VariantFeatureConfig(
                    name="baz",
                    values=[
                        "v5",
                        "v6",
                    ],
                    multi_value=False,
                ),
            ],
        ),
    }

    if include_aot_plugins:
        namespaces.add("second_namespace")
        # Note: technically a plugin returning a different value is not a valid use.
        # However, here it is used to verify that the correct code path is used.
        configs["second_namespace"] = ProviderConfig(
            namespace="second_namespace",
            configs=[
                VariantFeatureConfig(
                    name="name3",
                    values=[
                        "val3a",
                    ],
                    multi_value=False,
                )
            ],
        )

    with PluginLoader(variant_info, include_aot_plugins=include_aot_plugins) as loader:
        assert loader.namespaces == namespaces
        assert loader.get_supported_configs() == configs
        if include_aot_plugins:
            configs["test_namespace"].configs[0].values.extend(["val1c", "val1d"])
            configs["second_namespace"].configs[0].values.extend(["val3b", "val3c"])

            assert loader.get_all_configs() == configs
        else:
            with pytest.raises(AssertionError):
                loader.get_all_configs()


def plugin_use_expected(
    namespace: str, optional: bool, enabled: bool | list[str]
) -> bool:
    if optional is False:
        return True
    if enabled in (False, True):
        return enabled
    assert isinstance(enabled, list)
    return namespace in enabled


@pytest.mark.parametrize(
    ("optional", "enabled"),
    [
        (False, False),
        (True, False),
        (True, True),
        (True, ["private"]),
        (True, ["another"]),
    ],
)
def test_package_defined_properties_optional(
    optional: bool, enabled: bool | list[str]
) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "private",
        ],
        providers={
            "private": ProviderInfo(
                optional=optional,
                static_properties={
                    "baz": ["v5", "v6"],
                },
            ),
        },
    )

    namespaces = {"private"}
    configs = {
        "private": ProviderConfig(
            namespace="private",
            configs=[
                VariantFeatureConfig(
                    name="baz",
                    values=[
                        "v5",
                        "v6",
                    ],
                    multi_value=False,
                ),
            ],
        ),
    }
    if not plugin_use_expected("private", optional, enabled):
        namespaces = set()
        configs = {}

    with PluginLoader(variant_info, enable_optional_plugins=enabled) as loader:
        assert set(loader.namespaces) == namespaces
        assert loader.get_supported_configs() == configs


class MockedPluginOverride(PluginType):
    @classmethod
    def get_all_configs(cls) -> list[VariantFeatureConfigType]:
        return [
            VariantFeatureConfig("ov1", ["ov1val", "ov2val"], multi_value=False),
        ]

    @classmethod
    def get_supported_configs(cls) -> list[VariantFeatureConfigType]:
        return [
            VariantFeatureConfig("ov1", ["ov1val"], multi_value=False),
        ]


@pytest.mark.parametrize(
    ("optional", "enabled"),
    [
        (False, False),
        (True, False),
        (True, True),
        (True, ["private"]),
        (True, ["another"]),
    ],
)
def test_plugin_overrides(optional: bool, enabled: bool | list[str]) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "test_namespace",
            "second_namespace",
        ],
        providers={
            "test_namespace": ProviderInfo(
                requires=["variantlib"],
                plugin_api="tests.mocked_plugins:PluginThatDoesNotExist",
                optional=optional,
            ),
            "second_namespace": ProviderInfo(
                requires=["variantlib"], plugin_api="tests.mocked_plugins:MockedPluginB"
            ),
        },
    )

    expected_namespaces = {"second_namespace"}
    expected_all_configs = {
        "second_namespace": ProviderConfig(
            namespace="second_namespace",
            configs=[
                VariantFeatureConfig(
                    "name3", ["val3a", "val3b", "val3c"], multi_value=False
                ),
            ],
        )
    }
    expected_supported_configs = {
        "second_namespace": ProviderConfig(
            namespace="second_namespace",
            configs=[
                VariantFeatureConfig("name3", ["val3a"], multi_value=False),
            ],
        )
    }

    if plugin_use_expected("test_namespace", optional, enabled):
        expected_namespaces.add("test_namespace")
        expected_all_configs["test_namespace"] = ProviderConfig(
            namespace="test_namespace",
            configs=[
                VariantFeatureConfig("ov1", ["ov1val", "ov2val"], multi_value=False),
            ],
        )
        expected_supported_configs["test_namespace"] = ProviderConfig(
            namespace="test_namespace",
            configs=[
                VariantFeatureConfig("ov1", ["ov1val"], multi_value=False),
            ],
        )

    with PluginLoader(
        variant_info,
        plugin_overrides={"test_namespace": MockedPluginOverride},
        include_aot_plugins=True,
        enable_optional_plugins=enabled,
    ) as loader:
        assert set(loader.namespaces) == expected_namespaces
        assert loader.get_all_configs() == expected_all_configs
        assert loader.get_supported_configs() == expected_supported_configs


@pytest.mark.parametrize(
    ("optional", "enabled"),
    [
        (False, False),
        (True, False),
        (True, True),
        (True, ["test_namespace"]),
        (True, ["another"]),
    ],
)
def test_plugin_overrides_builtin(optional: bool, enabled: bool | list[str]) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "test_namespace",
        ],
        providers={
            "test_namespace": ProviderInfo(
                builtin="frobnicate",
                optional=optional,
            ),
        },
    )

    expected = (
        nullcontext()
        if plugin_use_expected("test_namespace", optional, enabled)
        else pytest.raises(RuntimeError)
    )

    with (
        expected,
        PluginLoader(
            variant_info,
            plugin_overrides={"test_namespace": MockedPluginOverride},
            include_aot_plugins=True,
            enable_optional_plugins=enabled,
        ) as loader,
    ):
        assert set(loader.namespaces) == {"test_namespace"}
        assert loader.get_all_configs() == {
            "test_namespace": ProviderConfig(
                namespace="test_namespace",
                configs=[
                    VariantFeatureConfig(
                        "ov1", ["ov1val", "ov2val"], multi_value=False
                    ),
                ],
            ),
        }
        assert loader.get_supported_configs() == {
            "test_namespace": ProviderConfig(
                namespace="test_namespace",
                configs=[
                    VariantFeatureConfig("ov1", ["ov1val"], multi_value=False),
                ],
            ),
        }
