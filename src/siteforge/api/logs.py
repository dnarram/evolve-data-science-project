"""Structured logs: one JSON object per line, with no titled name in clear (ADR-020).

A log line is read by a machine first: the metric of ``siteforge.monitoring`` is derived
from these lines. ADR-015 applies to them as to anything generated: a facility name, or a
text typed into the search, that carries a physician's title is written as the placeholder.
The pages show a titled name that is a listed hospital's (ADR-015, amended 2026-12-21); the
logs do not: a log is kept, and it withholds every titled name.
"""

import json
import logging
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final

from siteforge.entity_resolution.normalize import normalize_name
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER, has_person_title

LOGGER: Final[str] = "siteforge.api"
REQUEST: Final[str] = "request"
# A value typed into a search is logged up to this length; the rest is cut, never the line.
LOGGED_CHARACTERS: Final[int] = 200
PAIR: Final[str] = "pair_scored"
# Loggers of the server, brought to the same handler so that every line is JSON.
_SERVER_LOGGERS: Final[tuple[str, ...]] = ("uvicorn", "uvicorn.error", "uvicorn.access")


def withheld(text: str | None) -> str | None:
    """Return a text as a log may hold it: the placeholder when it carries a title.

    Args:
        text: A facility name or a text typed by a user, or ``None``.

    Returns:
        The text, or the placeholder of ADR-015.
    """
    if text is None:
        return None
    # As written, and as normalized: "Drª" reads as a title only once folded to "dra".
    titled = has_person_title(text) or has_person_title(normalize_name(text))
    return PERSON_NAME_PLACEHOLDER if titled else text


class JsonFormatter(logging.Formatter):
    """Render a log record as one JSON object: time, level, logger, event and its fields."""

    def format(self, record: logging.LogRecord) -> str:
        """Return the record as a line of JSON.

        Args:
            record: The record; its ``fields`` attribute, when present, is merged in.

        Returns:
            One line, with sorted keys.
        """
        line: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        line.update(getattr(record, "fields", {}))
        if record.exc_info:
            line["exception"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(line, ensure_ascii=False, sort_keys=True)


def configure_logging(level: int = logging.INFO) -> None:
    """Send every log of the process to standard output as JSON lines.

    Args:
        level: The lowest level written.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in _SERVER_LOGGERS:
        server = logging.getLogger(name)
        server.handlers = []
        server.propagate = True
    # The application logs each request itself, with the fields the metric reads.
    logging.getLogger("uvicorn.access").disabled = True


def _short(text: str | None) -> str | None:
    """Return a logged text cut to :data:`LOGGED_CHARACTERS`, with an ellipsis if it was cut."""
    if text is None or len(text) <= LOGGED_CHARACTERS:
        return text
    return text[:LOGGED_CHARACTERS] + "…"


def log_request(
    route: str,
    method: str,
    status: int,
    duration_ms: float,
    dataset: str,
    query: Mapping[str, str],
) -> None:
    """Log one request.

    Args:
        route: The route's template, such as ``/centro/{site_id}``, never the address asked
            for: an address may hold a name.
        method: The HTTP method.
        status: The status answered.
        duration_ms: How long the answer took.
        dataset: The data set served.
        query: What was searched; each value is withheld when it carries a title.
    """
    fields = {
        "route": route,
        "method": method,
        "status": status,
        "duration_ms": round(duration_ms, 1),
        "dataset": dataset,
        "query": {name: _short(withheld(value)) for name, value in sorted(query.items())},
    }
    logging.getLogger(LOGGER).info(REQUEST, extra={"fields": fields})


def log_pair(
    name_a: str,
    name_b: str,
    status: str,
    probability: float | None,
    same_site: bool | None,
    model_version: int,
) -> None:
    """Log one scored pair: the model's inference.

    Args:
        name_a: One name; withheld when it carries a title.
        name_b: The other.
        status: ``scored``, ``masked`` or ``blank``.
        probability: The score, or ``None`` when the pair was not scored.
        same_site: The decision, or ``None``.
        model_version: The version of the model that answered.
    """
    fields = {
        "name_a": withheld(name_a),
        "name_b": withheld(name_b),
        "status": status,
        "probability": probability,
        "same_site": same_site,
        "model_version": model_version,
    }
    logging.getLogger(LOGGER).info(PAIR, extra={"fields": fields})
