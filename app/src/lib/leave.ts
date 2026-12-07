/** Leaving a view that holds unsaved work. The admin is hash-routed, so a nav click unmounts
 *  the view; `beforeunload` only covers closing the tab. */
export const UNSAVED_HIGHLIGHTS = "You have unsaved Event highlights. Leave without saving?"

/** guard: null when nothing is unsaved; otherwise asks the person and returns true to leave. */
export function decideLeave(from: string, to: string, guard: (() => boolean) | null): "go" | "stay" {
  if (!guard || from === to) return "go"
  return guard() ? "go" : "stay"
}
