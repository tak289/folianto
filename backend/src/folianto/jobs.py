"""Background jobs, run by ``folianto worker`` through the Procrastinate queue in PostgreSQL."""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime

import procrastinate
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from folianto import accounts, backups, ldap, ocr, semantic
from folianto.config import get_settings
from folianto.db import session_scope
from folianto.indexing import index_document
from folianto.models import Document, Library
from folianto.scanner import scan_folder

log = logging.getLogger(__name__)

OCR_QUEUE = "ocr"
QUEUES = ("scan", "index", "embed", "backup", "sync")  # everything else
# Short or urgent jobs overtake the indexing of a large new library.
PRIORITY = 10
KEEP_FINISHED_HOURS = 24
KEEP_FAILED_HOURS = 30 * 24

app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(conninfo=get_settings().libpq_dsn),
)


def scan_cron(minutes: int) -> str:
    """Return the cron expression for scanning every ``minutes`` minutes (at most hourly)."""
    if minutes >= 60:
        return "0 * * * *"
    return f"*/{max(minutes, 1)} * * * *"


@app.task(name="folianto.scan_library", queue="scan", priority=PRIORITY)
async def scan_library(
    library_id: int, allow_empty: bool = False, retry_failed: bool = False
) -> int:
    """Scan all folders of a library and queue the new and changed documents for indexing."""
    async with session_scope() as db:
        library = await db.get(Library, library_id)
        if library is None:
            log.warning("library not found", extra={"library": library_id})
            return 0
        to_index: list[int] = []
        for folder in library.folders:
            result = await scan_folder(
                db, folder, allow_empty=allow_empty, retry_failed=retry_failed
            )
            to_index += result.to_index
    for document_id in to_index:
        await defer_indexing(document_id)
    log.info("library scanned", extra={"library": library.name, "queued": len(to_index)})
    return len(to_index)


async def defer_indexing(document_id: int) -> None:
    """Queue a document for indexing unless it is already waiting."""
    try:
        await index.configure(queueing_lock=f"index-{document_id}").defer_async(
            document_id=document_id
        )
    except procrastinate.exceptions.AlreadyEnqueued:
        log.debug("already queued", extra={"document": document_id})


@app.task(name="folianto.index_document", queue="index")
async def index(document_id: int) -> None:
    """Extract and index one document."""
    async with session_scope() as db:
        document = await db.get(Document, document_id)
        if document is None:
            log.info("document no longer exists", extra={"document": document_id})
            return
        await index_document(db, document)
        needs_ocr = ocr.pending(document)
    if needs_ocr and ocr.available(get_settings()):
        await defer_ocr(document_id)
    await defer_embedding_if_enabled(document_id)


async def defer_ocr(document_id: int) -> None:
    """Queue a scanned document for OCR unless it is already waiting."""
    try:
        await ocr_task.configure(queueing_lock=f"ocr-{document_id}").defer_async(
            document_id=document_id
        )
    except procrastinate.exceptions.AlreadyEnqueued:
        log.debug("OCR already queued", extra={"document": document_id})


@app.task(name="folianto.ocr_document", queue=OCR_QUEUE)
async def ocr_task(document_id: int) -> None:
    """Recognise the text of one scanned document."""
    recognised = await ocr.ocr_document(document_id, get_settings())
    if recognised:
        await defer_embedding_if_enabled(document_id)


async def defer_embedding_if_enabled(document_id: int) -> None:
    if semantic.embedder(get_settings()) is not None:
        await defer_embedding(document_id)


async def defer_embedding(document_id: int) -> None:
    """Queue the embedding of a document's pages unless it is already waiting."""
    try:
        await embed_task.configure(queueing_lock=f"embed-{document_id}").defer_async(
            document_id=document_id
        )
    except procrastinate.exceptions.AlreadyEnqueued:
        log.debug("embedding already queued", extra={"document": document_id})


@app.task(name="folianto.embed_document", queue="embed")
async def embed_task(document_id: int) -> None:
    """Compute the missing page embeddings of one document, for semantic search."""
    settings = get_settings()
    embedder = semantic.embedder(settings)
    if embedder is None:
        return
    async with session_scope() as db:
        if await db.get(Document, document_id) is None or not await semantic.ready(db):
            log.info("nothing to embed", extra={"document": document_id})
            return
    await semantic.embed_document(document_id, embedder, settings.embedding_max_chars)


async def prepare_semantic_search() -> bool:
    """Create the embedding table for the configured model. False if switched off or failing."""
    embedder = semantic.embedder(get_settings())
    if embedder is None:
        return False
    try:
        async with session_scope() as db:
            dimensions = await semantic.ensure_schema(db, embedder)
    except (semantic.SemanticSearchError, SQLAlchemyError):  # optional: never stop the start
        log.exception("semantic search is not available", extra={"model": embedder.model})
        return False
    log.info("semantic search ready", extra={"model": embedder.model, "dimensions": dimensions})
    return True


@app.periodic(cron=scan_cron(get_settings().scan_interval_minutes), periodic_id="scan_all")
@app.task(name="folianto.scan_all", queue="scan", priority=PRIORITY)
async def scan_all(timestamp: int) -> None:
    """Periodically rescan every library and remove expired sessions."""
    # Again, not only when the worker starts: the embedding service may have been down then.
    embedding = await prepare_semantic_search()
    async with session_scope() as db:
        library_ids = list((await db.scalars(select(Library.id))).all())
        purged = await accounts.purge_expired_sessions(db)
        waiting_for_ocr = await ocr.pending_ids(db) if ocr.available(get_settings()) else []
        to_embed = await semantic.pending_document_ids(db) if embedding else []
    log.info(
        "periodic scan",
        extra={
            "libraries": len(library_ids),
            "expired_sessions": purged,
            "ocr": len(waiting_for_ocr),
            "embed": len(to_embed),
        },
    )
    for library_id in library_ids:
        await defer_scan(library_id)
    for document_id in waiting_for_ocr:
        await defer_ocr(document_id)
    for document_id in to_embed:
        await defer_embedding(document_id)


