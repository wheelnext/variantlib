from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from variantlib._internal.models.provider import ProviderConfig, VariantFeatureConfig
from variantlib._internal.plugins.builtins import ABIDependencyBuiltinProvider
from variantlib._internal.plugins.loader import (
    PluginLoader,
)
from variantlib.models.variant_info import ProviderInfo, VariantInfo

if TYPE_CHECKING:
    import pytest_mock


@dataclass
class MockedDistribution:
    name: str
    version: str


def test_plugin_builtin_abi_dependency(mocker: pytest_mock.MockerFixture) -> None:
    variant_info = VariantInfo(
        namespace_priorities=[
            "abidep",
        ],
        providers={
            "abidep": ProviderInfo(
                builtin="abi_dependency",
            ),
        },
    )

    mocker.patch("importlib.metadata.distributions").return_value = [
        MockedDistribution("a", "4"),
        # the same distribution can appear multiple times
        MockedDistribution("b", "4.3b1"),
        MockedDistribution("b", "4.3b1"),
        MockedDistribution("c.ns", "7.2.3.post4"),
        # when multiple versions of the same package are listed, we take the last result
        MockedDistribution("d-foo", "1.2.3.4"),
        MockedDistribution("d-foo", "2.0.1.4"),
        # nonzero epoch versions are skipped
        MockedDistribution("e_benezer", "1!2.3.4"),
    ]

    with PluginLoader(
        variant_info,
        plugin_overrides={"abidep": ABIDependencyBuiltinProvider},
        include_aot_plugins=True,
    ) as loader:
        assert set(loader.namespaces) == {"abidep"}
        assert loader.get_all_configs() == {
            "abidep": ProviderConfig(
                namespace="abidep",
                configs=[
                    VariantFeatureConfig("a", ["4", "4.0", "4.0.0"], multi_value=False),
                    VariantFeatureConfig("b", ["4", "4.3", "4.3.0"], multi_value=False),
                    VariantFeatureConfig(
                        "c_ns", ["7", "7.2", "7.2.3"], multi_value=False
                    ),
                    VariantFeatureConfig(
                        "d_foo", ["2", "2.0", "2.0.1"], multi_value=False
                    ),
                ],
            ),
        }
        with pytest.raises(NotImplementedError):
            loader.get_supported_configs()
