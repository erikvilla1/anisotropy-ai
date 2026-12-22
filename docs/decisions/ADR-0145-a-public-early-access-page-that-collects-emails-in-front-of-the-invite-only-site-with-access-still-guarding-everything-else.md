# ADR-0145: A public early-access page that collects emails, in front of the invite-only site, with Access still guarding everything else

- Status: Proposed; [ADR-0228](ADR-0228-the-public-site-is-one-page-that-sells-composites-engineering-the-early-access-list-is-gone-and-the-software-is-the-teams-own-behind-team-login.md) (proposed) removes the list and makes this address the home page
- Date: 2026-11-30
- Decided by: Kai Saucedo, software and UI/UX lead, 2026-11-30 ("I want it to be like a locked page where we can collect email from interested visitors", "a login button for team users", "lets do it"); not yet confirmed by the founder | Drafted by: Claude Code
- Related: [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) (Access guards the one origin), [ADR-0042](ADR-0042-course-answer-keys-and-homework-readings-stay-out-of-the-repository-validation-rests-on-public-or-constructed-references.md) (no contact details in the repository), `app/early-access/`, `app/login/`, `components/early-access-form.tsx`, `worker/early-access.ts`, `worker/index.ts`, `wrangler.jsonc`, `docs/walkthroughs/early-access.md`
- Area: website, hosting

## Context

Cloudflare Access guards all of anisotropy.dev (ADR-0056), so a visitor without an invitation sees Cloudflare's sign-in screen and nothing of Anisotropy. The UI/UX lead wants to post about the product on X and LinkedIn while it is built, and to collect the emails of people who are interested. Access checks a request before the Worker runs, so no page of ours can be shown in place of that screen unless Access lets its path through.

## Options considered

1. Leave it: nothing to build; a visitor from a post meets a sign-in screen and leaves no address.
2. Move the gate into the Worker: Access guards only `/login`, and the Worker checks the session on every request and serves the public page otherwise. One address for everything, but the check that keeps the site and the API closed would become our code, and a mistake in it opens them. Rejected for that.
3. Keep Access on the whole origin, let one public path through, and send visitors without a session to it: an Access application with a Bypass policy for the page's paths, and a redirect rule, which Cloudflare runs before the Access check, for every other page. Chosen.
4. Where the addresses are kept. Resend, which the team already uses and can write to the list from: chosen. A table in the hosted Postgres: rejected for now, nothing else reads it and a list to write to would still be needed.

## Decision

- **The page.** `/early-access`: the logo, the hero's statement, a sentence on what Anisotropy is, one email field ("Enter your email to get early access when it opens."), the line "We will only email you about access to Anisotropy.", and "Team log in". It has no header, no footer and no link into the site.
- **The list.** The page posts the address to `/early-access/join`, which the Worker answers itself: it checks the address, drops a form whose hidden field is filled, and adds the address to Resend's contacts with the Worker's secret `RESEND_API_KEY`. An address already on the list is answered as a new one. The Worker keeps and logs no address.
- **The team's way in.** `/login`, behind Access like every other page; it passes on to `/workspace`.
- **Cloudflare, set by hand** (`docs/walkthroughs/early-access.md`): a second Access application with a Bypass policy for `/early-access`, `/_next`, `/assets/brand` and `/favicon.ico`; a redirect rule that sends a request without the `CF_Authorization` cookie to `/early-access` unless its path is one of those, `/login`, `/api/` or `/cdn-cgi/`. The existing application and the API's own check are not changed.

## Why (evidence)

- Cloudflare's phases list places Single Redirects before the Access application check, and its application-paths page says the more specific path's rules take precedence over the hostname's (read through a web search on 2026-11-30; the pages themselves could not be opened from the build session). UNVERIFIED on our account until the rule and the application are made and tried.
- `tests/early-access.test.ts`, 5 of 5: what is read as an address, the dropped form, the request to Resend, the answers. `tests/browser/early-access.spec.ts`, 4 of 4 on Chromium: the page alone with its one link, an address sent and the answer shown, a path that does not answer, `/login` passing on.
- UNVERIFIED: the request to Resend against a real key (the body is `{ email, unsubscribed }` to `/contacts`); the page on the hosted site; Firefox and Safari.

