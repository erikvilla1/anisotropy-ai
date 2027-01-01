# ADR-0255: A place clicked on the model goes with the message, is found again by its size and position, and the plan is held to it

- Status: Proposed
- Date: 2026-12-30
- Decided by: Founder, 2026-12-30 ("So go ahead and start", on the plan to make a clicked place count) | Drafted by: Claude Code
- Related: [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (a sentence on a part, planned), [ADR-0172](ADR-0172-a-part-is-worked-on-a-page-of-its-own-its-step-file-held-in-the-pages-memory-each-wall-drawn-by-role-every-sentence-planned-in-the-chat-and-one-approval-that-sets-it-up-and-solves-it.md) (the part's page, and what a click picks there, amendment 13), [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) (a part's request worked as stages), `api/src/anisotropy_api/part_clicks.py`, `lib/part-clicks.ts`, `tests/assistant-questions/part-clicks.json`
- Area: assistant, api, website
- Index: The faces, edges, holes and corners an engineer clicks on a part's model go with the message, as tags in the message box; the server finds each again by its size and position as well as its number, writes it into the sentence where words point ("this edge"), shows it to the planner, and stops a plan that goes anywhere else; a click it cannot tell is asked about; the plan's card lights its places on the model before anything runs (proposed)

## Context

An engineer could click an edge on the part's model and read its size, but the click stayed on the page. "Pull this edge with 2 kN" reached the planner with nothing to say which edge, and a plan on another edge passed every check: on a flat plate with two holes, 4 of its 5 edge groups were accepted.

A place's number alone does not name it. Walls are numbered by their area, and in 4 of the design library's 16 parts two walls changed numbers when one size changed by 15 to 40 percent.

## Options considered

1. Send the number of the picked place, and trust the planner's model to use it. Smallest. A number can name another wall after a size changes, and nothing stops a plan that ignores it.
2. Show the clicks to the model as they are, and compare the plan's places with them. The model still reads "this" and "that one" itself, so the comparison cannot say which of two clicks a step should be on.
3. Write each place into the sentence in our code, where its words point, then compare the plan with the sentence. The pointing words are read by rules that ask when two readings are possible, and every later reader (the planner, the stages, the size change) has one plain sentence.
4. Always make the engineer choose from a list of places. Certain, and slower than typing the place by hand.

## Decision

Option 3.

**What the page sends.** Beside the sentence, `picks`: each place clicked, in order, as `{is, wall, id, size, centre_mm, at_mm}`, with the size and the position the part map gives and the point under the pointer. `since` says where a message's own words begin after an earlier one's it answers. A page that sends no `picks` is answered as before.

**Finding the place again.** The place of that number stands when its kind, size and centre are the click's. When they are not, one other wall's place with the same own number, size and centre is it. Anything else is asked about, never guessed.

**The words.** "This edge", "these two holes", "the other one", "here" and their like are written out as the place clicked ("edge E4 of W1"; a point on a face by its coordinates, to 0.1 mm). Two clicks for one word, or a word with no click, is a question, asked with no model.

**Holding the plan.** A step whose words name a clicked place goes on that place and no other, and a step whose words name none goes on what was clicked. A plan that does not is not shown: the planner is given the reasons once, and if its second plan is off the place too the engineer is asked. A place on a joint of two walls is the same place under either wall's number; two walls in one plane are not.

**Words and a click that disagree.** Neither is taken for the other. Words beside the pointing word that name another place ("this edge at x = 0" with the edge at x = 200 clicked) are asked about with no model. Where no word points at the click ("clamp the end at x = 0" with the other end clicked), a plan with no step on the click, or with a step on the click whose words say another place, is a question at once. It is not sent back to the planner: a second plan would follow one of the two in silence. What the map can settle is a coordinate, an id, a side of the part (left and right along x, top and bottom along y or z), a short or long edge, a small or large hole, and a name the file gives a wall.

**Clicks named by their order.** "The first", "the second one I clicked", "my last click", "click 2" and "the first two" are the places in the order clicked. Words may also choose among the clicks ("only the second of my clicks", "ignore the first"): the others are then left out, and the plan's card says it does nothing there. One face clicked at two spots apart is two places.

**One instruction on two places.** "Clamp this edge and the left end" is one instruction: a plan may do it in one step or in two that are alike, and it has to reach both places.

**A changed value.** "Change the force on this edge to 3 kN" keeps the way the one force already there points. The planner is shown what acts on each clicked place now. With no word of a change, or no such force, the direction is asked as before.

**What the engineer reads.** A question or a refusal names an edge group by its words ("the end at x = 0 mm"), never by the planner's own id. A planner's question about which place is meant also says what was clicked. Reasons written for the planner's second try are not shown: the engineer is asked what goes on each place clicked.

**The page.** A click is a tag in the message box; Shift and click adds another or takes it off. What was clicked is read out in the corner of the view, not beside the pointer, so it does not cover the next place. A plan waiting for approval says where each step goes and lights it on the model, and names a clicked place it does nothing at.

## Why (evidence)

- Each of the 205 places of the design library's 16 parts (35 faces, 153 edges, 17 holes) was clicked in turn, with no model asked: the plan on the place clicked passed in 393 of 393 tries, and the same plan on every other place was stopped in 7,932 of 7,932. The mark was written before the run.
- The first run missed twice: a force at a point clicked on one flange of the hat stringer was taken on its other flange, which lies in the same plane. The check of the wall was added for it (`test_a_point_clicked_on_a_face_is_not_taken_on_another_face_of_the_same_plane`).
- The same test on 82 parts we did not build with: 2,077 of 2,077 passed on their place, 64,422 of 64,422 stopped elsewhere.
- In both sets a force on a hole's bore was stopped by the setup's own rule and not by the click (224 and 1,424 of the tries counted above).
- 20 sentences with clicks, written and marked by someone else and not shown to the builder, were sent to the model on 2026-12-31. 18 were right and the mark failed: the words and the click named different places in one, and the plan followed the words with nothing said. In another, clicks named by their order were asked about for no reason. The three paragraphs on disagreement, order and ids were added after it.
- Those paragraphs, with no model asked: the words name one end of a part and the click is on an edge elsewhere, 559 pairs on the 16 parts and 1,186 on the 82. Every one was asked about, whether the plan followed the words or the click. Where the click was at the end the words name, 206 of 206 and 265 of 265 plans were kept. The two runs above gave the same counts again.
- 20 new sentences, written and marked the same way on 2027-01-01: none on a wrong place without asking, and 15 right where the mark needs 18, so it failed again. The faults were a question that did not mention the click, three needless questions, and two spots named by order that ended in a refusal in the checks' own words. The paragraphs on choosing, one instruction on two places and a changed value were added after it. The counts without a model, run again after them, are the same.
- How the model does with all of these rules on 20 new sentences is not measured yet.

## Consequences

A size change that moves the clicked place asks for the click again. A click on one of many places costs a tag's worth of room in the message box. Left and right are the part's own, along x, and not the view's: a part turned round on the screen can bring a question that was not needed. The reading of pointing words is in English, as the planner's other readings are. Finding a place from words alone ("the top edge of the web") and keeping a place's name after a change are not part of this.

## How we will know it was wrong

A plan approved on another place than the one clicked, or more than 2 of 20 sentences with clicks written by someone else read wrongly or asked about for no reason.
