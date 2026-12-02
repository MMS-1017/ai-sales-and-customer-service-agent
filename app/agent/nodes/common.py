from __future__ import annotations


def message_text(msg) -> str:
    """Extract plain text content from a message dict or value."""
    if isinstance(msg, dict):
        return str(msg.get("content") or "")
    return str(msg or "")


def format_conversation_history(messages: list) -> str:
    """Label conversation turns cleanly for both string lists and role/content dicts."""
    if not messages:
        return "(no prior conversation)"

    role_map = {
        "user": "Customer",
        "customer": "Customer",
        "assistant": "Agent",
        "agent": "Agent",
        "admin": "Admin",
    }
    lines = []
    for i, msg in enumerate(messages):
        if isinstance(msg, dict):
            raw_role = str(msg.get("role") or "").strip().lower()
            role = role_map.get(raw_role, "Customer" if i % 2 == 0 else "Agent")
            content = str(msg.get("content") or "").strip()
        else:
            role = "Customer" if i % 2 == 0 else "Agent"
            content = str(msg or "").strip()
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines) if lines else "(no prior conversation)"


def get_node_llm():
    """Resolve get_llm through the nodes package so package-level patches apply."""
    import app.agent.nodes as nodes_pkg

    return nodes_pkg.get_llm()


def get_node_embedding_service(model: str):
    """Resolve get_embedding_service through the nodes package for test monkeypatching."""
    import app.agent.nodes as nodes_pkg

    return nodes_pkg.get_embedding_service(model)
