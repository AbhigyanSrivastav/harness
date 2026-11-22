"""
Help the agent to create a todo list for itself. 
for long running tasks, it can be used to keep track of progress and reminds of what is left
"""

icons = {
    "pending": "[ ]",
    "in_progress": "[~]",
    "done": "[x]",
}

TODOS : list[dict] = []

def write_todo_list(todos: list[dict]) -> str:
    """
    Write or update the todos list. only one task can be in progress at a time
    """

    active  = [t for t in todos if t["status"] == "in_progress"]
    if len(active) >1:
        return f"ERROR: Only one task can be in progress. {active} task already is in progress"

    # stops rushing multiple tasks to done so it does them one by one
    previously_done_tasks = sum(1 for t in TODOS if t.get("status")=="done")
    newly_done_tasks = sum(1 for t in todos if t.get("status")=="done")
    if newly_done_tasks - previously_done_tasks > 1 : # trying to mark done to more then 1 task in one go, stopping it
        return (
            "Error: You cannot mark multiple tasks 'done' in a single update. "
            "Execute each task with tools first and mark them done one by one."
        )
    for item in todos:
        if not {"task", "active_label", "status"}.issubset(item.keys()):
            return f"ERROR: Each item in toods should have tasl, active_label, status."
        if item["status"] not in icons:
            return f"ERROR: invalid status '{item['status']}', use from {", ".join(icons)} "
    TODOS[:] = todos
    return format_todos()

def format_todos()->str:
    "Formats the todos for late injection into prompt"
    if not TODOS:
        return "[No Todos]"

    return "\n".join(f"{icons[t["status"]]} {t["task"]} {t['active_label']}" for t in TODOS)

def get_active_todo()->str:
    "what the agent is doing right now"
    for todo in TODOS:
        if todo["status"] == "in_progress":
            return todo["active_label"]
    return None