"""Shared paths for the documentation tests."""
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
PROJECT = TOOLS.parent
ROOT = PROJECT.parent.parent
EXTENSIONS = PROJECT / '_extensions'
# CI sets this: a missing package or a missing build is then a failure, not a skip.
REQUIRED = os.environ.get('CTM_DOCS_REQUIRE_BUILD') == '1'
EXCLUDED = {'_site', '_extensions', '.private-extensions', '_generated', '.quarto', '_freeze', '_ctm-stack-native', '_tools', '_styles'}


def pages():
    """Every page of the site (.qmd files that are not includes) and every shared example."""
    found = []
    for path in sorted(PROJECT.rglob('*.qmd')):
        parts = path.relative_to(PROJECT).parts
        if parts[0] in EXCLUDED:
            continue
        found.append(path)
    return found


def site_pages():
    return [p for p in pages() if not p.relative_to(PROJECT).parts[0].startswith('_')]


def need(path, what):
    """Skip a test whose input is not built here, unless CI says it must be."""
    if Path(path).exists():
        return None
    if REQUIRED:
        raise AssertionError('%s is missing: the build must run first (%s)' % (what, path))
    raise unittest.SkipTest('%s is not built here (%s)' % (what, path))
