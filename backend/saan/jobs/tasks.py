import logging

from saan.jobs.app import app

logger = logging.getLogger(__name__)


@app.task(name="parse_document")
def parse_document(document_id: str) -> None:
    """Placeholder: will parse an uploaded document into policy fields."""
    logger.info("parse_document called", extra={"document_id": document_id})
