.. highlight:: python

===============================================
Implementing build backend support for variants
===============================================

PEP 517 API integration
=======================

:pep:`xxx` requires that variant wheels are never built by default. The recommended way
to enable building them is to add a ``variant-label`` key to the ``config_settings``
dictionary in the :pep:`517` build backend hooks. If that parameter is passed, variant
support is enabled and the variant with the specified label is built; otherwise, the
build backend behaves as before. In that case, building variant wheels is done by an
invocation like:

.. code-block:: bash

    python -m build -w -Cvariant-label=foo

Of the build hooks:

- ``get_requires_for_build_wheel()`` ought to be defined and include packages required
  for variant provider plugins in the returned package list.
- ``prepare_metadata_for_build_wheel()`` (if defined) ought to include the variant
  metadata in the produced ``.dist-info`` directory.
- ``build_wheel()`` ought to build the actual variant wheel.

Other build hooks are not affected.


Getting the required plugin packages
====================================

In order to get the plugin packages, the backend should:

1. Load the variant metadata from ``pyproject.toml`` file (usually via
   :meth:`VariantInfo.from_pyproject_toml_data()
   <variantlib.models.variant_info.VariantInfo.from_pyproject_toml_data>` or alike).
2. Find the requested label in the ``variants`` table (usually via
   :meth:`VariantInfo.get_variant_desc()
   <variantlib.models.variant_info.VariantInfo.get_variant_desc>`).
3. Look up the requirements for provider plugins needed to build the requested variant
   (usually via :meth:`VariantInfo.get_provider_requires()
   <variantlib.models.variant_info.VariantInfo.get_provider_requires>`).

.. note::

   Technically, the backend could return the requirements for all provider plugins,
   irrespective of the variant requested. However, it is better to filter the list to
   the union of:

   - the install-time providers used by the requested variant, as required to verify the
     variant metadata
   - all build-time providers, as required to populate static properties in the metadata

   This is done via passing the list of namespaces used by the requested variant to the
   :meth:`VariantInfo.get_provider_requires()
   <variantlib.models.variant_info.VariantInfo.get_provider_requires>` method.

An example implementation follows::

    from __future__ import annotations

    from pathlib import Path
    from typing import TYPE_CHECKING

    from variantlib.models.variant_info import VariantInfo

    if TYPE_CHECKING:
        from typing import Any


    def get_requires_for_build_wheel(config_settings: dict[Any, Any] | None = None) -> list[str]:
        if config_settings is None:
            config_settings = {}

        requirements = []
        # (add common requirements here, if necessary)

        variant_label = config_settings.get("variant-label")
        if variant_label is not None:
            # 1. load the variant metadata from pyproject.toml
            variant_metadata = VariantInfo.from_pyproject_toml_path(Path("pyproject.toml"))
            # 2. find the requested label
            variant = variant_metadata.get_variant_desc(variant_label)
            if variant is None:
                raise KeyError(f"No variant {variant_label!r} defined")
            # 3. determine the namespaces used and obtain requirements for install-time
            # providers using these namespaces, and all build-time providers
            namespaces = {vprop.namespace for vprop in variant.properties}
            requirements += variant_metadata.get_provider_requires(namespaces)

        return requirements


Preparing the variant metadata
==============================

Variant wheels have an additional metadata file, ``variant.json`` that is used to store
all the variant information. To prepare this metadata, the backend should:

1. Load the variant metadata from ``pyproject.toml`` file (usually via
   :meth:`VariantInfo.from_pyproject_toml_data()
   <variantlib.models.variant_info.VariantInfo.from_pyproject_toml_data>` or alike).
2. Find the requested label in the ``variants`` table (usually via
   :meth:`VariantInfo.get_variant_desc()
   <variantlib.models.variant_info.VariantInfo.get_variant_desc>`).
3. Validate the properties associated with the variant label against the providers using
   :func:`validate_variant() <variantlib.api.validate_variant>` (optional but
   recommended).
4. Obtain the variant metadata using :func:`make_variant_dist_info()
   <variantlib.api.make_variant_dist_info>` and write it to ``variant.json``.

Note that the two final steps may call into provider plugins, respectively to validate
properties defined by them and to obtain static properties from build-time plugins.
Therefore, it is necessary to perform these calls in an environment where said plugins
are installed; this is normally accomplished through the
``get_requires_for_build_wheel()`` hook defined before.

