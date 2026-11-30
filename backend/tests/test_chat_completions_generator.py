import json

import httpx
import pytest

from app.adapters.llm_generator import StructuredGenerationError
from app.adapters.openai_chat_completions import OpenAIChatCompletionsGenerator
from app.domain.project import ProblemFrameContent


def _sample_problem_frame() -> dict:
    return {
        "research_question": "不同界面信息密度是否与操作员任务错误率和认知负荷相关？",
        "human_factors_constructs": ["认知负荷", "可用性"],
        "candidate_outcomes": ["错误率", "NASA-TLX 得分"],
        "assumptions": ["参与者执行相同任务"],
        "uncertainties": ["操作经验可能构成混杂因素"],
    }


def test_chat_completions_generator_defaults_to_json_object_and_strips_code_fence() -> None:
    content = _sample_problem_frame()

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-key"
        assert payload["model"] == "deepseek-chat"
        assert payload["response_format"] == {"type": "json_object"}
        assert payload["messages"][0]["role"] == "system"
        assert "research_question" in payload["messages"][0]["content"]
        assert payload["messages"][1] == {"role": "user", "content": "user"}
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": f"```json\n{json.dumps(content, ensure_ascii=False)}\n```"
                        }
                    }
                ]
            },
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.deepseek.com/v1",
    )
    generator = OpenAIChatCompletionsGenerator(
        api_key="test-key",
        model="deepseek-chat",
        client=client,
    )

    result = generator.generate(
        ProblemFrameContent,
        "problem_frame",
        "system",
        "user",
    )

    assert result.research_question == content["research_question"]
    assert result.human_factors_constructs == ["认知负荷", "可用性"]


def test_chat_completions_generator_supports_json_schema_and_prompt_only_modes() -> None:
    content = _sample_problem_frame()
    seen_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(content)}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openai.com/v1",
    )

    schema_gen = OpenAIChatCompletionsGenerator(
        api_key="test-key",
        model="gpt-4o",
        structured_output_mode="json_schema",
        client=client,
    )
    schema_gen.generate(ProblemFrameContent, "problem_frame", "system", "user")

    prompt_gen = OpenAIChatCompletionsGenerator(
        api_key="test-key",
        model="qwen2.5",
        structured_output_mode="prompt_only",
        client=client,
    )
    prompt_gen.generate(ProblemFrameContent, "problem_frame", "system", "user")

    assert seen_payloads[0]["response_format"]["type"] == "json_schema"
    assert seen_payloads[0]["response_format"]["json_schema"]["strict"] is True
    assert seen_payloads[0]["messages"][0]["content"] == "system"
    assert "response_format" not in seen_payloads[1]
    assert "research_question" in seen_payloads[1]["messages"][0]["content"]


def test_chat_completions_generator_omits_auth_header_when_api_key_is_none() -> None:
    content = _sample_problem_frame()

    def handler(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in {k.lower() for k in request.headers.keys()}
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(content)}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://localhost:11434/v1",
    )
    generator = OpenAIChatCompletionsGenerator(
        api_key=None,
        model="qwen2.5:14b",
        client=client,
    )

    result = generator.generate(ProblemFrameContent, "problem_frame", "system", "user")
    assert result.research_question == content["research_question"]


def test_chat_completions_generator_retries_once_on_validation_error() -> None:
    content = _sample_problem_frame()
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"research_question": "incomplete"}'}}]},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(content)}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.deepseek.com/v1",
    )
    generator = OpenAIChatCompletionsGenerator(
        api_key="test-key",
        model="deepseek-chat",
        client=client,
    )

    result = generator.generate(ProblemFrameContent, "problem_frame", "system", "user")

    assert result.research_question == content["research_question"]
    assert len(calls) == 2
    assert len(calls[1]["messages"]) == 4
    assert calls[1]["messages"][2]["role"] == "assistant"
    assert calls[1]["messages"][3]["role"] == "user"
    assert "Validation error" in calls[1]["messages"][3]["content"]


def test_chat_completions_generator_raises_after_retry_exhausted() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"research_question": "incomplete"}'}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.deepseek.com/v1",
    )
    generator = OpenAIChatCompletionsGenerator(
        api_key="test-key",
        model="deepseek-chat",
        client=client,
    )

    with pytest.raises(StructuredGenerationError):
        generator.generate(ProblemFrameContent, "problem_frame", "system", "user")

    assert calls == 2


def test_build_problem_framer_selects_generator_by_api_mode_and_keyless_local() -> None:
    from app.adapters.openai_problem_framer import OpenAIProblemFramer
    from app.adapters.openai_responses import OpenAIResponsesGenerator
    from app.adapters.problem_framer import RuleBasedProblemFramer
    from app.config import Settings
    from app.main import build_problem_framer

    rule_framer, none_gen = build_problem_framer(Settings(llm_api_key=None))
    assert isinstance(rule_framer, RuleBasedProblemFramer)
    assert none_gen is None

    local_framer, local_gen = build_problem_framer(
        Settings(
            llm_api_key=None,
            llm_api_mode="chat_completions",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen2.5:14b",
            llm_structured_output_mode="prompt_only",
        )
    )
    assert isinstance(local_framer, OpenAIProblemFramer)
    assert isinstance(local_gen, OpenAIChatCompletionsGenerator)
    assert local_gen.structured_output_mode == "prompt_only"
    local_gen.close()

    resp_framer, resp_gen = build_problem_framer(
        Settings(llm_api_key="test-key", llm_api_mode="responses")
    )
    assert isinstance(resp_framer, OpenAIProblemFramer)
    assert isinstance(resp_gen, OpenAIResponsesGenerator)
    resp_gen.close()
