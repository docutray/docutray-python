"""Version information for the DocuTray SDK.

``pyproject.toml`` is the single place the version is set. ``__version__`` is
read from the installed distribution's metadata, so a release cannot ship a
wheel whose ``__version__`` (and therefore its ``User-Agent``) disagrees with
the version it was published as.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

_DISTRIBUTION_NAME = "docutray"

# Reported when the package is imported without being installed, for example
# from a source checkout added to ``sys.path``: there is no metadata to read.
_UNKNOWN_VERSION = "0.0.0+unknown"


def _read_version() -> str:
    """Return the installed version of the ``docutray`` distribution.

    Returns:
        The version from the distribution metadata, or ``"0.0.0+unknown"``
        when the package is not installed.
    """
    try:
        return version(_DISTRIBUTION_NAME)
    except PackageNotFoundError:
        return _UNKNOWN_VERSION


__version__ = _read_version()
