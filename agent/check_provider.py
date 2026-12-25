"""Non-publishing provider check for GitHub Actions / local diagnostics.

This script only verifies that the configured AI provider accepts the key,
lists the selected model, and can answer a tiny chat request. It never
generates an article and never writes, commits, or publishes anything.
"""

from __future__ import annotations

import sys

from openai import OpenAI

from agent import generator


def _safe(text: str, key: str) -> str:
    return text.replace(key, "<redacted>") if key else text


def main() -> int:
    try:
        providers = generator._load_providers()
    except RuntimeError as exc:
        print(f"NO_PROVIDERS: {exc}")
        return 1
    if not providers:
        print("NO_PROVIDERS: set AI_API_KEY (or AI_PROVIDERS) in GitHub Actions Secrets.")
        return 1

    passed = 0
    for provider in providers:
        name = provider["name"]
        base_url = provider["base_url"]
        model = provider["model"]
        key = provider["api_key"]
        print(f"Provider: {name} | base_url={base_url} | model={model}")
        try:
            client = OpenAI(api_key=key, base_url=base_url, timeout=30.0)
            available = [item.id for item in client.models.list().data]
            model_listed = model in available
            print(f"Models listed: {len(available)} | selected model listed: {model_listed}")
            if not model_listed:
                print("FAIL: selected model is not in the provider's model list")
                print("Available models: " + ", ".join(sorted(available)))
                continue
            response = client.chat.completions.create(
                model=model,
                temperature=0,
                max_tokens=64,
                reasoning_effort="low",
                messages=[{"role": "user", "content": "Reply with the single word OK."}],
            )
            content = (response.choices[0].message.content or "").strip()
            print(f"Chat test response: {content[:60]!r}")
            if not content:
                print("FAIL: empty chat response")
                continue
            print("OK")
            passed += 1
        except Exception as exc:  # noqa: BLE001 - show exact provider error
            print(f"FAIL: {type(exc).__name__}: {_safe(str(exc), key)[:400]}")

    print(f"RESULT: {passed}/{len(providers)} provider(s) passed")
    return 0 if passed == len(providers) else 1


if __name__ == "__main__":
    sys.exit(main())
