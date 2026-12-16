"""temps - a simple CLI punch-clock time tracker."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("temps")
except PackageNotFoundError:  # pragma: no cover - running from a source tree without installation
    __version__ = "0.0.0"
