"""Kobler API-et til køen. Byttes ut i tester."""

from __future__ import annotations

from typing import Protocol


class Dispatcher(Protocol):
    def process_job(self, job_id: str) -> None: ...
    def rerender_clip(self, job_id: str, index: int, style: str) -> None: ...


class CeleryDispatcher:
    def process_job(self, job_id: str) -> None:
        from worker.tasks import enqueue_job

        enqueue_job(job_id)

    def rerender_clip(self, job_id: str, index: int, style: str) -> None:
        from worker.tasks import rerender_clip

        rerender_clip.delay(job_id, index, style)
