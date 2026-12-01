/** The load-in moves (ADR-0070 amendments 1 and 14), for any element that carries `data-intro`:
 *
 *   data-intro="type"  the text is typed in as a person types it: one character at a time, in quick bursts a word long, one
 *                      line after the other from the first, running on from line to line;
 *   data-intro="rise"  each line of the text rises out from behind its own bottom edge (for a big heading);
 *   data-intro="fade"  the element fades in while it moves up 15% of its height (for an image or a block);
 *   data-intro-delay   milliseconds after the black starts to lift, to override the order below;
 *   data-intro-shift   on a fade: how far below its place the element starts, as a CSS length or a share of its own height
 *                      ("80%"), in place of 15%, for one that should be seen to come up;
 *   data-intro-caret   on a typed element that ends with a `.type-caret` (app/intro.css), the page's own blinking text
 *                      cursor: a copy of it stands at the end of whatever has been typed, on the line being typed or
 *                      taken away, as a text cursor does.
 *
 * Without a delay: a rise starts with the lift, a fade 100 ms later, and typing starts 250 ms after the lift, in document
 * order. The page's own text is never changed, moved or removed: it is only made transparent while a copy, absolutely placed
 * over it and hidden from assistive technology, plays the move, so nothing re-wraps and a screen reader reads the text once.
 * The copy goes when the move ends. Only elements in the viewport take part.
 *
 * Every move is a transform or opacity animation, which the browser keeps running while the page's scripts are busy; no
 * script runs between the start and the end. A typed line is seen through a window whose right edge steps from character to
 * character. (Until amendment 14 each new character was first shown as random letters and the lines came in together: a
 * move taken from another company's site, which the lead asked to be replaced with plain typing.) */

const EASE_OUT_EXPO = "cubic-bezier(0.19, 1, 0.22, 1)"; // Anduril's "easeOutExpo", as its stylesheet table gives it
const RISE_MS = 1500; // Anduril's page heading: 100% to its place in 1500 ms
const FADE_MS = 1500; // Anduril's image and text columns: 1500 ms
const FADE_SHIFT = "15%"; // Anduril's image starts 15% of its height low
const FADE_DELAY_MS = 100;
const RISE_STAGGER_MS = 100; // each rising line starts this long after the one above
// Typing (amendment 14). The pace is ours, chosen to read as a person typing quickly; no source.
const TYPE_DELAY_MS = 250; // the first character, after the black starts to lift: late enough to be seen through it
const TYPE_KEY_MS = 26; // a key's time on average
const TYPE_KEY_SPREAD = 0.22; // each key takes between 1 - this and 1 + this of the average, at random
const TYPE_WORD_PAUSE = 0.7; // and the first letter of a word this much of the average longer: words come in bursts
const TYPE_LINE_PAUSE_MS = 45; // at a line's end before the next line starts: the gap between two words, no more
const WHOLE_HOLD = 0.001; // the share of a typed line's time over which the whole line is held at the end (see typedLine)
// The way out (prepareOutro): the text is deleted from its end, the last line first, at the even pace of a held Backspace.
const DELETE_KEY_MS = 20;
const LEAVE_FADE_MS = 160;
const LEAVE_SPIN_DEG = -90; // the mark's quarter turn, anticlockwise
const LEAVE_SPIN_LEAD_MS = 350; // the mark starts first: the lines begin to go this long after it
const LEAVE_SPIN_EARLY_MS = 150; // and it is gone this long before the last character
const LEAVE_SPIN_ALONE_MS = 900; // the turn's length where there are no lines to go with it
const LEAVE_SPIN_EASE = "cubic-bezier(0.45, 0, 0.55, 1)"; // eases off the mark and into the stop

export type IntroRun = {
  /** Start the moves; call it in the frame the black starts to lift. */
  play: () => void;
  /** End now: remove every copy and show the page's own text. Safe to call twice. */
  finish: () => void;
  /** How long the moves take from play(), in ms. */
  totalMs: number;
};