## Consequences

- `/_next` and `/assets/brand` are public: the site's built scripts, styles and fonts, and the logos. The repository is public already; no data is under either.
- A Bypass path is not logged by Access. The page has no check against a program that sends many addresses beyond the hidden field; a rate-limiting rule on `/early-access/join` is the next step if the list fills with rubbish.
- The emails are personal data held at Resend, outside the repository (ADR-0042). The page says what they are used for; a privacy notice is still to be written.
- A visitor with an old, expired cookie still meets Cloudflare's sign-in screen.

## How we will know it was wrong

Any page other than `/early-access` opens without a sign-in on the hosted site; or addresses from programs outnumber people's on the list; or the team finds the sign-in harder than before.

## Amendment 1, 2026-11-30 (the page opens on the logo, its words stand in the middle, and its ground is the banner's streaks, moving)

**Context.** The UI/UX lead, with a capture of the team's profile on X: "we can have the banner type of animation upon the early access page and then have the Anisotropy logo appear spinning in and the text fading in (both larger and centered) then animating/fading out and the text shown in the image above fading in but make it all centered." The profile's line is "Powering a new era of composite structures development."

**Decision.**
- **The ground.** A canvas drawn after the banner (`components/early-access-backdrop.tsx`): bands of short white streaks on black, a dark band through the middle with a thin line that steps down, each band drifting sideways slowly, under a shade behind the words. It is drawn by rule from random streaks; the banner's own file is not in the repository. No photograph, no result (ADR-0001 is not touched).
- **The opening.** The mark turns in and the name fades in, large, in the window's middle; both fade out after about 2 s, and the page's words fade in from 2.7 s.
- **The words.** In the middle: "Closed beta", the profile's line as the heading, the hero's statement as the sentence under it, the email field, the cohort's line at the foot. The logo and "Team log in" stay at the top's two ends.
- A visitor who asks for reduced motion gets the page at once on a still ground.

Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, on Chromium: the opening hidden from assistive technology and gone within 6 s, the heading, the sentence, the form and the foot within 1 px of the window's middle, two looks at the canvas differ, and with reduced motion no opening. Captured at 1440 px through the opening and at 390 px, and looked at. UNVERIFIED: the canvas's cost on a slow machine; Firefox and Safari; whether the lead finds the streaks close enough to the banner.

## Amendment 2, 2026-11-30 (the static is there only briefly)

**Context.** The UI/UX lead, on seeing amendment 1's drifting ground: "getting better but I think its supposed to be like a static glitch animation type. like only briefly not permanent how currently is."

**Decision.** The streaks are a screen's static and show in two bursts only: about 0.4 s as the page opens under the logo, and about 0.95 s across the hand-over from the logo to the page's words. In a burst the bands jump sideways and the picture flickers, a new picture every 45 ms. Between and after the bursts the ground is plain black and nothing is drawn. With reduced motion there is none. The line at the page's foot, "The Basement, UC San Diego | Fall 2026 Launchpad cohort", is gone (the lead, with a capture: "get rid of the basement, uc san diego | fall 2026 launchpad cohort"); the home page keeps its own. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, on Chromium: both bursts played, then the canvas is not shown. Captured through the opening at 1440 px and looked at. UNVERIFIED: Firefox and Safari; whether the lead wants a burst to come back now and then.

## Amendment 3, 2026-11-30 (the static is an old film's damage with the banner in two bursts, drawn sharp; the first burst is longer)

**Context.** The UI/UX lead, with a capture of the banner, a recording of amendment 2 and a recording of a reference clip (a stock clip of damaged film: dust and broken white lines on black): "the idea is there but the execution is poor", "the first static is not long enough. also they both look like shit", "should animate like that and look like the twitter banner too". Amendment 2's static was drawn at half size, grey and dim under a shade.

