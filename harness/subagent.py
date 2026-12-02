import platform
import os
from openai import OpenAI
from harness.history import compact_if_needed, cap_output

MAX_TURNS = 10 # Max number of times to run the agent before giving up

RESTRICTED_TOOLS = {"task", "write_todos", "write_file", "str_replace"}

SUBAGENT_SYSTEM_PROMPT = f"""You are an autonomous read-only exploration subagent.
You have no memory of the parent conversation, and only your final reply returns to the lead agent.

Environment:
- Working Directory: {os.getcwd()}
- OS: {platform.system()}

Rules:
- If a file read is truncated, use head/tail/sed with line numbers on the original file instead of catting the whole file again.
- Always operate relative to the working directory. Never search from / or ~.
- Use `bash` (prefer `rg`, `grep`, `find`), `read_file`, and `read_skill` to inspect the codebase.
- Never modify, create, or delete files, and never run commands with side effects.
- Batch searches in a single turn when possible, and stop as soon as you have the answer.
- Keep your final answer under 150 words: exact file paths, line numbers, function names, and facts only. No preamble."""

def _get_subagent_tools() -> list[dict]:
    """Return all registered tools except those in RESTRICTED_TOOLS."""
    from harness.tools import TOOL_SCHEMAS
    return [t for t in TOOL_SCHEMAS if t["function"]["name"] not in RESTRICTED_TOOLS]

def run_subagent(description: str)->str:
    """Run an isolated agent loop for a single exploration task and return only its final answer."""
    from harness.tools import execute_tools

    client = OpenAI(
        base_url=os.getenv("BASE_URL"),
        api_key=os.getenv("GROQ_API_KEY"),
    )

    model_name = os.getenv("MODEL_NAME")

    messages = [
        {"role":"system", "content" : SUBAGENT_SYSTEM_PROMPT},
        {"role": "user", "content": description}
    ]

    print(f"\n[Subagent] {description}")

    report_back = None

    for _ in range(MAX_TURNS):
        messages = compact_if_needed(messages, client, model_name)

        response = client.chat.completions.create(
            model = model_name,
            messages=messages,
            tools=_get_subagent_tools(),
            tool_choice="auto"
        )

        model_msg = response.choices[0].message

        assistant_msg = {
            "role":"assistant",
            "content": model_msg.content or ""
        }

        if model_msg.tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id": call.id,
                    "type":"function",
                    "function":{
                        "name":call.function.name,
                        "arguments":call.function.arguments,
                    },
                }
                for call in model_msg.tool_calls
            ]

        messages.append(assistant_msg)

        if model_msg.content:
            report_back = model_msg.content

        # Done exploring -> return only the final summary; temporary `messages` gets discarded
        if not model_msg.tool_calls:
            return report_back or "(Subagent finished with no output.)"

        for tool_call in model_msg.tool_calls:
            name = tool_call.function.name
            args = tool_call.function.arguments

            print(f"  [Subagent -> {name}] {args}")
            tool_response = execute_tools(name, args)
            messages.append({
                "role":"tool",
                "tool_call_id": tool_call.id,
                "name": name,
                "content":cap_output(tool_response)
            })

    if report_back:
        return f"(Stopped after {MAX_TURNS} turns. Partial findings:)\n\n{report_back}"
    return f"(Stopped after {MAX_TURNS} turns with no findings.)"
