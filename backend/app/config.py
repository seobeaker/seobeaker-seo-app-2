"""App settings, read from environment variables / the .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]

DEFAULT_IGNORE = (
    "wikipedia.org,reddit.com,youtube.com,g2.com,capterra.com,forbes.com,techradar.com,quora.com,"
    "medium.com,linkedin.com,pcmag.com,zapier.com,trustpilot.com,facebook.com,x.com,twitter.com,"
    "instagram.com,tiktok.com,amazon.com,google.com,apple.com,github.com"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # DataForSEO credentials (https://app.dataforseo.com/api-access). Never sent to the browser.
    dataforseo_login: str = ""
    dataforseo_password: str = ""
    dataforseo_base_url: str = "https://api.dataforseo.com/v3"

    # Serve bundled sample responses instead of calling the API (no creds, no cost).
    dataforseo_mock: bool = False

    # Storage
    database_path: str = str(ROOT / "data" / "app.db")
    cache_ttl_days: int = 7
    locations_ttl_days: int = 30

    # Spend control (USD). 0 = no cap.
    daily_spend_cap_usd: float = 3.0

    # LLM Mentions price model, used only for the estimate shown before a search.
    # https://dataforseo.com/pricing/ai-optimization/llm-mentions. Real cost is read from each response.
    price_per_task: float = 0.10
    price_per_row: float = 0.001

    # How the domain + brand name are sent to search_mentions.
    #   combined: one call with both as target entities (cheapest; correct if DataForSEO ORs the entities)
    #   separate: one call per entity, merged (use if a combined call only returns prompts matching all of them)
    mentions_target_mode: str = "combined"

    # Default number of prompts per search; the UI lets you pick 15, 25, 50 or 100.
    prompts_limit: int = 15

    # Long-tail toggle: "long" prompts have at least this many words, "short" have fewer.
    long_tail_min_words: int = 4
    # Japanese, Chinese and Thai have no spaces between words, so long-tail there means this many characters.
    long_tail_min_chars: int = 12
    #   api   = DataForSEO filters by word count (question like "% % % %"), so you only pay for 15 rows
    #   local = fetch LOCAL_FETCH_LIMIT rows and filter in the app (fallback if the API filter is refused)
    length_filter_mode: str = "api"
    local_fetch_limit: int = 100  # at least 4x the prompts asked for, up to 1000

    # Domains never shown as "competitors" (they still count in "Top cited source domains").
    competitor_ignore_domains: str = DEFAULT_IGNORE

    # Defaults for the UI
    default_country_iso: str = "AU"
    default_language_code: str = "en"

    cors_origins: str = "http://localhost:5174"

    @property
    def ignore_domains(self) -> set[str]:
        return {d.strip().lower() for d in self.competitor_ignore_domains.split(",") if d.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