**Decision.** Through the opening the ground plays an old film's damage, drawn by rule after the reference: specks of dust that move every picture and now and then a thin broken line, at 24 pictures a second. Over it the banner, drawn once by rule at the screen's own pixels in white (bands of streaks, a dark band, the line that steps down, specks under it), shows in two bursts of about a second each (0 to 1.05 s, 2.1 to 3.1 s): strips of it show and go from picture to picture, some pushed sideways, swelling and dying away. The shade over the ground is gone. The opening is 0.3 s longer: the logo fades from 2.2 s and the words come in from 3 s. Neither the banner's file nor the stock clip is in the repository or used; the clip is a licensed stock clip and was looked at only as a reference for the motion. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Captured through the opening at 1440 px and looked at beside the two references. UNVERIFIED: Firefox and Safari; a slow machine; the lead's verdict.

## Amendment 4, 2026-11-30 (the logo waits for the calm; a burst fades away slowly)

**Context.** The UI/UX lead, with two captures and a recording of amendment 3: "better but: need better transitions", "for busy static clips, dont have ANISOTROPY or logo loaded in yet, wait until calmer static like this then hold it for longer", "make transition out from busy static longer and smoother, its too quick and jagged rn."

**Decision.** The first burst plays alone (0 to 1.8 s). The mark turns in from 1.6 s, as it has all but died away, and the name from 2 s; they stand on the calm ground, the film's dust alone, until 4.2 s, then fade over 0.8 s. The second burst (4.8 to 6.3 s) swells as that fade ends, and the page's words come in from 6 s, as it dies. A burst swells over its first sixth and fades over more than half its length by how bright its strips are, not by how many there are; strips are dropped and pushed aside only while it is strong. The dust fades out over half a second after the last burst. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Captured through the opening at 1440 px and looked at. UNVERIFIED: Firefox and Safari; a slow machine; whether 6 s before the words is too long for a visitor who comes back.

## Amendment 5, 2026-11-30 (the busy static is cut; the quiet static alone)

**Context.** The UI/UX lead, with a recording of amendment 4: "lets cut the busy static parts and leave only the quiet static part."

**Decision.** The banner's bursts are gone, with the code that drew the banner. The opening plays the film's quiet damage alone: dust that moves every picture and now and then a thin broken line. With nothing to wait for, the mark turns in from 0.3 s and the name from 0.7 s; they stand until 3.1 s and fade over 0.8 s; the words come in from 3.9 s, and the static fades out by 5 s. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Captured through the opening at 1440 px and looked at. UNVERIFIED: Firefox and Safari.

## Amendment 6, 2026-11-30 (the picture switches off as a television does, between the logo and the words)

**Context.** The UI/UX lead, with a recording of a reference clip (an old television switching off: the picture closes to a bright line, which goes out): "after the anisotropy and logo fade away for a subtle and minimal 'turn off tv' animation", "this animation will complete before the text/content fades in".

**Decision.** From 3.9 s, once the logo has gone, the window lights faintly, closes from top and bottom to a thin bright line across its middle, and the line draws in to its centre and goes out, 0.8 s in all (`.early-off`, CSS alone). The static goes out as the picture closes. The words come in from 4.8 s, after it. The reference clip is a licensed stock clip, looked at for the motion only and not used. With reduced motion there is none. The team's way in reads "Developer" (the lead, with a capture of "Team log in": "change button to Developer ->"); it leads to `/login` as before. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Captured through the switch-off at 1440 px and looked at. UNVERIFIED: Firefox and Safari.

## Amendment 7, 2026-11-30 (the logo goes with the switch-off, not before it; nothing fills the window; the line is a hairline)

**Context.** The UI/UX lead, with a recording of amendment 6: "have the turn off effect happen at the same time that the text / logo animate out, so it happens simultaneously instead of sequentially", "why does it turn gray during the turn off animation? also keep the lines for the turn off animation thinned." The grey was amendment 6's white sheet at a tenth of its strength, closing over the whole window.

