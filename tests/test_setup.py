import pytest

from app.setup import choose_model, make_model, use_settings


def test_blank_keys_mean_offline_and_no_tracing():
    env = {"MODEL": "google_genai:gemini-3.6-flash", "GOOGLE_API_KEY": "", "LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": ""}
    use_settings(env)
    assert env["MODEL"] == "" and env["LANGSMITH_TRACING"] == "false"


def test_filled_keys_are_left_alone():
    env = {"MODEL": "google_genai:gemini-3.6-flash", "GOOGLE_API_KEY": "x", "LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": "y"}
    before = dict(env)
    use_settings(env)
    assert env == before


ENV = {"MODEL": "google_genai:gemini-3.5-flash-lite", "LOCAL_MODEL": "ollama:llama3.2:3b"}


def test_model_choice():
    assert choose_model(ENV) == "google_genai:gemini-3.5-flash-lite"
    assert choose_model(ENV, local=True) == "ollama:llama3.2:3b"
    assert choose_model(ENV, offline=True) is None
    assert choose_model({}) is None


def test_local_without_a_model_name_is_a_clear_error():
    with pytest.raises(SystemExit, match="LOCAL_MODEL"):
        choose_model({}, local=True)


def test_local_model_is_built_for_ollama_with_steady_answers():
    model = make_model("ollama:llama3.2:3b")
    assert type(model).__name__ == "ChatOllama"
    assert model.model == "llama3.2:3b" and model.temperature == 0
