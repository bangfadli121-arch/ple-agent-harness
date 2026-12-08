"""Context compression for the PLE harness (pattern: custom-openai sample).

Two layers, both deterministic-first:
  1. clip(): middle-truncate a single tool result (plan-verify pattern).
  2. compress(): when the conversation grows past a char budget, replace the
     oldest tool results with a short summary. The summary is produced by a
     model call when a client is given; without one it falls back to a
     deterministic head/tail cut so the run never depends on the summarizer.

The system prompt and the most recent turns are never compressed.
"""

import re

CHARS_PER_TOKEN = 4  # rough estimate, used only for budgeting
DEFAULT_BUDGET_CHARS = 120_000
RESULT_CHARS = 20_000
KEEP_RECENT_TURNS = 6  # assistant+tool pairs kept verbatim at the tail


def clip(text, limit=RESULT_CHARS):
    """Middle-truncate `text` to `limit` characters (plan-verify pattern)."""
    if len(text) <= limit:
        return text
    half = limit // 2
    return (
        f"{text[:half]}\n[... {len(text) - limit} characters cut ...]\n"
        f"{text[-half:]}"
    )


def estimate_tokens(text):
    """Rough token estimate (chars/4). Budgeting only, never billed."""
    return len(text) // CHARS_PER_TOKEN


def conversation_chars(messages):
    total = 0
    for m in messages:
        content = m.get("content")
        if isinstance(content, str):
            total += len(content)
        elif isinstance(content, list):
            total += sum(len(p.get("text", "")) for p in content if isinstance(p, dict))
    return total


def _tool_result_text(message):
    content = message.get("content")
    if isinstance(content, str):
        return content
    return ""


def summarize_deterministic(text, keep=600):
    """Fallback summary: first lines + last lines, no model needed."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(text) <= keep * 2:
        return text
    head = "\n".join(lines[:8])[:keep]
    tail = "\n".join(lines[-8:])[:keep]
    return f"[truncated tool result]\n{head}\n...\n{tail}"


async def summarize_with_model(client, model, text, max_tokens=800):
    """Ask the model for a 5-line summary of a long tool result."""
    reply = await client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "Summarize the tool output below in at most 5 short lines. "
                    "Keep every file path, number, error message and decision "
                    "that later steps need. Drop raw dumps and repetition."
                ),
            },
            {"role": "user", "content": text[:12_000]},
        ],
        max_completion_tokens=max_tokens,
    )
    return (reply.choices[0].message.content or "").strip() or summarize_deterministic(text)


def _summarizable_indices(messages):
    """Indices of tool messages old enough to compress (not system, not recent)."""
    n = len(messages)
    out = []
    for i, m in enumerate(messages):
        if m.get("role") != "tool":
            continue
        # keep the most recent KEEP_RECENT_TURNS messages verbatim
        if i >= n - KEEP_RECENT_TURNS:
            continue
        if len(_tool_result_text(m)) > 2_000:
            out.append(i)
    return out


async def compress(messages, client=None, model=None, budget_chars=DEFAULT_BUDGET_CHARS):
    """Compress `messages` in place until under `budget_chars`.

    Returns True if anything was compressed. The system message (index 0) and
    the newest turns are never touched.
    """
    changed = False
    while conversation_chars(messages) > budget_chars:
        idxs = _summarizable_indices(messages)
        if not idxs:
            break
        # compress the oldest half of the summarizable results
        for i in idxs[: max(1, len(idxs) // 2)]:
            text = _tool_result_text(messages[i])
            if client is not None and model:
                try:
                    summary = await summarize_with_model(client, model, text)
                except Exception:  # noqa: BLE001 - summarizer failure must not kill the run
                    summary = summarize_deterministic(text)
            else:
                summary = summarize_deterministic(text)
            messages[i] = {
                **messages[i],
                "content": f"[summarized to save context]\n{summary}",
            }
            changed = True
        # one pass per loop iteration; re-check the budget
    return changed


# A short note the worker's system prompt carries so the model writes
# checkable numbers (paths + values) instead of prose that cannot be verified.
COMPRESSION_NOTE = (
    "When you write a deliverable, end your summary with a machine-checkable "
    "list: each deliverable path, each key number with its unit, and the "
    "formula or code that produced it. That list is what the verifier and "
    "the automatic domain checks read."
)
