.. highlight:: python

===================================================
Combine variant metadata and publish variant wheels
===================================================

The process for publishing variant wheels on an index is roughly the same as for regular
wheels, with two notable exceptions:

1. Variant wheels include the additional variant label component in the filename, so the
   index has to allow it.
2. For every project version including at least one variant wheel, an index-level
   metadata file needs to be published alongside the wheels. The file is named
   ``{project}-{version}-variants.json``. It can be either created dynamically by the
   index server by combining the variant metadata from the uploaded wheels, or manually
   by the publisher and uploaded along the variant wheels.

If additional wheels with different variant metadata (to the degree permitted by
:pep:`825`) are uploaded after the initial release, the index-level metadata file needs
to be updated as well.


Combining metadata from multiple variant wheels
===============================================

Irrespective of the method used, the algorithm for obtaining the combined metadata is
the same: iterate over the variant wheels, :doc:`read their metadata
<read-variant-metadata>` and use :meth:`VariantInfo.merge()
<variantlib.models.variant_info.VariantInfo.merge>` to merge one instance into another.
The library verifies that the metadata is consistent, and raises a
:class:`~variantlib.errors.ValidationError` if it is not.

The provided example additionally asserts that wheels for a single project version have
been passed, as combining metadata makes sense only in that case.

.. code-block::

    from pathlib import Path

    from variantlib.models.variant_info import VariantInfo


    def combine_metadata(wheels: list[Path]) -> VariantInfo:
        assert len({split_filename(x.name).project for x in wheels}) == 1, (
            "Wheels for multiple projects passed"
        )
        assert len({split_filename(x.name).version for x in wheels}) == 1, (
            "Wheels for multiple project versions passed"
        )

        out = None
        for wheel in wheels:
            wheel_fn = split_filename(wheel.name)
            if wheel_fn.variant_label is not None:
                # Read the variant metadata and check its correctness.
                variant_metadata = read_variant_metadata(wheel)

                # If this is the first variant wheel, use its metadata. Otherwise, merge
                # into the metadata obtained so far.
                if out is None:
                    out = variant_metadata
                else:
                    out.merge(variant_metadata)

        if out is None:
            raise RuntimeError("No variant wheels found in the list")
        return out


Writing the index-level metadata file
=====================================

The combined metadata needs to be written into ``{project}-{version}-variants.json``
file. The project name and version can be used straight from the wheel filename, as both
follow the same normalization rules. :meth:`VariantInfo.to_json_str()
<variantlib.models.variant_info.VariantInfo.to_json_str>` can be used to obtain the
serialized variant metadata.

.. code-block::

    from pathlib import Path

    from variantlib.models.variant_info import VariantInfo


    def write_index_json(wheels: list[Path]) -> None:
        combined_metadata = combine_metadata(wheels)
        wheel_fn = split_filename(wheels[0].name)
        wheels[0].parent.joinpath(
            f"{wheel_fn.project}-{wheel_fn.version}-variants.json"
        ).write_text(combined_metadata.to_json_str())
