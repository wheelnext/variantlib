.. highlight:: python

===============================================
Select a candidate wheel from a local directory
===============================================

Typically an installation request involves selecting a wheel to install among multiple
candidates. Prior to variant wheels, this decision would be driven by project version,
platform compatibility tags and build tags. :pep:`825` indicates that variants influence
selection over platform compatibility tags. As a result, the process of selecting
between multiple wheels for a particular project version typically involves:

1. Determining if any of the candidate wheels are variant wheels, reading their metadata
   and combining it. See :doc:`how to read variant metadata <read-variant-metadata>` and
   :doc:`how to combine variant metadata <combine-variant-metadata-and-publish-wheels>`.
   The subsequent steps apply only if there is at least one variant wheel in the
   candidate set.
2. Determining which of the variant properties are compatible with the system, and what
   is their preference order. This is usually done via calling
   :func:`~variantlib.api.get_variants_by_priority` to obtain an ordered list of
   compatible variant descriptions.
3. Selecting a candidate wheel based on variant preference, with fallback to platform
   compatibility tags and the build tag for tie-breaking.
4. If the selected wheel is a variant wheel, accounting for the variant information while
   processing environment markers in the dependency strings. The marker values can be
   obtained from :func:`~variantlib.api.get_variant_environment_dict` function, using
   the filtered descriptions produced by
   :func:`~variantlib.api.get_variants_by_priority`.

The provided example implements a simplified wheel selection process based on the
consensus behavior of common installers. As an optimization, filtering by Platform
compatibility tags is performed early; the variant-specific logic does not trigger if
all variant wheels have incompatible tags, and it operates only on wheels that would
otherwise be compatible, for example skipping provider plugins that are not applicable
to the platform used. The early filtering also simplifies the variant selection logic,
as all candidate wheels at that point are compatible with the system if their variant
properties are.

Note that the provided code does not account for installing variant providers; instead,
it relies on them being already installed in the environment. A real implementation will
likely need to determine which provider plugins are trusted, create an isolated
environment and install them there, as specified in :pep:`850`. Presumably, this will
reuse the isolated environment and package installation logic already present in the
tool. Optional providers are disabled unconditionally as well.

.. code-block::

    from dataclasses import dataclass
    from pathlib import Path

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    from packaging.version import Version
    from variantlib.api import get_variant_environment_dict, get_variants_by_priority

    from combine_metadata import combine_metadata
    from parse_fn import WheelFilename, split_filename
    from wheel_install import check_provider_plugins_installed, is_tag_compatible


    @dataclass
    class WheelPair:
        path: Path
        wheel_fn: WheelFilename


    def select_and_install_wheel(requirement: Requirement, path: Path) -> None:
        # Find all candidate wheels for a given package and order them by version.
        package = canonicalize_name(requirement.name).replace("-", "_")
        candidates = sorted(
            (WheelPair(x, split_filename(x.name)) for x in path.glob(f"{package}-*.whl")),
            key=lambda x: Version(x.wheel_fn.version),
            reverse=True,
        )

        # Select the latest version satisfying the requirement.
        for candidate in candidates:
            if Version(candidate.wheel_fn.version) in requirement.specifier:
                break
        else:
            raise RuntimeError(f"No wheels match the requirement: {requirement}")
        candidates = [
            x for x in candidates if x.wheel_fn.version == candidate.wheel_fn.version
        ]

        # Filter by Platform compatibility tag compatibility first, to avoid unnecessarily
        # calling variant provider plugins.
        candidates = [x for x in candidates if is_tag_compatible(x.wheel_fn)]
        if not candidates:
            raise RuntimeError("No wheels compatible per Platform compatibility tags")

        extra_env_markers = {}

        # Perform the variant-specific steps only if there is any variant wheel left.
        if any(x.wheel_fn.variant_label is not None for x in candidates):
            # Combine the metadata from the variant wheels.
            variant_metadata = combine_metadata([x.path for x in candidates])

            # Verify that the required variant provider plugins are installed. This
            # demonstrates how to query needed plugins. A real implementation would need
            # to securely install provider plugins in a virtual environment instead.
            namespaces = {
                vprop.namespace
                for vdesc in variant_metadata.variants.values()
                for vprop in vdesc.properties
                if not variant_metadata.providers[vprop.namespace].optional
            }
            check_provider_plugins_installed(variant_metadata, namespaces)

            # Obtain a list of compatible variant descriptions, in preference order.
            compatible_variants = get_variants_by_priority(variants_json=variant_metadata)

            # Select the most preferred variant from the candidate list.
            # Note that compatible_variants may contain labels not in candidate list.
            for variant_desc in compatible_variants:
                matching_candidates = [
                    x for x in candidates if x.wheel_fn.variant_label == variant_desc.label
                ]
                if matching_candidates:
                    candidates = matching_candidates
                    # Obtain the environment marker dictionary for the selected variant.
                    extra_env_markers.update(get_variant_environment_dict(variant_desc))
                    break
            else:
                # If no variant wheels were compatible, fall back to regular wheels.
                candidates = [x for x in candidates if x.wheel_fn.variant_label is None]

        # Proceed with the selection and installation from candidates as usual.
        # (Select by Platform compatibility tags, build number.)
