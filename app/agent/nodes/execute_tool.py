import logging

from app.agent.tools import TOOLS

logger = logging.getLogger(__name__)


def execute_tool(state):
    """Invoke the selected LangChain tool with the prepared input payload."""
    tool_name = state.get("tool_name")
    tool_input = state.get("tool_input")

    tool = TOOLS.get(tool_name)
    if not tool:
        result = {"success": False, "error": f"Unknown tool: {tool_name}"}
        logger.warning("Unknown tool requested: %s", tool_name)
        return {"tool_result": result}

    try:
        result = tool.invoke(tool_input)
        logger.debug("Tool %s executed successfully", tool_name)
        return {"tool_result": result}
    except Exception:
        logger.exception("Tool execution error for %s", tool_name)
        return {
            "tool_result": {
                "success": False,
                "error": "A system error occurred while executing the requested operation.",
            }
        }
