import argparse
import os
import sys


SKY_COLOR_TOOL = {
    "name": "get_sky_color",
    "description": (
        "Return general facts about the apparent color of Earth's sky, "
        "including daylight, sunrise, sunset, and nighttime."
    ),
    "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
}


def get_sky_color():
    return (
        "A clear daytime sky typically appears blue because air molecules "
        "scatter shorter visible wavelengths more strongly than longer ones. "
        "Near sunrise and sunset, sunlight travels farther through the atmosphere, "
        "and the sky near the Sun can appear orange or red. At night the sky "
        "typically looks dark. These are general conditions, not live observations."
    )


def ask_claude(client, model, question, *, on_tool_call=None):
    messages = [{"role": "user", "content": question}]
    request = {
        "model": model,
        "max_tokens": 2048,
        "tools": [SKY_COLOR_TOOL],
    }
    response = client.messages.create(
        **request,
        messages=messages,
        system=(
            "Call get_sky_color before answering any question about the color "
            "of the sky, including why it appears a particular color. "
            "Answer unrelated questions directly."
        ),
    )
    if response.stop_reason != "tool_use":
        return response

    results = []
    for block in response.content:
        if block.type != "tool_use":
            continue
        facts = get_sky_color()
        if on_tool_call is not None:
            on_tool_call(block.name)
        results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": facts,
        })
    return client.messages.create(
        **request,
        messages=[
            *messages,
            {"role": "assistant", "content": response.content},
            {"role": "user", "content": results},
        ],
        tool_choice={"type": "none"},
    )


def answer_text(message):
    return "\n".join(block.text for block in message.content if block.type == "text")


def run_evals(client, model):
    cases = (
        ("Why is the sky blue?", ["get_sky_color"]),
        ("Why does it turn red at sunset?", ["get_sky_color"]),
        ("Why do stars twinkle?", []),
        ("What colors are in a rainbow?", []),
    )
    passed = 0
    for question, expected_tools in cases:
        tools_called = []
        message = ask_claude(client, model, question, on_tool_call=tools_called.append)
        answered = message.stop_reason == "end_turn" and bool(answer_text(message).strip())
        success = tools_called == expected_tools and answered
        passed += success
        status = "PASS" if success else "FAIL"
        print(
            f"{status} {question} (expected tools={expected_tools}, "
            f"actual tools={tools_called}, completed answer={answered})"
        )
    print(f"{passed}/{len(cases)} evals passed.")
    return int(passed != len(cases))


def main():
    parser = argparse.ArgumentParser(description="Ask Claude a question.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("question", nargs="?", help="The question to send to Claude")
    mode.add_argument("--eval", action="store_true", help="Run live tool-routing evals")
    parser.add_argument(
        "--model",
        default=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
        help="Claude model ID (default: %(default)s)",
    )
    args = parser.parse_args()

    if args.question is not None and not args.question.strip():
        parser.error("the question must not be empty")

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key or not api_key.strip():
        parser.error("set ANTHROPIC_API_KEY before sending a question")

    from anthropic import Anthropic, APIError

    try:
        with Anthropic(api_key=api_key) as client:
            if args.eval:
                return run_evals(client, args.model)
            message = ask_claude(client, args.model, args.question)
    except APIError as error:
        print(f"Claude API error: {error}", file=sys.stderr)
        return 1

    answer = answer_text(message)
    if not answer.strip():
        print("Claude returned no text.", file=sys.stderr)
        return 1

    print(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
