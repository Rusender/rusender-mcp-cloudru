"""Version of this server. pyproject.toml is the only source: the catalog card and serverInfo take it from there."""

import tomllib
from pathlib import Path

VERSION: str = tomllib.loads((Path(__file__).resolve().parent / "pyproject.toml").read_text())["project"]["version"]
