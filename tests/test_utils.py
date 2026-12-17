from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.utils import get_combinations
from variantlib._internal.models.provider import ProviderConfig
from variantlib._internal.utils import (
    aggregate_feature_priorities,
    aggregate_namespace_priorities,
    aggregate_property_priorities,
)
from variantlib.models.variant import VariantDescription, VariantProperty

if TYPE_CHECKING:
    from variantlib._internal.models.provider import ProviderConfig
    from variantlib._internal.plugins.loader import BasePluginLoader


@pytest.fixture
def configs(
    mocked_plugin_loader: BasePluginLoader,
) -> list[ProviderConfig]:
    return list(mocked_plugin_loader.get_supported_configs().values())


def test_get_combinations(configs: list[ProviderConfig]) -> None:
    """Test `get_combinations` yields the expected result in the right order."""
    val1a = VariantProperty("test_namespace", "name1", "val1a")
    val1b = VariantProperty("test_namespace", "name1", "val1b")
    val2a = VariantProperty("test_namespace", "name2", "val2a")
    val2b = VariantProperty("test_namespace", "name2", "val2b")
    val2c = VariantProperty("test_namespace", "name2", "val2c")
    val3a = VariantProperty("second_namespace", "name3", "val3a")

    namespace_priorities = [
        "test_namespace",
        "second_namespace",
    ]

    assert list(
        get_combinations(configs, namespace_priorities, add_null_variant=True)
    ) == [
        VariantDescription([val1a, val2a, val3a], label="0_0"),
        VariantDescription([val1a, val2a], label="0_1"),
        VariantDescription([val1a, val2b, val3a], label="0_2"),
        VariantDescription([val1a, val2b], label="0_3"),
        VariantDescription([val1a, val2c, val3a], label="0_4"),
        VariantDescription([val1a, val2c], label="0_5"),
        VariantDescription([val1a, val3a], label="0_6"),
        VariantDescription([val1a], label="0_7"),
        VariantDescription([val1b, val2a, val3a], label="0_8"),
        VariantDescription([val1b, val2a], label="0_9"),
        VariantDescription([val1b, val2b, val3a], label="0_10"),
        VariantDescription([val1b, val2b], label="0_11"),
        VariantDescription([val1b, val2c, val3a], label="0_12"),
        VariantDescription([val1b, val2c], label="0_13"),
        VariantDescription([val1b, val3a], label="0_14"),
        VariantDescription([val1b], label="0_15"),
        VariantDescription([val2a, val3a], label="1_0"),
        VariantDescription([val2a], label="1_1"),
        VariantDescription([val2b, val3a], label="1_2"),
        VariantDescription([val2b], label="1_3"),
        VariantDescription([val2c, val3a], label="1_4"),
        VariantDescription([val2c], label="1_5"),
        VariantDescription([val3a], label="2_0"),
        VariantDescription(),
    ]


def test_get_combinations_flipped_order(configs: list[ProviderConfig]) -> None:
    """Test `get_combinations` yields the expected result in the right order."""
    val1a = VariantProperty("test_namespace", "name1", "val1a")
    val1b = VariantProperty("test_namespace", "name1", "val1b")
    val2a = VariantProperty("test_namespace", "name2", "val2a")
    val2b = VariantProperty("test_namespace", "name2", "val2b")
    val2c = VariantProperty("test_namespace", "name2", "val2c")
    val3a = VariantProperty("second_namespace", "name3", "val3a")

    namespace_priorities = [
        "second_namespace",
        "test_namespace",
    ]

    assert list(
        get_combinations(configs, namespace_priorities, add_null_variant=False)
    ) == [
        VariantDescription([val1a, val2a, val3a], label="0_0"),
        VariantDescription([val1a, val2b, val3a], label="0_1"),
        VariantDescription([val1a, val2c, val3a], label="0_2"),
        VariantDescription([val1a, val3a], label="0_3"),
        VariantDescription([val1b, val2a, val3a], label="0_4"),
        VariantDescription([val1b, val2b, val3a], label="0_5"),
        VariantDescription([val1b, val2c, val3a], label="0_6"),
        VariantDescription([val1b, val3a], label="0_7"),
        VariantDescription([val2a, val3a], label="0_8"),
        VariantDescription([val2b, val3a], label="0_9"),
        VariantDescription([val2c, val3a], label="0_10"),
        VariantDescription([val3a], label="0_11"),
        VariantDescription([val1a, val2a], label="1_0"),
        VariantDescription([val1a, val2b], label="1_1"),
        VariantDescription([val1a, val2c], label="1_2"),
        VariantDescription([val1a], label="1_3"),
        VariantDescription([val1b, val2a], label="1_4"),
        VariantDescription([val1b, val2b], label="1_5"),
        VariantDescription([val1b, val2c], label="1_6"),
        VariantDescription([val1b], label="1_7"),
        VariantDescription([val2a], label="2_0"),
        VariantDescription([val2b], label="2_1"),
        VariantDescription([val2c], label="2_2"),
    ]