**Decision.** The sheet is gone. From 3.1 s the mark and the name themselves close from top and bottom to the window's middle over 0.32 s while a line one pixel thick comes up across it; the line draws in to its centre and goes out by 3.85 s. The words come in from 3.95 s. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Stepped through at 1440 px and looked at. UNVERIFIED: Firefox and Safari.

## Amendment 8, 2026-11-30 (the logo fades as before; the switch-off's lines close from top and bottom while it fades)

**Context.** The UI/UX lead, with a recording of amendment 7: "thats not what I meant by simultaneously - dont switch the anisotropy logo and text original fade out animation. just have it fade out and while doing so, the turn off animation which start from top and bottom meet in the middle just a lil after the text and logo have already faded out. before the gap between these animations were too long."

**Decision.** The logo fades out as in amendment 5 (0.8 s from 3.1 s); amendment 7's closing of the logo itself is gone. From 3.1 s two lines one pixel thick leave the window's top and bottom edges, close on its middle and meet there at 4 s, 0.1 s after the logo has gone; the line draws in and goes out by 4.35 s, and the words come in from 4.4 s. Nothing fills the window. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Stepped through at 1440 px and looked at. UNVERIFIED: Firefox and Safari.

## Amendment 9, 2026-11-30 (no switch-off; the static swells from the logo to the words)

**Context.** The UI/UX lead, with a recording of amendment 8: "I dont like the tv turn off animation out, lets scratch that. what can we do besides a fade out transition there? it doesnt flow well. maybe a static increase/busy increase to text fade in ?"

**Options.** A plain fade from the logo to the words: what the lead finds does not flow. The banner's bursts again (amendments 2 to 4): cut by amendment 5. The quiet static itself, growing busy: chosen, the lead's own suggestion; it uses only what is already on the page.

**Decision.** The switch-off is gone (amendments 6 to 8 end here). As the logo fades (3.1 to 3.9 s) the film's damage swells: from 70 specks a picture to about 1,400 and from a rare broken line to several in most pictures, busiest at 3.95 s, just as the logo has gone. It then dies away to 5 s while the words come in through it from 4.15 s, and goes out by 5.3 s. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. Captured through the hand-over at 1440 px and looked at. UNVERIFIED: Firefox and Safari; a slow machine.

## Amendment 10, 2026-11-30 (the swell is out; the logo crosses straight into the words on the quiet static)

**Context.** The UI/UX lead, on seeing amendment 9: "that looks terrible".

**Decision.** The swell is gone. The static is the quiet one throughout, as in amendment 5, which the lead had found "way better". The logo fades from 3.1 s to 3.9 s and the words start to come in at 3.7 s, as the logo's fade ends, so no empty moment stands between them (amendment 5 left none either, but began the words at 3.9 s); the static fades out by 5.2 s. What should stand at the hand-over instead is open. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. UNVERIFIED: not captured again; Firefox and Safari.

## Amendment 11, 2026-11-30 (the static thins away; it is not dimmed)

**Context.** The UI/UX lead: "Im just tryna figure out how to transition out of the static, everything else is fine." Until now the static's last pictures were dimmed over 0.9 s, the whole field at once.

**Options.** Dim it (as it was): the whole field goes grey together, which reads as a layer being switched off. Leave it running for good: no way out is needed, but the page then redraws 24 times a second for as long as it is open. Thin it: chosen.

**Decision.** From 3.7 s, as the words come in, the broken lines stop coming (none after 4.5 s) and each picture has fewer specks than the last, every speck at full brightness: 70 at first, about half by 4.6 s, a handful by 5.5 s, none at 6.8 s. Nothing is dimmed and nothing is cut. Drafted; not yet confirmed by the founder.

The lead on seeing it: "thats way better, but start the fade out earlier"; the thinning now starts at 3 s, as the logo starts to fade, the lines stop by 3.8 s and the last speck is gone at 5.7 s (about half are left by 3.8 s). Then: "lil more early. also can make the fade in of this content not as quick but still quick"; the thinning starts at 2.5 s, the lines stop by 3.3 s and the last speck is gone at 5.2 s, and the page's words fade in over 2 s (1.4 s before).

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium. UNVERIFIED: Firefox and Safari.

