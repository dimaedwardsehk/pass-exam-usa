from __future__ import annotations

import json
import os
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import openai
from openai import OpenAI
from slugify import slugify

logger = logging.getLogger(__name__)

# --- Provider configuration -------------------------------------------------
# One AI provider is configured through GitHub Actions Secrets:
#   AI_API_KEY  -- fresh Groq API key (repository secret)
# Optional non-secret overrides can be supplied as environment variables:
#   AI_BASE_URL / AI_MODEL
# Keys are never stored in the repository or data/providers.json.
DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"
TEMPERATURE = 0.4
MAX_TOKENS = 3500
MAX_ATTEMPTS = 3
RETRY_DELAYS = (1, 2, 4)
META_MIN_LENGTH = 70
META_MAX_LENGTH = 155
STOPWORDS = ["the", "a", "in", "of", "and"]
SYSTEM_MESSAGE = (
    "You are an expert SEO content writer. Follow the user prompt strictly "
    "and return only the required two-block format."
)
META_PATTERN = re.compile(r"--META--\s*(.*?)\s*--END-META--", re.DOTALL)
ARTICLE_PATTERN = re.compile(r"<article\b[^>]*>.*?</article>", re.DOTALL)
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def generate_article(
    keyword: dict[str, Any],
    source_text: str,
    cta_html: str,
    canonical_base: str = "https://passexamusa.org/blog/",
) -> dict[str, str | None]:
    """Generate one SEO article and return parsed metadata plus HTML."""
    keyword_text = str(keyword["kw"])
    category = str(keyword["category"])
    state = keyword["state"]
    h1 = str(keyword["h1_pattern"])
    title = str(keyword["title_pattern"])
    meta_description = str(keyword["meta_pattern"])
    state_val = str(state) if state else "null"
    today_iso = datetime.now(timezone.utc).date().isoformat()
    provisional_slug = _build_slug(title)
    canonical_url = canonical_base + provisional_slug + ".html"

    logger.info(
        "Starting article generation keyword=%s source_text_length=%d",
        keyword_text,
        len(source_text),
    )

    prompt_template = _read_prompt_template()
    filled_prompt = _fill_prompt(
        prompt_template=prompt_template,
        keyword_text=keyword_text,
        state_val=state_val,
        category=category,
        h1=h1,
        title=title,
        meta_description=meta_description,
        source_text=source_text,
        cta_html=cta_html,
        canonical_url=canonical_url,
        today_iso=today_iso,
    )

    response_text = _request_article(filled_prompt)
    parsed = _parse_model_response(response_text)
    final_title = _trim_to_words(str(parsed["title"]), 60)
    final_meta_description = _validate_and_trim_meta(
        str(parsed["meta_description"])
    )
    final_slug = _normalize_slug(str(parsed["slug"]), final_title)
    final_canonical_url = canonical_base + final_slug + ".html"
    html = str(parsed["html"]).replace(canonical_url, final_canonical_url, 1)

    logger.info(
        "Finished article generation html_length=%d slug=%s title=%s",
        len(html),
        final_slug,
        final_title,
    )

    return {
        "html": html,
        "title": final_title,
        "meta_description": final_meta_description,
        "slug": final_slug,
        "canonical_url": final_canonical_url,
        "category": category,
        "state": state,
        "keyword": keyword_text,
    }


def _read_prompt_template() -> str:
    repo_root = Path(__file__).resolve().parent.parent
    prompt_path = repo_root / "prompts" / "article_prompt.txt"
    return prompt_path.read_text(encoding="utf-8")


def _fill_prompt(
    prompt_template: str,
    keyword_text: str,
    state_val: str,
    category: str,
    h1: str,
    title: str,
    meta_description: str,
    source_text: str,
    cta_html: str,
    canonical_url: str,
    today_iso: str,
) -> str:
    replacements = {
        "{keyword}": keyword_text,
        "{state}": state_val,
        "{category}": category,
        "{h1}": h1,
        "{title}": title,
        "{meta_description}": meta_description,
        "{source_text}": source_text,
        "{cta_html}": cta_html,
        "{canonical_url}": canonical_url,
        "{today_iso}": today_iso,
    }
    filled_prompt = prompt_template
    for placeholder, value in replacements.items():
        filled_prompt = filled_prompt.replace(placeholder, value)
    return filled_prompt


