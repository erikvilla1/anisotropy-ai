/** The key the home page's opening (components/site/opening.tsx) is remembered under for the life of a tab. It is kept here,
 * in a module that is not a client one, because app/layout.tsx reads it on the server to write the script that marks such a
 * tab before the page is drawn: a value a server file imports from a "use client" file arrives as a reference to it, not as
 * the string, and the script then asks the browser for a key named "undefined". */
export const SEEN_KEY = "an-opening-seen";
