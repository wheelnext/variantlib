.. highlight:: python

==================================================
Implementing support for installing variant wheels
==================================================

Installing a local wheel
========================

The recommended algorithm for installing a local variant wheel is outlined in
:pep:`825`. It largely matches the process used for regular wheels, except for
the four additional steps related to variant support:

1. Determining whether the wheel in question is a variant wheel by looking for the
   variant label component in the filename.
2. Reading the variant metadata from ``*.dist-info/variant.json`` file (usually
   via :meth:`VariantInfo.from_json_str(..., require_one_variant=...)
   <variantlib.models.variant_info.VariantInfo.from_json_str>` or similar).
3. Determining whether the variant properties are compatible with the system
   (usually using :func:`check_variant_supported()
   <variantlib.api.check_variant_supported>`).
4. Accounting for the variant information while processing environment markers
   in the dependency strings. The marker values can be obtained from
   :func:`get_variant_environment_dict() <variantlib.api.get_variant_environment_dict>`
   function.


Parsing the wheel filename
--------------------------

A regular wheel filename consists of 5 or 6 hyphen-separated components: a normalized
project name, version, optional build tag and the three platform compatibility tags.
Variant wheels add an additional optional variant label component at the end.

When the filename has 5 components, neither build tag nor variant label are present. If
it has 7 components, both are present. If it has 6, the optional component present is
determined by looking at the potential build tag: if it starts with a digit, it is a
build tag and therefore variant label is absent; otherwise, it is a Python tag and the
ultimate component must be the variant label.

Typically, wheel filename parsing is implemented using a regular expression. For
example, `variantlib includes a wheel name parsing regex
<https://github.com/wheelnext/variantlib/blob/74457dd8dbd4286d915f11a9d81acac1e317ad29/variantlib/constants.py#L109-L127>`__.
However, for readability the example provided here will implement the algorithm
explicitly.

.. code-block::

    from dataclasses import dataclass


    @dataclass(frozen=True)
    class WheelFilename:
        project: str
        version: str
        build: str | None
        py_tag: str
        abi_tag: str
        platform_tag: str
        variant_label: str | None


    def split_filename(filename: str) -> WheelFilename:
        components = filename.removesuffix(".whl").split("-")
        # There must be 5 to 7 components.
        assert len(components) in (5, 6, 7)
        # Every component must not be empty.
        assert all(x for x in components)
        project, version, *tail = components
        build = None
        variant_label = None
        if len(tail) == 5:
            # We have both build number and variant label.
            variant_label = tail.pop(4)
            build = tail.pop(0)
        elif len(tail) == 4:
            # We have one extra component: a build number or a variant label.
            # If the third component is numeric, it's a build number. Otherwise,
            # it is a Python tag and the extraneous component is a variant label.
            if tail[0][0].isdigit():
                build = tail.pop(0)
            else:
                variant_label = tail.pop(3)
        python_tag, abi_tag, platform_tag = tail
        return WheelFilename(
            project, version, build, python_tag, abi_tag, platform_tag, variant_label
        )


Processing the variant metadata
===============================

When working with a local variant wheel, the variant metadata can be obtained from the
``variant.json`` file within the archive. The provided example includes typical steps
needed to process variant-specific parts of wheel processing. For completeness, a
Platform compatibility tag check has been included as well.

The variant-specific logic is run only if variant label is present. The code does,
in order:

1. Open ``variant.json`` from within the wheel file and process it, ensuring that the
   metadata correctly identifies exactly one variant, and its label matches the label in
   the filename.
2. Check whether the variant is compatible with the system and filter its properties to
   contain only compatible values, for further processing.
3. Use these values to fill the ``extra_env_markers`` dictionary that can be passed
   afterwards to :external:meth:`packaging.markers.Marker.evaluate()`.

Note that the provided code does not account for installing variant providers; instead,
it relies on them being already installed in the environment. A real implementation will
need to query the required providers and ensure that trusted versions of them are
available, as specified in :pep:`850`. Presumably, this will reuse the isolated
environment and package installation logic already present in the tool.

.. code-block::

    from pathlib import Path
    from zipfile import ZipFile

    from packaging.tags import parse_tag, sys_tags
    from variantlib.api import check_variant_supported, get_variant_environment_dict
    from variantlib.models.variant_info import VariantInfo


    def install_wheel(path: Path) -> None:
        wheel_fn = split_filename(path.name)

        exploded_tags = parse_tag(
            f"{wheel_fn.python_tag}-{wheel_fn.abi_tag}-{wheel_fn.platform_tag}"
        )
        if not exploded_tags.intersection(sys_tags()):
            raise RuntimeError(f"{path} not compatible per Platform compatibility tags")

        with ZipFile(path) as wheel_file:
            extra_env_markers = {}

            if wheel_fn.variant_label is not None:
                with wheel_file.open(
                    f"{wheel_fn.project}-{wheel_fn.version}.dist-info/variant.json"
                ) as f:
                    variant_metadata = VariantInfo.from_json_str(
                        f.read(), require_one_variant=wheel_fn.variant_label
                    )
                vdesc = check_variant_supported(variant_info=variant_metadata)
                if vdesc is None:
                    raise RuntimeError(f"{path} not compatible per variant metadata")
                extra_env_markers.update(get_variant_environment_dict(vdesc))

            # Proceed with the installation as usual.
