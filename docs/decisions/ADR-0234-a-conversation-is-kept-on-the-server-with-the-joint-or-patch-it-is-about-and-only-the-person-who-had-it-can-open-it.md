# ADR-0234: A conversation is kept on the server with the joint or patch it is about, and only the person who had it can open it

- Status: Proposed
- Date: 2026-12-23
- Decided by: Founder, 2026-12-23 ("Approve all five steps", his choice on the card for the chat-first workspace's build brief; this is its step 1) | Drafted by: Claude Code
- Related: [ADR-0062](ADR-0062-the-chat-becomes-a-workspace-product-a-solver-independent-project-three-columns-one-panel-per-step-the-assistant-beside-it.md), [ADR-0104](ADR-0104-behind-the-sign-in-a-run-a-job-its-files-and-a-coupon-are-their-owners-alone-a-stranger-is-answered-as-if-there-were-none-and-the-local-api-narrows-nothing.md), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md)
- Area: api, website, assistant, hosting

## Context

The workspace is to open on a conversation in which an engineer states a problem, gets the answer and moves to CAD or FEA with the same
values. Nothing of a talk lasts today: each page's chat lives in the page and a reload loses it. A browser holds one joint and one
patch (ADR-0135, ADR-0184), so a second conversation would write over the first, and neither opens on another computer. A coupon, a
laminate, a wing and a part are projects on the server already (ADR-0062 part 6, ADR-0122, ADR-0206), without what was said of them.

## Options considered

1. Keep the talk in the browser, one record a conversation. No server change, but a second computer has nothing and a cleared browser loses it.
2. Make the joint and the patch two more kinds of project, and put the talk inside every project's content. One table, but each save of a
   size writes the whole talk, each word said moves the project's date and its versions, and a talk that has no project yet has no place.
3. A table of conversations. One about a joint or a patch holds its values; one about a project has the project's id and leaves them to it.
4. As 3, with each message a row of its own. Finer saves, but a card changes as its plan runs, so rows would be rewritten anyway, and an
   order and a merge would have to be defined.

## Decision

Option 3.

- **One row a conversation** (`conversations`, migration 0039): what it is about, its name, and its content as the page states it: the
  entries said, oldest first, and a joint's or a patch's values. It is kept as the JSON written, keys in the page's order, because a
  page matches a plan to the joint it left by that text.
- **The owner is a project's owner**: the signed-in email behind Cloudflare Access, the actor locally. Anyone else is answered 404, the
  same as for an id that does not exist. The list says no word of the talk.
- **A project's conversation has the project's id**, so the address that opens one opens the other. It is refused on another's project,
  and a deleted project takes it along. The table names no foreign key, because a page saves the two at once and either may arrive first.
- **An older copy never writes over a newer one.** A save names the revision it was made on; when another open page has saved since, it is
  refused (409) and the page says so. Two copies are not merged: whose size would stand is the engineer's to say.
- **An entry keeps its words beside its card.** Each entry holds what it showed as plain blocks and, where the page can bring the card
  back, the card's own data, so an entry is readable on any page and after a card's form changes.
- **Deleting removes it.** Nothing of a deleted conversation is kept.
- **The model is not sent the talk.** A request to the model carries what it carried before: the new message, the current values and the
  last answer.

## Why (evidence)

- `api/tests/test_conversations.py`: two joints in two conversations keep their own values; a second account gets 404 on reading, saving
  and deleting, and an empty list; a stale page is refused; a save whose answer was lost can be sent again by the page that made it.
- The project store has kept coupons this way since migration 0007, and a talk is the same shape of thing: one object, one owner, last
  save stands.

## Consequences

- A joint and a patch open on another computer. The browser still keeps a copy, for a server with its records off and for an outage.
- Two people cannot share a conversation, as they cannot share a project.
- A talk is bounded: 2,000 entries and 2 MB. The page drops the oldest cards' data first and keeps their words.
- The hosted database holds what engineers typed. It was sent to the site before; now it stays until its owner deletes it.

