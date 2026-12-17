.. highlight:: python

===============================================
Implementing build backend support for variants
===============================================

PEP 517 API integration
=======================

:pep:`xxx` requires that variant wheels are never built by default. The recommended way
to enable building them is to add a ``variant-label`` parameter to the :pep:`517` build
backend hooks that can be used to request building a variant wheel with specific label.
If that parameter is passed, variant support is enabled; otherwise, the build backend
behaves as before.

Of the build hooks:

- ``get_requires_for_build_wheel()`` ought to be defined and include packages required
  for variant provider plugin among the returned package list.
- ``prepare_metadata_for_build_wheel()`` (if defined) ought to include the variant
  metadata in the produced ``.dist-info`` directory.
- ``build_wheel()`` ought to build the actual variant wheel.

Other build hooks are not affected.


Getting the required plugin packages
====================================

In order to get the plugin packages, the backend should:

1. Load the variant metadata from ``pyproject.toml`` file (usually via
   :meth:`variantlib.models.variant_info.VariantInfo.from_pyproject_toml_data()` or
   alike).
2. Find the requested label in the ``variants`` table (usually via
   :meth:`variantlib.models.variant_info.VariantInfo.get_variant_desc()`).
3. Look up the requirements for provider plugins needed to build the requested variant
   (usually via
   :meth:`variantlib.models.variant_info.VariantInfo.get_provider_requires()`).

.. note::

   Technically, the backend could return the requirements for all provider plugins,
   irrespective of the variant requested. However, it is better to filter the list to
   the union of:

   - the install-time providers used by the requested variant, as required to verify the
     variant metadata
   - all build-time providers, as required to populate static properties in the metadata

   This is done via passing the list of namespaces used by the requested variant to the
   :meth:`variantlib.models.variant_info.VariantInfo.get_provider_requires()` method.

An example implementation follows::

    from __future__ import annotations

    from pathlib import Path
    from typing import TYPE_CHECKING

    from variantlib.models.variant_info import VariantInfo

    if TYPE_CHECKING:
        from typing import Any


    def get_requires_for_build_wheel(config_settings: dict[Any, Any] | None) -> list[str]:
        if config_settings is None:
            config_settings = {}

        requirements = []
        # (add common requirements here, if necessary)

        variant_label = config_settings.get("variant-label")
        if variant_label is not None:
            variant_metadata = VariantInfo.from_pyproject_toml_path(Path("pyproject.toml"))
            variant = variant_metadata.get_variant_desc(variant_label)
            if variant is None:
                raise ValueError(f"No variant {variant_label!r} defined")
            namespaces = {vprop.namespace for vprop in variant.properties}
            requirements += variant_metadata.get_provider_requires(namespaces)

        return requirements


Preparing the variant metadata
==============================


Building the variant wheel
==========================
