"""The tool list's `report` group (ADR-0192): the Report agent's tools, each defined once. Both only read: a report changes nothing in a
model, and every number in it is read from the project's runs.

- `write_report` writes the report of a kept project as it stands (`POST /v1/projects/{project_id}/reports`): the record of its runs,
  the agent's words checked against it, and the report kept. A stage of the Report agent runs it (slice 4b); the page's Report row
  will (slice 4d). Offered by no door yet: no planner plans a report, and the MCP server does not show it.
- `read_report` reads a report kept earlier (`GET /v1/projects/{project_id}/reports/{report_id}`).

A report is written for a wing, a coupon and a plate project (`report.KINDS`; a coupon and a plate since ADR-0192 amendment 2).
"""

from __future__ import annotations

from ..tool_list import Route, Tool

PROJECT = {"type": "string", "description": "The id of a kept project of yours"}
REPORT = {"type": "string", "description": "The id of a report of that project"}

TOOLS: tuple[Tool, ...] = (
    Tool(group="report", name="write_report", kind="reads", fits=("wing", "coupon", "plate"), doors=(),
         words="The report of how a project's model was analysed, written from the project's runs in five sections (the problem, how it "
               "was analysed, the results, the checks, the limits): every number read from those runs, each equation from the theory "
               "pages, the verdict as the analysis gives it; nothing in the model changes.",
         input={"type": "object", "properties": {"project_id": PROJECT}, "required": ["project_id"]},
         route=Route(method="POST", path="/v1/projects/{project_id}/reports", body={})),
    Tool(group="report", name="read_report", kind="reads", fits=("wing", "coupon", "plate"), doors=(),
         words="A report of a project written earlier, as it was kept: its sections, the record it was written from, and who wrote it.",
         input={"type": "object", "properties": {"project_id": PROJECT, "report_id": REPORT}, "required": ["project_id", "report_id"]},
         route=Route(method="GET", path="/v1/projects/{project_id}/reports/{report_id}", body={})),
)
