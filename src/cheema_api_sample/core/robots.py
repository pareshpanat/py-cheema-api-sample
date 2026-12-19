"""A small extension added with ``app.use_extension()``.

An extension is an object with a ``name`` and a ``setup(app)`` method (or a plain function that
takes the app). ``use_extension()`` calls it once, while the app is being built, and keeps it under
its name for ``app.get_extension("robots-txt")``. Package reusable setup this way: routes,
middleware, auth providers or telemetry exporters that several apps share.
"""

from __future__ import annotations

from collections.abc import Sequence

from cheema import Cheema, TextResponse


class RobotsTxt:
    """Serves ``/robots.txt``, asking crawlers to stay out of the listed paths."""

    name = "robots-txt"

    def __init__(self, disallow: Sequence[str]):
        self.disallow = list(disallow)

    def body(self) -> str:
        return "User-agent: *\n" + "".join(f"Disallow: {path}\n" for path in self.disallow)

    def setup(self, app: Cheema) -> None:
        @app.get("/robots.txt", include_in_schema=False)
        async def robots_txt():
            return TextResponse(self.body())
