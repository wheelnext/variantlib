.. highlight:: python

===============================================
Select a candidate wheel from a local directory
===============================================

TODO: text tomorrow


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