def test_get_combinations_one_one_namespace_one(configs: list[ProviderConfig]) -> None:
    """Test `get_combinations` yields the expected result in the right order."""

    namespace_priorities = ["second_namespace"]

    assert list(
        get_combinations(configs, namespace_priorities, add_null_variant=True)
    ) == [
        VariantDescription(
            [
                VariantProperty("second_namespace", "name3", "val3a"),
            ],
            label="0_0",
        ),
        VariantDescription(),
    ]


def test_get_combinations_one_one_namespace_two(configs: list[ProviderConfig]) -> None:
    """Test `get_combinations` yields the expected result in the right order."""
    val1a = VariantProperty("test_namespace", "name1", "val1a")
    val1b = VariantProperty("test_namespace", "name1", "val1b")
    val2a = VariantProperty("test_namespace", "name2", "val2a")
    val2b = VariantProperty("test_namespace", "name2", "val2b")
    val2c = VariantProperty("test_namespace", "name2", "val2c")

    namespace_priorities = [
        "test_namespace",
    ]

    assert list(
        get_combinations(configs, namespace_priorities, add_null_variant=True)
    ) == [
        VariantDescription([val1a, val2a], label="0_0"),
        VariantDescription([val1a, val2b], label="0_1"),
        VariantDescription([val1a, val2c], label="0_2"),
        VariantDescription([val1a], label="0_3"),
        VariantDescription([val1b, val2a], label="0_4"),
        VariantDescription([val1b, val2b], label="0_5"),
        VariantDescription([val1b, val2c], label="0_6"),
        VariantDescription([val1b], label="0_7"),
        VariantDescription([val2a], label="1_0"),
        VariantDescription([val2b], label="1_1"),
        VariantDescription([val2c], label="1_2"),
        VariantDescription(),
    ]


@pytest.mark.parametrize(
    ("lists", "expected"),
    [
        ([None, [1, 2, 3]], [1, 2, 3]),
        ([[], [1, 2, 3]], [1, 2, 3]),
        ([[1], [1, 2, 3]], [1, 2, 3]),
        ([[1, 4], [1, 2, 3]], [1, 4, 2, 3]),
        ([[5], [1, 2, 3]], [5, 1, 2, 3]),
        ([[3], [1, 2, 3]], [3, 1, 2]),
        ([[3], [1, 3], [3, 2, 1]], [3, 1, 2]),
        ([[3], None, [3, 2, 1]], [3, 2, 1]),
        ([None, None, [2, 3, 1]], [2, 3, 1]),
    ],
)
def test_aggregate_namespace_priorities(
    lists: list[list[int] | None], expected: list[int]
) -> None:
    assert aggregate_namespace_priorities(*lists) == expected


@pytest.mark.parametrize(
    ("dicts", "expected"),
    [
        ([None, {1: [1, 2], 2: [2, 3]}], {1: [1, 2], 2: [2, 3]}),
        ([{}, {1: [1, 2], 2: [2, 3]}], {1: [1, 2], 2: [2, 3]}),
        ([{1: [2], 3: [1]}, {1: [1, 2], 2: [2, 3]}], {1: [2, 1], 2: [2, 3], 3: [1]}),
        ([{1: [], 3: [1]}, {1: [1, 2], 2: [3]}], {1: [1, 2], 2: [3], 3: [1]}),
        ([{1: [], 3: [1]}, None, {1: [1, 2], 2: [3]}], {1: [1, 2], 2: [3], 3: [1]}),
        ([{1: [], 3: [1]}, {1: [2]}, {1: [1, 2], 2: [3]}], {1: [2, 1], 2: [3], 3: [1]}),
    ],
)
def test_aggregate_feature_priorities(
    dicts: list[dict[int, list[int]] | None], expected: dict[int, list[int]]
) -> None:
    assert aggregate_feature_priorities(*dicts) == expected


@pytest.mark.parametrize(
    ("dicts", "expected"),
    [
        (
            [None, {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}}],
            {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}},
        ),
        (
            [{}, {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}}],
            {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}},
        ),
        (
            [
                {1: {2: [4], 4: [1]}, 2: {4: [1]}},
                {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}},
            ],
            {1: {2: [4, 3], 3: [4, 5], 4: [1]}, 2: {3: [4], 4: [1, 5, 6]}},
        ),
        (
            [
                {1: {2: [4], 4: [1]}, 2: {4: [1]}},
                None,
                {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}},
            ],
            {1: {2: [4, 3], 3: [4, 5], 4: [1]}, 2: {3: [4], 4: [1, 5, 6]}},
        ),
        (
            [
                {1: {2: [4], 4: [1]}, 2: {4: [1]}},
                {1: {4: [2]}, 2: {3: [1]}},
                {1: {2: [3, 4], 3: [4, 5]}, 2: {3: [4], 4: [5, 6]}},
            ],
            {1: {2: [4, 3], 3: [4, 5], 4: [1, 2]}, 2: {3: [1, 4], 4: [1, 5, 6]}},
        ),
    ],
)
def test_aggregate_property_priorities(
    dicts: list[dict[int, dict[int, list[int]]] | None],
    expected: dict[int, dict[int, list[int]]],
) -> None:
    assert aggregate_property_priorities(*dicts) == expected
