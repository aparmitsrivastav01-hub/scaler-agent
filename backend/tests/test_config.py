from app.core.config import BACKEND_ENV_FILE, Settings


def test_backend_env_path_is_absolute_and_app_local():
    assert BACKEND_ENV_FILE.is_absolute()
    assert BACKEND_ENV_FILE.name == ".env"
    assert BACKEND_ENV_FILE.parent.name == "backend"


def test_empty_process_environment_values_are_ignored():
    assert Settings.model_config.get("env_ignore_empty") is True