def _load_providers() -> list[dict[str, str]]:
    """Build the provider from environment variables set by GitHub Actions."""
    api_key = (os.getenv("AI_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("$"):
        raise RuntimeError(
            "No AI provider configured. Add the AI_API_KEY secret in "
            "GitHub Actions -> Settings -> Secrets and variables -> Actions."
        )
    return [
        {
            "name": "groq_env",
            "api_key": api_key,
            "base_url": (os.getenv("AI_BASE_URL") or DEFAULT_BASE_URL).strip(),
            "model": (os.getenv("AI_MODEL") or DEFAULT_MODEL).strip(),
        }
    ]


def _request_article(filled_prompt: str) -> str:
    """Rotate over the provider pool, returning the first successful response.

    Every provider's outcome is recorded so the failure log shows exactly what
    each key returned (auth ok / quota / billing / network), ending guesswork.
    """
    providers = _load_providers()
    results: list[str] = []

    for provider in providers:
        name = provider["name"]
        try:
            content = _request_from_provider(provider, filled_prompt)
            logger.info("Provider %s succeeded.", name)
            return content
        except Exception as exc:  # noqa: BLE001 - record and try the next key
            detail = f"[{name}] {type(exc).__name__}: {exc}"
            results.append(detail)
            logger.warning("Provider failed, rotating to next: %s", detail)
            continue

    raise RuntimeError(
        "All "
        + str(len(providers))
        + " provider(s) failed. Per-provider results:\n"
        + "\n".join(results)
    )


def _request_from_provider(provider: dict[str, str], filled_prompt: str) -> str:
    client = OpenAI(api_key=provider["api_key"], base_url=provider["base_url"])
    model = provider["model"]

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            request_kwargs: dict[str, Any] = {}
            if model.startswith("openai/gpt-oss"):
                # Reasoning models spend output tokens on hidden reasoning;
                # keep it low so the article body is not truncated.
                request_kwargs["reasoning_effort"] = "low"
            response = client.chat.completions.create(
                model=model,
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
                messages=[
                    {"role": "system", "content": SYSTEM_MESSAGE},
                    {"role": "user", "content": filled_prompt},
                ],
                **request_kwargs,
            )
            content = response.choices[0].message.content
            if content is None:
                raise ValueError("Response did not contain message content.")
            return content
        except (openai.AuthenticationError, openai.PermissionDeniedError):
            # Permanent for this key (bad key / billing not activated).
            # Do not retry - let the revolver move to the next provider.
            raise
        except (
            openai.APIError,
            openai.RateLimitError,
            openai.APIConnectionError,
            httpx.TimeoutException,
        ) as exc:
            if attempt == MAX_ATTEMPTS:
                raise
            delay = RETRY_DELAYS[attempt - 1]
            logger.warning(
                "Request failed on attempt %d/%d; retrying in %d seconds: %s",
                attempt,
                MAX_ATTEMPTS,
                delay,
                exc,
            )
            time.sleep(delay)

    raise RuntimeError("Retry loop ended without returning a response.")


def _parse_model_response(response_text: str) -> dict[str, str]:
    preview = response_text[:500]
    meta_match = META_PATTERN.search(response_text)
    if not meta_match:
        raise ValueError(
            "Model response is missing the --META-- block. "
            f"First 500 characters: {preview!r}"
        )

    try:
        meta = json.loads(meta_match.group(1).strip())
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Model response contains invalid JSON in the --META-- block. "
            f"First 500 characters: {preview!r}"
        ) from exc

    for field_name in ("title", "meta_description", "slug"):
        if field_name not in meta:
            raise ValueError(
                f"Model response meta block is missing {field_name!r}. "
                f"First 500 characters: {preview!r}"
            )

    article_match = ARTICLE_PATTERN.search(response_text)
    if not article_match:
        raise ValueError(
            "Model response is missing the <article>...</article> block. "
            f"First 500 characters: {preview!r}"
        )

    return {
        "title": str(meta["title"]),
        "meta_description": str(meta["meta_description"]),
        "slug": str(meta["slug"]),
        "html": article_match.group(0),
    }


def _validate_and_trim_meta(meta_description: str) -> str:
    """Clean up the meta description.

    A meta description that is a bit short is fine for SEO, so we never fail the
    whole pipeline over it - we only trim it when it is too long and log a note
    when it is on the short side.
    """
    clean_meta = " ".join(meta_description.strip().split())
    if not clean_meta:
        raise ValueError("Model returned an empty meta_description.")
    if len(clean_meta) > META_MAX_LENGTH:
        clean_meta = _trim_to_words(clean_meta, META_MAX_LENGTH)
    if len(clean_meta) < META_MIN_LENGTH:
        logger.warning(
            "meta_description is short (%d chars); using it as-is.",
            len(clean_meta),
        )
    return clean_meta


def _normalize_slug(slug: str, title: str) -> str:
    clean_slug = slug.strip()
    if _is_valid_slug(clean_slug):
        return clean_slug
    rebuilt_slug = _build_slug(title)
    if not _is_valid_slug(rebuilt_slug):
        raise ValueError(f"Could not build a valid slug from title: {title!r}")
    return rebuilt_slug


def _trim_to_words(text: str, max_length: int) -> str:
    clean_text = " ".join(text.strip().split())
    if len(clean_text) <= max_length:
        return clean_text

    words: list[str] = []
    for word in clean_text.split():
        candidate = " ".join([*words, word])
        if len(candidate) > max_length:
            break
        words.append(word)
    return " ".join(words)


def _build_slug(title: str) -> str:
    return slugify(
        title,
        max_length=60,
        word_boundary=True,
        stopwords=STOPWORDS,
    )


def _is_valid_slug(slug: str) -> bool:
    return len(slug) <= 60 and SLUG_PATTERN.fullmatch(slug) is not None
