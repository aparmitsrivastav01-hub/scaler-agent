from app.core.config import PROJECT_ENV_FILE, Settings
import pytest


def test_project_env_path_is_absolute_and_independent_of_working_directory():
    assert PROJECT_ENV_FILE.is_absolute()
    assert PROJECT_ENV_FILE.name == ".env"
    assert PROJECT_ENV_FILE.parent.name == "medsathi"


def test_empty_process_environment_values_are_ignored():
    assert Settings.model_config.get("env_ignore_empty") is True


def test_cors_origins_accept_explicit_domains_and_reject_wildcards():
    settings = Settings(_env_file=None, CORS_ORIGINS="https://medsathi.vercel.app,https://preview.vercel.app/")
    assert settings.resolved_cors_origins() == [
        "https://medsathi.vercel.app",
        "https://preview.vercel.app",
    ]
    wildcard = Settings(_env_file=None, CORS_ORIGINS="*")
    with pytest.raises(ValueError, match="cannot use"):
        wildcard.resolved_cors_origins()
