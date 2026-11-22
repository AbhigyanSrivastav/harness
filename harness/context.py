"""
Appends system levls of context to the prompt. 
goes in the end so it doesnt break the cache
"""

import subprocess
from datetime import datetime
from harness.todos import format_todos

def git_branch():
    """ Info about the current brnach"""
    try:
        result = subprocess.run(
                    "git branch --show-current", shell=True, capture_output=True, text=True)
        return result.stdout.strip() or "[No Branch]"
    except Exception as e:
        return f"Error: {e}"

def git_status():
    """summary of the files touched"""
    try:
        result = subprocess.run(
            "git status --short",
            shell = True,
            capture_output= True,
            text = True
        )
        return result.stdout.strip() or "[Clean]"
    except Exception as e:
            return f"Error: {e}"

def get_repo_root():
    """Returns the top-level Git directory path, or '[Not a Git Repo]' if outside a repo."""
    try:
        result = subprocess.run(
            "git rev-parse --show-toplevel",
            shell=True,
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            return result.stdout.strip()
        else:
            return "[Not a Git Repo]"
    except Exception:
        return "[Not a Git Repo]"

def final_context()->str: 
     """
     Adds system level info at the last of each prompt
     """

     now = datetime.now().strftime("%Y-%m-%d %H:%M:%S (%A)")
     branch = git_branch()
     status = git_status()
     repo_root = get_repo_root()
     todos = format_todos()

     return(
        "<environment_context>\n"
        f"Date & Time: {now}\n"
        f"Git Branch: {branch}\n"
        f"Git Status: {status}\n"
        f"Repo Root: {repo_root}"
        f"Todos: \n{todos}"
        "</environment_context>"
    )
