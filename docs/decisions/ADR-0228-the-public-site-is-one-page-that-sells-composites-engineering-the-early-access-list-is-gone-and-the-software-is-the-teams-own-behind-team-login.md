# ADR-0228: The public site is one page that sells composites engineering, the early-access list is gone, and the software is the team's own behind "Team login"

- Status: Proposed
- Date: 2026-12-12
- Decided by: not yet decided by the founder. Asked for by Kai Saucedo, 2026-12-11 ("cancel the email sign up and early access list. we're not doing that anymore. so just land on anisotropy.dev"; "we're simply gonna be a consulting composites company"; "the software will be internal and proprietary"; "rename it to like team login"; "We dont need the resources anymore either so we can hide it"; "everyones been mocking it for how similar it looks to anduril and physicsx") | Drafted by: Claude Code
- Related: [ADR-0145](ADR-0145-a-public-early-access-page-that-collects-emails-in-front-of-the-invite-only-site-with-access-still-guarding-everything-else.md), [ADR-0077](ADR-0077-the-home-hero-follows-physicsx-the-material-photo-full-bleed-a-twelve-column-grid-the-3d-stack-in-a-lens-and-the-header-over-it.md), [ADR-0058](ADR-0058-one-name-anisotropy-five-service-pages-under-a-services-menu-the-calculator-on-the-home-page-and-a-contact-page.md), `lib/site-content.ts`, `lib/site-media.ts`, `lib/site-nav.ts`, `app/site.css`, `components/site/`, `components/site-shell.tsx`, `app/page.tsx`, `app/early-access/page.tsx`, `worker/index.ts`, `wrangler.jsonc`, `docs/walkthroughs/public-site.md`
- Area: website, hosting

## Context

The company changed what it sells. Until now the site sold software: a laminate calculator, coupon finite element analysis and a workspace, with an early-access page that collected emails in front of an invite-only site (ADR-0145). As of 2026-12-11 the company sells engineering work on composite structures (step-patch repair, wing and structural repair, nondestructive evaluation; the list is not final), and the software is the team's own tool.

The site therefore had three problems. It asked visitors to join a list for a product that is no longer offered. Its pages (five service pages for software services, an industries page, an about page, the Resources libraries, a product demo on the home page) described the wrong business. And its look followed PhysicsX on purpose (ADR-0077) and was close to Anduril's, which people outside the team had noticed.

The team has no licensed photography or film. Kai made a set of generated studio renders and loops for the site on 2026-12-12 (Nano Banana Pro through Higgsfield, in a separate thread of the project).

The hosted site is behind Cloudflare Access, and a redirect rule sends a visitor without a session to `/early-access` (docs/walkthroughs/early-access.md). Only `/early-access`, `/_next`, `/assets/brand` and `/favicon.ico` are let through. Changing that needs the Cloudflare dashboard, which the pull request cannot do.

## Options considered

1. Keep the pages and restyle them. Rejected: the words would still sell software, and each page past the first needs its own way through Access.
2. A new site of several pages (about, one page per service, industries, contact). Rejected for now: the services are not final, so the pages would be thin; a client reads one page; and every page added is one more path to open in Cloudflare.
3. One page of eight sections, with everything a client needs to decide whether to write to us. Chosen.

For the look:

