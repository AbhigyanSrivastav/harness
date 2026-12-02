import tempfile
from harness.sandbox import TMP_DIR
import json

MAX_TOOL_CHARS = 4_000   # Cap a single tool output at 4k chars while the agent is using it
KEEP_CHARS = 300         # Once a turn finishes, shrink old tool outputs down to 300 chars
TRIM_MARKER = "[Output trimmed:"

TOKEN_LIMIT = 6_000      # Set to ~6,000 for Groq free tier (raise to 100_000+ on larger models)
COMPACT_AT = 0.85        # Trigger compaction when history hits 85% of TOKEN_LIMIT
KEEP_RECENT = 0.35       # Keep the newest 35% of tokens raw; summarize everything older

SYSTEM_PROMPT = """
You are compacting the transcript of a coding session. The session is out of
context window. Write the handoff note that lets a fresh agent pick the work up
without re-reading anything.

Use these sections, in this order. Skip any that would be empty.

## Goal
What the user asked for. Quote them where the exact wording matters.

## What happened
Decisions taken and the reasoning behind them. Include approaches that were
tried and abandoned, and why - those are the expensive lessons, and an agent
without them will try the same dead end again.

## Files
Every file touched: path, and what changed in it.

## State
What works, what is broken, what was left half-finished.

## Next
The immediate next step.

Rules:
- Be specific. Real paths, function names, error text, exact commands.
- Keep anything the user explicitly asked for, corrected, or rejected.
- Never invent progress. If something was not finished, say it was not.
- No preamble and no sign-off. Start at the first heading.
"""


def estimate_tokens(messages: list[dict]) -> int:
    """Estimates the number of tokens ~4char per token"""
    return sum(len(json.dumps(m)) for m in messages) // 4

def cap_output(output: str) -> str:
    "If a tool call is larger then 10k, save it on disk(/tmp) and link to the file"

    if len(output) <= MAX_TOOL_CHARS:
        return output

   # Create a temp file inside TMP_DIR (already allowed by our macOS Seatbelt sandbox)
    dump = tempfile.NamedTemporaryFile(
        mode="w",
        dir=TMP_DIR,
        prefix="tool_",
        suffix=".txt",
        delete=False,  # Keep the file on disk after closing so the agent can inspect it
        encoding="utf-8"
    )

    dump.write(output)
    dump.close()

    omitted = len(output) - MAX_TOOL_CHARS
    return (
        f"{output[:MAX_TOOL_CHARS]}\n\n"
        f"[Output truncated: {omitted:,} chars omitted. Full output saved at {dump.name} "
        f"— inspect with bash (`head`, `tail`, `grep`) if needed.]"
    )

def trim_history(messages: list[dict]) ->None:
    """Shrink old tool outputs after the agent finishes answering a prompt."""
    for m in messages:
        content = m.get("content") or ""

        # Only shrink tool results that are longer than KEEP_CHARS and haven't been trimmed yet
        if m.get("role") == "tool" and len(content) > KEEP_CHARS and TRIM_MARKER not in content:
            removed = len(content) - KEEP_CHARS
            m["content"] = f"{content[:KEEP_CHARS]} \n\n {TRIM_MARKER} {removed:,} chars omitted. " # changing list[dist] does the changes in place in memory

def compact_if_needed(messages: list[dict], client, model: str)-> list[dict]:
    """Summarize older messages into a handoff block when history hits 85% full."""
    if estimate_tokens(messages) < TOKEN_LIMIT * COMPACT_AT:
        return messages

    # Walk backward from the end to find where the newest ~35% starts
    number_of_tokens_that_can_be_kept = TOKEN_LIMIT * KEEP_RECENT
    token_count = 0
    cut_idx = 1

    for i in range(len(messages) - 1, 0, -1):
        token_count += estimate_tokens([messages[i]])
        # Cut right before a 'user' message so tool_calls and tool results never get split
        if token_count > number_of_tokens_that_can_be_kept and messages[i]["role"] == "user":
            cut_idx = i
            break

        # If there isn't enough old history to summarize safely, skip compaction
    if cut_idx <= 1: #in case the first msg itself was big enough so we dont cut it
            return messages

        # Flatten old messages into plain text for the summarizer call
    old_transcript = "\n\n".join(
            f"{m["role"].upper()}: {m.get("content") or m.get("tool_calls")}"
             for m in messages[1:cut_idx]
        )

    resp = client.chat.completions.create(
            model=model,
            messages=[
                {
                "role":"system",
                "content": SYSTEM_PROMPT
                },
                {"role": "user", "content": old_transcript},
            ]

        )

    summary = (resp.choices[0].message.content or "").strip()

    handoff = {
            "role": "user",
            "content": (
                "<summary>\n"
                "Everything before this point has been compacted out of the context window to "
                "free up room. This is the record of it - treat it as your own memory of the "
                "work so far, not as something the user told you.\n\n"
                f"{summary}\n"
                "</summary>"
            ),
        }

    print("[Compacted older history into session handoff]")
    return [messages[0], handoff, *messages[cut_idx:]]
