"""
All configuration through .env (#44).

One example file, infra/.env.example, documents every setting; the API reads
infra/.env and then apps/api/.env (which wins), the web app reads infra/.env.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

import config
import models
from config import Settings

REPO = Path(__file__).resolve().parents[3]


def _settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


# ---------------------------------------------------------------------------
# QC threshold
# ---------------------------------------------------------------------------


def test_qc_threshold_defaults_to_half_missing():
    assert _settings().qc_missing_threshold_pct == 50.0


@pytest.mark.parametrize("bad", [-1, 100.5])
def test_qc_threshold_must_be_a_percentage(bad):
    with pytest.raises(ValidationError):
        _settings(qc_missing_threshold_pct=bad)


async def _dataset(db) -> int:
    study = models.Study(name="QC threshold study")
    db.add(study)
    await db.flush()
    ds = models.Dataset(study_id=study.id, name="qc", modality="generic")
    db.add(ds)
    await db.commit()
    return ds.id


@pytest.mark.parametrize(("threshold", "status"), [(50.0, "ok"), (20.0, "requires_curator_review")])
async def test_qc_uses_the_configured_threshold(db_session, monkeypatch, threshold, status):
    from validate_dataset_qc import run_qc_pipeline

    monkeypatch.setenv("QC_MISSING_THRESHOLD_PCT", str(threshold))
    config.get_settings.cache_clear()
    try:
        ds_id = await _dataset(db_session)
        # 3 of 10 values missing: 30 % sparsity.
        matrix = pd.DataFrame([[1.0, None, 2.0, 3.0, None], [4.0, 5.0, None, 6.0, 7.0]])
        await run_qc_pipeline(db_session, ds_id, matrix)
        dataset = await db_session.get(models.Dataset, ds_id)
        await db_session.refresh(dataset)
        assert dataset.status == status
        assert dataset.dataset_qc_metrics["sparsity_pct"] == 30.0
    finally:
        config.get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Production start-up check
# ---------------------------------------------------------------------------


def test_development_needs_nothing():
    assert _settings().production_problems() == []


def test_production_needs_a_jwt_secret():
    # Since #46 writes need a login (JWT); ADMIN_API_KEY is an optional service token.
    problems = _settings(environment="production").production_problems()
    assert any("JWT_SECRET" in p for p in problems)


def test_production_refuses_a_short_service_token():
    problems = _settings(
        environment="production", jwt_secret="j" * 32, admin_api_key="short"
    ).production_problems()
    assert any("ADMIN_API_KEY" in p for p in problems)


def test_production_refuses_any_origin():
    problems = _settings(
        environment="production", jwt_secret="j" * 32, cors_origins="*"
    ).production_problems()
    assert any("CORS_ORIGINS" in p for p in problems)


def test_production_with_its_values_is_fine():
    s = _settings(environment="production", jwt_secret="j" * 32, cors_origins="https://a.org")
    assert s.production_problems() == []


async def test_api_refuses_to_start_in_production_without_its_values(monkeypatch):
    from main import app

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("AUTO_MIGRATE", "false")
    config.get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="JWT_SECRET"):
            async with app.router.lifespan_context(app):
                pass
    finally:
        config.get_settings.cache_clear()


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------


def test_cors_origins_are_a_list():
    assert _settings(cors_origins=" https://a.org , https://b.org ").cors_origin_list() == [
        "https://a.org",
        "https://b.org",
    ]
    assert _settings().cors_origin_list() == []


def test_cors_middleware_follows_the_setting():
    from main import build_app

    app = build_app(_settings(cors_origins="https://a.org"))
    assert any(m.cls.__name__ == "CORSMiddleware" for m in app.user_middleware)
    assert not any(
        m.cls.__name__ == "CORSMiddleware" for m in build_app(_settings()).user_middleware
    )


def test_api_title_uses_the_project_name():
    from main import build_app

    assert build_app(_settings(project_name="Acme Omics")).title == "Acme Omics API"


# ---------------------------------------------------------------------------
# Where settings come from
# ---------------------------------------------------------------------------


def test_api_reads_infra_env_then_its_own(tmp_path, monkeypatch):
    infra_env = tmp_path / "infra.env"
    api_env = tmp_path / "api.env"
    infra_env.write_text("PROJECT_NAME=From Infra\nPACKS=ptm\n")
    api_env.write_text("PACKS=rnaseq\n")
    for key in ("PROJECT_NAME", "PACKS"):
        monkeypatch.delenv(key, raising=False)
    s = Settings(_env_file=(infra_env, api_env))
    assert s.project_name == "From Infra"
    assert s.packs == "rnaseq"


def test_env_example_documents_every_setting():
    example = (REPO / "infra" / ".env.example").read_text()
    keys = {
        line.split("=", 1)[0].lstrip("# ").strip() for line in example.splitlines() if "=" in line
    }
    for name in Settings.model_fields:
        assert name.upper() in keys, name.upper()
    for web_key in ("API_INTERNAL_URL",):
        assert web_key in keys
