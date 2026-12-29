from __future__ import annotations

import importlib
import importlib.resources
import json
import logging
import subprocess
import sys
from abc import abstractmethod
from collections.abc import Collection
from contextlib import suppress
from importlib.metadata import Distribution, entry_points
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Self, cast

from packaging.markers import default_environment

from variantlib._internal.models.provider import ProviderConfig, VariantFeatureConfig
from variantlib._internal.validators.base import validate_matches_re
from variantlib.constants import VALIDATION_PROVIDER_PLUGIN_API_REGEX
from variantlib.errors import NoPluginFoundError, PluginError

if TYPE_CHECKING:
    from types import TracebackType
    from typing import Any, Literal

    from variantlib.models.variant_info import ProviderInfo, VariantInfo
    from variantlib.protocols import (
        PluginType,
        VariantFeatureName,
        VariantFeatureValue,
        VariantNamespace,
    )


logger = logging.getLogger(__name__)


VARIANT_PROVIDER_CACHE_TABLE: dict[int, dict[str, Any]] = {}


class BasePluginLoader:
    """Load and query plugins"""

    _namespace_map: dict[str, VariantNamespace] | None = None
    _plugin_overrides: dict[str, type[PluginType]]
    _python_executable: Path

    def __init__(
        self,
        venv_python_executable: Path | None = None,
        package_defined_properties: dict[
            VariantNamespace, dict[VariantFeatureName, list[VariantFeatureValue]]
        ]
        | None = None,
        plugin_overrides: dict[str, type[PluginType]] | None = None,
    ) -> None:
        self._python_executable = (
            venv_python_executable
            if venv_python_executable is not None
            else Path(sys.executable)
        )
        self._package_defined_properties = package_defined_properties or {}
        self._plugin_overrides = plugin_overrides or {}

    def __enter__(self) -> Self:
        if self._namespace_map is not None:
            raise RuntimeError("Already inside the context manager!")
        self._load_all_plugins()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._namespace_map is None:
            raise RuntimeError("Context manager not entered!")
        self._namespace_map = None

    def _call_subprocess(
        self,
        plugin_apis: list[str],
        commands: dict[str, Any],
        args: Collection[str] = (),
    ) -> dict[str, Any]:
        _plugin_apis: tuple[str, ...] = tuple(plugin_apis)
        _commands = json.dumps(commands).encode("utf8")
        _args: tuple[str, ...] = tuple(args)

        cache_key = hash((_plugin_apis, _commands, _args))

        with suppress(KeyError):
            return VARIANT_PROVIDER_CACHE_TABLE[cache_key]

        result = self._run_call_subprocess(
            plugin_apis=_plugin_apis,
            commands=_commands,
            args=_args,
        )
        VARIANT_PROVIDER_CACHE_TABLE[cache_key] = result
        return result

    def _run_call_subprocess(
        self, plugin_apis: tuple[str, ...], commands: bytes, args: tuple[str, ...]
    ) -> dict[str, Any]:
        with TemporaryDirectory(prefix="variantlib") as temp_dir:
            # Copy `variantlib/plugins/loader.py` into the temp_dir
            script = Path(temp_dir) / "loader.py"
            assert __package__ is not None
            script.write_bytes(
                (importlib.resources.files(__package__) / "_subprocess.py")
                .read_bytes()
                .replace(b"from variantlib.protocols", b"from _variantlib_protocols")
                .replace(
                    b"from variantlib._internal.validators.base",
                    b"from _variantlib_validators_base",
                )
            )

            # Copy `variantlib/protocols.py` into the temp_dir
            (Path(temp_dir) / "_variantlib_protocols.py").write_bytes(
                (importlib.resources.files("variantlib") / "protocols.py").read_bytes()
            )

            # Copy `variantlib/validators/base.py` into the temp_dir
            (Path(temp_dir) / "_variantlib_validators_base.py").write_bytes(
                (
                    importlib.resources.files("variantlib._internal.validators")
                    / "base.py"
                ).read_bytes()
            )

            cmd_args = list(args)
            for plugin_api in plugin_apis:
                cmd_args += ["--plugin-api", plugin_api]

            # ruff: noqa: S603
            process = subprocess.run(
                [self._python_executable, script, *cmd_args],
                input=commands,
                capture_output=True,
                check=False,
            )

            if process.returncode != 0:
                raise PluginError(
                    f"Plugin invocation failed:\n{process.stderr.decode('utf8')}"
                )

            return json.loads(process.stdout)  # type: ignore[no-any-return]

    @abstractmethod
    def _load_all_plugins(self) -> None: ...

    def _load_all_plugins_from_map(
        self, plugin_apis: dict[VariantNamespace, str]
    ) -> None:
        if self._namespace_map is not None:
            raise RuntimeError(
                "Impossible to load plugins - `self._namespace_map` is not None"
            )
        self._namespace_map = {}

        if not plugin_apis:
            return

        normalized_plugin_apis = []
        for namespace, plugin_api in plugin_apis.items():
            plugin_api_match = validate_matches_re(
                plugin_api, VALIDATION_PROVIDER_PLUGIN_API_REGEX
            )
            import_name: str = plugin_api_match.group("module")
            attr_path: str = plugin_api_match.group("attr") or ""
            # normalize it before passing to the subprocess
            normalized_plugin_apis.append(f"{import_name}:{attr_path}")

            logger.info(
                "Loading plugin for namespace %(namespace)s via %(plugin_api)s",
                {
                    "namespace": namespace,
                    "plugin_api": plugin_api,
                },
            )

            self._namespace_map[plugin_api] = namespace

        # Currently we assume that PDPs are only specified for plugins with
        # static-properties, and therefore there must be no overlap with
        # regular plugins.
        assert not (
            set(self._namespace_map.values()).intersection(
                self._package_defined_properties.keys()
            )
        ), (
            f"package_defined_properties ({self._package_defined_properties.keys()}) "
            f"must not overlap with plugins ({self._namespace_map.values()})"
        )

        # Make sure we do not load plugins that were overrode.
        assert not (
            set(self._namespace_map.values()).intersection(
                self._plugin_overrides.keys()
            )
        )

        if self._namespace_map:
            self._call_subprocess(normalized_plugin_apis, {"load": {}})

    def _check_plugins_loaded(self) -> None:
        if self._namespace_map is None:
            raise NoPluginFoundError("No plugin has been loaded in the environment.")

    def _get_configs(
        self,
        method: Literal["get_all_configs", "get_supported_configs"],
        require_non_empty: bool,
        require_fixed: bool,
    ) -> dict[str, ProviderConfig]:
        self._check_plugins_loaded()
        assert self._namespace_map is not None

        # grab supported values from PDP if we don't have the relevant
        # plugin loaded
        provider_cfgs = {
            namespace: ProviderConfig(
                namespace=namespace,
                configs=[
                    VariantFeatureConfig(name=name, values=values, multi_value=False)
                    for name, values in features.items()
                ],
            )
            for namespace, features in self._package_defined_properties.items()
            if features
        }

        for namespace, plugin_override in self._plugin_overrides.items():
            provider_cfgs[namespace] = ProviderConfig(
                namespace,
                configs=[
                    VariantFeatureConfig(
                        name=vfeat_cfg.name,
                        values=list(vfeat_cfg.values),
                        multi_value=vfeat_cfg.multi_value,
                    )
                    for vfeat_cfg in getattr(plugin_override, method)()
                ],
            )

        if not self._namespace_map:
            return provider_cfgs

        configs = self._call_subprocess(
            list(self._namespace_map.keys()),
            {method: {}},
            args=["--require-fixed"] if require_fixed else [],
        )[method]

        for plugin_api, plugin_configs in configs.items():
            namespace = self._namespace_map[plugin_api]

            if not plugin_configs:
                if require_non_empty:
                    raise PluginError(
                        f"Provider {namespace}, {method}() returned no valid configs!"
                    )
                continue

            provider_cfgs[namespace] = ProviderConfig(
                namespace,
                configs=[
                    VariantFeatureConfig(**vfeat_cfg) for vfeat_cfg in plugin_configs
                ],
            )

        return provider_cfgs

    def get_all_configs(
        self,
    ) -> dict[str, ProviderConfig]:
        """Get a mapping of namespaces to all valid configs"""
        return self._get_configs(
            "get_all_configs", require_non_empty=True, require_fixed=False
        )

    def get_supported_configs(
        self,
        require_fixed: bool = False,
    ) -> dict[str, ProviderConfig]:
        """Get a mapping of namespaces to supported configs"""
        return self._get_configs(
            "get_supported_configs",
            require_non_empty=False,
            require_fixed=require_fixed,
        )

    @property
    def plugin_api_values(self) -> dict[str, str]:
        self._check_plugins_loaded()
        assert self._namespace_map is not None
        return {
            namespace: plugin_api
            for plugin_api, namespace in self._namespace_map.items()
        }

    @property
    def namespaces(self) -> set[VariantNamespace]:
        self._check_plugins_loaded()
        assert self._namespace_map is not None
        return (
            set(self._namespace_map.values())
            | set(self._package_defined_properties.keys())
            | set(self._plugin_overrides.keys())
        )