type Kind = "type" | "rise" | "fade";
type Piece = { parent: Element; text: string };
type MeasuredLine = { pieces: Piece[]; first: DOMRect };
type Move = { element: HTMLElement; keyframes: Keyframe[]; options: KeyframeAnimationOptions };

/** Where a typed element's text cursor stands against the end of a line: `dx` right of the line's last character and `dy`
 * below the line's top, read from the page's own cursor at the end of the last line. */
type CaretPlace = { dx: number; dy: number };

/** The element's text as the browser has laid it out: one entry per line, each a list of runs of text with the inline element
 * that holds them, and the place of the line's first word. Null when the text keeps its own spaces (`white-space: pre…`) or
 * nothing is laid out. */
function measureLines(element: HTMLElement): MeasuredLine[] | null {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  const lines: MeasuredLine[] = [];
  let line: MeasuredLine | null = null;
  let gap = false; // white space since the last word
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    const parent = node.parentElement;
    if (!parent) continue;
    if (getComputedStyle(parent).whiteSpace.startsWith("pre")) return null;
    const words = /\S+/g;
    let end = 0;
    for (let match = words.exec(node.data); match; match = words.exec(node.data)) {
      if (match.index > end) gap = true;
      end = match.index + match[0].length;
      range.setStart(node, match.index);
      range.setEnd(node, end);
      const rect = range.getClientRects()[0];
      if (!rect || (rect.width === 0 && rect.height === 0)) continue;
      const middle = (rect.top + rect.bottom) / 2;
      if (!line || middle < line.first.top || middle > line.first.bottom) {
        line = { pieces: [], first: rect };
        lines.push(line);
        gap = false;
      }
      const lead = gap && line.pieces.length ? " " : "";
      const last = line.pieces[line.pieces.length - 1];
      if (last && last.parent === parent) last.text += lead + match[0];
      else line.pieces.push({ parent, text: lead + match[0] });
      gap = false;
    }
    if (end < node.data.length) gap = true;
  }
  return lines.length ? lines : null;
}

function span(className: string) {
  const element = document.createElement("span");
  element.className = className;
  return element;
}

/** The copy that plays the move: one block per measured line, placed exactly on the page's own line. */
function buildOverlay(element: HTMLElement, kind: "type" | "rise", lines: MeasuredLine[]) {
  const style = getComputedStyle(element);
  const overlay = span("intro-overlay");
  overlay.setAttribute("aria-hidden", "true");
  overlay.setAttribute("inert", "");
  overlay.dataset.kind = kind;
  overlay.style.setProperty("--intro-ink", style.color);
  overlay.style.setProperty("--intro-pad", `${Math.ceil(parseFloat(style.fontSize) * 0.35)}px`);
  if (style.textShadow && style.textShadow !== "none") overlay.style.textShadow = style.textShadow;
  const rows = lines.map((line) => {
    const row = span("intro-line");
    const text = span("intro-line-in");
    if (kind === "rise") {
      // The box a rising line comes out of: it cuts off what is below it.
      const mask = span("intro-win");
      mask.append(text);
      row.append(mask);
    } else row.append(text);
    for (const piece of line.pieces) {
      // The inline elements between the text and the tagged element (a link, emphasis), copied without their children.
      const chain: Element[] = [];
      for (let up: Element | null = piece.parent; up && up !== element; up = up.parentElement) chain.unshift(up);
      let host: HTMLElement = text;
      for (const original of chain) {
        const copy = original.cloneNode(false) as HTMLElement;
        for (const name of ["id", "data-intro", "data-intro-delay", "data-intro-run"]) copy.removeAttribute(name);
        host.append(copy);
        host = copy;
      }
      host.append(piece.text);
    }
    overlay.append(row);
    return { row, text, first: line.first };
  });
  element.append(overlay);
  element.setAttribute("data-intro-run", style.position === "static" ? "text" : "text-own");
  // Each block starts where the flow puts it; move it onto the page's own line, whatever the alignment or indent.
  const range = document.createRange();
  for (const line of rows) {
    const first = document.createTreeWalker(line.text, NodeFilter.SHOW_TEXT).nextNode() as Text | null;
    if (!first) continue;
    range.setStart(first, 0);
    range.setEnd(first, Math.min(1, first.data.length));
    const mine = range.getClientRects()[0];
    if (!mine) continue;
    line.row.style.left = `${line.first.left - mine.left}px`;
    line.row.style.top = `${line.first.top - mine.top}px`;
  }
  return { overlay, rows };
}

