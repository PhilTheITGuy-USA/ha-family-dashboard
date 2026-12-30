"""Entry point of the add-on. It has no switches on purpose: see `create_app`."""

from pathlib import Path

import uvicorn

from .server import create_app


def main() -> None:
    uvicorn.run(
        create_app(static_dir=Path("/app/static"), data_dir=Path("/data")),
        host="0.0.0.0",
        port=8099,
        # Keep the real peer address. Otherwise uvicorn may replace it with one taken from a
        # forwarded header, and the gateway check would compare a value the caller chose.
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
