import subprocess
import json
import os
from harness.skills import read_skill
from harness.todos import write_todo_list
from harness.sandbox import wrap_cmd
from harness.subagent import run_subagent
from pathlib import Path
from harness.sandbox import PROJECT


def _safe_path(file_path: str) -> Path:
    """Ensure a file path stays inside the project folder and never touches .git."""
    # Expand '~' and resolve '..' or symlinks to get the true physical path
    target = Path(file_path).expanduser().resolve()

    # Block any path that points outside the project directory
    if not target.is_relative_to(PROJECT):
        raise PermissionError(f"Access denied: {target} is outside {PROJECT}")

    # Block any edits inside .git so commit history and hooks stay protected
    if target.is_relative_to(PROJECT / ".git"):
        raise PermissionError("Access denied: modifying .git is not allowed")

    return target

def execute_bash(command: str, timeout: int = 30) -> str:
    """Execute a bash command inside the macOS Seatbelt sandbox."""
    try:
        result = subprocess.run(
            wrap_cmd(command),
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0:
            return f"[Exit Code {result.returncode}]\n{output.strip()}"
        return output.strip() or "[No Output]"
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout}s"
    except Exception as e:
        return f"Error: {e}"

def read_file(file_path: str) -> str:
    """Read a file and return its contents. If the file is empty, return '[Empty File]'"""
    try:
        # Validate and resolve the path before opening
        safe_path = _safe_path(file_path)
        with open(safe_path, "r", encoding="utf-8") as file:
            content = file.read()
        return content if content else "[Empty File]"
    except Exception as e:
        return f"Error reading file: {e}"

def write_file(file_path: str, content: str) -> str:
    try:
        # Validate and resolve the path before creating folders or writing
        safe_path = _safe_path(file_path)

        # safe_path.parent: the folder containing the file (e.g., 'src/utils' for 'src/utils/helper.py')
        # parents=True: create any missing parent folders along the path (like `mkdir -p`)
        # exist_ok=True: don't raise an error if those folders already exist
        safe_path.parent.mkdir(parents=True, exist_ok=True)

        with open(safe_path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote to {file_path}"
    except Exception as e:
        return f"Error writing to {file_path}: {e}"

def str_replace(old_str: str, new_str: str, file_path: str, allow_multi_edits: bool = False) -> str:
    """Replace occurrences of old_str with new_str in the specified file. If no edits are made, return [No Edits Made]"""
    try:
        # Validate and resolve the path before reading or editing
        safe_path = _safe_path(file_path)
        with open(safe_path, "r", encoding="utf-8") as f:
            content = f.read()

        occurrences = content.count(old_str)
        if occurrences == 0:
            return f"[No Edits Made]: No matching string was found in {file_path}"

        if occurrences > 1 and not allow_multi_edits:
            return (
                f"[Conflict]: Given string matches {occurrences} times in {file_path}. "
                "Add surrounding context lines to make the target unique, "
                "or set allow_multi_edits to true."
            )

        replace_count = -1 if allow_multi_edits else 1
        updated_content = content.replace(old_str, new_str, replace_count)

        with open(safe_path, "w", encoding="utf-8") as f:
            f.write(updated_content)

        return f"[Successful]: Replaced {occurrences if allow_multi_edits else 1} occurrence(s) in {file_path}"

    except Exception as e:
        return f"Error editing {file_path}: {e}"
    
TOOL_SCHEMAS=[
    {
        "type" : "function",
        "function" : {
            "name" : "bash",
            "description": "Run a bash command",
            "parameters":{
                "type":"object",
                "properties":{
                    "command":{"type":"string","description":"The bash command to eexecute"},
                },
                "required":["command"]
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Reads the contents of a file.",
            "parameters": {
                "type":"object",
                "properties":{
                    "file_path":{"type":"string","description":"The path of the file to read."},
                    },
                "required":["file_path"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"read_skill",
            "description":"Load and reads full content of a skill file from the skills catalog",
            "parameters":{
                "type":"object",
                "properties":{
                    "name":{
                        "type":"string",
                        "description" : "The exact name of the skill file to read"
                        },
                    },
                    "required" : ["name"]
                }
            }
    },
    {
        "type":"function",
        "function":{
            "name":"write_file",
            "description":"Create a file or overwrite it if it exists",
            "parameters":{
                "type":"object",
                "properties":{
                    "file_path":{
                        "type":"string",
                        "description":"The path of the file to write."
                    },
                    "content":{
                        "type":"string",
                        "description":"The content to write into the file."
                    }
                },
                "required":["file_path", "content"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"str_replace",
            "description":"Replace a single or multiple occurrence of a string in a file",
            "parameters":{
                "type":"object",
                "properties":{
                    "old_str":{
                        "type":"string",
                        "description":"The old string which is to be replaced."
                    },
                    "new_str":{
                        "type":"string",
                        "description":"The new string which will replace the old string."
                    },
                    "file_path":{
                        "type":"string",
                        "description":"The path of the file to edit."
                    },
                    "allow_multi_edits":{
                        "type":"boolean",
                        "description":"If true, multiple occurrences of the old string will be replaced with the new string. If false, only the first occurrence will be replaced."
                    }
                },
                "required":["old_str", "new_str", "file_path"]
            }
        }
    },
    {
        "type" : "function",
        "function":{    
            "name": "write_todos",
            "description" : (
                "Create or update the task checklist for multi-step work. "
                "Only one task may be 'in_progress' at a time."
            ),
            "parameters": {
                "type" : "object",
                "properties" : {
                    "todos" : {
                        "type":"array",
                        "description" : "the full udpated list of tasks",
                        "items" :{
                            "type" : "object",
                            "properties":{
                            "task": {
                                    "type": "string",
                                    "description": "Imperative task description (e.g., 'Update tools.py').",
                                },
                                "active_label": {
                                    "type": "string",
                                    "description": "Present-tense label shown while running (e.g., 'Updating tools.py').",
                                },
                                "status" : {
                                    "type" : "string", 
                                    "enum" : ["pending" , "in_progress", "done"],
                                    "description": "Current state: 'pending', 'in_progress', or 'done'.",
                                }
                            },
                            "required" : ["task", "active_label", "status"],
                        },
                    }
                },
                "required" : ["todos"]
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "task",
            "description": (
                "ALWAYS use this tool first when you need to inspect multiple files, survey a directory, "
                "or trace how features connect across the codebase. Spawns a read-only subagent with its own "
                "context window and returns a concise summary so your main context stays clean."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "description": {
                        "type": "string",
                        "description": "Self-contained instructions: what to find, where to look, and what to report.",
                    }
                },
                "required": ["description"],
            },
        },
    }
]

TOOL_MAP={
    "bash": execute_bash,
    "read_file" : read_file,
    "read_skill": read_skill,
    "write_file": write_file,
    "str_replace" : str_replace,
    "write_todos": write_todo_list,
    "task": run_subagent,
}


def execute_tools(tool_name, tool_args):
    if tool_name not in TOOL_MAP:
        return f"No such tool found: {tool_name}"

    try:
        args = json.loads(tool_args)
    except json.JSONDecodeError as e:
        return f"Invalid JSON arguments: {e}"

    if not isinstance(args, dict):
        return "Error: Tool arguments must be a JSON object."

    tool = TOOL_MAP[tool_name]
    try:
        return tool(**args)
    except TypeError as e:
        return f"Error calling {tool_name} (invalid arguments): {e}"
    except Exception as e:
        return f"Error executing {tool_name}: {e}"