/** Where the text cursor of an element that asks for one (`data-intro-caret`) stands: read from the page's own `.type-caret`
 * after its last word, against the copy's last line. Null when the element has none. */
function caretPlace(element: HTMLElement, rows: { row: HTMLElement; text: HTMLElement }[]): CaretPlace | null {
  const own = element.hasAttribute("data-intro-caret") ? element.querySelector<HTMLElement>(":scope > .type-caret") : null;
  const last = rows[rows.length - 1];
  if (!own || !last) return null;
  const range = document.createRange();
  range.selectNodeContents(last.text);
  const at = own.getBoundingClientRect();
  return { dx: at.left - range.getBoundingClientRect().right, dy: at.top - last.row.getBoundingClientRect().top };
}

/** Sets a typed line up behind its window and returns its animations, which start `start` ms after play().
 *
 *   row
 *     window > the line's text
 *     the text cursor, where the element has one
 *
 * The window is a box as wide as the line that cuts off what overflows it and slides so its right edge sits on a character
 * boundary; the text slides back by as much and so stays still on the page. The edge steps one character at a time. Typed,
 * each key takes a slightly different time and a word's first letter a little longer, as a person's typing does; `leaving`,
 * the same steps run backwards at an even pace, so the line is deleted from its end.
 *
 * The cursor stands at the edge. It shows from the line's start for `shownMs` (its own time, and the stop before the next
 * line where there is one); `rests` says whether it also shows before its line starts and after it ends, for the first line
 * to move and the last. */
