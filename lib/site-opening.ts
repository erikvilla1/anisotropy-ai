/** The mark on the document that says the home page's opening (components/site/loader.tsx) has played since the document
 * was loaded: app/site.css shows the page at once under it. The opening sets it once it has played; a load, or a refresh,
 * starts a document without it, so the opening plays again. A browser test sets it itself where the opening is not what
 * is being tested (tests/browser/site.ts). */
export const SEEN_MARK = "data-an-seen";
/** How long after the page is there the mark is set, in ms: the opening (2.8 s) and then the last of the first window's
 * entrances, which wait 2.1 s for it and are done by 4.2 s (app/site.css, `--an-open`). */
export const PLAYED_AFTER = 4800;