An example implementation follows::

    from __future__ import annotations

    import tomllib
    from pathlib import Path
    from typing import TYPE_CHECKING

    from packaging.utils import canonicalize_name, canonicalize_version
    from variantlib.api import make_variant_dist_info, validate_variant
    from variantlib.models.variant_info import VariantInfo

    if TYPE_CHECKING:
        from typing import Any


    def prepare_metadata_for_build_wheel(
        metadata_directory: str, config_settings: dict[Any, Any] | None = None
    ) -> str:
        if config_settings is None:
            config_settings = {}

        # example code for getting generic project metadata
        with open("pyproject.toml", "rb") as f:
            pyproject_data = tomllib.load(f)
        project_table = pyproject_data["project"]
        project_name = canonicalize_name(project_table["name"], validate=True).replace(
            "-", "_"
        )
        project_version = canonicalize_version(project_table["version"])
        dist_info_filename = f"{project_name}-{project_version}.dist-info"

        dist_info_path = Path(metadata_directory) / dist_info_filename
        dist_info_path.mkdir(parents=True)

        # (emit generic package metadata here)

        variant_label = config_settings.get("variant-label")
        if variant_label is not None:
            # 1. load the variant metadata from pyproject.toml
            variant_metadata = VariantInfo.from_pyproject_toml_path(Path("pyproject.toml"))
            # 2. find the requested label
            variant = variant_metadata.get_variant_desc(variant_label)
            if variant is None:
                raise KeyError(f"No variant {variant_label!r} defined")
            # 3. validate the properties associated with the label
            valid_result = validate_variant(variant, variant_metadata)
            if not valid_result.is_valid():
                # a real implementation will want to inspect the result and provide a better
                # error message
                raise ValueError("Variant properties invalid")
            # 4. create variant.json
            (dist_info_path / "variant.json").write_text(
                make_variant_dist_info(variant, variant_metadata)
            )

        return dist_info_filename


Building the variant wheel
==========================

Building a variant wheel follows essentially the same process as building a regular
wheel, with two exceptions: the filename contains an additional variant label suffix,
and the metadata directory contains the ``variant.json`` file. That is:

1. Prepare the variant metadata file. Per :pep:`517`, if the caller provided a prepared
   metadata directory, the backend must copy it into the wheel and may assume that all
   the verification steps were performed. Otherwise, follow the same algorithm as when
   `preparing the variant metadata`_, except that ``variant.json`` is written into the
   wheel rather than a directory.

2. Append the requested variant label into the wheel filename, after the tags, separated
   by a minus-hyphen.

The build backend may provide additional extensions for altering the build process
according to the properties of the variant being built. For example, if it provides user
with the ability to specify build scripts, it may provide said scripts with access to
the selected variant description, or it may support altering the C compiler flags
according to the CPU variant selected.

An example of a trivial implementation follows::

    from __future__ import annotations

    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from typing import TYPE_CHECKING
    from zipfile import ZIP_DEFLATED, ZipFile

    if TYPE_CHECKING:
        from typing import Any


    def build_wheel(
        wheel_directory: str,
        config_settings: dict[Any, Any] | None = None,
        metadata_directory: str | None = None,
    ):
        if config_settings is None:
            config_settings = {}
        variant_label = config_settings.get("variant-label")

        with TemporaryDirectory() as temp_dir:
            # to keep things simple, reuse prepare_metadata_for_build_wheel()
            if metadata_directory is None:
                metadata_directory = str(
                    Path(temp_dir)
                    / prepare_metadata_for_build_wheel(temp_dir, config_settings)
                )

            # example code to start writing a wheel file
            assert metadata_directory.endswith(".dist-info")
            metadata_path = Path(metadata_directory)
            name_version = metadata_path.name.removesuffix(".dist-info")
            suffix = "py3-none-any"
            # when building a variant wheel, append the variant label
            if variant_label is not None:
                suffix += f"-{variant_label}"
            wheel_filename = f"{name_version}-{suffix}.whl"
            wheel_path = Path(wheel_directory) / wheel_filename

            with ZipFile(wheel_path, "w", compression=ZIP_DEFLATED) as wheel_file:
                for dirpath, dirnames, filenames in os.walk(metadata_path):
                    relative_dir = Path(dirpath).relative_to(metadata_path.parent)
                    for filename in filenames:
                        wheel_file.write(
                            Path(dirpath) / filename, arcname=relative_dir / filename
                        )

                # (add actual Python sources here)

            return wheel_filename


Note on variantlib dependency
=============================

The examples provided in this how-to assume that the build backend will depend on
``variantlib`` unconditionally. It is also possible to put the respective ``import``
statements in blocks conditional to a variant wheel being built, and therefore require
the library only when variant wheels are built.

However, the problem with such an approach is ensuring that ``variantlib`` is actually
installed. One possibility is to define an extra for it, e.g.:

.. code-block:: toml

    [project.optional-dependencies]
    variant = ["variantlib"]

and then expect users defining variants to request it:

.. code-block:: toml

    [build-system]
    requires = ["example-backend[variant]"]
    ...

Another possibility is to inline the logic required by
``get_requires_for_build_wheel()`` and return ``variantlib`` as part of the
requirements. An example of that approach can be found in `scikit-build-core requirement
logic
<https://github.com/scikit-build/scikit-build-core/blob/1b6ead0ee86e2c960b253b368256cbe1eb3fae69/src/scikit_build_core/_variants.py#L61-L98>`__.