## How we will know it was wrong

- People are often told that a conversation changed in another window: merge entries, option 4.
- Conversations reach the 2 MB limit in normal use: keep the entries in rows, option 4.
- Teams ask to open one another's conversations: sharing is decided for projects and conversations together.

## As built, 2026-12-23 (the bonded joint's and the patch repair's pages)

- `lib/conversation.ts` holds the rules: the copy this browser keeps, which conversation a page opens on, and `ConversationKeeper`, which saves
  1.5 s after the last change and at once when the page is left. `components/workspace/conversation.tsx` ties them to a page and
  `conversation-menu.tsx` draws the chat's head.
- A conversation begins when something is said or changed, never on the example alone.
- When another window saved since, the page stops saving and says so. What it held is set aside as a conversation of its own when it is
  opened again, named "(this browser's)", so nothing typed is lost.
- The server not answering, or keeping no records: the copy in the browser is used and sent when it answers again. A conversation the
  server says is not this person's is never shown from a browser's copy.
- Checked against the API run locally behind its sign-in check, two accounts and two browsers: `api/tests/two_accounts.py` with
  `CONVERSATIONS_LIVE=1` and `tests/browser/conversation.spec.ts`, 2 passed.

## Amendment 1, 2026-12-23 (a project's page keeps its talk under the project's id, and two copies of a talk alone are joined; not yet confirmed by the founder)

**Context.** The decision refuses a save on an older copy and merges nothing, because two sizes of one joint cannot both stand. A project's
conversation holds no values, and one project is often open in two windows, its FEA page and its CAD page.

**Decision.**
- The coupon's and the plate's, the laminate's, the wing's and the part's chats, their CAD pages and the FEA start keep their talk with
  the project they show (`ProjectTalk`). The project opened again, here or on another computer, opens with what was said.
- Two copies of such a talk are joined by entry: what the server has first, then what only this page has. Nothing said is lost and
  nothing is asked. A joint's or a patch's conversation is still refused and set aside.
- On these pages a message comes back as a message, and a plan or a staged request comes back with its buttons only while it waits for the
  engineer. Everything else comes back in the words it showed: its run and its results belong to the project, which has its own.
- What a page says of itself (a greeting, the question for the next row) is not kept.
- A wing asked about is kept as a project though none of its values was changed, so that its talk has a place.
- A part deleted takes its talk along, on the server and in the browser.

**Evidence.** `tests/conversation.test.ts` (two windows' words kept as one; what waits comes back); `tests/browser/conversation.spec.ts`
(a coupon, a laminate and a wing, and the wing's CAD page going on with the same talk).

## Amendment 2, 2026-12-23 (a conversation about no work yet is kept, and goes on as the conversation of the work it opens; step 2 of the chat-first workspace, "Approve all five steps")

**Context.** With ADR-0124 amendment 4 a talk begins before there is any work, and a message of it opens some.

**Options.** (1) Keep the opening talk as a conversation of its own beside the work's. Rejected: one talk would stand twice in the list, and
the work would open without what led to it. (2) Change the conversation's kind on the server. Rejected: a joint's and a patch's rows must hold
values and a project's must have the project's id, so a kind that changes breaks what the table is held to. (3) Hand the talk to the work's
conversation and delete the opening one once the work's holds it. Chosen.

**Decision.**
- The kind `chat` holds what was said and no values (migration 0040). A chat with values is refused, as a project's is.
- When a message opens some work, what was said before it is handed to the work's page through this tab, joined to that page's conversation
  in the order it was said, and the opening conversation is deleted only after the work's one is kept in this browser.
- A page opened without a conversation in its address starts a new chat; earlier ones are opened from the list.
- The list shows the account's conversations with those this browser has not sent yet, and follows what the open page keeps.
- Going back past migration 0040 is refused while any chat is kept, so that none is deleted by it.

**Evidence.** `tests/conversation.test.ts`, `tests/browser/opening.spec.ts` and `api/tests/test_conversations.py`.
