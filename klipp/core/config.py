"""Konfigurasjon hentet fra miljøvariabler (og eventuelt `.env`)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SubtitleStyleName = Literal["bold", "clean", "karaoke"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # Generelt
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    public_base_url: str = "http://localhost:8000"
    # Ekstra nettsteder som får sende endrende forespørsler (f.eks. frontend på Vercel
    # som videresender /api hit). Kommaseparert: https://snipt.no,https://snipt.vercel.app
    allowed_origins: str = ""
    # Nettsteder som får vise Snipt i en ramme, f.eks. https://huggingface.co for Spaces.
    frame_ancestors: str = ""
    secret_key: SecretStr = Field(
        default=SecretStr("dev-insecure-change-me"),
        description="Brukes til å signere nedlastingslenker.",
    )

    # Infrastruktur
    database_url: str = "sqlite:///./data/klipp.db"
    redis_url: str = "redis://localhost:6379/0"
    celery_always_eager: bool = False
    celery_concurrency: int = Field(default=2, ge=1)

    # LLM
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    anthropic_fallbacks: bool = True
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"
    openai_effort: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] = "low"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_thinking_level: Literal["minimal", "low", "medium", "high"] = "low"
    # Visuell modus: Gemini ser en nedskalert versjon av videoen (1 bilde/s) når klipp velges.
    # auto = tilgjengelig som valg i skjemaet når GEMINI_API_KEY er satt.
    visual_mode: Literal["auto", "off"] = "auto"
    visual_max_minutes: float = Field(default=45, gt=0)
    visual_max_tokens_per_job: int = Field(default=800_000, ge=10_000)
    llm_backend: Literal["anthropic", "openai", "gemini", "fake"] = "anthropic"
    # Reserve ved forbigående feil (nedetid, rate limit) hos hovedleverandøren
    llm_fallback_backend: Literal["anthropic", "openai", "gemini"] | None = None
    llm_max_calls_per_job: int = Field(default=8, ge=1)
    llm_max_tokens_per_job: int = Field(default=200_000, ge=1000)
    llm_max_output_tokens: int = Field(default=8000, ge=256)
    llm_max_revisions: int = Field(default=2, ge=0)
    llm_chunk_seconds: float = Field(default=1200.0, gt=60)
    llm_chunk_overlap_seconds: float = Field(default=60.0, ge=0)

    # Transkribering
    transcriber_backend: Literal["faster_whisper", "fake"] = "faster_whisper"
    whisper_model: str = "small"
    whisper_device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_compute_type: str = "int8"
    whisper_language: str | None = None
    # Slipp modellen etter hver transkribering, så klippingen får minnet (små servere).
    whisper_keep_loaded: bool = True

    # Inndata
    max_upload_mb: int = Field(default=2048, ge=1)
    # Nedlasting fra lenker. Skyservere blir ofte stoppet av YouTube; en proxy med
    # «hjemme-adresser» (f.eks. http://bruker:passord@vert:port) løser det.
    ytdlp_proxy: SecretStr | None = None
    # Innholdet i en cookies.txt (Netscape-format) fra en egen YouTube-konto, rett
    # eller base64-kodet. Gratis alternativ til proxy; bruk aldri en personlig konto.
    ytdlp_cookies: SecretStr | None = None
    # Vid Kraken (betalt API) henter YouTube-videoer forbi botsjekken. Med nøkkel
    # brukes det først for YouTube-lenker; yt-dlp er reserve.
    # VidFetch (https://www.vidfetch.dev): betalt API, 1 GB gratis i måneden. Prøves
    # først for YouTube-lenker; deretter Vid Kraken (hvis satt) og til slutt yt-dlp.
    vidfetch_api_key: SecretStr | None = None
    vidfetch_base_url: str = "https://api.vidfetch.dev"
    vidfetch_timeout_seconds: float = Field(default=900, gt=0)
    vidkraken_api_key: SecretStr | None = None
    vidkraken_base_url: str = "https://vidkraken.com/api/v2"
    vidkraken_timeout_seconds: float = Field(default=900, gt=0)
    ytdlp_max_height: int = Field(default=1080, ge=144)
    max_video_seconds: float = Field(default=3 * 3600, gt=0)
    min_video_seconds: float = Field(default=20, ge=1)
    download_timeout_seconds: int = Field(default=900, ge=10)

    # Klipp
    clip_count: int = Field(default=4, ge=1, le=10)
    clip_min_seconds: float = Field(default=15.0, ge=3)
    clip_max_seconds: float = Field(default=60.0, ge=5)
    output_width: int = Field(default=1080, ge=144)
    output_height: int = Field(default=1920, ge=256)
    default_subtitle_style: SubtitleStyleName = "bold"
    # face = følg ansiktet (MediaPipe), center = alltid midt i bildet
    crop_mode: Literal["face", "center"] = "face"
    face_model_path: Path = Path("./data/models/blaze_face_full_range.tflite")
    # Fargede nøkkelord og emojier valgt av AI-redaktøren (ett ekstra, billig LLM-kall)
    caption_extras: bool = True
    emoji_font_path: Path = Path("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf")
    # B-roll fra stockvideo: auto = Pexels hvis nøkkel finnes, ellers Pixabay, ellers av
    broll_provider: Literal["auto", "pexels", "pixabay", "none"] = "auto"
    broll_max_per_clip: int = Field(default=2, ge=0, le=5)
    pexels_api_key: SecretStr | None = None
    pixabay_api_key: SecretStr | None = None
    subtitle_font: str = "DejaVu Sans"
    # Lite «snipt»-merke i hjørnet av klippene. `watermark` gjelder alle (f.eks. åpen
    # tjeneste uten kontoer); `watermark_free_plan` gjelder bare gratisbrukere.
    watermark: bool = False
    watermark_free_plan: bool = True

    # Lagring
    storage_backend: Literal["local"] = "local"
    storage_root: Path = Path("./data/storage")
    retention_hours: float = Field(default=48.0, gt=0)
    signed_url_ttl_seconds: int = Field(default=3600, ge=60)

    # Ytelse
    render_concurrency: int = Field(default=2, ge=1)
    ffmpeg_threads: int = Field(default=0, ge=0, description="0 = la ffmpeg velge")
    ffmpeg_preset: str = "veryfast"

    # Kontoer og planer. Av = åpen tjeneste uten innlogging (som før).
    accounts_enabled: bool = False
    session_days: int = Field(default=30, ge=1)
    # Minutter video per kalendermåned og maks lengde per video, per plan
    plan_free_minutes: int = Field(default=30, ge=0)
    plan_free_max_video_minutes: int = Field(default=30, ge=1)
    plan_pro_minutes: int = Field(default=300, ge=1)
    plan_pro_max_video_minutes: int = Field(default=180, ge=1)
    # Vises på pris-siden; selve prisen styres av Stripe-prisen.
    plan_pro_price_label: str = "$9 / month"
    # Ordinær pris som vises overstrøket ved siden av et tilbud. Tom = ingen tilbud.
    plan_pro_regular_price_label: str = "$15 / month"
    plan_studio_minutes: int = Field(default=1200, ge=1)
    plan_studio_max_video_minutes: int = Field(default=240, ge=1)
    plan_studio_price_label: str = "$34.90 / month"
    # Ekstra minutter (engangskjøp). Gjelder ut kalendermåneden de kjøpes i.
    topup_minutes: int = Field(default=100, ge=1)
    topup_price_label: str = "$3"

    # Stripe (betaling)
    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None
    # Pris-ID-er (price_…). Flere kan skilles med komma: den første brukes for nye kjøp,
    # de andre gjenkjennes (f.eks. gamle tilbudspriser som eksisterende kunder har).
    stripe_price_pro: str | None = None
    stripe_price_studio: str | None = None
    stripe_price_topup: str | None = None
    # Publiserbar nøkkel (pk_…) for Stripe.js i det innebygde betalingsskjemaet. Ikke hemmelig.
    stripe_publishable_key: str | None = None

    # Analyse uten cookies (valgfritt). plausible: ANALYTICS_SITE = domenet (sniptclips.com).
    # umami: ANALYTICS_SITE = website-ID. ANALYTICS_SCRIPT_URL overstyrer skriptets adresse.
    analytics_provider: Literal["plausible", "umami"] | None = None
    analytics_site: str | None = None
    analytics_script_url: str | None = None

    # Innlogging med Google (OAuth-klient fra Google Cloud Console). Begge må være satt.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None

    # E-post (tilbakestilling av passord). Uten SMTP_HOST logges lenken i stedet.
    smtp_host: str | None = None
    # Resend via HTTPS (anbefalt på Railway, der utgående SMTP er sperret på små planer).
    resend_api_key: SecretStr | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    mail_from: str = "Snipt <no-reply@localhost>"
    # Svar på e-post fra Snipt går hit (f.eks. hello@ditt-domene). Tom = ingen Reply-To.
    mail_reply_to: str | None = None
    # E-post til brukeren når klippene er ferdige.
    notify_job_done: bool = True

    # API-beskyttelse
    rate_limit_jobs_per_window: int = Field(default=5, ge=1)
    rate_limit_window_seconds: int = Field(default=3600, ge=1)
    max_request_mb: int | None = None

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @field_validator(
        "whisper_language",
        "max_request_mb",
        "anthropic_api_key",
        "openai_api_key",
        "gemini_api_key",
        "pexels_api_key",
        "pixabay_api_key",
        "llm_fallback_backend",
        "stripe_secret_key",
        "stripe_webhook_secret",
        "stripe_price_pro",
        "stripe_price_topup",
        "stripe_price_studio",
        "stripe_publishable_key",
        "analytics_provider",
        "analytics_site",
        "analytics_script_url",
        "google_client_id",
        "google_client_secret",
        "smtp_host",
        "resend_api_key",
        "mail_reply_to",
        "smtp_user",
        "smtp_password",
        "ytdlp_proxy",
        "ytdlp_cookies",
        "vidfetch_api_key",
        "vidkraken_api_key",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, v: object) -> object:
        return None if v == "" else v

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_driver(cls, v: object) -> object:
        # Railway, Render, Heroku m.fl. gir «postgres://…» eller «postgresql://…».
        # SQLAlchemy trenger driveren eksplisitt for psycopg 3.
        if isinstance(v, str):
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix) :]
        return v

    @model_validator(mode="after")
    def _check(self) -> Settings:
        if self.clip_min_seconds >= self.clip_max_seconds:
            raise ValueError("CLIP_MIN_SECONDS må være mindre enn CLIP_MAX_SECONDS")
        if self.output_width % 2 or self.output_height % 2:
            raise ValueError("OUTPUT_WIDTH og OUTPUT_HEIGHT må være partall")
        if (
            self.environment == "production"
            and self.secret_key.get_secret_value() == "dev-insecure-change-me"
        ):
            raise ValueError("SECRET_KEY må settes i produksjon")
        if self.llm_fallback_backend is not None and self.llm_fallback_backend == self.llm_backend:
            raise ValueError("LLM_FALLBACK_BACKEND må være en annen leverandør enn LLM_BACKEND")
        return self

    @property
    def analytics(self) -> dict[str, str] | None:
        """Det nettleseren trenger for å laste analyseskriptet, eller None når det er av."""
        if not self.analytics_provider or not self.analytics_site:
            return None
        default = {
            "plausible": "https://plausible.io/js/script.js",
            "umami": "https://cloud.umami.is/script.js",
        }[self.analytics_provider]
        src = self.analytics_script_url or default
        if not src.startswith("https://"):
            return None
        return {"provider": self.analytics_provider, "site": self.analytics_site, "src": src}

    @property
    def google_login_enabled(self) -> bool:
        return (
            self.accounts_enabled
            and bool(self.google_client_id)
            and self.google_client_secret is not None
        )

    @property
    def billing_enabled(self) -> bool:
        return (
            self.accounts_enabled
            and self.stripe_secret_key is not None
            and self.stripe_webhook_secret is not None
            and bool(self.stripe_price_pro)
            and bool(self.stripe_publishable_key)
        )

    def price_ids(self, plan: str) -> list[str]:
        raw = {"pro": self.stripe_price_pro, "studio": self.stripe_price_studio}.get(plan)
        return [p.strip() for p in (raw or "").split(",") if p.strip()]

    @property
    def studio_enabled(self) -> bool:
        return self.billing_enabled and bool(self.price_ids("studio"))

    @property
    def topup_enabled(self) -> bool:
        return self.billing_enabled and bool(self.stripe_price_topup)

    @property
    def trusted_origin_hosts(self) -> frozenset[str]:
        from urllib.parse import urlparse

        urls = [self.public_base_url, *self.allowed_origins.split(",")]
        return frozenset(urlparse(u.strip()).netloc for u in urls if u.strip())

    @property
    def secure_cookies(self) -> bool:
        return self.public_base_url.startswith("https://")

    @property
    def visual_mode_available(self) -> bool:
        return self.visual_mode == "auto" and self.gemini_api_key is not None

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def max_request_bytes(self) -> int:
        mb = self.max_request_mb if self.max_request_mb is not None else self.max_upload_mb + 1
        return mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
