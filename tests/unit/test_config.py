from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from homerag.config import LimitsConfig, Settings, load_documents, load_experiment, load_limits


def test_reads_api_key_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.anthropic_api_key.get_secret_value() == "test-key"


def test_missing_api_key_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(ValidationError, match="anthropic_api_key"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_reads_the_chat_limits_from_the_environment(limits_env: dict[str, str]) -> None:
    limits = LimitsConfig(_env_file=None)  # type: ignore[call-arg]

    assert (limits.daily_budget_usd, limits.total_budget_usd) == (1.5, 4.0)
    assert limits.ends_on is not None
    assert limits.ends_on.isoformat() == "2027-01-31"
    assert limits.visitor_questions_per_day == 7


def test_proxies_are_trusted_only_when_told(
    limits_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert LimitsConfig(_env_file=None).trusted_proxies == 0  # type: ignore[call-arg]

    monkeypatch.setenv("HOMERAG_TRUSTED_PROXIES", "-1")
    with pytest.raises(ValueError, match="trusted_proxies"):
        LimitsConfig(_env_file=None)  # type: ignore[call-arg]


def test_a_total_budget_below_one_day_is_rejected(
    limits_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOMERAG_TOTAL_BUDGET_USD", "1")

    with pytest.raises(ValidationError, match="at least daily_budget_usd"):
        LimitsConfig(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.usefixtures("no_limits_env")
def test_missing_limits_name_the_variable() -> None:
    with pytest.raises(ValueError, match="daily_budget_usd"):
        load_limits()


# --- experiment configs ------------------------------------------------------------

BASELINE = Path("configs/experiments/baseline.yaml")


def write_config(tmp_path: Path, **changes: dict[str, object]) -> Path:
    data = yaml.safe_load(BASELINE.read_text(encoding="utf-8"))
    for section, values in changes.items():
        data[section] = {**data[section], **values}
    path = tmp_path / "exp.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_baseline_config_is_valid() -> None:
    cfg = load_experiment(BASELINE)

    assert cfg.name == "baseline"
    assert cfg.chunking.overlap_tokens < cfg.chunking.size_tokens


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    path = write_config(tmp_path, retrieval={"top_kk": 3})

    with pytest.raises(ValueError, match=r"exp\.yaml(.|\n)*top_kk"):
        load_experiment(path)


def test_unknown_strategy_is_rejected(tmp_path: Path) -> None:
    path = write_config(tmp_path, chunking={"strategy": "magic"})

    with pytest.raises(ValueError, match="strategy"):
        load_experiment(path)


def test_overlap_must_be_smaller_than_size(tmp_path: Path) -> None:
    path = write_config(tmp_path, chunking={"size_tokens": 50, "overlap_tokens": 50})

    with pytest.raises(ValueError, match="overlap_tokens"):
        load_experiment(path)


def test_config_cannot_change_during_a_run() -> None:
    cfg = load_experiment(BASELINE)

    with pytest.raises(ValidationError, match="frozen"):
        cfg.retrieval.top_k = 10  # type: ignore[misc]


def test_top_level_must_be_a_mapping(tmp_path: Path) -> None:
    path = tmp_path / "list.yaml"
    path.write_text("- a\n- b\n", encoding="utf-8")

    with pytest.raises(ValueError, match="mapping"):
        load_experiment(path)


def test_evaluation_ks_must_be_increasing(tmp_path: Path) -> None:
    path = write_config(tmp_path, evaluation={"ks": [3, 1]})

    with pytest.raises(ValueError, match="increasing"):
        load_experiment(path)


def test_evaluation_ks_cannot_exceed_top_k(tmp_path: Path) -> None:
    path = write_config(tmp_path, evaluation={"ks": [1, 10]})

    with pytest.raises(ValueError, match="top_k"):
        load_experiment(path)


def test_language_gate_must_include_english(tmp_path: Path) -> None:
    path = write_config(tmp_path, language_gate={"languages": ["it", "de"]})

    with pytest.raises(ValueError, match="include 'en'"):
        load_experiment(path)


# --- documents offered in the chat ---------------------------------------------------


def test_the_committed_document_list_points_at_existing_configs() -> None:
    documents = load_documents(Path("configs/documents.yaml"))

    assert documents
    assert all(d.config.exists() for d in documents)


def test_document_list_rejects_repeated_titles(tmp_path: Path) -> None:
    entry = {
        "title": "Same",
        "author": "A",
        "url": "https://example.org",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "config": "configs/experiments/baseline.yaml",
    }
    path = tmp_path / "documents.yaml"
    path.write_text(yaml.safe_dump({"documents": [entry, entry]}), encoding="utf-8")

    with pytest.raises(ValueError, match="titles must be unique"):
        load_documents(path)


def test_a_document_offers_at_most_four_suggested_questions(tmp_path: Path) -> None:
    entry = {
        "title": "One",
        "author": "A",
        "url": "https://example.org",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "config": "configs/experiments/baseline.yaml",
        "suggested_questions": [f"Question {n}?" for n in range(5)],
    }
    path = tmp_path / "documents.yaml"
    path.write_text(yaml.safe_dump({"documents": [entry]}), encoding="utf-8")

    with pytest.raises(ValueError, match="suggested_questions"):
        load_documents(path)
