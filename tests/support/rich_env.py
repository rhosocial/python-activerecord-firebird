# tests/support/rich_env.py
"""Which environment this test run is: with rich, or the JSON fallback.

``rich`` is an optional dependency of the CLI. With it installed the default
``-o table`` renders a table or a panel; without it the same command emits JSON.
It is not installed by ``requirements-dev.txt``, so the suite's ordinary run is
the no-rich side and CI adds one step that installs it.

``rich`` does not change *what* the command reports, only how -- so the two
states divide the coverage rather than each repeating the other:

* The **no-rich** run is the deliverable that is always present, and it carries
  every content assertion: what a listing says, which introspector method
  answered, which argument arrived. A module whose assertions are about the
  report marks itself ``pytestmark = no_rich``; where a module also holds
  parser or helper tests that hold either way, the content classes are marked
  at class level instead.
* The **with-rich** run keeps a handful of style-only smoke tests, one per
  notable command, that assert a table or panel reached the console and say
  nothing about its contents. They all live in ``test_cli_rich_smoke.py`` and
  use ``requires_rich``.

A content test therefore never depends on what happens to be installed: it is
either skipped where rich would change the rendering, or it is a style test
that is skipped where there is nothing to render.
"""

import pytest

from rhosocial.activerecord.backend.impl.firebird.cli.output import RICH_AVAILABLE

#: Content assertions: only meaningful while the CLI emits JSON.
no_rich = pytest.mark.skipif(
    RICH_AVAILABLE,
    reason="rich renders a table here; the content is asserted in the no-rich run",
)

#: Style assertions: only meaningful while rich is installed.
requires_rich = pytest.mark.skipif(
    not RICH_AVAILABLE,
    reason="rich is not installed, so there is nothing to render",
)
