"""Typede unntak. `user_message` er trygg å vise til brukeren; detaljer logges."""

from __future__ import annotations


class KlippError(Exception):
    code = "internal_error"
    user_message = "Noe gikk galt under behandlingen. Prøv igjen senere."
    retryable = False

    def __init__(self, detail: str = "", *, user_message: str | None = None) -> None:
        super().__init__(detail or self.user_message)
        self.detail = detail
        if user_message is not None:
            self.user_message = user_message


class InputValidationError(KlippError):
    code = "invalid_input"
    user_message = "Filen eller lenken kunne ikke brukes."


class DownloadError(KlippError):
    code = "download_failed"
    user_message = "Kunne ikke laste ned videoen. Sjekk at lenken er offentlig og gyldig."


class TransientDownloadError(DownloadError):
    retryable = True


class TranscriptionError(KlippError):
    code = "transcription_failed"
    user_message = "Transkriberingen feilet. Har videoen et tydelig lydspor?"


class LLMError(KlippError):
    code = "llm_failed"
    user_message = "Klarte ikke å velge gode øyeblikk fra videoen."


class TransientLLMError(LLMError):
    retryable = True


class LLMBudgetExceeded(LLMError):
    code = "llm_budget_exceeded"
    user_message = "Jobben brukte opp kvoten for AI-analyse. Prøv en kortere video."


class RenderError(KlippError):
    code = "render_failed"
    user_message = "Renderingen av klippene feilet."


class StorageError(KlippError):
    code = "storage_failed"
