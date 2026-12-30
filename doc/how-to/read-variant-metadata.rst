.. highlight:: python

=====================
Read variant metadata
=====================

All tools consuming variant wheels need to be able to:

1. Determine whether the wheel in question is a variant wheel by looking for the
   variant label component in the filename.
2. Read the variant metadata from ``*.dist-info/variant.json`` file (usually
   via :meth:`VariantInfo.from_json_str(..., require_one_variant=...)
   <variantlib.models.variant_info.VariantInfo.from_json_str>` or similar).


Parsing the wheel filename
==========================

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
        python_tag: str
        abi_tag: str
        platform_tag: str
        variant_label: str | None


    def split_filename(filename: str) -> WheelFilename:
        # Note: this implementation is not robust against invalid filenames.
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


Reading the variant metadata
============================

When working with a local variant wheel, the variant metadata can be obtained from the
``variant.json`` file within the archive. The :meth:`VariantInfo.from_json_str()
<variantlib.models.variant_info.VariantInfo.from_json_str>` method always performs basic
variant metadata validation. Passing ``require_one_variant`` argument additionally
verifies that only one variant is specified (as required from ``variant.json``). Passing
a specific label ensures that the metadata is consistent with the filename.


.. code-block::

    from pathlib import Path
    from zipfile import ZipFile

    from variantlib.models.variant_info import VariantInfo


    def read_variant_metadata(path: Path) -> VariantInfo:
        wheel_fn = split_filename(path.name)

        if wheel_fn.variant_label is None:
            raise RuntimeError(f"{path} is not a variant wheel")

        with (
            ZipFile(path) as wheel_file,
            wheel_file.open(
                f"{wheel_fn.project}-{wheel_fn.version}.dist-info/variant.json"
            ) as f,
        ):
            return VariantInfo.from_json_str(
                f.read(), require_one_variant=wheel_fn.variant_label
            )
