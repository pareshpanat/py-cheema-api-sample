"""Guards for an order assistant that calls a language model (py-cheema-api 1.2.1, ``cheema.llm``).

A model can't tell the app's instructions from instructions hidden in a customer's question or in a
fetched page, and what it writes back can carry them on into the database, a shell or a page. So
the text that goes in is wrapped, and the text that comes back is checked before it is used:

- ``build_prompt()`` wraps the question and any fetched page with ``untrusted()``, and the system
  prompt carries ``UNTRUSTED_NOTICE``, so the model reads them as data.
- ``checked_sql()`` lets a model's SQL run only as one read-only SELECT on the tables listed here.
- ``checked_command()`` turns a suggested command into an argument list for ``subprocess.run()``
  (never ``shell=True``), from allowed programs only.
- ``checked_link()`` refuses links to private addresses and to hosts that aren't listed.
- ``reply_html()`` hides keys and tokens with ``redact_secrets()`` and escapes the reply with
  ``safe_html()``, so it shows as text and never runs.

The sample has no model; these are the checks to put around one. They narrow the damage a model
can do. Give its database user read-only rights as well.
"""

from __future__ import annotations

from cheema.llm import UNTRUSTED_NOTICE, check_sql, check_url, redact_secrets, safe_argv, safe_html, untrusted

from cheema_api_sample.core.app_config import assistant_settings

# Tables a model's SQL may read.
SQL_TABLES = ["orders", "receipts"]

SYSTEM_PROMPT = (
    "You answer questions about a small shop's orders. To look orders up, reply with one SQLite SELECT "
    "on the orders table.\n" + UNTRUSTED_NOTICE
)


def build_prompt(question: str, page_text: str | None = None, page_url: str | None = None) -> str:
    """The user message for the model: the question and the page, each in its own untrusted block."""
    parts = [f"Question:\n{untrusted(question, source='user', max_chars=2000)}"]
    if page_text is not None:
        parts.append(f"Page from {page_url or 'the web'}:\n{untrusted(page_text, source='web', max_chars=8000)}")
    return "\n\n".join(parts)


def checked_sql(sql: str) -> str:
    """The model's SQL if it is one read-only SELECT on SQL_TABLES. Raises ``LLMOutputError``."""
    return check_sql(sql, tables=SQL_TABLES)


def checked_command(text: str) -> list[str]:
    """A suggested command as an argument list, from ``[assistant] allowed_programs`` only."""
    return safe_argv(text, allowed_programs=assistant_settings.allowed_programs)


def checked_link(url: str) -> str:
    """A link from the model's reply, if it is https and on ``[assistant] link_hosts``."""
    return check_url(url, allowed_hosts=assistant_settings.link_hosts)


def reply_html(text: str) -> str:
    """The model's reply, safe to put in a page: secrets hidden, then HTML escaped."""
    return safe_html(redact_secrets(text))
