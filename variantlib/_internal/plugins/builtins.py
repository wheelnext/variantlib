from __future__ import annotations

import importlib.metadata
from typing import TYPE_CHECKING

from packaging.utils import canonicalize_name
from packaging.version import Version

from variantlib._internal.models.provider import VariantFeatureConfig
from variantlib.protocols import PluginType, VariantFeatureConfigType

if TYPE_CHECKING:
    from collections.abc import Generator


def _normalize_package_name(name: str) -> str:
    """Normalize the package name as for wheel"""
    return canonicalize_name(name).replace("-", "_")


def _generate_version_matches(vspec: Version) -> Generator[str]:
    """Generate version match values up to three components"""
    yield f"{vspec.major}"
    yield f"{vspec.major}.{vspec.minor}"
    yield f"{vspec.major}.{vspec.minor}.{vspec.micro}"


class ABIDependencyBuiltinProvider(PluginType):
    """A minimal implementation of `abi-dependency` builtin provider"""

    provider_name = "abi_dependency"

    @classmethod
    def get_all_configs(cls) -> list[VariantFeatureConfigType]:
        # Use the first result for every distribution found. This should match
        # the ``import`` behavior. Multiple results could be returned when we are
        # inside a venv with --system-site-packages.
        distributions = {}
        for dist in importlib.metadata.distributions():
            distributions.setdefault(dist.name, Version(dist.version))
        return [
            VariantFeatureConfig(
                _normalize_package_name(name),
                list(_generate_version_matches(version)),
                multi_value=True,
            )
            for name, version in distributions.items()
            if version.epoch == 0
        ]

    @classmethod
    def get_supported_configs(cls) -> list[VariantFeatureConfigType]:
        raise NotImplementedError("This class provides build backend support only")