function typedLine(
  row: HTMLElement, text: HTMLElement, start: number, leaving: boolean,
  caret: (CaretPlace & { extraMs: number; rests: FillMode }) | null,
): { moves: Move[]; end: number } | null {
  const box = row.getBoundingClientRect();
  // The row, and so the window, is a whole number of pixels wide and a little wider than the text: an edge at `full` shows
  // the whole line, and every other edge is a whole pixel too, so the text stays sharp.
  const full = Math.ceil(box.width) + 1;
  row.style.width = `${full}px`;
  const range = document.createRange();
  const walker = document.createTreeWalker(text, NodeFilter.SHOW_TEXT);
  const cells: { char: string; left: number; right: number }[] = [];
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    let at = 0;
    for (const char of node.data) {
      range.setStart(node, at);
      range.setEnd(node, at + char.length);
      at += char.length;
      const rect = range.getClientRects()[0];
      if (rect) cells.push({ char, left: rect.left - box.left, right: rect.right - box.left });
    }
  }
  const count = cells.length;
  if (!count) return null;

  const shown = span("intro-win");
  shown.append(text);
  row.append(shown);

  // How long each key takes, as a share of the average: even when deleting; uneven when typing, and longer into a new word.
  const keys = cells.map((cell, index) =>
    leaving ? 1 : 1 + (Math.random() * 2 - 1) * TYPE_KEY_SPREAD + (index > 0 && cells[index - 1].char.trim() === "" ? TYPE_WORD_PAUSE : 0));
  const sum = keys.reduce((total, key) => total + key, 0);
  // When each step is taken, as a share of the line's time: the first character shows at once, the last at the end.
  const when = [0];
  for (const key of keys) when.push(when[when.length - 1] + key / sum);
  // The edge after each step: nothing, then the right side of each character in turn.
  const edges = [0, ...cells.map((cell, index) => (index === count - 1 ? full : Math.round(cell.right)))];
  // The whole line is held over a last sliver of the time. A line that leaves waits its turn at that end of the keyframes,
  // and while an animation waits, the browser reads a stepped keyframe from the side before its jump: without the sliver
  // every waiting line showed one character short.
  const steps = (value: (edge: number) => number): Keyframe[] => [
    ...edges.map((edge, index) => ({
      offset: Math.min(when[index], 1) * (1 - WHOLE_HOLD),
      transform: `translateX(${value(edge)}px)`,
      easing: index < count ? "steps(1, end)" : "linear",
    })),
    { offset: 1, transform: `translateX(${value(full)}px)` },
  ];
  const duration = sum * (leaving ? DELETE_KEY_MS : TYPE_KEY_MS);
  const timing: KeyframeAnimationOptions = { duration, delay: start, fill: "both", direction: leaving ? "reverse" : "normal" };
  const moves: Move[] = [
    { element: shown, keyframes: steps((edge) => edge - full), options: timing },
    { element: text, keyframes: steps((edge) => full - edge), options: timing },
  ];
  if (caret) {
    // The copy's cursor: drawn as the page's own is, and at the line's end placed as the page's own is. It steps with the
    // window's edge, which is the end of what has been typed.
    const rest = cells[count - 1].right + caret.dx;
    const rider = span("type-caret intro-caret");
    rider.style.left = `${rest}px`;
    rider.style.top = `${caret.dy}px`;
    row.append(rider);
    moves.push(
      { element: rider, keyframes: steps((edge) => (edge === full ? 0 : edge - rest)), options: timing },
      { element: rider, keyframes: [{ opacity: 1 }, { opacity: 1 }], options: { duration: duration + caret.extraMs, delay: start, fill: caret.rests } },
    );
  }
  return { moves, end: start + duration };
}

/** Get every tagged element in the viewport ready, hidden in its starting state. Call it while the black covers the page, then
 * `play()` as the black lifts. Null when there is nothing to move or the visitor asked for reduced motion. */
