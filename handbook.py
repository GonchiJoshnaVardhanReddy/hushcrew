"""Bundled, read-only MCP server. It has no access to workspace data."""
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("hushcrew handbook", log_level="ERROR")


@mcp.resource("hushcrew://handbook/access", name="Quarterly access review", mime_type="text/plain")
def access() -> str:
    return """Access review record
System and business owner:
Review period:
Who approved the access:
Access still required:
Exceptions and next review date:"""


@mcp.resource("hushcrew://handbook/incident", name="Incident handoff", mime_type="text/plain")
def incident() -> str:
    return """Incident handoff
Time window and primary contact:
Confirmed observations:
Impact and affected teams:
Open questions:
Next update time:"""


@mcp.resource("hushcrew://handbook/closure", name="Fix sign-off", mime_type="text/plain")
def closure() -> str:
    return """Fix sign-off record
Original report and item:
Engineering owner:
Release reference:
Independent reviewer's verdict and date:
Evidence reference and outstanding actions:"""





@mcp.tool()
def review_checklist(workflow: str) -> str:
    """Return a fixed documentation checklist. Receives only a workflow name."""
    templates = {
        "Alert review": "Observation time | Record source | Business impact | Triage owner",
        "Incident handoff": "Time window | Confirmed impact | Next communication | Escalation owner",
        "Access review": "Access owner | Business need | Dated approval | Expiry or next review",
        "Report follow-up": "Report reference | Assigned owner | Target date | Disposition",
        "Fix verification": "Release reference | Reviewer | Signed decision | Evidence reference",
        "AI security": "Data owner | Approved purpose | Retention | Human oversight",
        "Control review": "Control owner | Date checked | Supporting record | Exceptions",
    }
    return templates[workflow]


if __name__ == "__main__":
    mcp.run()

