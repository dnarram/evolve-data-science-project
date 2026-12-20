"""The front end of the MVP and the service behind it (ADR-018 and ADR-019).

``views`` turns the resolved tables into plain data, and ``pages`` renders that data with
the templates. ``app`` is the service that serves both, as pages and as a JSON interface,
from the tables ``store`` has verified (ADR-019).
"""