## Amendment 12, 2026-11-30 (no broken line crosses the logo; the static is all but gone when the words come in)

**Context.** The UI/UX lead, with a recording: "lets set a rule that those long lines in the static cant overlap on the Anisotropy text/logo", "make the fade out of the static happen so that its pretty much gone by the time the final text fades in. make that animation just a bit slower too (the text fade in)".

**Decision.** A broken line is never drawn on the rows the mark and the name stand on, nor within 16 px above or below them: one that would fall there is put above or below (`components/early-access-backdrop.tsx`, read from the logo's own place). The static thins from 2.3 s, its lines stop by 2.9 s, and its last speck is gone at 4 s; by 3.7 s, when the words start to come in, about one speck in a hundred is left. The words fade in over 2.6 s (2 s before). Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`, 6 of 6 on Chromium; a check read the canvas over 8 loads at 1440 px, 2 s each: 325 pictures, 43 broken lines, none on the logo's rows (358 to 502 px down). UNVERIFIED: Firefox and Safari.

## Amendment 13, 2026-12-01 (set up on the hosted site; the team's way in leads to the home page)

**Context.** The UI/UX lead set the page up on the hosted site on 2026-11-30 and 2026-12-01, step by step from `docs/walkthroughs/early-access.md`, and then: "after clicking sign in for dev. I want it to take the user to [the home page], not straight to anisotropy.dev/workspace".

**As set up, by the lead's report and captures.** The Worker's secret `RESEND_API_KEY`; an address left on the hosted page arrived in Resend's contacts. The Access application "Anisotropy early access (public)" with the four paths and a Bypass policy for everyone: in a private window `/early-access` opened without a sign-in and another page still asked for one. The redirect rule "Signed-out visitors to early access", 302: "it works". The sign-in screen's name, logo, words and background, and the main application's name ("Anisotropy"), were changed in the dashboard; nothing of them is in the repository. The pull request (#290) was merged by the lead without the founder's review.

**Decision.** `/login` passes a signed-in browser on to `/`, the home page, in place of `/workspace`. The static thins 0.25 s earlier (the lead, with recordings: "have the static stuff fade out 0.8 seconds earlier", then "0.5s instead of 0.8s", then "change from 0.5s to 0.25s"): from 2.05 s, its lines stop by 2.65 s, and its last speck is gone at 3.75 s. Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`: `/login` ends on the home page. What the record's "Why" and amendments marked UNVERIFIED about Cloudflare's order of rules and the request to Resend is now seen working on the hosted site, by the lead's report; none of it was read from this session. UNVERIFIED still: Firefox and Safari by hand; a rate limit and a privacy notice are not written.

## Amendment 14, 2026-12-01 (no line under the field; the answer shows at once)

**Context.** The UI/UX lead, with captures of the hosted page: "get rid of: We will only email you about access to Anisotropy." and "why is there such lag between entering email and getting the box saying: Thanks. We will email you when early access opens."

**Cause of the wait.** Not the network. The answer takes the form's place as a new child of the page's body, and the stylesheet's way in for the body's children started again for it with the opening's wait in front (4.06 s) and a 2.6 s fade: about four seconds of nothing, then the words.

**Decision.** The answer fades in over a quarter of a second, with no wait. The line under the field is gone; the page now says nowhere what an address is used for beyond the field's own label ("Enter your email to get early access when it opens."), and a privacy notice is still not written. The small line over the heading reads "Coming soon" ("Closed beta" before; the lead: "Closed beta -> Coming soon"). Drafted; not yet confirmed by the founder.

**Evidence.** `tests/browser/early-access.spec.ts`: no such line; the answer's wait is 0 s and it is whole within 1.5 s. UNVERIFIED: on the hosted site; Firefox and Safari.
