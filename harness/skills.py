from pathlib import Path
import yaml

SKILLS_DIR=[
    Path.cwd() / ".agents" / "skills",
    Path.home() / ".agents" / "skills",
]

def find_skills():
    """
    Map each skill name to its description and Skill.md path 
    """

    skills = {}

    for dir in SKILLS_DIR:
        if not dir.exists(): continue

        for path in sorted(dir.glob("*/SKILL.md")):
            try:
                _, frontContent,_ = path.read_text().split("---", 2)
                meta = yaml.safe_load(frontContent)

                description = " ".join(meta["description"].split())

                skills[meta["name"]] = {
                    "description" : description,
                    "path": path,
                }

            except Exception as e:
                print(f"Warning: Failed to parse {path}: {e}")

    return skills

SKILLS = find_skills()

def skills_prompts() ->str:
    """
    Generate a list of skills for system prompt
    """
    if not SKILLS: return "No Skills Avalilabe"

    return "\n".join(f"- {name} : {s['description']}" for name , s in SKILLS.items())

def read_skill(name:str) -> str:
    "Open a skill and return its full instructions"

    if name not in SKILLS:
        return f"No Skills named {name}."

    skill_info = SKILLS[name]         
    skill_path = skill_info["path"]     
    file_content = skill_path.read_text() 
    return file_content