export function prepareIntro(root: ParentNode = document): IntroRun | null {
  if (typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return null;
  const overlays: HTMLElement[] = [];
  const marked: HTMLElement[] = [];
  const moves: Move[] = [];
  let typeAt = TYPE_DELAY_MS; // when the next typed line starts: they follow one another
  let totalMs = 0;

  for (const element of Array.from(root.querySelectorAll<HTMLElement>("[data-intro]"))) {
    const kind = element.dataset.intro as Kind;
    if (kind !== "type" && kind !== "rise" && kind !== "fade") continue;
    if (element.hasAttribute("data-intro-run") || element.closest(".intro-overlay")) continue;
    const box = element.getBoundingClientRect();
    const onScreen = box.width > 0 && box.height > 0 && box.bottom > 0 && box.top < window.innerHeight && box.right > 0 && box.left < window.innerWidth;
    if (!onScreen) continue;
    const asked = Number(element.dataset.introDelay);
    const delay = element.dataset.introDelay !== undefined && Number.isFinite(asked) && asked >= 0 ? asked : null;
    const lines = kind === "fade" ? null : measureLines(element);
    if (!lines) {
      // A block, an image, or text that cannot be measured: the whole element fades up.
      element.setAttribute("data-intro-run", "fade");
      marked.push(element);
      const start = delay ?? FADE_DELAY_MS;
      const asked = element.dataset.introShift?.trim() ?? "";
      const shift = /^\d+(\.\d+)?(px|%|em|rem|vh|vw)$/.test(asked) ? asked : FADE_SHIFT;
      moves.push({
        element,
        keyframes: [
          { opacity: 0, transform: `translateY(${shift})` },
          { opacity: 1, transform: "translateY(0)" },
        ],
        options: { duration: FADE_MS, delay: start, easing: EASE_OUT_EXPO, fill: "both" },
      });
      totalMs = Math.max(totalMs, start + FADE_MS);
      continue;
    }
    const built = buildOverlay(element, kind as "type" | "rise", lines);
    overlays.push(built.overlay);
    marked.push(element);
    const place = kind === "type" ? caretPlace(element, built.rows) : null;
    if (kind === "type" && delay !== null) typeAt = delay;
    built.rows.forEach((line, index) => {
      if (kind === "rise") {
        const start = (delay ?? 0) + index * RISE_STAGGER_MS;
        moves.push({
          element: line.text,
          keyframes: [{ transform: "translateY(125%)" }, { transform: "translateY(0)" }],
          options: { duration: RISE_MS, delay: start, easing: EASE_OUT_EXPO, fill: "both" },
        });
        totalMs = Math.max(totalMs, start + RISE_MS);
        return;
      }
      // The cursor waits at the first line's start before the typing begins, stands at each line's end through the stop
      // before the next, and stays at the last line's end until the copy goes and the page's own takes its place.
      const last = index === built.rows.length - 1;
      const rests: FillMode = last ? (index === 0 ? "both" : "forwards") : index === 0 ? "backwards" : "none";
      const typed = typedLine(line.row, line.text, typeAt, false, place ? { ...place, extraMs: last ? 0 : TYPE_LINE_PAUSE_MS, rests } : null);
      if (!typed) return;
      moves.push(...typed.moves);
      totalMs = Math.max(totalMs, typed.end);
      typeAt = typed.end + TYPE_LINE_PAUSE_MS;
    });
    built.overlay.setAttribute("data-armed", "");
  }
  if (!marked.length) return null;

  const animations: Animation[] = [];
  let timer = 0;
  let finished = false;
  const width = window.innerWidth;
  // The copies were measured at this width; a change of width ends the moves rather than leaving them misplaced.
  const onResize = () => {
    if (window.innerWidth !== width) finish();
  };

  function finish() {
    if (finished) return;
    finished = true;
    window.clearTimeout(timer);
    window.removeEventListener("resize", onResize);
    for (const element of marked) element.removeAttribute("data-intro-run");
    for (const overlay of overlays) overlay.remove();
    for (const animation of animations) animation.cancel();
  }

  function play() {
    if (finished || animations.length) return;
    for (const move of moves) animations.push(move.element.animate(move.keyframes, move.options));
    window.addEventListener("resize", onResize);
    timer = window.setTimeout(finish, totalMs + 60);
  }

  return { play, finish, totalMs };
}

/** The way out, for elements that carry `data-outro`:
 *
 *   data-outro="type"  the text is deleted as a held Backspace deletes it: one character at a time from its end, the last
 *                      line first, then the one above;
 *   data-outro="fade"  the element fades out, after the lines have gone;
 *   data-outro-at      on a fade: "start" has it go as the first line begins to go, not after the last, for a rule or a
 *                      mark that belongs to a line of text and should not be left standing once that line has gone;
 *   data-outro="spin"  the element makes a quarter turn anticlockwise about its middle and fades. It is the first to move:
 *                      the lines begin to go a moment after it, and it is gone a moment before the last of them.
 *
 * It uses the load-in's copies and windows, run backwards at an even pace. When it ends, each element carries `data-outro-done`, which the
 * stylesheet turns invisible; its text stays in the page for a screen reader. Null when there is nothing on screen to take
 * away or the visitor asked for reduced motion. `play()` starts it at once. */
export function prepareOutro(root: ParentNode = document): IntroRun | null {
  if (typeof window === "undefined" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return null;
  const overlays: HTMLElement[] = [];
  const marked: HTMLElement[] = [];
  const fading: HTMLElement[] = [];
  const moves: Move[] = [];
  let totalMs = 0;

  const leaving = Array.from(root.querySelectorAll<HTMLElement>("[data-outro]")).filter((element) => {
    if (element.hasAttribute("data-intro-run") || element.hasAttribute("data-outro-done") || element.closest(".intro-overlay")) return false;
    const box = element.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && box.bottom > 0 && box.top < window.innerHeight;
  });
  // A mark that turns starts first, so the lines wait for it.
  const lead = leaving.some((element) => element.dataset.outro === "spin") ? LEAVE_SPIN_LEAD_MS : 0;
  const typing: { row: HTMLElement; text: HTMLElement; place: CaretPlace | null; last: boolean }[] = [];
  for (const element of leaving) {
    const measured = element.dataset.outro === "type" ? measureLines(element) : null;
    if (!measured) {
      fading.push(element);
      continue;
    }
    const built = buildOverlay(element, "type", measured);
    overlays.push(built.overlay);
    marked.push(element);
    const place = caretPlace(element, built.rows);
    built.rows.forEach((line, index) => typing.push({ ...line, place, last: index === built.rows.length - 1 }));
  }
  // Deleted from the end: the last line of the last element first, each line starting as the one under it is gone. The cursor
  // stands at the end of the last line until the deleting starts, and on each line only while it is deleted.
  let deleteAt = lead;
  for (const line of typing.reverse()) {
    const typed = typedLine(line.row, line.text, deleteAt, true, line.place ? { ...line.place, extraMs: 0, rests: line.last ? "backwards" : "none" } : null);
    if (!typed) continue;
    moves.push(...typed.moves);
    totalMs = Math.max(totalMs, typed.end);
    deleteAt = typed.end;
  }
  const linesMs = totalMs;
  for (const element of fading) {
    if (element.dataset.outro === "spin") {
      // A quarter turn, anticlockwise, that eases in and out and fades over its last part. It begins at once, before any
      // line, and ends a little before the last character goes.
      const duration = linesMs > 0 ? Math.max(LEAVE_SPIN_LEAD_MS, linesMs - LEAVE_SPIN_EARLY_MS) : LEAVE_SPIN_ALONE_MS;
      moves.push({
        element,
        keyframes: [
          { transform: "rotate(0deg)", opacity: 1, offset: 0 },
          { opacity: 1, offset: 0.7 },
          { transform: `rotate(${LEAVE_SPIN_DEG}deg)`, opacity: 0, offset: 1 },
        ],
        options: { duration, easing: LEAVE_SPIN_EASE, fill: "both" },
      });
      totalMs = Math.max(totalMs, duration);
    } else {
      // After the lines, or with the first of them where the element asks for it (`data-outro-at="start"`).
      const delay = element.dataset.outroAt === "start" ? lead : linesMs;
      moves.push({ element, keyframes: [{ opacity: 1 }, { opacity: 0 }], options: { duration: LEAVE_FADE_MS, delay, fill: "both" } });
      totalMs = Math.max(totalMs, delay + LEAVE_FADE_MS);
    }
    marked.push(element);
  }
  if (!marked.length) return null;

  const animations: Animation[] = [];
  let timer = 0;
  let finished = false;

  function finish() {
    if (finished) return;
    finished = true;
    window.clearTimeout(timer);
    // Invisible first, so the page's own text is never seen between the copy's going and the mark's.
    for (const element of marked) element.setAttribute("data-outro-done", "");
    for (const element of marked) element.removeAttribute("data-intro-run");
    for (const overlay of overlays) overlay.remove();
    for (const animation of animations) animation.cancel();
  }

  function play() {
    if (finished || animations.length) return;
    for (const move of moves) animations.push(move.element.animate(move.keyframes, move.options));
    timer = window.setTimeout(finish, totalMs + 60);
  }

  return { play, finish, totalMs };
}
