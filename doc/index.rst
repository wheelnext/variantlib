variantlib documentation
========================

variantlib is the reference library for the wheel variants
specification, as detailed in :pep:`817`, :pep:`825`, :pep:`850` and the
subsequent PEPs.

.. Note::

   This codebase grew organically over the course of developing Wheel Variants, and due
   to changes in prototypes for standards as well as support for functionality that
   isn't being standardized, there is a lot of code in variantlib that either isn't
   necessary in support of the current set of PEPs, or isn't (yet) production-quality.
   Please keep this in mind when looking at variantlib internals.

   Both variantlib and wheel variant PEPs are under active development, and may still
   change. While we are going to try to avoid breaking existing callers, major API
   changes may still occur before 1.0.0.


.. toctree::
   :maxdepth: 2
   :caption: Contents:

   how-to/index
   reference/index
