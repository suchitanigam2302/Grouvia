import httpx2
import pytest
from google.genai import errors
from pydantic import BaseModel

from app.agents.llm import GeminiLLM, LLMError


class Answer(BaseModel):
    number: int


class FakeResponse:
    def __init__(self, text):
        self.text = text


def llm_that(monkeypatch, behaviour) -> GeminiLLM:
    llm = GeminiLLM(api_key="fake", model="fake")
    monkeypatch.setattr(llm._client.models, "generate_content", lambda **_: behaviour())
    return llm


def test_valid_json_becomes_a_typed_object(monkeypatch):
    llm = llm_that(monkeypatch, lambda: FakeResponse('{"number": 7}'))

    assert llm.generate("s", "p", Answer) == Answer(number=7)


@pytest.mark.parametrize("text", [None, "not json", '{"number": "many"}'])
def test_invalid_answers_become_llm_errors(monkeypatch, text):
    llm = llm_that(monkeypatch, lambda: FakeResponse(text))

    with pytest.raises(LLMError, match="invalid answer"):
        llm.generate("s", "p", Answer)


@pytest.mark.parametrize("error", [errors.ServerError(503, {}), httpx2.ConnectError("no network")])
def test_service_and_network_failures_become_llm_errors(monkeypatch, error):
    def fail():
        raise error

    with pytest.raises(LLMError):
        llm_that(monkeypatch, fail).generate("s", "p", Answer)
