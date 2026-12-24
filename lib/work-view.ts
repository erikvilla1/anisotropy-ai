/**
 * How the workspace shows one piece of work (ADR-0124 amendment 4): as the conversation about it, in CAD or in FEA. The conversation is a
 * view of the work's own page, named in its address (`?view=chat`), so a reload, a link and the browser's Back keep it; the page without
 * it shows the model. The screen changes only when the engineer asks, by words or by a button.
 */

export const VIEW_PARAM = "view";

/** The address of a page as its conversation. */
export function asChat(href: string): string {
  const [path, query = ""] = href.split("?");
  const params = new URLSearchParams(query);
  params.set(VIEW_PARAM, "chat");
  return `${path}?${params}`;
}

/** Whether an address's query shows the conversation. */
export function showsChat(search: string): boolean {
  return new URLSearchParams(search).get(VIEW_PARAM) === "chat";
}

/** The address of a page that goes on in the view the engineer is in: opened by the work itself (a draft applied, a stage's next page),
 * never by a wish to see CAD or FEA. */
export function inThisView(href: string, search: string): string {
  return showsChat(search) ? asChat(href) : href;
}

/** The view a message asks for and nothing else ("show me in CAD", "open the 3D model", "back to the chat"), or null: one that says anything
 * more is read as any other message, so no value in it is passed over. */
export function viewAsked(message: string): "cad" | "fea" | "chat" | null {
  const text = message.trim().toLowerCase().replace(/[.!?]+$/, "").replace(/^(?:ok(?:ay)?|now|please|then|and)[, ]+/, "").replace(/^(?:can|could) (?:you|u|i|we) (?:please )?/, "").replace(/[, ]+(?:please|now)$/, "");
  const asks = "(?:show|open|see|view|draw|take|bring|go|switch|move|look at)", it = "(?: me| us)?(?: (?:it|this|that|the (?:joint|repair|patch|model|shape)|this (?:joint|repair|patch|model|shape)))?";
  const to = new RegExp(`^${asks}${it}(?: (?:in|to|into|on|over to|back to))?(?: the)? (cad|fea|chat)(?: (?:view|page|workspace))?$`).exec(text);
  if (to) return to[1] as "cad" | "fea" | "chat";
  return /^(?:back|just) (?:to )?(?:the )?chat$/.test(text) ? "chat" : /^(?:show|open|see)(?: me)? the (?:3d|solid|finite element) model$/.test(text) ? "fea" : null;
}

/** What the engineer asked to see, said to the open page by a button of its chat ("Show me on the model"). */
export const SHOW_MODEL = "anisotropy:show-model";

/** Shows the model where the page shows its conversation: for a button of the chat that opens something of the model. */
export const showModel = (): void => { window.dispatchEvent(new Event(SHOW_MODEL)); };
/** The conversation alone, asked for in words beside the model. */
export const SHOW_CHAT = "anisotropy:show-chat";
export const showChat = (): void => { window.dispatchEvent(new Event(SHOW_CHAT)); };

/** The views of a page's work: `here`, the one this page draws, and the address of the other where the work has it. `current` is the
 * work's id in the list of earlier ones; the address of the service fills that list. */
export type WorkViews = { here: "cad" | "fea" | "both" | "laminate"; cad?: string; fea?: string; current: string | null; apiBaseUrl: string };
