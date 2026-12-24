/** Said to the open page when this browser keeps something of the person's work, a project or a conversation, so that its list follows. */
export const WORK_KEPT = "anisotropy:work-kept";
export function workKept(): void {
  if (typeof window !== "undefined") window.dispatchEvent?.(new Event(WORK_KEPT));
}

/** The conversations this page let go, for the list: one the server is still being asked to delete is listed no more. */
export const letGo = new Set<string>();
export function conversationGone(id: string): void {
  letGo.add(id);
  workKept();
}
