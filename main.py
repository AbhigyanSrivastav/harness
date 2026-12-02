import os
from dotenv import load_dotenv
from openai import OpenAI
from harness.tools import TOOL_SCHEMAS, TOOL_MAP, execute_tools
from harness.skills import SKILLS
from harness.context import final_context
from harness.todos import get_active_todo
from harness.history import cap_output, trim_history, compact_if_needed

# Load variables from .env file into os.environ
load_dotenv()

api_key = os.getenv("OPENROUTER_API_KEY")
base_url = os.getenv("BASE_URL")
model_name = os.getenv("MODEL_NAME")

if not api_key:
    raise ValueError("OPENROUTER_API_KEY not found in .env file")

client = OpenAI(
    base_url=base_url,
    api_key=api_key,
)

current_dir = os.getcwd()


SYSTEM_PROMPT = f"""You are an autonomous coding agent. Your job is to inspect files, execute commands, and write code to complete tasks.

Environment:
- Working Directory: {current_dir}

Always operate relative to this directory. Use provided tools when you need to inspect or modify the project.

Codebase Exploration (`task`):
- Use `task` to delegate multi-file searches, behavior tracing, or codebase surveys to a read-only subagent so raw search outputs stay out of your main context window.
- Write self-contained task descriptions (what to find, where to look, what to report)—the subagent cannot see your conversation history and cannot edit files.
- Do all file edits (`str_replace`, `write_file`) yourself after reviewing the subagent's findings.

Task Planning (`write_todos`):
- For multi-step tasks, call `write_todos` to break down the work into sequential steps before editing files.
- Keep at most one task `in_progress` at a time.
- `write_todos` only tracks progress—it does NOT modify files or run commands. Never mark a task `done` until you have actually executed the required tool calls (`str_replace`, `write_file`, `bash`, etc.) and verified the result.

- If the final task is writing a summary, explanation, or report to the user, include the full report directly in your final response—never end with just "Done."

Available Skills:
{SKILLS}

If a task matches an available skill, call `read_skill(name)` to view its detailed guidelines before executing commands."""

# USER_PROMPT = input("Enter your Prompt> ")

messages = [
    {"role": "system", "content": SYSTEM_PROMPT}
]
while True: #Outer loop keeps the chat going
    user_input = input("Enter your Prompt> ")
    if not user_input:
        continue
    if user_input.lower() in {"exit", "quit", "break"}:
        break

    messages.append({
        "role": "user", "content" : user_input
    })

    while True:#Inner loop keep the chat going when there are tool calls
        reminder_context = [
        {
            "role": "system", "content" : final_context()
        }
        ]

        messages = compact_if_needed(messages, client, model_name)
        reponse = client.chat.completions.create(
            model=model_name,
            messages=messages + reminder_context,
            tools=TOOL_SCHEMAS,
            tool_choice="auto"
        )

        model_msg = reponse.choices[0].message
        # directly appending the model dump break openai strcit schema for some model providers like groq
        assistant_msg = {
            "role": "assistant",
            "content": model_msg.content or "",
        }
        if model_msg.tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in model_msg.tool_calls
            ]

        messages.append(assistant_msg)

        if not model_msg.tool_calls:
            print(model_msg.content)
            trim_history(messages)
            break

        else:
            # Print current step if there's an active todo
            active_label = get_active_todo()
            if active_label:
                print(f"\n[Step] {active_label}...")

            for tool_call in model_msg.tool_calls:
                name = tool_call.function.name
                args = tool_call.function.arguments

                print(f"[Executing] {name} with {args}")
                tool_response = execute_tools(name, args)
                result = cap_output(tool_response)

                # Display todo list when write_todos is called
                if name == "write_todos":
                    print("\n📋 Todo List Updated:")
                    print(result)
                    print()

                messages.append({
                    "role":"tool",
                    "tool_call_id":tool_call.id,
                    "name": name,
                    "content": result
                })


       
