"""Typede unntak. `user_message` er trygg å vise til brukeren; detaljer logges."""

from __future__ import annotations


class KlippError(Exception):
    code = "internal_error"
    user_message = "Something went wrong while processing. Please try again later."
    retryable = False

    def __init__(self, detail: str = "", *, user_message: str | None = None) -> None:
        super().__init__(detail or self.user_message)
        self.detail = detail
        if user_message is not None:
            self.user_message = user_message


class InputValidationError(KlippError):
    code = "invalid_input"
    user_message = "The file or link could not be used."


class DownloadError(KlippError):
    code = "download_failed"
    user_message = "Couldn't download the video. Check that the link is public and valid."


class TransientDownloadError(DownloadError):
    retryable = True


class TranscriptionError(KlippError):
    code = "transcription_failed"
    user_message = "Transcription failed. Does the video have clear speech?"


class LLMError(KlippError):
    code = "llm_failed"
    user_message = "Couldn't pick good moments from the video."


class TransientLLMError(LLMError):
    retryable = True


class LLMBudgetExceeded(LLMError):
    code = "llm_budget_exceeded"
    user_message = "This job used up its AI analysis quota. Try a shorter video."


class RenderError(KlippError):
    code = "render_failed"
    user_message = "Rendering the clips failed."


class StorageError(KlippError):
    code = "storage_failed"