1. A full-bleed film behind the headline. Rejected: it is the pattern the site is being compared to, and there is no film.
2. Drawings only, made by code. Considered and built first: an engineering drawing on black is the company's own subject and nobody else's look. On its own it lacks the weight of a real object.
3. Drawings as the language of the page, with a few generated renders shown as specimens (an aircraft, a satellite, a rocket's fins, carbon fiber), each beside the drawing that explains it. Chosen.

For the rollout:

1. Show the new page only after Cloudflare is changed. Rejected: the code and the dashboard would have to change in the same hour, and until then visitors would get the old list form.
2. Make `/early-access` the same page. Chosen: the rule that is already on then shows the new site from the first deploy, and nothing in Cloudflare has to change for a visitor to see it.

For the old pages: `/about`, `/services` and its five pages and `/industries` were never public (Access stood in front of them), so they are deleted and not redirected. `/contact` is kept as a pass to `/#contact` because the team has used it in messages.

## Decision

- The public site is one page, `/`, in eight sections: the statement, the problem, services, a step-patch repair from start to finish, industries, approach, team, contact. Every word of it is in `lib/site-content.ts`, so a service or an industry is added by editing one file.
- The page is drawn as an engineering sheet on black, in the logo's green and blue, with Inter for words and Geist Mono for labels. The eight sections are the eight plies of a symmetric layup, [0/+45/90/−45]s, shown in a rail at the left. Each visual is a numbered figure.
- The early-access list is removed: the form, the Worker's `/early-access/join` and the page's own look. `/early-access` renders the home page.
- The software is not offered. The header's "Workspace" is "Team login", which leads to `/login` and from there to the workspace. The Resources pages (`/library`, `/sources`, `/calculator`, `/data`) stay where they are for the team and are linked from nowhere on the public page.
- The contact form writes an email in the visitor's own email app, as before (ADR-0058); nothing is sent from the page.
- No number, client name or claim of performance appears on the page (docs/brain/voice.md).

## As built (2026-12-12)

- `components/site/home.tsx` is the page. `components/site/hero.tsx` and `micrograph.ts` draw Fig. 01, a laminate in section, in WebGL: it is inspected, analyzed, repaired and proved in a loop, and follows the pointer. `components/site/repair-sequence.tsx` and `figures/step-patch-sequence.tsx` draw one stepped repair in section, played by the scroll. `figures/service-figures.tsx` draws the plan of a stepped repair, a wing box and an ultrasonic scan. `components/site/industries.tsx` shows each industry twice: a render, and our drawing of its composite parts (`figures/industry-figures.tsx`).
- The renders and their loops are generated pictures, not photographs of real hardware. They show no real aircraft, spacecraft or customer part, and the footer says so. The stills are in `public/assets/site/`, converted to WebP, and the loops beside them as MP4 (the largest 2.0 MB). A loop is fetched and played only while it is in the window, and a visitor who asks for reduced motion keeps the still (`components/site/loop-video.tsx`).
- Every picture and loop is imported, so the build serves it from `/_next/static/media`, which Access already lets through (`lib/site-media.ts`).
- `components/site/pass-to-home.tsx`: on `/early-access` the page asks for `/` without following redirects. If `/` answers, the browser goes there. If not, the visitor stays and only the address shown becomes `/`, so they read `anisotropy.dev`.
- Header and footer: `components/site-shell.tsx`, drawn by `app/site.css`. The pages kept from before get the same header on a solid ground. The workspace's own header is unchanged.
- Removed: `app/about`, `app/services`, `app/industries`, the early-access styles and form, `worker/early-access.ts` and its route, `/early-access/join` in `wrangler.jsonc`.
- Differences from the plan: the home page's old parts (`components/home/`, `components/services/`, `lib/services.ts`, `lib/about-content.ts` and their styles) are no longer mounted but are not deleted in this change, to keep it reviewable. The `RESEND_API_KEY` secret is no longer read and has to be deleted by hand. Making `/` itself public is a Cloudflare change and is not done (docs/walkthroughs/public-site.md).
- The page veil (ADR-0070, `components/page-transition.tsx`) changes in two places, found by the browser suite. The public page under its other address is one page, so setting the address shown to `/` brings no veil. And the lift of any page that comes in by a link is held at black until that page's first picture (`data-held`): the router measures the page in the update that brings it in, and WebKit had the lift 0.23 s to 0.29 s on before the public page was first drawn.
- A page loaded at a place (`/#team`) is brought there and held there while it settles, until the visitor moves it (`components/site/arrive-at-place.tsx`). The hero's WebGL picture is set up after the page's first picture, and the reveal rule is armed before the page is first measured (`components/site/motion.tsx`).

## Why (evidence)

- `npm test`: 1134 tests, 1133 pass, 1 skipped (2026-12-12). `npm run typecheck`: clean.
- `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build`: exit 0; the export holds `index.html`, `early-access.html` and the four loops under `_next/static/media`.
- `BROWSER_CHANNEL=chromium npm run test:site`: see the pull request for the run on the final build. `tests/browser/site.spec.ts` plays the redirect rule in front of the page and checks that `/early-access` is the whole site, that every picture and loop comes from a path the rule leaves alone, and that no request but the page's one question is sent back.
- That the page reads as the company's own and not as another's is a judgment, and there is no measure of it yet. Kai reviews it on the scroll-through recording and on the site.
- That the Cloudflare steps in the walkthrough do what they say is UNVERIFIED: they were written from Cloudflare's documentation of application paths, not run.

## Consequences

- A visitor without a session sees the new site at once, at `/early-access` with `anisotropy.dev` in the address bar. The site is still not indexed by search engines until `/` is opened.
- The services, industries and every sentence are one file to edit. A second page (a case study, a careers page) is new work, and a new path to open in Cloudflare.
- The page depends on WebGL for Fig. 01 and falls back to the ply labels on black without it.
- Code for the old home page and service pages is dead until it is deleted. The Resources pages are reachable by address for a signed-in member only.
- docs/brain/company.md still describes the software company and needs the founder's edit.

## How we will know it was wrong

- A prospective client says they could not tell what the company does or how to reach it after reading the page.
- The comparison to Anduril or PhysicsX is made again about the new page.
- The page's largest picture takes more than 2.5 s to show on a phone connection (Largest Contentful Paint), measured on the hosted site once it is public.
- The team needs a second public page within a month, which would say one page was too little.

## Amendment 1, 2026-12-13 (the page is drawn again from the logo out: ink on mist grey, the triangle as a live object, photographs large, no green, "Team login" at the foot)

**Context.** Kai Saucedo reviewed the page as built on 2026-12-13 and rejected its look as a whole: "it is still reallly reallly AI SLOP"; "green is not a tertiary color for us. the gradient's cool used sparingly."; "lets make the team login not the main button there, it should be located somewhere in the bottom or somewhere more discrete."; "the portaits is shit."; "its like the entirety. it feels like ai slop, it feels boring, it feels to plain and black and unoriginal, it feels like the visuals are doing shit or arent as big of a focus, it feels like corners were cut."; "non negotiables are the logo and the text. so that could be the starting point, build off that aesthetic and vibe there and get creative." With it he showed the rail of plies and a portrait card as examples of what is wrong, and the home page's blue card with the contour colours in its corners (`app/home.css`, `.home-feed-card`) as "cool used sparingly". The words, the eight sections and the rollout of this record are not in question.

**Options considered.**
1. Keep the sheet on black and change the parts named (the portraits, the green, the button). Rejected: the review says it is the whole and not the parts.
2. A new look led by a generated film or picture behind the headline. Rejected for the reason this record already gives: it is the pattern the site was compared to.
3. Draw the page out from the logo, which is fixed: an ink outline of an impossible triangle on mist grey, with the name in bold capitals of Inter. Chosen.

For the page's first picture: a generated still of the triangle, or the triangle built and drawn live. The live one is chosen because it can answer the scroll and the pointer, and because the triangle closing only from one direction is itself the point the page makes about direction. A still drawn from the same scene stands in for it where it cannot be drawn.

**Decision.** Drafted; not yet confirmed by the founder.
- **Grounds and colour.** The logo's two colours are the page's: mist grey `#D1D5DB`, ink `#0F1115`, and a near-white for the sections between. Black is kept for the sections that are photographs. There is no green. The analysis's blue and its contour colours appear in two places only: the contact card, which is the old changelog card's gradient, and the last picture of the repair, which is a calculation. Buttons turn that blue under the pointer.
- **Type.** Inter only, the name's own face: titles bold and tight, labels in small bold capitals behind the logo's triangle. No monospace, no numbered figures, no rail, no line screens.
- **The first stage.** The statement stands beside the logo's triangle built as three beams of carbon laminate (`components/site/tribar.tsx`, three.js). At rest it is the logo. As the page scrolls through the problem it turns and its corner comes apart, then its plies part; the pointer turns it a little and it settles back.
- **Pictures.** Every service, every step of the repair and every industry has a photograph that fills its room (generated renders, as before; `lib/site-media.ts`). The repair is five pictures that fill the window, played by the scroll. The industries are three tall plates; one is open at a time.
- **Team.** The five portraits are cut from their backgrounds and set the same way (`scripts/team-photos.py`): grey, the head the same size and in the same place, on the mist ground. Nothing in a face is changed.
- **The way in for the team.** "Team login" is a plain link in the footer's last row and nowhere else. The header's one button is "Talk to an engineer", to the contact section.
- **Where the live object is drawn.** Only where the graphics hardware draws WebGL. A browser without WebGL, one that draws it in software (`lib/site-graphics.ts`), one whose first frames come slower than 15 a second, and a visitor who asks for reduced motion keep the still or the closed triangle.

**As built.** `app/site.css` is rewritten; `components/site/home.tsx`, `hero.tsx`, `repair-sequence.tsx`, `industries.tsx` and `components/site-shell.tsx` are redrawn; `components/site/figures/`, `layup-rail.tsx` and `micrograph.ts` are deleted. `scripts/site-fields.py` draws the two stress fields (the contour over the repair's last picture and the lines on the software card) from the textbook solution for a plate with a round hole (Kirsch); they are pictures and the page calls the first one illustrative. The header keeps its height (76 px, 64 px on a phone), so the pages kept from before are not moved.

**Evidence.**
- The review: Kai Saucedo's two messages of 2026-12-13, quoted under Context.
- `npm test`: 1137 tests, 1136 pass, 0 fail, 1 skipped. `npm run typecheck` and `npm run typecheck:worker`: exit 0. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build`: exit 0.
- Browser checks, Chromium only (`playwright.site.config.ts`): the whole suite on a build before the last photographs and the repair's layout, 245 tests, 224 passed, 19 skipped, 2 failed. The two expected the kept pages' header and footer in the old black (`expansion.spec.ts`, `research.spec.ts`) and now hold the new colours. On the final build `site`, `team`, `expansion`, `research` and `shell`: 51 passed, 0 failed. `phone`, `intro` and `portfolio` passed in the whole run and were not run again after it.
- The live object in software: headless Chromium (SwiftShader) drew it at 2 frames a second and the page scrolled at that rate; `failIfMajorPerformanceCaveat` alone did not refuse it, so the renderer's name is read too. With the object left out the page scrolled at 60 frames a second there.
- Looked at by screenshot at 1440 by 900 and 390 by 844, every section, with the object drawn in software for the pictures.
- UNVERIFIED: WebKit and Firefox (they run in CI only). The live object's frame rate on a machine with graphics hardware: not measured, no such machine here. Whether the look answers the review: Kai had not seen it when this was written. The photographs are generated renders; that each shows its subject correctly is the author's judgment and no engineer has checked them.

## Amendment 2, 2026-12-14 (the triangle stays whole, in woven carbon, and turns; services and industries on black; the team as a plain list; the button reads "Let's work")

**Context.** Kai Saucedo reviewed amendment 1's page from screenshots on 2026-12-14 and asked for five changes: "Change the talk to an engineer to 'let's work'"; "I like the idea of the anisotropy triangle big there. But I don't like how it animates and dissects. If we can keep it whole but have an animation where maybe it rotates to show the illusion of the triangle?"; "is possible to make the triangle carbon fiber there"; "the version where the pix are black is great I like better than the black background of the pix against the white background. If we can have it be more smooth looking there tho let's do it"; "Also change the team section design. It's doing too much. Keep it simple". The rest of amendment 1 stands.

**Options considered.**
- The triangle's motion: (1) keep the opening corner and drop only the parting plies; rejected, he asked for it whole. (2) A slow endless spin; rejected, the logo would rarely be seen closed. (3) Rest as the logo, go once round, rest again, with the scroll taking it round once more. Chosen.
- Its material: a photograph mapped onto the beams, or a weave drawn in code. The weave is drawn in code (a 2x2 twill), so nothing is licensed and it stays sharp at any size.
- "the pix are black": read as the sections whose ground is the photographs' own black (the repair), against the services' black photographs on a light ground. This reading is the author's and is not confirmed. The industries were black plates on mist grey, the same case, so they are changed too.
- The team: smaller cards in a row, or a plain list. The list is chosen as the simplest thing that still shows who the people are.

**Decision.** Drafted; not yet confirmed by the founder.
- **The button.** "Let's work", in the hero, the header and the phone's menu (`lib/site-content.ts`, `hero.primary.label`).
- **The triangle.** One rigid object that never comes apart. It rests as the logo for 3.4 s, goes once round the screen's upright in 8.4 s and is the logo again; the stage's scroll takes it once round as well (`lib/site-graphics.ts`, `turnsAt`). Turned, it is three beams at right angles, which is the illusion. It is drawn a little smaller while turned so that it stays in its frame. For a visitor who asks for reduced motion it stands as the logo.
- **Its material.** Woven carbon fiber: a 2x2 twill drawn at run time as a tone, a relief and a fiber-direction picture, under a clear coat (`components/site/tribar.tsx`). The still that stands in for it is drawn from the same scene (`public/assets/site/tribar.webp`).
- **Grounds.** From the fiber band to the end of the industries the ground is black and the words are the light ones (`.an-night` in `app/site.css`). A service's photograph has no frame: its four edges fade into the ground. The band fades out of the mist grey at its top; the industries' plates run to the window's edges and the section ends in a ramp back to the paper ground.
- **Team.** A list, one line a person: a small portrait, the name as the link to their profile, and what they do. The cards, the pointer's zoom and the arrow are gone. The portraits are the same files as before.

**As built.** `components/site/tribar.tsx` (the plies and the opening corner removed, the weave and the turn added), `lib/site-graphics.ts` (`turnsAt`, `REST`, `ROUND`), `components/site/home.tsx` (the two sections marked `an-night`, the team's list), `app/site.css`, `lib/site-content.ts`, `public/assets/site/tribar.webp`. Tests: `tests/site-graphics.test.ts` (the turn), `tests/site-content.test.ts` (the button), `tests/browser/site.spec.ts` (the black sections), `tests/browser/team.spec.ts` (rewritten for the list). `tests/browser/shell.spec.ts` now reads where the phone's menu hangs until it has come to rest: the menu slides its last 8 px over 0.4 s and one read 5 to 80 ms after the press was 3 to 8 px short (measured frame by frame in Chromium, 2026-12-14; it failed once in a full run here).

**Evidence.**
- The review: Kai Saucedo's two messages of 2026-12-14, quoted under Context.
- `npm test`: 1167 tests, 1166 pass, 0 fail, 1 skipped. `npm run typecheck` and `npm run typecheck:worker`: exit 0. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build`: exit 0.
- Browser checks, Chromium only (`playwright.site.config.ts`; `site`, `team`, `shell`, `intro`, `phone`, `expansion`, `research`, `portfolio`): 69 tests, 67 passed, 2 failed on the first run. The two were the team's list (the test did not bring the fifth line far enough into the window for it to be let in) and the phone menu's read described above; both specs were corrected and the two tests then passed 4 runs of 4 each. The other 67 were not run again after that; only the two spec files changed.
- Looked at by screenshot: the triangle at rest and through a turn with the scene drawn in software (1440 by 900, and 390 by 844), and every section from top to foot at both sizes.
- UNVERIFIED: WebKit and Firefox (CI only). The scene's frame rate on a machine with graphics hardware, as in amendment 1. Whether these changes answer the review: Kai had not seen them when this was written. The reading of "the pix are black" above.

## Amendment 3, 2026-12-14 (the triangle's carbon is made to look like the real thing: a baked twill, fibers that mirror the light across themselves, a clear coat, a studio's soft boxes)

**Context.** Kai Saucedo, 2026-12-14, of amendment 2's triangle: "Make the carbon fiber triangle look hyper realistic". Amendment 2's cloth was drawn at run time on canvases and lit by a few plain lights. The triangle's shape, its turn and the rest of amendment 2 stand.

**Options considered.**
- A film of the turn rendered ahead (a path tracer, or the generated clips in the project's files). Not chosen: the object follows the scroll and the pointer, and a film would have to be scrubbed to do that.
- Keep the run-time cloth and change only the lights. Not chosen: that cloth had no relief of its own to light.
- Bake the cloth once as the pictures a physically based material reads, and light the scene with a studio drawn in code. Chosen. Nothing is a photograph, so nothing is licensed.

**Decision.** Drafted; not yet confirmed by the founder.
- **The cloth.** `scripts/site-weave.py` builds a 2x2 twill as a surface (two families of tows, each over two and under two, the higher one seen; each tow wanders, varies in width and tone and carries streaks) and writes three pictures of it that repeat at their edges, 16 tows by 16 at 1024 px: its tone, its relief as a normal map, and the direction across its fibers. They are static imports in `lib/site-media.ts`. A beam's side takes 24 tows.
- **The material.** The fibers are a metal that mirrors the light drawn out across each tow (three.js's physical material with anisotropy), under a clear coat that follows the weave slightly.
- **The light.** A studio made in code and given to the scene as its environment: soft boxes placed where the three families of tows and the three kinds of face mirror the eye at rest, two rim lights, and a low band of wall light so no face goes black as the object turns. The room is mirrored as a room of a size, not one infinitely far away, so a flat face shows a soft box's light falling off across it; depth is left out of that, so the corner that closes the illusion stays seamless. One light still moves slowly round, so the sheen moves at rest.
- **When it is shown.** The scene tells the stage it is ready once its three pictures have loaded, not before; until then, and if they fail, the still stands. The still (`public/assets/site/tribar.webp`) is drawn again from this scene. The face the stub's cut leaves is closed with the same cloth.

**As built.** `scripts/site-weave.py`, `public/assets/site/weave-tone.webp`, `weave-normal.webp`, `weave-grain.png` (245 kB together), `lib/site-media.ts` (`weave`, `WEAVE_TOWS`), `components/site/tribar.tsx`, `public/assets/site/tribar.webp`. Tests: `tests/site-graphics.test.ts` (the three pictures are imported and exist, the scale the scene is told matches the script, the scene is ready only with its cloth).

**Evidence.**
- The ask: Kai Saucedo's message of 2026-12-14, quoted under Context.
- `npm test`: 1170 tests, 1169 pass, 0 fail, 1 skipped. `npm run typecheck` and `npm run typecheck:worker`: exit 0. `uvx ruff@0.17.5 check scripts/site-weave.py`: all checks passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build`: exit 0. Running the script again wrote the same three files, byte for byte.
- Browser checks, Chromium only (`playwright.site.config.ts`; the same eight specs as amendment 2): 69 tests, 69 passed.
- Looked at by screenshot, the scene drawn in software: at rest and at five moments of the turn at 1440 by 900 (device scale 1 and 2), and on a phone's window (390 by 844).
- UNVERIFIED: how it looks and how fast it draws where the graphics hardware draws it; every picture here was drawn in software. The material costs more to draw than amendment 2's, and the scene still gives way to the still under 15 frames a second. WebKit and Firefox (CI only). Whether it is what Kai meant by "hyper realistic": he had not seen it when this was written.

## Amendment 4, 2026-12-14 (the third review: the triangle only rotates, the first stage is held and its words change in place, fewer lines, a black bar over the black grounds, the team closer and in colour)

**Context.** Kai Saucedo, 2026-12-14, in sixteen notes on the desktop previews of amendment 3, each with a screenshot or a recording:
1. the small line over the headline: "dont need this";
2. the triangle's turn, and a seam at a joint: "this animation doesnt make any sense. dont have the triangle disect, just rotate. also no splits like shown";
3. the row "01 Inspect, 02 Analyze, 03 Repair, 04 Prove": "dont need this too";
4. "See what we do": "lets move this scroll to explore button to the bottom right corner of the page and not a press-able button since its just a scroll indicator";
5. a close-up of the triangle: "I dont like exactly how this looks.";
6. the headline: "text shouldnt be touching like the p and the l";
7. "maybe we can just have the animation engage after scrolling to the next section and for this part leave the cursor nudging effect as seen in this vid";
8. the hero and the problem: "for these first two, I want there to be a transition maybe like a fade or something? rather than just a continous long scroll where all the content is visible like a long page. shouldn't be like an article here.";
9. the band's start: "make this transition/gradient here super smooth, its kinda noticeable rn that theres a shift in white to black";
10. the word "an·i·sot·ro·py": "increase the width spacing between these letters here, there too tight rn";
11. the portraits: "no black and white";
12. the team section: "condense, wasted / blank space here.";
13. the footer: "can we condense height here";
14. "on the scroll up for the black background, lets try making the top header bar black instead of white.";
15. a rule: "I also feel like in general, theres too many ___ thru out the website...";
16. "can we also have text animate in upon scroll and refresh?"

**Options considered.**
- The turn (2). The triangle is whole from one line of sight only, so a turn about any other line shows it open, which is amendment 2's turn and what the note calls dissecting. Chosen: a turn flat to the screen, about the line it is seen along, a third of the way round at a time; the logo is the same picture every third. Not chosen: no turn at all (note 7 asks for one after the hero).
- The first stage (8). Not chosen: the long page with each part fading in as it arrives (that was amendment 1's, and what the note is about). Not chosen: a cross-fade tied to the scroll's position, which can leave the page resting on two frames half faded. Chosen: the window is held while the stage is scrolled through and the words change in place at set points of the scroll, each change in its own time.
- The portraits (11). Chosen: the photographs' own colours, unchanged. Not chosen: levelling the five to one range of light and dark, as the grey set was; it lifted the dark clothes to grey.

**Decision.** Drafted; not yet confirmed by the founder. The readings marked "mine" are the session's and were not confirmed by Kai when this was written.
- **Hero.** No line over the headline and no row of four words. One button, "Let's work". In the first window's bottom right corner a sign, "Scroll to explore" with an arrow, that is not a link and takes no press (the wording is mine, from the note; it is left out under 900 px, where that corner is the object's). The headline's lines are a full line apart (line-height 1; under 0.94 a p meets an l in this typeface), and the section titles too.
- **The triangle.** It only rotates: flat to the screen, a third of the way round in 6 s, then 3 s at rest as the logo (mine, for "just rotate"). At the hero it stands as the logo and only the pointer tips it; it turns once the page has gone on from the hero, and if the page comes back mid-turn it finishes that turn and stops. No seams: each beam runs its whole length through the corner and the cloth is laid by place, so it meets itself at every joint. For note 5, which names nothing (the readings are mine): a finer weave (32 tows to a beam's side), a softer tone, a glossier coat, more of the studio's light round the turn, a darker carbon.
- **The first stage.** On a window at least 900 px wide and 620 px tall, where motion is wanted and the script runs, the stage holds the window for 1.7 window heights of scroll. The hero stands first; a tenth of the way through, the problem's statement takes its place; from 0.42 its four lines take the statement's place one at a time. The object is held beside them. Elsewhere (narrow or short windows, reduced motion, no script) the stage is the plain run of words it was. The hero's button is the only thing in the stage the keyboard reaches; focus on it brings the hero back.
- **Text comes in.** The headline rises line by line from under each line when the page opens and at every refresh; a section's title rises word by word when it first enters the window. A title is named whole for a screen reader and its pieces are hidden from it. Other text keeps amendment 1's rise.
- **Grounds.** The band's ramp from grey to the fiber is longer (64% of the band, 620 px at most) and eased: flat where it starts and ends, in fifteen stops. The ramp back to paper after the industries is eased the same way. The word in the band is set at its natural spacing (0, from -0.06 em).
- **The bar.** Where it comes back over a black ground (the band past its first third, services, the repair, industries above their ramp, the footer) it is black with the logo and links light and the button turned over.
- **Lines.** Removed: the bar's hairline, and the rules in the phone menu, the problem's lines, the band, services, what comes back, the repair's steps, the approach's steps, the roster and the footer. Kept (mine, as the ones that do a job): the contact form's field lines, the upright hairlines between the industries' plates, the repair's progress line, a link's underline.
- **Team.** The portraits are in colour: `scripts/team-photos.py` cuts each person out as before and changes no colour or tone. The roster's lines are shorter and closer, each role stands right after the names' column, and the cohort's line ends level with the last person. Less room above and below.
- **Footer.** Each list runs along a line. Less room between its parts.

**As built.** `components/site/home.tsx` (`Words`, the stage's markup), `components/site/hero.tsx` (the stage's frames and beats, `engaged`), `components/site/tribar.tsx` (the flat turn, full-length beams, cloth by place, the look), `lib/site-graphics.ts` (`TURN`, `turnsAt`, `clockAfter`, `BEATS`, `beatAt`, `HELD`), `components/header-scroll.ts` (`overDarkGround`) and `components/site-shell.tsx` (`useHeaderGround`), `app/site.css`, `lib/site-content.ts`, `scripts/site-weave.py` and `scripts/team-photos.py` with the pictures they write, `public/assets/site/tribar.webp` (drawn again from the scene). Tests: `tests/site-graphics.test.ts`, `tests/site-content.test.ts`, `tests/browser/site.spec.ts`, `tests/browser/team.spec.ts`.

**Evidence.**
- The asks: Kai Saucedo's messages of 2026-12-14, quoted under Context.
- Run in this session's container on the change as committed: `npm test` 1178 tests, 1177 pass, 0 fail, 1 skipped. `npm run typecheck` and `npm run typecheck:worker` exit 0. `uvx ruff@0.17.5 check scripts/site-weave.py scripts/team-photos.py` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 72 tests, 72 passed. An earlier run in this round had 1 of 71 fail, `team.spec.ts` asking for a portrait at least 56 px wide where the shorter roster draws it 52 px; the spec was changed to the new size.
- Looked at by screenshot: the stage's frames at 1440 by 900, the page's sections at 1440 by 900 and 390 by 844, and the triangle drawn in software at rest and at seven moments of a turn.
- UNVERIFIED: how the triangle looks and how fast it draws on graphics hardware (every picture here was drawn in software). WebKit and Firefox (CI only). How the held stage feels under a real wheel or trackpad; it was stepped by script. Whether any of this is what Kai meant: he had not seen it when this was written.

## Amendment 5, 2026-12-14 (the fourth review: the triangle is a photograph that never comes apart and does not turn, one line of the problem at a time, words hidden before the first paint, the logo's two parts further apart)

**Context.** Kai Saucedo, 2026-12-14, in nine notes on amendment 4 run on his own machine, each with a screenshot or a recording:
1. the hero's triangle with its far corner open: "why is it split? its a penrose triangle so its all connected.";
2. the footer's line "San Diego, CA": "get rid of";
3. the hero: "move the triangle down, its too close to top";
4. the header's logo: "also add lil space between triangle and ANISOTROPY, it seems too close";
5. a recording of a refresh: "the text that animates here on this page glitches, see. and fix";
6. the hero: "prolly descale it too.";
7. the problem's four lines: "okay the replacement of the long scroll of the first two sections is good. but now theres just too much text here.";
8. "also the rotation animation looks stupid so get rid of it, and what else could we put there? ...";
9. the triangle close up: "also idk if this should be final, it looks kinda cartoonish still".

Asked what goes beside the problem in the turn's place (a picture for each problem on a black screen, the triangle standing still, or words only), he chose "A picture for each problem".

**Causes found.**
- The split (1). Amendment 4 tipped the object toward the pointer by a real turn of up to 0.14 rad. The triangle closes from one direction only, and that tip opens its far corner by about a beam's width. Seen in this session with the pointer held in a corner of the window; amendment 4's previews never moved the pointer.
- The glitch (5). The mark that hides words for their entrance (`an-js`) was set by the page's script, after the browser had drawn the server's page. On a wide window the problem's words share the hero's place, so a refresh drew them over the hero and then faded them. Seen on amendment 4's build in a recording of a refresh.

**Options considered.**
- The pointer's lean (1). Not chosen: no answer to the pointer (note 7 of amendment 4 asked to keep it). Chosen at first: a lean that moves no point by its depth (`leanAt`), so the built triangle cannot open. Then note 9 replaced the built triangle with a photograph, which leans as one picture.
- The triangle's look (9). Not chosen: more work on the live material; it had two rounds (amendments 3 and 4) and still read as drawn. Chosen: the studio render made for the hero on 2026-12-13 (`r2-07-hero-e`), which is a picture of a carbon laminate block, with its loop in which only the light moves.
- Too much text (7). Not chosen: cutting or rewriting the lines (the wording is Kai's to settle). Not chosen: the four headings together with one answer open. Chosen: one line at a time.

**Decision.** Drafted; not yet confirmed by the founder. The readings marked "mine" are the session's and were not confirmed by Kai when this was written.
- **The triangle is a photograph.** The hero shows the studio render with its light loop, cut out with a soft edge so it lies on the page's ground with no frame. It does not turn (8). It leans to the pointer as a picture: the frame tilts by at most 4.5 degrees across and 3 up and down, the pointer's side nearer, and settles back (mine). The live scene of amendments 1 to 4 is kept behind `?triangle=live` so the two can be compared on a real graphics card, and goes once he has chosen (mine). In it the turn is removed and the lean is `leanAt`.
- **Smaller and lower (3, 6).** Beside the hero the object's frame is at most 86% of its column's width and 84% of the room under the header, and stands with its middle a little under that room's middle (the numbers are mine).
- **One line at a time (7).** On the held stage one of the problem's four lines stands at a time, in larger type, with four dots that say which (the dots are mine). The stage is 3.4 windows tall, from 2.7, so each line has about 0.42 of a window's height of scroll to itself. Off the held stage the four are the plain list they were.
- **Words wait from the first paint (5).** A script in the page's head sets `an-js` before anything is drawn; the page's script takes it over. If that script has not come after 8 s the mark is taken away and every word stands plainly (the wait is mine).
- **The logo (4).** The gap between the triangle and the name is 0.42 of the mark's height, from 0.26, wherever the lockup is drawn (the number, and changing it on every page, are mine).
- **The footer (2).** The location line is gone; "Composites engineering" stays under the name (mine: the screenshot showed only the location). The page's description for search engines still names San Diego.
- **A picture for each problem (8).** Chosen by Kai; not built in this change. Until it is, the triangle stands beside the problem's lines as it did.

**As built.** `components/site/hero.tsx` (the photograph, its lean, `asksLive`), `lib/site-media.ts` (`tribarPhoto`), `public/assets/site/tribar-photo.webp` and `.mp4` (cut from `site-visuals/round2` in the project's files: the still at 1600 by 1440 with a soft-edged cut-out, the loop at 1500 by 1350, on the same pixels), `components/site/tribar.tsx` and `lib/site-graphics.ts` (`leanAt`; `TURN`, `turnsAt` and `clockAfter` removed; `BEATS`), `app/layout.tsx` (`armScript`), `components/site/motion.tsx`, `components/site/home.tsx` (the dots), `app/site.css`, `app/brand.css`, `components/site-shell.tsx`, `lib/site-content.ts`. Tests: `tests/site-graphics.test.ts`, `tests/browser/site.spec.ts`, `tests/browser/shell.spec.ts`.

**Evidence.**
- The asks: Kai Saucedo's messages of 2026-12-14, quoted under Context, and his answer on the decision card.
- Run in this session's container on the change as committed: `npm test` 1180 tests, 1179 pass, 0 fail, 1 skipped. `npm run typecheck` and `npm run typecheck:worker` exit 0. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 77 tests, 77 passed.
- Looked at by screenshot: the hero at 1440 by 900 and 390 by 844 with the photograph, at rest and with the pointer in two corners; the stage's six frames at 1440 by 900; the live scene (`?triangle=live`, drawn in software) with the pointer at the window's middle and four corners, closed in all five. A refresh filmed before and after the change: the words over the hero are gone.
- UNVERIFIED: the page on Kai's machine (a real graphics card, a real wheel) and in WebKit and Firefox (CI only). Whether the loop's ground matches the page's in every browser; it is shown through the still's outline so that it need not. Whether the photograph, the lean, the dots and the sizes are what Kai meant: he had not seen them when this was written. `public/assets/site/tribar.webp`, the live scene's still, was not drawn again.

## Amendment 6, 2026-12-14 (the fifth review: the generated photograph is rejected; the hero's triangle is a path-traced render of the logo's own triangle, the light goes over it with the pointer, and the live scene is removed)

**Context.** Kai Saucedo, 2026-12-14, of amendment 5's hero on his own machine, with a screenshot of the generated photograph alone: he rejected it, in one line and without specifics. Read (the session's and the project coordinator's reading, not his words): that picture is a thick ring with ply edges and bevelled corners, not the logo's mark, whose bars are slim and pass over and under each other. Amendment 5's note on the live scene still stood: "it looks kinda cartoonish still". The hero went back to the live scene the same hour (commit `ff3fcda`). He was then shown the live scene and a path-traced render of the same triangle side by side, on a card that asked "Pick the hero triangle: the new carbon render or the live 3D one", and chose "Use the new render". That option read: "The hero shows the new render. It still leans to the cursor as one piece, and I add a light that glides over the carbon as the cursor moves."

**Options considered.**
- For a triangle that reads as real carbon and is the logo's: another generated picture (not chosen: the generator does not hold a shape; the rejected one was the closest of the round made on 2026-12-13); more work on the live material (not chosen: two rounds already, amendments 3 and 4); chosen and then picked by Kai: the triangle's own geometry, path traced offline (`scripts/site-tribar-render.py`; Blender's Cycles).
- For a light that goes with the pointer: a highlight painted over the picture in CSS (not chosen: a painted glare is not a light on the cloth; mine); a film of the light moving, sought by the pointer (not chosen: one way only, and seeking a film is not smooth in every browser; mine); chosen: the same picture rendered four more times with the studio moved left, right, up and down, laid over the first and each shown as far as the pointer is that way.
- For the live scene: kept behind a switch (not chosen: he has chosen) or removed (chosen).

**Decision.** Drafted; not yet confirmed by the founder.
- **The hero's triangle is the studio render**, cut out, on the page's own ground with the ground shadow under it. It is in the page's markup, so it is there before any script. It does not turn. It leans to the pointer as one picture, by at most 4.5 degrees across and 3 up and down, and settles back.
- **The light goes with the pointer.** Where the device has a pointer that hovers and motion is allowed, four more pictures lie over the first, and `lightAt` (`lib/site-graphics.ts`) gives each its share, so what is seen is the first picture plus the difference each way; with the pointer still the light drifts slowly by a quarter of its reach (the drift and its rates are mine). Elsewhere the first picture stands alone and the four are not fetched.
- **How the render is made.** Three square beams, each running on from the last one's end at a right angle, and a fourth short piece nearer the eye, cut by a plane that holds the view's direction; seen along (1, 1, 1) without perspective. A path tracer would show that this cannot be built, so every light is a band that is the same all along the view's direction, and no piece shadows, mirrors or lights another; the corner that cannot be built is then lit as the two that can. 2x2 twill, 12 tows to a beam's side, under a clear coat; three soft boxes, one near the direction each kind of face looks, and three narrow ones for the rounded edges (the cloth's and the studio's numbers are mine).
- **The logo's proportions.** The mark is drawn 246.24 by 201.02, which is wider than three equal beams seen that way (2 to the root of 3). The object is made wider across the picture by 1.065, a stretch across the view's direction, which leaves the closing of the corner as it was. Measured on the pictures: the render's outline and the mark's, at one height, overlap by 0.934 of their union without the stretch and 0.986 with it; what remains is at the two lower corners, which the mark cuts a little steeper.
- **Removed:** the live scene (`components/site/tribar.tsx`), its cloth's three pictures and their script (`scripts/site-weave.py`; the cloth's model is now in the render's script, and writes the same four pictures as before the move, by their hashes), its still, `leanAt` and `drawsInSoftware`, the generated photograph and its loop, and the `?triangle` switch. `three` stays a dependency: the team's software draws with it.

**As built.** `components/site/hero.tsx` (the picture, its lean, the light), `lib/site-graphics.ts` (`LIGHT`, `lightAt`), `lib/site-media.ts` (`tribarPhoto`, `tribarLights`), `app/site.css` (`.an-object-tilt`, `.an-object-photo`, `.an-object-light`), `scripts/site-tribar-render.py`, `public/assets/site/tribar-photo.webp` and `tribar-photo-left.webp`, `-right`, `-up`, `-down` (written by the script, 1830 by 1710, cut out, 758 kB together). Tests: `tests/site-graphics.test.ts`, `tests/browser/site.spec.ts`.

**Evidence.**
- The asks: Kai Saucedo's message of 2026-12-14 with his screenshot, and his answer on the decision card, quoted under Context.
- Run in this session's container on the change as committed: `npm test` 1177 tests, 1175 pass, 1 fail, 1 skipped; the one was `tests/marketing-pages.test.ts`, which listed the removed `components/site/tribar.tsx` among the page's parts; with that name taken out its file was run again, 7 of 7 pass (the whole suite was not run again). `npm run typecheck` exit 0. `uvx ruff@0.17.5 check .` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 76 tests, 76 passed.
- Looked at by screenshot at 1440 by 900, device scale 2: the hero at rest and with the pointer held in each of the window's four corners (the triangle leans whole and stays closed in all five, and the sheen is on the side the pointer is); a film of the pointer going round the triangle and then a refresh (the picture comes in with the words, with nothing drawn before its turn). The render's outline laid over the logo's mark, as said above.
- UNVERIFIED: the page on Kai's machine. The page in WebKit and Firefox (CI only). `uv run scripts/site-tribar-render.py` itself: the five pictures were written by this script, one `--light` at a time, with the module its header names (`bpy` 5.3.1 on Python 3.13) from an environment made by hand, not through `uv run`; five renders in one run of the module were made at a small size, and the script's own default, all five at full size in one run, was not. Whether the reading of his rejection is what he meant. Whether the widened triangle, the light's reach and its drift are what he wants: he chose the render from a picture of it before the stretch and before the light moved.

## Amendment 7, 2026-12-14 (the choice made on amendment 5's card is built: the problem stands on black with a picture beside its statement and beside each of its lines, and the triangle is the hero's alone)

**Context.** Kai Saucedo, 2026-12-14, on the card of amendment 5 that asked "Pick what goes beside The Problem now that the rotation is gone", chose "A picture for each problem". That option read: "Each problem brings its own photo or loop on the right. That screen fades to black, because the pictures sit on black, and the triangle stays in the hero only." Amendment 5 left it unbuilt.

**Options considered.**
- Where the black starts. Not chosen: the statement on the mist and only the four lines on black, which changes the held stage's ground twice. Chosen: the whole problem on black from its statement on, and the statement has a picture too (mine).
- Which pictures. Not chosen: licensed photographs (the brief: nothing licensed) or loops (none exist for these subjects). Chosen: five stills from the project's generated set (`site-visuals/` in the project's files), one to a thought (the picks are mine): a bundle of fibers running one way for the statement; a panel with a shallow dent for the damage; a panel with an area ringed in paint marker and nothing to see inside it for the indication; one fin standing alone for the part that waits; and the micrograph of a laminate in section, already on the page, for the answer that can be defended. The dented and the ringed panel were made for this on 2026-12-14.
- Off the held stage. Chosen: the same pictures in the plain run, each over its line (mine).

**Decision.** Drafted; not yet confirmed by the founder. The wording is unchanged.
- **The problem is on black.** On the held stage the ground goes to black in 0.7 s as the stage leaves the hero. The words keep the left 46% of the window; the picture has the rest, under the header, at most 68% of the window's height. The statement's picture comes in after its words; each line's picture goes and comes with its line (the sizes and times are mine).
- **The triangle is the hero's alone.** It is hidden once the black has covered it and is back with the hero; its light stops moving while it is covered.
- **Off the held stage** (a phone, a short window, reduced motion) the section is black under an eased ramp out of the hero's mist, with each picture over its line; on a wide window, the words beside the picture.
- **The fiber band** now comes out of that black; its top was a ramp from the mist.
- **The header's bar is black over the problem**, as over the other black grounds (amendment 4): on the held stage, whenever the stage shows the problem.
- **How the pictures were prepared** (mine). The fiber bundle is mirrored so it fans toward the words. The bundle and the fin had a faint haze around the subject (levels 1 to 8 of 255), which drew a box on a black page when the dark levels were amplified; a soft toe takes it to black and leaves brighter levels as they were. The micrograph is shown at 0.8 of its brightness beside the darker four.

**As built.** `lib/site-content.ts` (`ProblemPicture`, a `picture` for the statement and for each line), `lib/site-media.ts` (`problemPictures`), `components/site/home.tsx` (`ProblemFigure`; a line's fade is on its words), `app/site.css`, `components/site/hero.tsx` (the light's pause), `components/site-shell.tsx` (the bar's ground), `public/assets/site/problem-direction.webp`, `problem-damage.webp`, `problem-indication.webp`, `problem-waiting.webp` (2200 by 1228, 398 kB together). Tests: `tests/site-graphics.test.ts`, `tests/browser/site.spec.ts`, `tests/browser/shell.spec.ts`.

**Evidence.**
- The ask: Kai Saucedo's answer on the decision card, quoted under Context.
- Run in this session's container on the change as committed: `npm test` 1178 tests, 1177 pass, 0 fail, 1 skipped. `npm run typecheck` exit 0. `uvx ruff@0.17.5 check .` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium: 76 tests, 74 passed and 2 failed on the first run; both tests described the page before this change (the header's bar read as mist at a place where the stage now shows the problem on black, and a line's fade read on the list item, which is now on its words). With the two brought up to date and the two pictures prepared again, the build was made again and all eight were run on it: 76 tests, 76 passed. After this text was written, `tests/agent-files.test.ts` and `tests/changelog.test.ts` were run again: 8 of 8 pass.
- Looked at by screenshot at 1440 by 900, device scale 2: the hero and the stage's five frames of the problem. At 390 by 844: the plain run. With reduced motion at 1440 by 900: the plain run with the words beside the pictures. A film of the stage down to the band and back up. The stage's frames with the dark levels multiplied by 24: no box round any picture.
- The checks' WebKit runs of the site suite on `ff3fcda` and on `31cd0b0` each failed one case, on both tries (238 passed, 20 skipped, 1 failed, both times): `site.spec.ts`, "the page's own script takes the words' entrance over", which refreshes the page in the middle of the held stage. On `ff3fcda` it read only the stage's frame, the hero's. On `31cd0b0` it read the page's place with the frame: five seconds after the reload the page was not within a pixel of where it had been, and the frame was the hero's. So WebKit, as the checks run it, did not put the reloaded page back. Where the page was instead, the run does not say. The case now turns the browser's own putting back off and puts the page at its place itself as the document is read, the same way in every browser; what the page then draws is tested as before, and a failure now says where the page was. In Chromium here: 6 runs of 6 pass. Nothing in the page is changed. WebKit is not installed in this session's container; on `dfddc7d`, which carries this change, the checks' WebKit run of the site suite passed (239 passed, 20 skipped, this case on its first try) and the Chromium run passed (240 passed, 19 skipped), read from the check runs, 2026-12-14 08:58 UTC.
- No check runs are listed for `dfbe675` or `840491e`: the branch conflicted with `main` in `CHANGELOG.md`, and was merged with it as `d1e1adb`. On `31cd0b0` every other check passed, the Chromium run of the site suite and the WebKit run of the workspace's suite included (read from the check runs, 2026-12-14 08:39 UTC).
- UNVERIFIED: the page on Kai's machine. The page in Firefox (no check runs the site suite in it). What Safari itself does with a refresh in the middle of the stage. Whether the picks, their crops, the sizes and the times are what Kai wants: he had not seen the pictures on the page when this was written, and had not seen the dented and the ringed panel at all. Those two are illustrations made by a generator, not records of an inspection: the dent is plainer than barely visible impact damage usually is.

## Amendment 8, 2026-12-15 (the sixth review: the triangle's render is lit to read as a solid, in the same shape)

**Context.** Kai Saucedo, 2026-12-15, with a screenshot of the hero's triangle as amendment 6 rendered it: "this should be 3 dimensional too. its 2d flat rn".

What that render did, read from `scripts/site-tribar-render.py` as it stood and from its picture: the faces that look down and right took the most light, about three times what the faces that look up took (measured under Evidence), so the light came from below; each face carried a soft sheen and no edge took a line of light; nothing was shaded where one beam meets the next; the weave was 12 tows to a beam's side; the ground's shadow lay well under the object. That this is why it read as flat is my reading.

**Options considered.**
- Perspective, or shadows and reflections traced between the beams. Not chosen: the triangle closes only as amendment 6 draws it (no perspective, and a closing piece nearer the eye than the beam it runs into), and anything traced between the pieces would differ at that corner.
- The object turning under the pointer as a solid: pictures rendered from several directions, with the beams' lengths worked out again for each so the triangle stays closed. Not built: it is many pictures and another way of showing them, and the still has to read as a solid first. Offered to Kai as a next step.
- A scene drawn live. Not chosen: amendment 6.
- Chosen: the same shape, camera and outline, lit and finished to read as a solid. The means below are mine.

**Decision.** Drafted; not yet confirmed by the founder. That Kai's words ask for this, and not for an object that turns, is my reading.
- **Light from the upper left, a tone to each kind of face.** The faces that look up are the lightest by far; the faces that look left are darker, and the faces that look down and right the darkest. A far light that depends on direction alone gives each kind its tone; a soft box for each kind adds a sheen that rises and falls along the face. Both are the same at every depth, as amendment 6 requires of every light.
- **Edges that take the light.** The beams' edges are rounded to 0.07 of a side (0.05 before), and each edge the eye sees from in front carries one line of light. The cloth's relief and its drawn-out sheen are left off the rounding, where they broke that line into dashes.
- **Shaded corners.** Where a beam stands on the end of the last one, the face it stands on darkens toward that corner. The shade is worked out from where a point is along its own beam, not traced, and the piece that closes the triangle follows the same rule, so the corner that cannot be built is shaded as the other two.
- **A finer weave.** 16 tows to a beam's side (12 before).
- **The ground.** The shadow under the object is denser in its middle, lies a little to the right of it, and slides a few pixels against the picture's lean.
- Unchanged: the camera, `WIDE`, the frame, the five pictures' names and size, the lean, and the light that goes with the pointer.

**As built.** `scripts/site-tribar-render.py` (`FAR`, `RIM`, `STUDIO`, `NOOK`, `EDGE`, `TOWS`; a soft box now hides nothing behind it), the five pictures `public/assets/site/tribar-photo*.webp` rendered again by it (1830 by 1710, 625 kB together; 758 kB before), `app/site.css` (`.an-object-shadow`), `tests/site-graphics.test.ts`.

**Evidence.**
- The ask: Kai Saucedo's words, quoted under Context.
- Tone, measured on the two pictures as the mean of an 80 px square on each face the eye sees (of 255). Amendment 6's render: the faces that look down and right 141 and 136, the faces that look up 40 and 34, the faces that look left 33 and 57. This render: up 153 and 162; left 62 to 114 along the left beam and 63 on the right beam; down and right 37 to 74.
- The outline against the logo's mark, measured as for amendment 6 (the outer shapes, the render scaled to the mark's height): they overlap by 0.9835 of their union, 0.986 with amendment 6's narrower rounding; the widest gap is 26 px of the mark's 1261.
- The five pictures are the script's own output (`--light all`, exit 0; six to ten minutes a picture on this container's four cores, 4.3 before). Only the script's opening description was edited after that run started.
- Run in this session's container on the change as committed: `npm test` 1179 tests, 1178 pass, 0 fail, 1 skipped. `npx tsc --noEmit` exit 0. `uvx ruff@0.17.5 check .` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 76 tests, 76 passed. After this text was written, `tests/agent-files.test.ts` and `tests/changelog.test.ts` were run again: 8 of 8 pass.
- Looked at by screenshot at 1440 by 900, device scale 2: the hero at rest and with the pointer held in each of the window's four corners (whole and closed in all five, the sheen in a different place in each, the shadow moved against the lean). At 390 by 844: the hero. A film of the pointer going round the triangle and then a refresh.
- UNVERIFIED: the page on Kai's machine, and in WebKit and Firefox (WebKit is the checks' to give). Whether this is what Kai meant by three dimensional: when this was written he had been sent the still beside the old one and had not answered. The amounts of light, the rounding, the weave and the shadow are mine.

## Amendment 9, 2026-12-22 (a second reference: the page takes Ironsite's structure and motion, the stress plot's spectrum replaces the blue, and the pictures stay as they are)

**Context.** Kai Saucedo, 2026-12-22, with seven screen recordings of ironsite.ai, a stress contour plot of a beam (violet through blue, cyan, green, yellow and orange to red) and a screenshot of this page's blue contact card: "i think I found the perfect reference website to merge design with and take inspiration from: ironsite.ai"; "for our color, instead of blue, lets use the spectrum as seen in stress analysis like this. and instead of the ironsite logo, we have our anisotropy. lets try to blend what we have rn and this new reference for design. ask me what you want to know before making a new entire draft."; "instead of join waitlist, will be Let's Work".

Six questions were asked before anything was built. His answers, in his words: on how loud the spectrum may be, "yeah I dont want it to be too strong and bold"; on the type, "lets keep our fonts the same for now."; on the hero's film, an existing carbon fiber loop "as a place holder for now"; on a part walked through by the scroll in place of the reference's city, "yeah that sounds good, obv not a city cus ironsite.ai is for construction"; on a section of proof, "well, we dont have a proven section yet so omit."; on keeping this page's wording, with services as large picture panels, industries as a dark grid, the contact form in a "Let's work" sheet and the links in a menu sheet, and on leaving out the reference's ticker, quote cards and partner carousel, "yes, right." Then: "keep visuals for now, let's focus on overall design and layout first before changing any visuals or making new ones..."

The recordings were read as stills taken from them (one or two a second), not watched. What the reference is, read from those stills: a loader with a counter that opens onto a full-bleed film; a statement split around the mark; a menu button and one coloured button and no bar; the film shrinking away into the next screen; a model walked through in numbered steps with a ring pager; cards that turn by themselves; large rounded picture panels; a dark grid of markets; a sheet from the right for the menu and a two-card sheet for the sign-up; a wordmark across the foot that lights under the pointer.

**Options considered.**
- The reference's condensed capitals and mono labels. Not chosen: Kai's answer on the type.
- The spectrum as a ground: a filled loader, a filled screen after the hero, words filled with it. Not chosen: Kai's answer on how loud. That the answer rules these out is my reading.
- New pictures for it (a white model of a wing panel for the walk, line drawings for the industries, a new hero film). Not made: Kai's last message above. The walk uses the five repair pictures, the industries their three renders, the hero an existing loop.
- The reference's own logo, film, model, drawings or words. Not used, in any option: the layout and the motion are taken, nothing else.
- Chosen: this page's sections, words, type, logo and pictures, laid out and moved as the reference is.

**Decision.** Drafted; not yet confirmed by the founder. Kai had been sent stills and a clip of it and had not given a verdict when this was written.
- **Colour.** The blue `#1418f0` is gone from the page. Seven colours sampled from Kai's plot (`--an-s1` to `--an-s7`, together `--an-scale`) replace it, and only ever as a line, a ring or a dot: under the last words of a title, along the foot of "Let's work", on the loader's seam, a pager's ring, the lit card's edge, the iso-lines behind the triangle, the light in the footer's name. No ground and no word is filled with it.
- **Opening.** Once in a tab: two black halves with the white mark and a counter from 00 to 100, the spectrum on their seam, which part onto the page (`components/site/loader.tsx`, CSS alone; none where less motion is asked for).
- **First window.** A carbon fiber loop to the window's edges, the statement split around the white mark ("Hand us the" above and left, "composites problem." below and right), one line under it, "Scroll" bottom right. No link and no button in it.
- **Header.** No bar on this page: the logo, a "Menu" button and "Let's work", in ink or snow by the ground under them. On the way down the logo leaves and the two buttons stay. The links are in a sheet from the right, which holds "Let's work" and the two social links too. Pages kept from before keep their mist bar.
- **Held stage** (windows of at least 900 by 620 with motion): the first window's picture shrinks toward the place of the carbon triangle and gives way to it on mist, with the company's name read as a dictionary entry beside it (`components/site/stage.tsx`, `STAGE` in `lib/site-graphics.ts`). Elsewhere the two follow each other down the page.
- **Order.** The repair now comes second: top, the name, repair, problem, services, industries, approach, team, contact.
- **Repair.** One step at a time in a pinned window, played by the scroll: the picture, a numbered pager with a ring that fills, and a glass card with the step's words (`components/site/walkthrough.tsx`).
- **Problem.** Four cards, one shown at a time with its picture, turning every seven seconds; dots and a "Next problem" button; stopped while the pointer or the focus is on it or it is out of view (`components/site/problem-cards.tsx`).
- **Services.** Each a rounded panel the height of the window with its picture to the edges and its words on glass; on a wide window each lies over the last.
- **Industries.** A dark grid of three; the one under the pointer is lit, all three where there is no pointer.
- **Contact.** The blue card is gone. The section is one call with the "Let's work" button and the address. Every "Let's work" opens one sheet over the page, a black card with the mark beside a white card with the form (`components/site/work-dialog.tsx`); without scripts the button is a mail link.
- **Footer.** Three columns of links, then the name across the page, lit where the pointer is, then "Team login" and "Back to top".
- While either sheet is open the page behind it does not scroll.
- Unchanged: the wording (`lib/site-content.ts` gains only the menu's two words, a line over the address, and which last words of each title take the line; "Scroll to explore" is now "Scroll"), Inter, the logo, the carbon triangle's five pictures, the team, the approach, `/early-access`.
- Removed: `components/site/hero.tsx`, `opening.tsx`, `repair-sequence.tsx`.

**As built.** `app/site.css` (written again), `components/site/home.tsx`, `stage.tsx`, `loader.tsx`, `walkthrough.tsx`, `problem-cards.tsx`, `industries.tsx`, `work-dialog.tsx`, `components/site-shell.tsx`, `components/page-transition.tsx`, `app/layout.tsx`, `lib/site-content.ts`, `lib/site-graphics.ts`, `lib/site-opening.ts`; `tests/browser/site.spec.ts` and `shell.spec.ts` written again for it.

**Evidence.**
- The ask and the answers: Kai Saucedo's words, quoted under Context.
- The seven colours: sampled from the plot he sent, one from the middle of each band.
- Run in this session's container on the change as committed: `npm test` 1198 tests, 1197 pass, 0 fail, 1 skipped. `npx tsc --noEmit` exit 0. `uvx ruff@0.17.5 check .` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 81 tests, 81 passed. After this text was written, `tests/agent-files.test.ts` and `tests/changelog.test.ts` were run again: 8 of 8 pass.
- Looked at by screenshot at 1440 by 900 and 390 by 844: every section, the opening, the stage through its scroll, the menu, the sheet, the footer.
- UNVERIFIED: the page on Kai's machine, and in WebKit and Firefox (WebKit is the checks' to give). The hero's loop playing: the container's Chromium does not play it, and only its still was seen. Whether this is what Kai meant by blending the two: his verdict was not in. How loud the spectrum may be, and each amount, time and size on the page, are mine.

## Amendment 10, 2026-12-22 (the lead's notes on amendment 9's draft: the mark stays and becomes the carbon triangle, a stress plot's blue under it and under the opening, the opening after the reference's and on every load, no paragraph in the first window)

**Context.** Kai Saucedo ran amendment 9's draft at localhost on 2026-12-22 and wrote, each time with a recording or a screenshot of the reference:
- of the reference's mark as its first screen scrolls: "lets make the anisotropy logo follow what this one does when scroll, except doesnt rotate along y axis. and then it can be the 3d carbon fiber version of itself."
- of the reference's plain blue screen: "and this background can be the stress gradient we been using'"
- of the opening: "the loading screen like this doesnt appear for localhost:3000 upon CMD+R - refresh. also shouldnt be black background there, but the stress gradient blue colored"
- with a recording of the reference's opening: "just make it just like this. the load in animation."
- of the line under the first window's statement: "we also dont need this"

The recordings were read as stills taken from them (up to twelve a second), not watched.

**Options considered.**
- "the stress gradient we been using" drawn as the blue card the contact section had before amendment 9: blue, with the spectrum as soft corners that stand for nothing. Not chosen.
- Chosen for it: that card's blue, with the stress an analysis would plot round a hole of the triangle's own outline, so the colour lies where the stress is. That this is what he meant is my reading. He was sent a still of it and went on to the opening without a word on it.
- The opening kept once in a tab (amendment 9). Not kept: his third note.
- A small dot that stands below the middle of the reference's opening in his recording. Not drawn: I read it as his pointer. UNVERIFIED.

**Decision.** Drafted; not yet confirmed by the founder.
- **Held stage.** The first window's picture shrinks to six tenths and leaves through the window's top. The white mark stays where it stood, at the window's middle, and gives way in place to the carbon triangle, which begins at the mark's size and grows to its own; neither turns. The name's words rise in under it, and at the stage's end the screen goes to black (`STAGE`, `stageAt` and `OBJECT` in `lib/site-graphics.ts`; `components/site/stage.tsx`). This replaces amendment 9's picture that "shrinks toward the place of the carbon triangle and gives way to it on mist".
- **The name's screen** is a stress plot's blue (`--an-plot`, `#1418f0`) with white words, and one picture under the triangle: the stress round a hole of the triangle's outline under a far shear (antiplane shear, a Laplace solve on a grid), in the page's scale, clear where the stress is the far stress (`python3 scripts/site-fields.py ground` writes `public/assets/site/field-ground.webp`). It is a decoration, not an analysis of a part. Amendment 9 said no ground is filled with colour; two now are, this screen and the opening.
- **Opening.** On every load, a refresh too. Only a return to the page with no load skips it: the document is marked `data-an-seen` 4.8 s after the page is there, and nothing is stored. It goes as the reference's does: the window in the plot's blue, a count from 000 to 100 at the middle of its foot, two white hairlines growing out from beside the middle, the white mark growing in between them where the first window's mark stands, then the blue's two halves leaving to the left and the right, so the first window is seen through an upright opening that widens (`app/site.css`, CSS alone; `components/site/loader.tsx`). None where less motion is asked for.
- **First window.** The line under the statement is removed, and `hero.lede` with it.
- **Header.** The light ink over the whole stage. The public page's header is sent with the light ink (`data-ground="dark"` in the page as served), so the logo is read over the first window before the script reads the ground, and with scripting off.

**As built.** `app/site.css`, `components/site/home.tsx`, `stage.tsx`, `loader.tsx`, `components/site-shell.tsx`, `app/layout.tsx`, `lib/site-content.ts`, `lib/site-graphics.ts`, `lib/site-media.ts`, `lib/site-opening.ts`, `scripts/site-fields.py`, `public/assets/site/field-ground.webp`; `tests/site-graphics.test.ts`, `tests/site-content.test.ts`, `tests/browser/site.spec.ts`, `tests/browser/site.ts`.

**Evidence.**
- The asks: Kai Saucedo's words, quoted under Context.
- Run in this session's container on the change as committed: `npm test` 1200 tests, 1199 pass, 0 fail, 1 skipped. `npx tsc --noEmit` exit 0. `uvx ruff@0.17.5 check .` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 81 tests, 81 passed. After this text was written, `tests/agent-files.test.ts` and `tests/changelog.test.ts` were run again.
- Two browser tests were changed for a fault of their own, not the page's. The footer's light test failed once in a run of the 81: it moved the pointer before the page's script had taken the page over. It failed the same way with the script held back 1.5 s, and now waits for the script. The menu test read the sheet's width through the last of its slide as 580.00006 for 580, and now reads it to the pixel.
- Looked at by screenshot: the stage through its scroll at 1440 by 900, 1280 by 720 and 900 by 620; the opening at fourteen moments at 1440 by 900 and seven at 390 by 844, with its clock stepped by hand, beside the stills of his recording. The opening's mark and the first window's were measured at six window sizes and are the same box at each.
- UNVERIFIED: the page on Kai's machine, and in WebKit and Firefox (WebKit is the checks' to give). Whether the plot is the "stress gradient" he meant, and how loud it may be. Whether the opening's times are the reference's: they were read from stills. The plot's levels and colours, the triangle's size on the name's screen and every time in the opening are mine.

## Amendment 11, 2026-12-22 (the lead's notes on amendment 10's build: the mark spins in and slows to a stop, the opening and the name's screen are one moving stress ground, the mark keeps its size and its place, white over the picture and carbon under it, and the stage scrolls on instead of fading to black)

**Context.** Kai Saucedo ran amendment 10's build at localhost on 2026-12-22 and wrote, with recordings and screenshots:
- of the opening's mark: "can we have the anisotropy logo start by decelerating from a spin, similarly to how the ironsite does it"
- of the opening's ground: "theres no gradient showing stress on the background loader. can we have animated stress cureves with some of the super faint grid style like shown in the old pic. if it can be dynamic thatd be great. maybe moving from top left corner down towards bottom right."
- of the mark as the first picture leaves: "also look, for any part of the triangle still against the hero background, it should be white outline style, and for any below and against the gradient background, should be the CF style."
- of the stress drawn round the triangle's outline, which he rejected: it is "like a dog bone shape around the pennrose / infinity symbol", and the screen "should be the same type of dynamic stress background from intro loading."
- "also, please ensure the logo doesnt enlarge or change position, it should remain in same spot and at same size, and the text should float up towards it underneath. not the other way around."
- of the stage's end, with a recording of this page and one of the reference: "I dont like how it just fades to black and the a-nis-ot-... stuff/page still remains there. it should be more fluid and transitional as ironsite.ai does. it feels fluid and it connects."

- then, of the spin as first built for these notes, a turn about the mark's upright: "not a rotate like ironsite but an actual spin"

The recordings were read as stills taken from them, not watched.

**Options considered.**
- "the old pic". Read as the blue card of the pages kept from before (`app/home.css`, `.home-feed-card`): the scale's colours in two opposite corners of a blue, under a white mesh 18 px apart. My reading of his two screenshots.
- The spin. Read as the opening's alone. First built as a turn about the mark's upright, three turns in 2.8 s, ever slower, as the reference's mark turns. Not kept: his last note. "an actual spin" is read as a spin flat on the window, as a wheel's, with the triangle always facing the visitor; that reading is mine, and he was sent a clip of it. The scroll still does not turn the mark (amendment 10: "doesnt rotate along y axis").
- Amendment 10's stress round the triangle's outline. Removed: his fourth note. `public/assets/site/field-ground.webp` and the `ground` mode of `scripts/site-fields.py` go with it.
- Amendment 10's mark fading into the carbon triangle in place, and the carbon triangle growing. Removed: his third and fifth notes.
- Amendment 10's blue going to black with the name's screen still held. Removed: his sixth note.
- Bands drawn by moving a gradient inside a fixed layer. Not chosen: the browser paints the layer again each frame. Chosen: each band is a layer that is only moved and faded.
- A mask that dims the bands over the window's middle. Tried and dropped: it showed as a blob. Chosen: a band's warm crest fades out and the rest dims while it crosses the middle.

**Decision.** Drafted; not yet confirmed by the founder. This replaces amendment 10's held stage, name's screen and the opening's ground.
- **Stress ground** (`StressGround` in `components/site/ground.tsx`, `.an-ground` in `app/site.css`). The plot's blue, a faint white mesh over all of it, and two curved bands of the scale, cyan to green with a crest of yellow and orange. A band lies across the window's diagonal and goes along it, from the top left corner to the bottom right. Standing still, one band is on each of those corners, which is the old card. Over the window's middle a band has no crest and is faint, so the mark and the words read on it. A decoration, not a result.
- **Opening.** The ground in two halves, with one band crossing it. The mark grows in spinning flat on the window, three turns the way a clock's hand goes, about the triangle's own middle (the middle of its outline, 60.8% down its box, worked out from the logo's drawing), and slows to a stop upright; the first window's own mark spins in step under the ground, so nothing jumps when the halves part, and it comes to rest about three quarters of a second after they have gone. The count, the lines, the times of the halves and `data-an-seen` are amendment 10's.
- **Held stage** (wide windows, motion wanted, script running). The first picture shrinks to six tenths and leaves through the window's top. The white mark and the carbon triangle are one size (7% of the window's width, 58 to 112 px) at one place, 46% down the window. The picture lies over the carbon triangle and under the white mark, and the white mark is drawn only down to the picture's lower edge: white over the picture, carbon under it. Neither moves, grows, turns or fades. The name's words come up from below to stand under the triangle. Then the stage lets go: the page scrolls on, the triangle and the words go up with it, and the ground runs down into the black of the repair section (`STAGE`, `stageAt`, `pictureFoot` in `lib/site-graphics.ts`; `components/site/stage.tsx`).
- **The name's screen** is the same ground with its bands going round, one round in 20 s. Nothing is drawn round the triangle. The bands rest while the picture covers the ground.
- **Phones, short windows, less motion, no script.** Nothing is held, as before: the name's screen follows the first window down the page with its larger triangle. Where less motion is asked for the bands stand on their corners. That his fifth note is about the held scroll only is my reading.

**As built.** `app/site.css`, `components/site/ground.tsx` (new), `home.tsx`, `loader.tsx`, `stage.tsx`, `work-dialog.tsx`, `lib/site-graphics.ts`, `lib/site-media.ts`, `scripts/site-fields.py`; `public/assets/site/field-ground.webp` deleted; `tests/site-graphics.test.ts`, `tests/site-content.test.ts`, `tests/browser/site.spec.ts`.

**Evidence.**
- The asks: Kai Saucedo's words, quoted under Context.
- Two commits. The first (`b8104c6`) was pushed when he asked whether he could pull, with seven browser tests still describing amendment 10's stage and opening; they failed on it (27 of 34 passed in `tests/browser/site.spec.ts`, Chromium). The second rewrites those seven for this amendment, skips none, and takes the plot's blue off the name's screen itself, which the colour test found still laid under the ground.
- Run in this session's container on the second commit: `npm test` 1200 tests, 1199 pass, 0 fail, 1 skipped. `npx tsc --noEmit` exit 0. `uvx ruff@0.17.5 check .` passed. `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build` exit 0. The eight site browser specs in Chromium on that build: 81 tests, 81 passed. A run before it was cut short when the session's preview server stopped, and was run again whole. On the third commit: the same unit tests, type check, lint and build with the same results, and the two browser tests it changes, both passed in Chromium. After this text was written, `tests/agent-files.test.ts` and `tests/changelog.test.ts` were run again.
- The flat spin is a fourth commit. Run on it here: `npm test` and `npx tsc --noEmit` as above, `uvx ruff@0.17.5 check .` passed, build exit 0, and `tests/browser/site.spec.ts` in Chromium, 34 tests, 34 passed. Looked at as stills at ten moments of the opening and as a clip made from stepped frames.
- Every check on the third commit (`61b5ae5`) passed, WebKit's among them, so the two answers below held there.
- Two tests older than this amendment failed in the checks' WebKit on `4815ef3`, `52b7c18` and `b8104c6`, and passed in Chromium. A third commit answers them.
  - "/early-access ... every picture loaded" named `tribar-photo` as not loaded. Two pictures in the page use that file: the stage's, whose own test passes in WebKit, and the form sheet's, which was marked `loading="lazy"` inside a closed dialog. In Chromium here the sheet's reads as loaded although it is not drawn. The mark is removed (`components/site/work-dialog.tsx`), and the "Let's work" test now asks for the sheet's picture when the sheet opens. WebKit passed both on `61b5ae5`.
  - "Let's work": the page's place after the press was 26 px less than the place read before it, each time. 26 px is how far a part rises as it comes in, and the test read the place while the button was still rising. It now reads the place with the button at rest, and says at which step the place changes if it does. What moves the page is not established: WebKit has had scroll anchoring on since 2026-03, and a fault where a change of transform did not hold it back was fixed there in 2026-04 (bugs.webkit.org 298514 and 312277). No evidence yet that this is it. WebKit passed the test as it now reads on `61b5ae5`, one run.
- Looked at by screenshot, with the animations' clocks stepped by hand: the opening at set moments at 1440 by 900; the stage through its scroll, with close-ups at twice the size of the mark where the picture's edge crosses it; the name's screen at 390 by 844; the page with less motion asked for, and with scripting off.
- UNVERIFIED: the page on Kai's machine, and in WebKit and Firefox (WebKit is the checks' to give). How smooth the bands and the scroll are on a real display: here the frames were stepped, not played. Whether the card is the "old pic" he meant. Whether a flat spin is the "actual spin" he meant. The spin's turns, time and easing, the bands' colours, width and speed, and the length of the run to black are mine; the reference's were judged from stills.
