# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = 'carbon-scheduler'
copyright = '2024, CCP Games'
author = 'CCP Games'
release = '0.1'

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = ['sphinx.ext.autodoc',
              'breathe',
              'myst_parser']

source_suffix = {
    '.rst': 'restructuredtext',
    '.txt': 'markdown',
    '.md': 'markdown',
}

breathe_default_project = "doxygen"
breathe_implementation_filename_extensions = ['.c', '.cc']

templates_path = ['_templates']
exclude_patterns = []

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'sphinx_rtd_theme'

# -- Carbon documentation theme ----------------------------------------------
# sphinx_rtd_theme with Carbon branding, matching the Carbon overview site
# (https://github.com/carbonengine/documentation). _static/carbon-tokens.css is shared with that site
# and must stay identical to its assets/css/carbon-tokens.css.

carbon_component = 'scheduler'

html_static_path = ['_static']
html_css_files = ['carbon-tokens.css', 'carbon.css']
# Version switcher, filled in from the versions.json written when the docs are published.
html_js_files = [('carbon-versions.js', {'defer': 'defer'})]
html_logo = '_static/carbon_logo.png'
html_favicon = '_static/carbon_favicon.png'
html_title = f'{carbon_component} documentation'
html_theme_options = {
    'logo_only': True,
}
html_context = {
    'carbon_component': carbon_component,
    # The Carbon Engine documentation home page (carbonengine/documentation), on the same host.
    'carbon_home': '/documentation/',
}
pygments_style = 'github-dark'