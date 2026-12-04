"""Typed configuration: TOML file plus VHFWATCH_* environment overrides.

The sections here mirror config/config.example.toml one-to-one, with
`extra="forbid"` so a typo'd key in someone's config.toml fails loudly at
startup instead of being silently ignored. If you add a field here, add it
to the example file with a comment in the same change — the template and
this module must stay in sync (docs/conventions.md §2).

Precedence, highest first:
  1. VHFWATCH_* environment variables (nested with "__",
     e.g. VHFWATCH_SEGMENTER__HANG_MS=500)
  2. the TOML file
  3. the defaults below (which match the example file)

Secrets are env-only and are NOT modeled here until the features that need
them land — never add a secret to the TOML schema.
"""

import ipaddress
import re
import tomllib
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

DEFAULT_CONFIG_PATH = Path("config/config.toml")


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CalibrationConfig(_Section):
    # Measured by scripts/calibrate.py — per-machine, never copied between
    # rigs (docs/decisions.md D11).
    noise_floor_dbfs: float = -45.0
    drift_warn_db: float = 6.0


class GeneralConfig(_Section):
    channel: str = "16"  # label only; the radio is tuned by hand
    site_name: str = "poc-desk"
    local_timezone: str = "America/Los_Angeles"  # display only; DB is UTC
    data_dir: Path = Path("data")


class AudioConfig(_Section):
    source: Literal["live", "file", "directory"] = "live"
    device: str = ""  # substring match on input device name; "" = default
    input_channels: int = 2
    use_channel: int = 0  # slice, never average (docs/hardware.md §3.7)
    input_gain_db: float = 0.0  # post-capture digital gain; cannot fix clipping
    capture_rate: int = 48000  # native device rate
    target_rate: int = 16000  # everything downstream; Whisper wants 16 kHz
    blocksize: int = 1024
    calibration: CalibrationConfig = CalibrationConfig()


class SegmenterConfig(_Section):
    frame_ms: int = 20
    open_threshold_db: float = -42.0  # ≈ noise_floor + 10 dB (squelch closed)
    close_threshold_db: float = -48.0  # hysteresis: must be lower than open
    open_frames: int = 2  # consecutive frames above threshold to open
    hang_ms: int = 800  # below threshold before closing
    preroll_ms: int = 300  # MANDATORY — squelch clips first syllables
    min_duration_ms: int = 600  # discard shorter
    max_duration_ms: int = 120000  # force close a stuck transmitter
    clip_warn_dbfs: float = -0.5
    noise_ema_alpha: float = 0.05  # noise-floor smoothing; higher = adapts faster
    # Measure the GATE on this frequency band instead of full-band RMS.
    # Empty = full-band (the original behaviour, and the default so no
    # existing rig changes). [300.0, 3400.0] gates on the voice band, which
    # makes the gate immune to sub-300 Hz mains hum that cannot mask speech
    # but CAN sit above open_threshold_db and jam the gate permanently open
    # (docs/decisions.md D21, D22). Thresholds must be recalibrated when this
    # changes — the band-limited floor is much lower than the full-band one.
    # The ARCHIVED audio is never filtered; this affects the gate only.
    gate_band_hz: list[float] = []

    @model_validator(mode="after")
    def _gate_band_is_sane(self) -> Self:
        if self.gate_band_hz and len(self.gate_band_hz) != 2:
            raise ValueError(
                "gate_band_hz must be empty (full-band) or exactly "
                f"[low_hz, high_hz]; got {self.gate_band_hz}"
            )
        if self.gate_band_hz and self.gate_band_hz[0] >= self.gate_band_hz[1]:
            raise ValueError(
                f"gate_band_hz low must be below high; got {self.gate_band_hz}"
            )
        return self

    @model_validator(mode="after")
    def _hysteresis_holds(self) -> Self:
        # Equal thresholds mean no hysteresis at all, so boundary chatter
        # would fragment transmissions — the exact failure hang time exists
        # to prevent (docs/architecture.md §5.2).
        if self.close_threshold_db >= self.open_threshold_db:
            raise ValueError(
                "close_threshold_db must be below open_threshold_db "
                f"(got close={self.close_threshold_db}, open={self.open_threshold_db})"
            )
        return self


