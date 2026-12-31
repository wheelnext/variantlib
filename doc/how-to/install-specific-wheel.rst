.. highlight:: python

================================
Install a specific variant wheel
================================

The recommended algorithm for installing a local variant wheel is outlined in
:pep:`825`. It largely matches the process used for regular wheels, except for
the three additional steps related to variant support:

1. Determining whether the wheel in question is a variant wheel and reading its
   metadata; see: :doc:`how to read variant metadata <read-variant-metadata>`. The
   subsequent steps apply only if it is a variant wheel.
2. Determining whether the variant properties are compatible with the system
   (usually using :func:`check_variant_supported()
   <variantlib.api.check_variant_supported>`).
3. Accounting for the variant information while processing environment markers
   in the dependency strings. The marker values can be obtained from
   :func:`~variantlib.api.get_variant_environment_dict` function.

The example implementation provided below demonstrates these steps. As an optimization,
Platform tag compatibility check is performed early. The variant-specific logic triggers
only when working with a variant wheel: the code reads variant metadata, verifies
whether the required variant provider plugins are installed, uses them to check whether
the wheel is compatible with the system, and then uses the result to fill
``extra_env_markers`` with environment marker values needed to process dependencies.

Note that the provided code does not account for installing variant providers; instead,
it relies on them being already installed in the environment. A real implementation will
likely need to determine which provider plugins are trusted, create an isolated
environment and install them there, as specified in :pep:`850`. Presumably, this will
reuse the isolated environment and package installation logic already present in the
tool. Optional providers are disabled unconditionally as well.

.. code-block::

    import importlib.metadata
    from pathlib import Path

    from packaging.requirements import Requirement
    from packaging.tags import parse_tag, sys_tags
    from variantlib.api import check_variant_supported, get_variant_environment_dict
    from variantlib.models.variant_info import VariantInfo


    def is_tag_compatible(wheel_fn: WheelFilename) -> bool:
        exploded_tags = parse_tag(
            f"{wheel_fn.python_tag}-{wheel_fn.abi_tag}-{wheel_fn.platform_tag}"
        )
        return bool(exploded_tags.intersection(sys_tags()))


    def check_provider_plugins_installed(
        variant_metadata: VariantInfo, namespaces: set[str]
    ) -> None:
        # Note that the dependency check is not robust.
        for dependency in variant_metadata.get_provider_requires(
            namespaces, include_aot_plugins=False
        ):
            req = Requirement(dependency)
            if req.marker is not None and not req.marker.evaluate():
                continue
            try:
                installed_version = importlib.metadata.version(req.name)
            except importlib.metadata.PackageNotFoundError:
                raise RuntimeError(f"Provider plugin not installed: {req}") from None
            if installed_version not in req.specifier:
                raise RuntimeError(
                    f"Installed provider plugin version does not meet requirements: need: {req}, have: {installed_version}"
                )


    def install_wheel(path: Path) -> None:
        wheel_fn = split_filename(path.name)

        # Verify Platform compatibility tag compatibility first, to avoid unnecessarily
        # calling variant provider plugins.
        if not is_tag_compatible(wheel_fn):
            raise RuntimeError(f"{path} not compatible per Platform compatibility tags")

        extra_env_markers = {}

        # Perform the variant-specific steps only if the file is a variant wheel.
        if wheel_fn.variant_label is not None:
            # Read the variant metadata and check its correctness.
            variant_metadata = read_variant_metadata(path)

            # Verify that the required variant provider plugins are installed. This
            # demonstrates how to query needed plugins. A real implementation would need
            # to securely install provider plugins in a virtual environment instead.
            namespaces = {
                vprop.namespace
                for vprop in variant_metadata.variant_desc.properties
                if not variant_metadata.providers[vprop.namespace].optional
            }
            check_provider_plugins_installed(variant_metadata, namespaces)

            # Check whether the variant wheel is compatible with the system and obtain
            # a filtered version of variant description.
            vdesc = check_variant_supported(variant_info=variant_metadata)
            if vdesc is None:
                raise RuntimeError(f"{path} not compatible per variant metadata")
            # Obtain the environment marker dictionary for the filtered description.
            extra_env_markers.update(get_variant_environment_dict(vdesc))

        # Proceed with the installation as usual.
