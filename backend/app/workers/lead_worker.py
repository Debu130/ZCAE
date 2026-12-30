"""Sequential DB-backed lead processing worker (pdf_import, enrich, strategize)."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from typing import Any

from app.config import Settings
from app.repositories.base import RepositorySet
from app.repositories.sqlite._utils import utc_now_iso
from app.services.alerts import EventBus
from app.services.dedup import find_existing_duplicate
from app.services.enrichment import enrich_website
from app.services.pdf_pipeline import PDFValidationError, extract_leads_from_pdf_file
from app.services.sales_brain import SalesBrain


class LeadWorker:
    """Processes queued lead_jobs strictly sequentially using asyncio.Lock."""

    def __init__(
        self,
        *,
        repos: RepositorySet,
        settings: Settings,
        event_bus: EventBus,
        sales_brain: SalesBrain,
        poll_interval: float = 1.0,
    ) -> None:
        self.repos = repos
        self.settings = settings
        self.event_bus = event_bus
        self.sales_brain = sales_brain
        self.poll_interval = poll_interval
        self._lock = asyncio.Lock()
        self._wakeup = asyncio.Event()
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def notify(self) -> None:
        """Wake up the background worker immediately when a new job is enqueued."""
        self._wakeup.set()

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="lead-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        self._wakeup.set()
        if self._task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(self._task, timeout=5.0)
            self._task = None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            processed = await self.process_next_job()
            if processed:
                continue
            self._wakeup.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wakeup.wait(), timeout=self.poll_interval)

    async def process_next_job(self) -> bool:
        """Pick and execute the oldest queued job under the sequential asyncio.Lock."""
        async with self._lock:
            job = await self.repos.jobs.get_next_queued()
            if not job:
                return False
            await self._execute_job(job)
            return True

    async def run_job_now(self, job_id: str) -> dict[str, Any] | None:
        """Execute a specific job synchronously under the sequential lock."""
        async with self._lock:
            job = await self.repos.jobs.get(job_id)
            if not job:
                return None
            await self._execute_job(job)
            return await self.repos.jobs.get(job_id)

    async def _execute_job(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        job_type = job["job_type"]

        await self.repos.jobs.update(
            job_id,
            {"status": "running", "started_at": utc_now_iso()},
        )
        await self.event_bus.publish(
            "job_progress",
            {"job_id": job_id, "job_type": job_type, "status": "running"},
        )

        try:
            if job_type == "pdf_import":
                await self._handle_pdf_import(job)
            elif job_type == "enrich":
                await self._handle_enrich_job(job)
            elif job_type == "strategize":
                await self._handle_strategize_job(job)
            else:
                raise ValueError(f"Unsupported job_type: {job_type}")
        except Exception as exc:
            await self.repos.jobs.update(
                job_id,
                {
                    "status": "failed",
                    "error_message": str(exc)[:500],
                    "finished_at": utc_now_iso(),
                },
            )
            await self.event_bus.publish(
                "job_progress",
                {
                    "job_id": job_id,
                    "job_type": job_type,
                    "status": "failed",
                    "error_message": str(exc)[:200],
                },
            )

    async def _handle_pdf_import(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        file_path_str = job.get("file_path")
        if not file_path_str:
            raise PDFValidationError("Job has no file_path attached.")

        path = Path(file_path_str)
        if not path.exists():
            raise PDFValidationError(f"PDF file not found on disk: {path.name}")

        result = await asyncio.to_thread(
            extract_leads_from_pdf_file,
            path,
            max_size_mb=self.settings.max_pdf_size_mb,
            max_pages=self.settings.max_pdf_pages,
        )

        dedup_enabled = bool(await self.repos.settings.get("dedup_enabled", True))
        total_items = len(result.candidates)
        processed = 0
        created_leads = 0
        duplicate_leads = 0
        warnings = list(result.warnings)

        await self.repos.jobs.update(
            job_id,
            {"total_items": total_items, "warnings": warnings},
        )

        for cand in result.candidates:
            existing, keys = await find_existing_duplicate(
                self.repos.leads,
                business_name=cand.business_name,
                city=cand.city,
                email=cand.email,
                phone=cand.phone,
            )
            if dedup_enabled and existing is not None:
                duplicate_leads += 1
            else:
                await self.repos.leads.create(
                    {
                        "business_name": cand.business_name,
                        "contact_name": cand.contact_name,
                        "email": cand.email,
                        "email_normalized": keys.email_normalized,
                        "phone": cand.phone,
                        "phone_normalized": keys.phone_normalized,
                        "website": cand.website,
                        "socials": cand.socials,
                        "city": cand.city,
                        "category": cand.category,
                        "language": cand.language,
                        "source_pdf_id": job_id,
                        "raw_text": cand.raw_text,
                        "dedup_hash": keys.dedup_hash,
                        "status": "new",
                    }
                )
                created_leads += 1

            processed += 1
            await self.repos.jobs.update(
                job_id,
                {
                    "processed_items": processed,
                    "created_leads": created_leads,
                    "duplicate_leads": duplicate_leads,
                },
            )
            await self.event_bus.publish(
                "job_progress",
                {
                    "job_id": job_id,
                    "job_type": "pdf_import",
                    "status": "running",
                    "processed_items": processed,
                    "total_items": total_items,
                    "created_leads": created_leads,
                    "duplicate_leads": duplicate_leads,
                },
            )

        final_status = "completed_with_warnings" if warnings else "completed"
        await self.repos.jobs.update(
            job_id,
            {
                "status": final_status,
                "total_items": total_items,
                "processed_items": processed,
                "created_leads": created_leads,
                "duplicate_leads": duplicate_leads,
                "warnings": warnings,
                "finished_at": utc_now_iso(),
            },
        )
        await self.repos.audit.log(
            actor="worker",
            action="pdf_import_completed",
            entity_type="job",
            entity_id=job_id,
            details={
                "created_leads": created_leads,
                "duplicate_leads": duplicate_leads,
                "warnings_count": len(warnings),
            },
        )
        await self.event_bus.publish(
            "job_progress",
            {
                "job_id": job_id,
                "job_type": "pdf_import",
                "status": final_status,
                "processed_items": processed,
                "total_items": total_items,
                "created_leads": created_leads,
                "duplicate_leads": duplicate_leads,
                "warnings": warnings,
            },
        )

    async def _handle_enrich_job(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        lead_id = job.get("filename")  # lead_id stored in filename when enqueued directly
        if not lead_id:
            await self.repos.jobs.update(
                job_id,
                {"status": "completed", "finished_at": utc_now_iso()},
            )
            return
        lead = await self.repos.leads.get(lead_id)
        if not lead or not lead.get("website"):
            await self.repos.jobs.update(
                job_id,
                {
                    "status": "completed_with_warnings",
                    "warnings": ["no_website_to_enrich"],
                    "finished_at": utc_now_iso(),
                },
            )
            return
        enrichment_status, data = await enrich_website(str(lead["website"]))
        await self.repos.leads.update(
            lead_id,
            {
                "enrichment": data,
                "enrichment_status": enrichment_status,
                "status": "enriched" if enrichment_status == "success" and lead["status"] == "new" else lead["status"],
            },
        )
        await self.repos.jobs.update(
            job_id,
            {
                "status": "completed" if enrichment_status == "success" else "completed_with_warnings",
                "total_items": 1,
                "processed_items": 1,
                "warnings": [] if enrichment_status == "success" else [enrichment_status],
                "finished_at": utc_now_iso(),
            },
        )

    async def _handle_strategize_job(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        lead_id = job.get("filename")
        if not lead_id:
            await self.repos.jobs.update(
                job_id,
                {"status": "completed", "finished_at": utc_now_iso()},
            )
            return
        lead = await self.repos.leads.get(lead_id)
        if not lead:
            raise ValueError(f"Lead '{lead_id}' not found.")
        await self.sales_brain.strategize_lead(lead)
        await self.repos.jobs.update(
            job_id,
            {
                "status": "completed",
                "total_items": 1,
                "processed_items": 1,
                "finished_at": utc_now_iso(),
            },
        )
