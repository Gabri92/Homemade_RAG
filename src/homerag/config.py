"""Settings (.env) and experiment configs (YAML), both validated with pydantic.

Settings hold secrets and machine-specific values. An experiment config holds every parameter
that can change between experiments: nothing of the kind is hard-coded elsewhere.
"""

from datetime import date
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Settings(BaseSettings):
    """Secrets and machine-specific settings. Experiment parameters live in YAML configs."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: SecretStr


def load_settings() -> Settings:
    """Load settings, failing fast with a clear error if a required value is missing."""
    return Settings()


class LimitsConfig(BaseSettings):
    """Cost and abuse limits of the web chat (ADR 0013). Read from `HOMERAG_*` environment
    variables (`.env` locally, the host's secret store online), like the API key: the real
    values are not in the repository. Every limit is required, so the chat never starts
    without limits."""

    model_config = SettingsConfigDict(
        env_prefix="HOMERAG_", env_file=".env", env_file_encoding="utf-8", extra="ignore",
        frozen=True,
    )  # fmt: skip

    # Global spend in USD: per UTC day, and in total (never reset: the demo's lifetime budget).
    daily_budget_usd: float = Field(gt=0)
    total_budget_usd: float = Field(gt=0)
    # Last day (UTC) the demo answers; empty means no end date.
    ends_on: date | None = None
    # Per visitor: questions per UTC day and per minute, and the longest question accepted.
    visitor_questions_per_day: int = Field(gt=0)
    visitor_questions_per_minute: int = Field(gt=0)
    max_question_chars: int = Field(gt=0)
    # Proxies in front of the chat that add the address they received a request from to
    # X-Forwarded-For (a hosted demo; ADR 0014). 0, the default: the header is ignored and the
    # visitor is the connection's address, so nobody can pick their own by sending the header.
    trusted_proxies: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _total_covers_a_day(self) -> Self:
        if self.total_budget_usd < self.daily_budget_usd:
            raise ValueError("total_budget_usd must be at least daily_budget_usd")
        return self


def load_limits() -> LimitsConfig:
    """Read the chat's limits, naming every missing or invalid variable."""
    try:
        return LimitsConfig()  # every value comes from the environment
    except ValidationError as error:
        raise ValueError(f"invalid or missing HOMERAG_* limit variables\n{error}") from error


class _Section(BaseModel):
    # Frozen: a config never changes during a run. Forbid: a typo ("top_kk") fails the run
    # instead of being silently ignored.
    model_config = ConfigDict(frozen=True, extra="forbid")


class LanguageGateConfig(_Section):
    # ISO 639-1 codes the detector chooses among; a small set makes detection more accurate.
    languages: tuple[str, ...] = Field(min_length=2)
    # Messages with fewer words are let through: detection on very short text is unreliable.
    min_words: int = Field(gt=0)
    # A message is blocked only if a non-English language reaches this confidence.
    min_confidence: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def _english_among_unique_codes(self) -> Self:
        if "en" not in self.languages or len(set(self.languages)) != len(self.languages):
            raise ValueError("languages must include 'en' and have no repeats")
        return self


class ChunkingConfig(_Section):
    strategy: Literal["fixed"]
    size_tokens: int = Field(gt=0)
    overlap_tokens: int = Field(ge=0)

    @model_validator(mode="after")
    def _overlap_smaller_than_size(self) -> Self:
        if self.overlap_tokens >= self.size_tokens:
            raise ValueError("overlap_tokens must be smaller than size_tokens")
        return self


class EmbeddingConfig(_Section):
    strategy: Literal["local"]
    model: str
    device: Literal["auto", "cuda", "cpu"] = "auto"
    batch_size: int = Field(default=16, gt=0)


class RetrievalConfig(_Section):
    strategy: Literal["dense"]
    top_k: int = Field(gt=0)


class GenerationConfig(_Section):
    model: str
    effort: Effort
    max_tokens: int = Field(gt=0)
    prompt: str


class JudgeConfig(_Section):
    model: str
    effort: Effort
    max_tokens: int = Field(gt=0)
    prompt: str


class EvaluationConfig(_Section):
    # Cut-offs for hit rate and recall: all computed from the same top_k ranking.
    ks: tuple[int, ...] = Field(min_length=1)
    # An answer copying a longer run of words from one source fails the "paraphrase" check.
    max_copied_words: int = Field(gt=0)

    @model_validator(mode="after")
    def _sorted_positive_unique(self) -> Self:
        if any(k <= 0 for k in self.ks) or list(self.ks) != sorted(set(self.ks)):
            raise ValueError("ks must be positive, increasing and without repeats")
        return self


class ExperimentConfig(_Section):
    """One experiment: which document, the language gate, how to chunk, embed, retrieve,
    generate, judge."""

    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    document: Path
    language_gate: LanguageGateConfig
    chunking: ChunkingConfig
    embedding: EmbeddingConfig
    retrieval: RetrievalConfig
    generation: GenerationConfig
    judge: JudgeConfig
    evaluation: EvaluationConfig

    @model_validator(mode="after")
    def _ks_within_top_k(self) -> Self:
        if self.evaluation.ks[-1] > self.retrieval.top_k:
            raise ValueError(
                f"evaluation.ks goes up to {self.evaluation.ks[-1]}, "
                f"but retrieval.top_k is {self.retrieval.top_k}"
            )
        return self


def load_experiment(path: Path) -> ExperimentConfig:
    """Read and validate an experiment YAML; any error names the file and the bad field."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping at the top level")
    try:
        return ExperimentConfig.model_validate(data)
    except ValidationError as error:
        raise ValueError(f"{path}: invalid experiment config\n{error}") from error


class DocumentEntry(_Section):
    """A document offered in the web chat: its experiment config and what the reader is told
    about it (title, author, license and where to read it, ADR 0010)."""

    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    url: str = Field(pattern=r"^https://")
    license: str = Field(min_length=1)
    license_url: str = Field(pattern=r"^https://")
    config: Path
    # Shown in the empty chat for a reader who does not know the document; one click asks.
    suggested_questions: tuple[str, ...] = Field(default=(), max_length=4)


class DocumentCatalog(_Section):
    documents: tuple[DocumentEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_titles(self) -> Self:
        titles = [d.title for d in self.documents]
        if len(set(titles)) != len(titles):
            raise ValueError("document titles must be unique: the chat picks a document by title")
        return self


def load_documents(path: Path) -> tuple[DocumentEntry, ...]:
    """Read and validate the list of documents the web chat offers."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        return DocumentCatalog.model_validate(data).documents
    except ValidationError as error:
        raise ValueError(f"{path}: invalid document list\n{error}") from error
