"""The tool list's `verification` group (ADR-0221): the Verification agent's tools, each defined once. Both only read: a verification
changes nothing in a model, and every number in it is the engineer's own, read from their words, or the solve's.

- `propose_rule` reads a sentence that states what a part's result should read into a pass rule (`POST /v1/part-verifications`): each
  target by the value and place it names, its value and tolerance as the sentence states them, and the lines the engineer confirms
  before anything is compared.
- `check_round` works one round of a confirmed rule on a part's result (`POST /v1/part-verifications/rounds`): the comparison, the
  causes of a gap checked in a fixed order, and the one step or question the round offers.

Offered by no door: no planner plans a verification, and the MCP server does not show it. The orchestrator gives the agent a stage of
its own on a part (`orchestrator.READS`, `CONFIRMS`; ADR-0221 amendment 1), which proposes the rule, waits for the engineer's yes and
keeps each round. A verification reads a part today (`verification.RESULT_SCHEMA`).
"""

from __future__ import annotations

from ..tool_list import Route, Tool

JOB = {"type": "string", "description": "The id of a done solve of the part, yours"}
MAP = {"type": "object", "description": "The part map that solve was given, unchanged"}
SETUP = {"type": "object", "description": "The setup that solve was given, unchanged"}

TOOLS: tuple[Tool, ...] = (
    Tool(group="verification", name="propose_rule", kind="reads", fits=("part",), doors=(),
         words="The pass rule for a target the engineer states for a part's result (a test's value, a hand calculation's, a reference's): "
               "which value of the result each target means and where, the target and its tolerance as stated, and the lines the "
               "engineer confirms before anything is compared; a tolerance not stated is proposed and said to be; nothing in the model "
               "changes.",
         input={"type": "object", "properties": {"ask": {"type": "string", "description": "The engineer's sentence, with the target"},
                                                 "job_id": JOB, "part_map": MAP, "setup": SETUP},
                "required": ["ask", "job_id", "part_map", "setup"]},
         route=Route(method="POST", path="/v1/part-verifications", body={key: {"from": key} for key in ("ask", "job_id", "part_map", "setup")})),
    Tool(group="verification", name="check_round", kind="reads", fits=("part",), doors=(),
         words="One round of a confirmed pass rule on a part's result: each line compared, the causes of a gap checked in a fixed order "
               "(units, direction, where the value is read, material, layup, supports, loads, mesh, the kind of model, a second "
               "solver), and the one question or step the round offers, or that the rule is matched or cannot be matched; nothing in "
               "the model changes.",
         input={"type": "object", "properties": {"rule": {"type": "object", "description": "The pass rule as it was proposed, confirmed"},
                                                 "job_id": JOB, "part_map": MAP, "setup": SETUP,
                                                 "earlier": {"type": "array", "description": "The rounds before this one, in order"}},
                "required": ["rule", "job_id", "part_map", "setup"]},
         route=Route(method="POST", path="/v1/part-verifications/rounds",
                     body={key: {"from": key} for key in ("rule", "job_id", "part_map", "setup", "earlier")})),
)
