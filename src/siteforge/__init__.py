"""SiteForge: clinical trial site identification and profiling from public registry data."""

import os
from importlib.metadata import version

# SiteForge needs no network beyond the registry's API, and sends nothing anywhere. MLflow
# reports usage to its maintainers unless told not to, so this is set before any module of
# the package imports it. A value the user has set is kept.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")

__version__ = version("siteforge-trials")