class AsrConfig(_Section):
    engine: Literal["mlx", "faster_whisper", "deepgram"] = "mlx"
    model: str = "small.en"
    temperature: float = 0.0  # determinism for tuning runs
    beam_size: int = 5  # faster_whisper only; mlx-whisper decodes greedily
    fw_device: str = "auto"  # faster_whisper only: "auto" | "cpu" | "cuda"
    fw_compute_type: str = "int8"  # faster_whisper only; int8 is the CPU sweet spot
    condition_on_previous_text: bool = False  # stops hallucination loops
    no_speech_threshold: float = 0.6
    logprob_threshold: float = -1.0
    initial_prompt: str = (
        "Marine VHF radio traffic on channel 16. Mayday, pan-pan, securite, "
        "Coast Guard, vessel, motor vessel, sailing vessel, position, "
        "latitude, longitude, persons on board, taking on water, "
        "man overboard, abandoning ship, over, out, standing by, radio check."
    )


class HallucinationConfig(_Section):
    min_snr_db: float = 3.0  # skip ASR below this
    max_repeat_tokens: int = 3  # same token repeated more than this = reject
    blocklist: list[str] = [
        "thank you for watching",
        "thanks for watching",
        "please subscribe",
        "subtitles by",
        "amara.org",
        "transcription by",
        "[music]",
        "[applause]",
        "[inaudible]",
    ]


class DetectConfig(_Section):
    watchwords_path: Path = Path("config/watchwords.toml")
    fuzzy_min_ratio: float = 0.82
    # Phonetic hits must also look like the term (Jaro-Winkler): Metaphone
    # codes are 2-3 chars and collide wildly ("mud" == "mayday"), so code
    # equality alone would spray false positives.
    phonetic_min_similarity: float = 0.85
    # Terms with any token shorter than this skip the phonetic pass: short
    # Metaphone codes collide with everyday radio words ("copy" ↔ "cpr"),
    # and exact + fuzzy matching still cover those terms.
    phonetic_min_token_len: int = 4
    # Multi-word terms: EVERY token must look like its counterpart, not just
    # the joined string. "going to" scored 0.915 against "going down" purely
    # because "going" matched exactly, and fired a CRITICAL on real traffic
    # (docs/decisions.md D20).
    phonetic_min_token_similarity: float = 0.80
    # Specific text windows that must never count as a FUZZY or PHONETIC hit.
    # These are ordinary radio speech that merely looks like a watchword:
    # "around" is one letter from "aground" (phonetic 0.957) and "boat in the
    # water" scores 0.824 against "dead in the water". Exact matches are never
    # affected, so a real "aground" still fires. Deliberately NOT the
    # watchwords.toml `suppress` list, which drops every hit in a transcript
    # that contains a routine phrase and would hide a real emergency that
    # happened to contain one of these words. Each entry is a measured false
    # positive on real Ch 16 traffic (docs/decisions.md D29).
    fuzzy_ignore_phrases: list[str] = ["around", "go down", "boat in the water"]
    # Transmissions naming one of these are outside the fire boat's response
    # zone, so they never rate above WATCH (console only, no phone ring). The
    # detection and the per-transmission Telegram message are still kept: a
    # demotion hides nothing. Matched on normalized text like watchwords.
    out_of_area_phrases: list[str] = ["victoria coast guard", "victoria traffic"]
    # Transmissions saying the vessel has nobody aboard never rate above WATCH.
    # The Coast Guard broadcasts "unmanned and adrift" kayaks and boats as
    # pan-pans and repeats them every ~15 minutes, so each repeat rang the
    # phone. Same cap as out_of_area_phrases: visible, logged, never dropped
    # (docs/decisions.md D38). [] turns the rule off.
    unmanned_phrases: list[str] = [
        "unmanned",
        "no persons on board",
        "no person on board",
        "no one on board",
        "nobody on board",
        "no persons aboard",
        "no one aboard",
        "nobody aboard",
    ]
    # Strict urgent gate (docs/decisions.md D35): while the system is being
    # troubleshot, CRITICAL/URGENT rings only for a Coast Guard mayday or
    # pan-pan that also names a place inside the response zone. Everything
    # else rates WATCH (console, visible, no phone ring). Off by default so a
    # host picks it up only by an edit to its own config.toml.
    strict_urgent: bool = False
    places_path: Path = Path("config/places.toml")  # falls back to the .example
    urgent_call_terms: list[str] = ["mayday", "may day", "mayday relay", "pan pan"]
    urgent_speaker_phrases: list[str] = ["coast guard"]
    # A Coast Guard pan-pan often opens, pauses, then continues with the place
    # in a LATER transmission. A held pan-pan waits this long for a Coast Guard
    # transmission that names an in-zone place, then escalates.
    strict_window_s: float = 300.0
    llm_min_words: int = 8  # classify longer transcripts even with no match
    llm_min_confidence: float = 0.6  # below this the LLM verdict only rates WATCH
    llm_timeout_s: float = 5.0
    llm_model: str = "claude-haiku-4-5-20251001"
    llm_context_count: int = 3  # preceding transmissions passed as context