class PluginLoader(BasePluginLoader):
    _variant_info: VariantInfo

    def __init__(
        self,
        variant_info: VariantInfo,
        venv_python_executable: Path | None = None,
        enable_optional_plugins: bool | list[VariantNamespace] = False,
        filter_plugins: list[VariantNamespace] | None = None,
        include_aot_plugins: bool = False,
        plugin_overrides: dict[str, type[PluginType]] | None = None,
    ) -> None:
        self._variant_info = variant_info
        self._enable_optional_plugins = enable_optional_plugins
        self._filter_plugins = filter_plugins
        self._environment = cast("dict[str, str]", default_environment())
        self._include_aot_plugins = include_aot_plugins
        super().__init__(
            venv_python_executable=venv_python_executable,
            package_defined_properties={
                namespace: provider_info.static_properties
                for namespace, provider_info in variant_info.providers.items()
                if provider_info.static_properties
                and (
                    not provider_info.optional
                    or self._optional_provider_enabled(namespace)
                )
            },
            plugin_overrides={
                namespace: override
                for namespace, override in (plugin_overrides or {}).items()
                if (
                    not variant_info.providers[namespace].optional
                    or self._optional_provider_enabled(namespace)
                )
            },
        )

    def _optional_provider_enabled(self, namespace: str) -> bool:
        """Determine if optional provider for ``namespace`` was enabled"""

        # if enable_optional_plugins is a bool, it controls all plugins
        if self._enable_optional_plugins in (False, True):
            assert isinstance(self._enable_optional_plugins, bool)
            return self._enable_optional_plugins
        # otherwise, it's a list of enabled namespaces
        assert isinstance(self._enable_optional_plugins, Collection)
        return namespace in self._enable_optional_plugins

    def _plugin_enabled(self, namespace: str, provider_data: ProviderInfo) -> bool:
        """Determine if external plugin should be loaded"""

        # filtering implies we never load this plugin
        if self._filter_plugins is not None and namespace not in self._filter_plugins:
            return False

        if namespace in self._plugin_overrides:
            return False

        if provider_data.builtin is not None:
            raise RuntimeError("Builtin providers are not supported at the time")

        # if we have static-properties, there is nothing to load
        if provider_data.static_properties:
            return False

        # load build-time plugins only if requested
        if provider_data.build_requires and not self._include_aot_plugins:
            return False

        if provider_data.optional and not self._optional_provider_enabled(namespace):
            logger.debug(
                "The variant provider plugin corresponding "
                "to namespace `%(ns)s` has been skipped - optional provider disabled.",
                {"ns": namespace},
            )
            return False

        return True

    def _load_all_plugins(self) -> None:
        if self._namespace_map is not None:
            raise RuntimeError(
                "Impossible to load plugins - `self._namespace_map` is not None"
            )

        plugins = {
            namespace: provider_data.object_reference
            for namespace, provider_data in self._variant_info.providers.items()
            if self._plugin_enabled(namespace, provider_data)
        }

        self._load_all_plugins_from_map(plugin_apis=plugins)

    def get_all_configs(
        self,
    ) -> dict[str, ProviderConfig]:
        assert self._include_aot_plugins, (
            "To use get_all_configs(), use PluginLoader(include_aot_plugins=True)"
        )

        return super().get_all_configs()