@app.periodic(cron="17 3 * * *", periodic_id="remove_old_jobs")
@app.task(name="folianto.remove_old_jobs", queue="scan", priority=PRIORITY)
async def remove_old_jobs(timestamp: int) -> None:
    """Delete finished jobs every day; the queue would otherwise only ever grow. Failed ones
    stay longer, for those who look into a problem."""
    await app.job_manager.delete_old_jobs(nb_hours=KEEP_FINISHED_HOURS)
    await app.job_manager.delete_old_jobs(
        nb_hours=KEEP_FAILED_HOURS,
        include_failed=True,
        include_cancelled=True,
        include_aborted=True,
    )


async def defer_scan(
    library_id: int, *, allow_empty: bool = False, retry_failed: bool = False
) -> bool:
    """Queue a scan of a library. Returns False if one is already waiting."""
    options = {
        name: True
        for name, value in (("allow_empty", allow_empty), ("retry_failed", retry_failed))
        if value
    }
    # A waiting normal scan must not swallow one that does more.
    lock = "-".join([f"scan-{library_id}", *(name.replace("_", "-") for name in options)])
    try:
        await scan_library.configure(queueing_lock=lock).defer_async(
            library_id=library_id, **options
        )
    except procrastinate.exceptions.AlreadyEnqueued:
        return False
    return True


@app.task(name="folianto.backup", queue="backup", priority=PRIORITY)
async def backup_task() -> str:
    """Make a backup on request (from the web interface or the API)."""
    return (await backups.create_backup(get_settings(), "manual")).name


async def defer_backup() -> bool:
    """Queue a backup. Returns False if one is already waiting."""
    try:
        await backup_task.configure(queueing_lock="backup").defer_async()
    except procrastinate.exceptions.AlreadyEnqueued:
        return False
    return True


@app.periodic(cron="*/5 * * * *", periodic_id="backup_check")
@app.task(name="folianto.scheduled_backup", queue="backup", priority=PRIORITY)
async def scheduled_backup(timestamp: int) -> str | None:
    """Make a backup if the schedule set by an administrator says one is due, and delete the
    oldest scheduled ones beyond the limit. Checked every five minutes."""
    settings = get_settings()
    backups.remove_stale(settings.backup_dir)
    async with session_scope() as db:
        schedule = await backups.get_schedule(db)
    if not backups.due(schedule, datetime.now(UTC), settings.backup_dir):
        return None
    backup = await backups.create_backup(settings, "scheduled")
    backups.prune(settings.backup_dir, schedule.keep)
    return backup.name


@app.periodic(cron=scan_cron(get_settings().ldap_sync_interval_minutes), periodic_id="ldap_sync")
@app.task(name="folianto.ldap_sync", queue="sync", priority=PRIORITY)
async def ldap_sync(timestamp: int) -> ldap.SyncResult | None:
    """Re-check LDAP users: update their groups and disable those who lost access."""
    settings = get_settings()
    if not settings.ldap_enabled or settings.ldap_sync_interval_minutes <= 0:
        return None
    directory = ldap.Directory(settings)
    try:
        async with session_scope() as db:
            return await ldap.sync_users(db, settings, directory)
    except ldap.LdapUnavailableError:
        log.warning("LDAP synchronisation skipped: directory not available")
        return None


async def ensure_schema() -> bool:
    """Create the Procrastinate tables unless they exist. Return True if they were created."""
    async with app.open_async():
        exists = await app.connector.execute_query_one_async(
            "SELECT to_regclass('procrastinate_jobs') IS NOT NULL AS exists"
        )
        if exists["exists"]:
            return False
        await app.schema_manager.apply_schema_async()
        return True


async def run_worker(concurrency: int = 2) -> None:
    """Run the worker until it is stopped by a signal.

    OCR has a place of its own: it takes minutes to hours per document and runs one document at
    a time, so a batch of scans would otherwise hold up indexing, backups and everything else.
    """
    await prepare_semantic_search()
    async with app.open_async():
        log.info("worker started", extra={"concurrency": concurrency})
        async with asyncio.TaskGroup() as group:
            workers = [
                group.create_task(_work(QUEUES, concurrency)),
                group.create_task(_work([OCR_QUEUE], 1)),
            ]
            with _on_stop_signal(lambda: [worker.cancel() for worker in workers]):
                await asyncio.wait(workers)


async def _work(queues: Sequence[str], concurrency: int) -> None:
    await app.run_worker_async(
        queues=list(queues), concurrency=concurrency, install_signal_handlers=False
    )


@contextlib.contextmanager
def _on_stop_signal(stop: Callable[[], object]) -> Iterator[None]:
    """Call ``stop`` on SIGINT and SIGTERM. Procrastinate's own handlers serve only one worker."""
    loop = asyncio.get_running_loop()
    signals = (signal.SIGINT, signal.SIGTERM)
    for number in signals:
        loop.add_signal_handler(number, stop)
    try:
        yield
    finally:
        for number in signals:
            loop.remove_signal_handler(number)