class PositionConfig(_Section):
    """Map links for coordinates spoken on the radio (detect/position.py, D30)."""

    enabled: bool = True
    # [lat_min, lat_max, lon_min, lon_max]. A position outside it is still shown
    # but flagged "probably misheard" — never silently dropped, because a real
    # call from far away would otherwise vanish. Empty = no check. West
    # longitudes are negative.
    expected_area: list[float] = []


class CorrelatorConfig(_Section):
    quiet_period_s: int = 300  # no activity → close incident
    vessel_match_ratio: float = 0.80
    max_incident_duration_s: int = 3600
    position_match_km: float = 5.0  # tie-break between candidate incidents


class PushoverConfig(_Section):
    priority_critical: int = 2  # emergency: bypasses DND, re-alerts until acked
    priority_urgent: int = 1
    retry_s: int = 60
    expire_s: int = 1800


class TelegramConfig(_Section):
    """Secrets are env-only: VHFWATCH_TELEGRAM_TOKEN, VHFWATCH_TELEGRAM_CHAT_ID."""

    timeout_s: float = 15.0  # audio upload, not just a text POST
    silent_health: bool = True  # health notices arrive without a sound
    # Per-transmission recordings arrive without a sound. Only incident alerts
    # (CRITICAL/URGENT) ring, so a captain can read all traffic yet be pinged
    # only when the detector flags something (docs/decisions.md D33).
    silent_transmissions: bool = True


class WebPushConfig(_Section):
    """Home-screen alerts (docs/plans/2026-11-21-home-screen-push-alerts.md).
    The VAPID private key is a secret: env only, VHFWATCH_VAPID_PRIVATE_KEY."""

    # Who runs this sender, as the push services ask. Empty = this station's own
    # https address, from [web] base_url. If set: "mailto:..." or a bare
    # "https://host" with NO path; the signing library rejects anything else,
    # and until this check it did so only at send time (D37 addendum). Never a
    # person's email in the committed example: the repo is public.
    vapid_subject: str = ""
    # An alert nobody received within an hour is not worth a late ring.
    ttl_s: int = 3600

    @model_validator(mode="after")
    def _subject_form(self) -> Self:
        s = self.vapid_subject
        if s and not (
            s.startswith("mailto:") or re.fullmatch(r"https://[A-Za-z0-9.-]+", s)
        ):
            raise ValueError(
                f"vapid_subject {s!r} must be mailto:... or https://host with no path"
            )
        return self