class EntryPointPluginLoader(BasePluginLoader):
    _plugin_provider_packages: dict[str, Distribution] | None = None

    def __init__(
        self,
        venv_python_executable: Path | None = None,
    ) -> None:
        super().__init__(
            venv_python_executable=venv_python_executable,
        )

    def _load_all_plugins(self) -> None:
        if self._namespace_map is not None:
            raise RuntimeError(
                "Impossible to load plugins - `self._namespace_map` is not None"
            )

        self._plugin_provider_packages = {}
        plugin_apis: dict[VariantNamespace, str] = {}
        eps = entry_points().select(group="variant_plugins")
        for ep in eps:
            logger.info(
                "Plugin discovered via entry point: %(name)s = %(value)s; "
                "provided by package %(package)s %(version)s",
                {
                    "name": ep.name,
                    "value": ep.value,
                    "package": ep.dist.name if ep.dist is not None else "unknown",
                    "version": (ep.dist.version if ep.dist is not None else ""),
                },
            )

            if ep.name in plugin_apis:
                raise PluginError(
                    f"Two plugins use the same entry point name {ep.name!r}: "
                    f"{plugin_apis[ep.name]!r} and {ep.value!r}"
                )
            plugin_apis[ep.name] = ep.value
            if ep.dist is not None:
                self._plugin_provider_packages[ep.value] = ep.dist

        self._load_all_plugins_from_map(plugin_apis=plugin_apis)

    @property
    def plugin_provider_packages(self) -> dict[str, Distribution]:
        """plugin_api -> provider Distribution mapping"""
        if self._namespace_map is None:
            raise NoPluginFoundError("No plugin has been loaded in the environment.")
        assert self._plugin_provider_packages is not None
        return self._plugin_provider_packages


class DictPluginLoader(BasePluginLoader):
    """Load plugins from an explicit plugin-api map"""

    _plugin_apis: dict[VariantNamespace, str]

    def __init__(
        self,
        plugin_apis: dict[VariantNamespace, str],
        venv_python_executable: Path | None = None,
    ) -> None:
        self._plugin_apis = plugin_apis
        super().__init__(
            venv_python_executable=venv_python_executable,
        )

    def _load_all_plugins(self) -> None:
        if self._namespace_map is not None:
            raise RuntimeError(
                "Impossible to load plugins - `self._namespace_map` is not None"
            )

        self._load_all_plugins_from_map(plugin_apis=self._plugin_apis)
