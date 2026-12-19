"""An order assistant's endpoints, with the guards a language model needs (py-cheema-api 1.2.1).

- ``POST /assistant/prompt`` builds what the app would send to a model. When the question names a
  page, it is fetched with ``cheema.outbound.afetch()``, which refuses private, loopback and cloud
  metadata addresses (checked after DNS and on every redirect), so a user can't make the server
  read ``http://169.254.169.254/`` or an internal service (server-side request forgery). The page
  and the question go into the prompt as untrusted blocks.
- ``POST /assistant/sql`` runs SQL a model wrote, only if ``check_sql()`` finds one read-only
  SELECT on the orders and receipts tables.
- ``POST /assistant/reply`` turns a model's reply into safe HTML and checks the links in it.

Staff only, like the other order tools. The guards live in ``services/assistant.py``.
"""

from __future__ import annotations

from cheema import APIRouter, HTTPError, Model, field, status
from cheema.llm import LLMOutputError
from cheema.outbound import OutboundBlocked, afetch

from cheema_api_sample.core.app_config import assistant_settings
from cheema_api_sample.core.security import StaffUser
from cheema_api_sample.db.database import Conn
from cheema_api_sample.services import assistant

router = APIRouter(prefix="/assistant", tags=["assistant"])


class PromptIn(Model):
    question: str = field(min_len=1, max_len=2000)
    page_url: str | None = None


class PromptOut(Model):
    system: str
    prompt: str


class SqlIn(Model):
    sql: str = field(min_len=1, max_len=10_000)


class ReplyIn(Model):
    text: str = field(max_len=20_000)
    links: list[str] = []


def _refused(reason: str, *, field_name: str) -> HTTPError:
    return HTTPError(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The {field_name} was refused: {reason}")


@router.post("/prompt", response_model=PromptOut, summary="Build a model prompt, fetching a page safely")
async def build_prompt(body: PromptIn, me=StaffUser):
    page_text = None
    if body["page_url"]:
        try:
            page = await afetch(
                body["page_url"],
                allowed_hosts=assistant_settings.fetch_allowed_hosts or None,
                schemes=("https",),
                timeout=assistant_settings.fetch_timeout.total_seconds(),
                max_bytes=assistant_settings.fetch_max_kb * 1024,
            )
        except OutboundBlocked as exc:
            raise HTTPError(status.HTTP_400_BAD_REQUEST, f"That page can't be fetched: {exc.reason}") from None
        except OSError as exc:  # DNS failure, refused connection, timeout
            raise HTTPError(status.HTTP_502_BAD_GATEWAY, f"The page didn't answer: {exc}") from None
        page_text = page.text()
    return {
        "system": assistant.SYSTEM_PROMPT,
        "prompt": assistant.build_prompt(body["question"], page_text, body["page_url"]),
    }


@router.post("/sql", summary="Run SQL a model wrote, if it is one read-only SELECT")
async def run_model_sql(body: SqlIn, conn: Conn, me=StaffUser):
    try:
        sql = assistant.checked_sql(body["sql"])
    except LLMOutputError as exc:
        raise _refused(exc.reason, field_name="query") from None
    rows = await conn.fetch_all(sql)
    return {"rows": rows[:200], "count": len(rows)}


@router.post("/reply", summary="Make a model's reply safe to show")
async def safe_reply(body: ReplyIn, me=StaffUser):
    links, refused = [], []
    for url in body["links"]:
        try:
            links.append(assistant.checked_link(url))
        except LLMOutputError as exc:
            refused.append({"url": url, "reason": exc.reason})
    return {"html": assistant.reply_html(body["text"]), "links": links, "refused_links": refused}
