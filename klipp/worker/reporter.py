"""Rapporterer fremdrift fra pipelinen til databasen."""

from __future__ import annotations

from core.llm.budget import LLMBudget
from core.llm.validate import Moment
from core.render.render import RenderResult
from core.storage import LocalStorage
from db import repo
from db.models import ClipStatus
from db.session import session_scope


class DbReporter:
    def __init__(self, database_url: str, job_id: str, default_style: str) -> None:
        self.url = database_url
        self.job_id = job_id
        self.default_style = default_style

    def step(self, step: str, progress: float) -> None:
        with session_scope(self.url) as s:
            repo.update_job(s, self.job_id, step=step, progress=round(progress, 4))

    def source_info(self, *, title: str | None, duration: float) -> None:
        with session_scope(self.url) as s:
            fields: dict[str, object] = {"duration_seconds": duration}
            if title:
                fields["title"] = title
            repo.update_job(s, self.job_id, **fields)

    def moments(self, moments: list[Moment]) -> list[tuple[int, str]]:
        with session_scope(self.url) as s:
            clips = repo.replace_clips(
                s, self.job_id, [m.to_dict() for m in moments], self.default_style
            )
            for c in clips:
                if c.status != ClipStatus.READY:
                    c.status = ClipStatus.RENDERING
            return [(c.index, c.subtitle_style) for c in clips if c.status != ClipStatus.READY]

    def clip_rendered(self, result: RenderResult, storage: LocalStorage) -> None:
        with session_scope(self.url) as s:
            if result.error or result.video is None or result.thumbnail is None:
                repo.update_clip(
                    s,
                    self.job_id,
                    result.index,
                    status=ClipStatus.FAILED,
                    error_message=result.error,
                )
                return
            repo.update_clip(
                s,
                self.job_id,
                result.index,
                status=ClipStatus.READY,
                video_key=storage.key_for(result.video),
                thumb_key=storage.key_for(result.thumbnail),
                width=result.width,
                height=result.height,
                error_message=None,
            )

    def llm_usage(self, budget: LLMBudget) -> None:
        """Akkumulerer, slik at forbruk fra tidligere forsøk (retry) ikke går tapt."""
        with session_scope(self.url) as s:
            job = repo.get_job(s, self.job_id)
            if job is None:
                return
            job.llm_calls += budget.calls
            job.llm_input_tokens += budget.input_tokens
            job.llm_output_tokens += budget.output_tokens