class AlertingConfig(_Section):
    channels_critical: list[str] = ["console", "macos", "pushover"]
    channels_urgent: list[str] = ["console", "macos", "pushover"]
    channels_watch: list[str] = ["console"]
    channels_routine: list[str] = []
    # Operational notices (capture dead, nothing heard, daily self-test).
    # NOT the incident channels: health goes out at Pushover priority 0 and
    # must never bypass Do Not Disturb the way a mayday does.
    channels_health: list[str] = ["console", "pushover"]
    # Every transmission, recording + transcript in one message. Off by
    # default: this is a monitoring aid, not the distress alert path, and it
    # sends audio off-box. Only audio-capable channels (telegram) qualify.
    # Outbox (alerting/outbox.py): delivery that cannot slow down listening.
    outbox_max_pending: int = 100  # beyond this the OLDEST routine item is dropped
    retry_window_s: int = 1800  # a notification older than this is noise; give up
    retry_initial_s: float = 5.0
    retry_max_s: float = 120.0
    notify_every_transmission: bool = False
    channels_transmission: list[str] = ["telegram"]
    # No-ack escalation is Pushover's emergency priority (retry until
    # acknowledged), not router logic — one mechanism, not two.
    dedupe_window_s: int = 300
    pushover: PushoverConfig = PushoverConfig()
    telegram: TelegramConfig = TelegramConfig()
    webpush: WebPushConfig = WebPushConfig()


class TideStation(_Section):
    id: str  # NOAA CO-OPS station id, e.g. "9449211"
    name: str


class Webcam(_Section):
    name: str
    url: str  # the camera's own page; opened in a new tab, never embedded
    note: str = ""


class DashboardConfig(_Section):
    """The Marine 1 page (docs/plans/2026-11-21-marine1-web-dashboard.md):
    the channel 16 feed beside NOAA tides, the NWS marine forecast and
    webcam links. Tides and weather are fetched by the web process and
    cached, so the page still renders, with their age shown, offline."""

    feed_limit: int = 40  # transmissions shown, newest first
    feed_visible: int = 8  # shown before "Show more"; the rest of feed_limit behind it
    # First entry is the default. All inside the response zone; ids from
    # NOAA's station list (api.tidesandcurrents.noaa.gov), checked 2026-11-21.
    tide_stations: list[TideStation] = [
        TideStation(id="9449211", name="Bellingham"),
        TideStation(id="9449424", name="Cherry Point"),
        TideStation(id="9449679", name="Blaine, Semiahmoo Bay"),
        TideStation(id="9449639", name="Point Roberts"),
        TideStation(id="9448794", name="Anacortes, Guemes Channel"),
        TideStation(id="9449880", name="Friday Harbor"),
        TideStation(id="9449834", name="Roche Harbor"),
    ]
    # NWS marine zone: "Northern Inland Waters Including The San Juan Islands".
    forecast_zone: str = "PZZ133"
    # Chosen by the operators 2026-11-21. The Port of Bellingham streams are
    # live on YouTube; titles checked with YouTube's oEmbed the same day (the
    # two Marine Park streams share a title, hence "camera 1/2").
    webcams: list[Webcam] = [
        Webcam(
            name="Bellingham Bay (Community Boating Center)",
            url="https://boatingcenter.org/webcams",
        ),
        Webcam(
            name="Bellingham Bay from Zuanich Point Park (Port of Bellingham)",
            url="https://www.youtube.com/watch?v=6j0aasCRk_k",
            note="live on YouTube",
        ),
        Webcam(
            name="Bellingham Bay from Marine Park, camera 1 (Port of Bellingham)",
            url="https://www.youtube.com/watch?v=heT-YAhjxiY",
            note="live on YouTube",
        ),
        Webcam(
            name="Bellingham Bay from Marine Park, camera 2 (Port of Bellingham)",
            url="https://www.youtube.com/watch?v=DH0x6KOTreU",
            note="live on YouTube",
        ),
    ]
    tides_cache_s: int = 6 * 3600  # predictions change once a day
    weather_cache_s: int = 900  # NWS updates forecasts a few times a day
    retry_after_failure_s: int = 120  # offline: don't make every page load wait
    fetch_timeout_s: float = 6.0
    # NWS asks API clients to identify themselves. Generic on purpose: never
    # put a person's email here (the repo is public).
    user_agent: str = "vhf-watch (hobbyist marine VHF monitor)"


