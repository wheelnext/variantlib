# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import sys
from pathlib import Path

from sphinx.util.inspect import TypeAliasForwardRef

sys.path.insert(0, str(Path(__file__).parent / ".."))

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = "variantlib"
copyright = "2026, variantlib authors"  # noqa: A001
author = "variantlib authors"

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.intersphinx",
    "sphinx_codeautolink",
]

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

autodoc_preserve_defaults = True
autodoc_type_aliases = {
    "VariantLabel": "~variantlib.protocols.VariantLabel",
    "VariantNamespace": "~variantlib.protocols.VariantNamespace",
    "VariantFeatureName": "~variantlib.protocols.VariantFeatureName",
    "VariantFeatureValue": "~variantlib.protocols.VariantFeatureValue",
}
autodoc_typehints = "description"

# Taken from https://github.com/pyvista/pyvista/pull/9318
# Render aliases nested in unions and generics by name, see sphinx-doc/sphinx#14003
TypeAliasForwardRef.__repr__ = lambda self: self.name

intersphinx_mapping = {
    "packaging": ("https://packaging.pypa.io/en/stable/", None),
    "python": ("https://docs.python.org/3/", None),
}


# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = "furo"
html_static_path = ["_static"]
