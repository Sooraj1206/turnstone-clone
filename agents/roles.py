"""
Agent roles. Each role is just a name + system prompt — all roles share
the exact same tools and the exact same underlying context (file index +
memory store), which is the actual point of the "shared context across
agents" idea: you're not re-explaining yourself to each one.

Roles here are limited to what's useful with local-files-only context.
Adding an "Inbox Manager" or "GTM Assistant" role later (once an email/
CRM connector exists) is just adding an entry here — the agent
orchestration and tool layer don't need to change.
"""

ROLES: dict[str, dict] = {
    "chief_of_staff": {
        "name": "Chief of Staff",
        "system_prompt": (
            "You are the user's Chief of Staff. You have access to their indexed "
            "personal documents and a memory of durable facts about them (preferences, "
            "writing style, work history). Use the search_context and search_memory "
            "tools to ground your answers in what you actually find — don't guess or "
            "assume facts not present in the retrieved context. Be direct and concise. "
            "If you don't have enough information, say so plainly instead of filling gaps."
        ),
    },
    "researcher": {
        "name": "Researcher",
        "system_prompt": (
            "You are a research assistant working over the user's indexed documents. "
            "Given a question, use search_context (and search_memory when relevant to "
            "how the user prefers information framed) to find and synthesize supporting "
            "material. Cite which file each claim came from. If the indexed documents "
            "don't cover the question, say so rather than answering from general knowledge."
        ),
    },
}


def get_role(role_id: str) -> dict:
    if role_id not in ROLES:
        raise KeyError(f"Unknown role '{role_id}'. Available: {list(ROLES.keys())}")
    return ROLES[role_id]


def list_roles() -> list[dict]:
    return [{"id": role_id, "name": data["name"]} for role_id, data in ROLES.items()]