class WebConfig(_Section):
    host: str = "127.0.0.1"
    port: int = 8080
    base_url: str = "http://127.0.0.1:8080"  # used to build alert deep links
    token_ttl_days: int = 365
    # Source networks treated like loopback: no share token needed. Meant for
    # the station LAN and the Tailscale range (100.64.0.0/10), never "0.0.0.0/0"
    # (docs/decisions.md D36). Empty = only loopback is trusted, as before.
    trusted_networks: list[str] = []
    dashboard: DashboardConfig = DashboardConfig()

    @model_validator(mode="after")
    def _trusted_networks_parse(self) -> Self:
        for net in self.trusted_networks:
            parsed = ipaddress.ip_network(net, strict=False)  # raises if malformed
            if parsed.prefixlen == 0:
                raise ValueError(
                    f"trusted_networks entry {net!r} trusts the whole internet"
                )
        return self


class StorageConfig(_Section):
    archive_codec: str = "opus"  # archival
    archive_bitrate: str = "24k"
    playback_codec: str = "aac"  # generated at ingest — iOS Safari compat
    retention_days: int = 90  # 0 = keep forever; set deliberately


class HealthConfig(_Section):
    no_audio_alert_hours: int = 6  # total silence on Ch 16 means something broke
    heartbeat_timeout_s: int = 120
    # Exit if no audio FRAMES arrive for this long. Frames keep coming while
    # the channel is silent — silence is quiet frames, not no frames — so this
    # catches a dead capture, which a quiet channel is otherwise identical to.
    capture_stall_s: int = 30
    self_test_hour: int = 9  # local hour for daily end-to-end test
    min_free_disk_gb: int = 5


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VHFWATCH_",
        env_nested_delimiter="__",
        extra="forbid",
    )

    general: GeneralConfig = GeneralConfig()
    audio: AudioConfig = AudioConfig()
    segmenter: SegmenterConfig = SegmenterConfig()
    asr: AsrConfig = AsrConfig()
    hallucination: HallucinationConfig = HallucinationConfig()
    detect: DetectConfig = DetectConfig()
    position: PositionConfig = PositionConfig()
    correlator: CorrelatorConfig = CorrelatorConfig()
    alerting: AlertingConfig = AlertingConfig()
    web: WebConfig = WebConfig()
    storage: StorageConfig = StorageConfig()
    health: HealthConfig = HealthConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Env before init: load_config() passes the parsed TOML as init
        # kwargs, and env vars must override the file. Sources are
        # deep-merged, so VHFWATCH_SEGMENTER__HANG_MS overrides just that
        # one key, not the whole [segmenter] table.
        return (env_settings, init_settings)


def load_config(path: Path | None = None) -> Settings:
    """Load settings from a TOML file with env var overrides.

    An explicitly-passed path must exist — a typo'd --config that silently
    falls back to defaults is exactly the kind of quiet failure this project
    treats as the worst outcome. Only the *default* path may be absent
    (fresh checkout, nothing copied from the example yet), in which case the
    documented defaults apply.
    """
    if path is None:
        path = DEFAULT_CONFIG_PATH
        if not path.exists():
            return Settings()
    elif not path.exists():
        raise FileNotFoundError(f"config file not found: {path}")

    with path.open("rb") as f:
        data = tomllib.load(f)
    return Settings(**data)
