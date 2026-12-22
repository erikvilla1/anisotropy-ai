import { Fragment, type CSSProperties, type ReactNode } from "react";
import { ArrowRight } from "lucide-react";
import { StageObject } from "@/components/site/stage";
import { StressGround } from "@/components/site/ground";
import { Loader } from "@/components/site/loader";
import { ArriveAtPlace } from "@/components/site/arrive-at-place";
import { SiteMotion } from "@/components/site/motion";
import { Walkthrough } from "@/components/site/walkthrough";
import { ProblemCards } from "@/components/site/problem-cards";
import { Industries } from "@/components/site/industries";
import { WorkDialog } from "@/components/site/work-dialog";
import { LoopVideo } from "@/components/site/loop-video";
import { CONTACT } from "@/lib/contact-mail";
import { accentOf, approach, contact, hero, industriesIntro, material, problem, repair, sections, services, servicesIntro, teamIntro, type SectionId } from "@/lib/site-content";
import { basementMark, carbonTows, fieldLines, labMicroscopy, portraits, servicePictures } from "@/lib/site-media";
import { team } from "@/lib/team";
import "@/app/site.css";

const two = (n: number) => String(n).padStart(2, "0");
const css = (vars: Record<string, string | number>) => vars as CSSProperties;

/** A section's label: the logo's triangle, small, and the section's name. */
function Label({ children, id }: { children?: ReactNode; id?: SectionId }) {
  return (
    <p className="an-label" data-reveal>
      <i className="an-label-mark" aria-hidden="true" />
      <span>{children ?? sections.find((section) => section.id === id)?.label}</span>
    </p>
  );
}

/** A title's words, each behind a mask of its own, so the title comes in word by word from under its line when it first
 * enters the window (app/site.css, `data-reveal="words"`; the lead's review of 2026-12-14 asked for text that animates
 * in). Its last words, `accent`, are the ones the page sets in the colours of an analysis's scale (ADR-0228 amendment 9):
 * each carries how many they are and which it is, so one run of colour goes through them. The title's element carries
 * the sentence whole as its name (`aria-label`), and these pieces are kept from a reader that speaks the page, so it is
 * said once and in one breath. */
function Words({ text, accent = "" }: { text: string; accent?: string }) {
  const [plain, last] = accentOf(text, accent);
  const before = plain ? plain.split(" ") : [];
  const marked = last ? last.split(" ") : [];
  /** One word: `w` is its place in the title, and `k`, for one of the last words, its place among them. */
  const piece = (value: string, w: number, k?: number) => (
    <span className={k === undefined ? "an-word" : "an-word is-accent"} style={css(k === undefined ? { "--w": w } : { "--w": w, "--n": marked.length, "--k": k })}>
      <span>{value}</span>
    </span>
  );
  return (
    <span aria-hidden="true">
      {before.map((value, index) => (
        <Fragment key={`${index}-${value}`}>
          {index > 0 ? " " : null}
          {piece(value, index)}
        </Fragment>
      ))}
      {marked.length > 0 ? (
        <>
          {before.length > 0 ? " " : null}
          <span className="an-accent-run">
            {marked.map((value, index) => (
              <Fragment key={`${index}-${value}`}>
                {index > 0 ? " " : null}
                {piece(value, before.length + index, index)}
              </Fragment>
            ))}
          </span>
        </>
      ) : null}
    </span>
  );
}

/** A section's head: the label, then the title with the lede beside it, or all three in the middle (`centred`). */
function Head({ id, title, accent, lede, centred }: { id: SectionId; title: string; accent?: string; lede: string; centred?: boolean }) {
  return (
    <header className={centred ? "an-head is-centred" : "an-head"}>
      <Label id={id} />
      <h2 className="an-title" id={`an-${id}-title`} data-reveal="words" aria-label={title}>
        <Words text={title} accent={accent} />
      </h2>
      <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
        {lede}
      </p>
    </header>
  );
}

/** The public site's one page (ADR-0228; laid out as its amendment 9 says, after the reference the lead gave on
 * 2026-12-22): who Anisotropy is, what it takes on and for whom, read top to bottom. lib/site-content.ts holds every word
 * and the sections' order.
 *
 *   the stage        the first window, all picture, with the statement split across it; then the screen it opens into:
 *                    the logo's triangle in carbon fiber, and the word the company is named for
 *   the repair       one step-patch repair in five pictures, held in the window and played by the scroll
 *   the problem      the statement, and four headaches as cards, one at a time
 *   services         what we take on: three large panels
 *   industries       aerospace and defense: aircraft, spacecraft, fins, as a grid on black
 *   approach         how an engagement runs, our own software, our own lab
 *   team             the five engineers, as a plain list
 *   contact          the page's last words and its one button, which opens the form that writes an email
 *
 * A server component: the parts that move are client components of their own (components/site). */
export function SiteHome() {
  const [first, ...rest] = hero.title;
  return (
    <main id="main" className="an-site">
      <Loader />
      <SiteMotion />
      <ArriveAtPlace />

      <div className="an-stage">
        <div className="an-stage-pin">
          <section className="an-hero" id="top" aria-labelledby="an-hero-title" data-an-ground="dark">
            {/* what the scroll takes away, as one card: the picture */}
            <div className="an-hero-card">
              <div className="an-hero-film">
                <LoopVideo render={carbonTows} />
              </div>
            </div>
            {/* the statement, split across the window: its first words high at the left, the logo's triangle in the
                middle, its last words low at the right. On the held stage the triangle stays where it is while the
                picture goes: it is drawn only where the picture still is, and the one in carbon is under the picture. */}
            <h1 className="an-hero-title" id="an-hero-title" aria-label={hero.title.join(" ")}>
              <span className="an-hero-part an-hero-a" aria-hidden="true">
                <span className="an-hero-line" style={css({ "--i": 0 })}>
                  <span>{first}</span>
                </span>
              </span>
              <span className="an-hero-window" aria-hidden="true">
                <span className="an-hero-mark">
                  <i />
                </span>
              </span>{" "}
              <span className="an-hero-part an-hero-b" aria-hidden="true">
                {/* a space between the lines, so the statement is one sentence to whatever reads the page's text */}
                {rest.map((line, index) => (
                  <Fragment key={line}>
                    {index > 0 ? " " : null}
                    <span className="an-hero-line" style={css({ "--i": index + 1 })}>
                      <span>{line}</span>
                    </span>
                  </Fragment>
                ))}
              </span>
            </h1>
            {/* in the window's bottom right corner: a sign that the page goes on, with nothing to press */}
            <div className="an-hero-foot">
              <p className="an-scroll" aria-hidden="true">
                <span>{hero.scroll}</span>
                <i />
              </p>
            </div>
          </section>

          {/* the screen the first window opens into: the company's name, explained by the material itself, on the
              opening's stress ground */}
          <section className="an-name" id="name" aria-label={`${material.word.replaceAll("·", "")}: ${material.meaning}`} data-an-ground="dark">
            <StressGround />
            <StageObject />
            <div className="an-name-words">
              <p className="an-name-word" style={css({ "--i": 0 })}>
                {material.word}
              </p>
              <p className="an-name-meaning" style={css({ "--i": 1 })}>
                <i>{material.kind}</i>
                <span>{material.meaning}</span>
              </p>
              <p className="an-name-text" style={css({ "--i": 2 })}>
                {material.text}
              </p>
            </div>
          </section>
        </div>
      </div>

      <section className="an-walk" id="repair" aria-labelledby="an-repair-title" data-an-ground="dark">
        <Walkthrough>
          <Label id="repair" />
          <h2 className="an-title" id="an-repair-title" aria-label={repair.title}>
            <Words text={repair.title} accent={repair.accent} />
          </h2>
          <p className="an-lede">{repair.lede}</p>
        </Walkthrough>
      </section>

      <section className="an-problem an-night" id="problem" aria-labelledby="an-problem-title" data-an-ground="dark">
        <div className="an-wrap an-problem-grid">
          <header className="an-problem-head">
            <Label id="problem" />
            <h2 className="an-title" id="an-problem-title" data-reveal="words" aria-label={problem.title} style={css({ "--i": 1 })}>
              <Words text={problem.title} accent={problem.accent} />
            </h2>
            <p className="an-lede" data-reveal style={css({ "--i": 2 })}>
              {problem.lede}
            </p>
          </header>
          <ProblemCards />
        </div>
      </section>

      <section className="an-section an-services-section an-night" id="services" aria-labelledby="an-services-title" data-an-ground="dark">
        <div className="an-wrap">
          <Head id="services" title={servicesIntro.title} accent={servicesIntro.accent} lede={servicesIntro.lede} />
        </div>
        <div className="an-panels">
          {services.map((service, index) => {
            const picture = servicePictures[service.picture];
            return (
              <article className="an-panel" key={service.id} id={service.id} data-reveal="cover">
                <figure className="an-panel-picture">
                  <LoopVideo render={picture} />
                </figure>
                <div className="an-panel-words">
                  <div className="an-panel-name">
                    <p className="an-panel-tag">
                      <b>{two(index + 1)}</b>
                      <span>{service.tag}</span>
                    </p>
                    <h3>{service.name}</h3>
                  </div>
                  <div className="an-panel-more">
                    <p className="an-panel-text">{service.text}</p>
                    <ul className="an-deliverables" aria-label="What you get back">
                      {service.deliverables.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <p className="an-panel-caption">{service.caption}</p>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section className="an-section an-industries-section an-night" id="industries" aria-labelledby="an-industries-title" data-an-ground="dark">
        <div className="an-wrap">
          <Head id="industries" title={industriesIntro.title} accent={industriesIntro.accent} lede={industriesIntro.lede} />
          <Industries />
        </div>
      </section>

      <section className="an-section an-approach-section" id="approach" aria-labelledby="an-approach-title">
        <div className="an-wrap">
          <Head id="approach" title={approach.title} accent={approach.accent} lede={approach.lede} centred />
          <ol className="an-process">
            {approach.steps.map((step, index) => (
              <li key={step.name} data-reveal style={css({ "--i": index })}>
                <span className="an-process-n">{two(index + 1)}</span>
                <h3>{step.name}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
          <div className="an-proof">
            <div className="an-software" data-reveal="cover">
              <img className="an-software-field" src={fieldLines.src} width={fieldLines.width} height={fieldLines.height} alt="" loading="lazy" decoding="async" />
              <div className="an-software-words">
                <h3>{approach.software.title}</h3>
                <p>{approach.software.text}</p>
              </div>
            </div>
            <figure className="an-lab" data-reveal="cover" style={css({ "--i": 1 })}>
              <div className="an-picture">
                <img src={labMicroscopy.src} width={labMicroscopy.width} height={labMicroscopy.height} alt="Microscope image of a fractured composite test coupon" loading="lazy" decoding="async" />
              </div>
              <figcaption>
                <strong>{approach.lab.text}</strong>
                <span>{approach.lab.caption}</span>
              </figcaption>
            </figure>
          </div>
        </div>
      </section>

      <section className="an-section an-team-section" id="team" aria-labelledby="an-team-title">
        <div className="an-wrap an-team">
          <header className="an-head an-team-head">
            <Label id="team" />
            <h2 className="an-title" id="an-team-title" data-reveal="words" aria-label={teamIntro.title}>
              <Words text={teamIntro.title} accent={teamIntro.accent} />
            </h2>
            <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
              {teamIntro.text}
            </p>
            <p className="an-cohort" data-reveal style={css({ "--i": 2 })}>
              <img src={basementMark.src} width={basementMark.width} height={basementMark.height} alt="UC San Diego, The Basement" loading="lazy" decoding="async" />
              <span>{teamIntro.cohort}</span>
            </p>
          </header>
          {/* The roster: one plain line for each person, a small portrait, the name and what they do. */}
          <ul className="an-roster">
            {team.map((person, index) => {
              const portrait = person.photo ? portraits[person.photo] : undefined;
              return (
                <li key={person.name} className="an-person" data-reveal style={css({ "--i": index })}>
                  <div className="an-person-frame">{portrait ? <img src={portrait.src} width={portrait.width} height={portrait.height} alt={`Portrait of ${person.name}`} loading="lazy" decoding="async" /> : null}</div>
                  <h3>
                    {person.linkedin ? (
                      <a href={person.linkedin} target="_blank" rel="noopener noreferrer" aria-label={`${person.name} on LinkedIn (opens in a new tab)`}>
                        {person.name}
                      </a>
                    ) : (
                      person.name
                    )}
                  </h3>
                  <p>{person.title}</p>
                </li>
              );
            })}
          </ul>
        </div>
      </section>

      {/* the page's last words and its one button. The button opens the form's sheet (components/site/work-dialog.tsx);
          without the page's script it is a link that writes an email, as the address under it is */}
      <section className="an-contact" id="contact" aria-labelledby="an-contact-title">
        <div className="an-call">
          <Label>Contact</Label>
          <h2 className="an-call-title" id="an-contact-title" data-reveal="words" aria-label={contact.title}>
            <Words text={contact.title} accent={contact.accent} />
          </h2>
          <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
            {contact.lede}
          </p>
          <div data-reveal style={css({ "--i": 2 })}>
            <a className="an-button" href={`mailto:${CONTACT.email}`} data-an-work="">
              {hero.primary.label} <ArrowRight size={17} aria-hidden="true" />
            </a>
          </div>
          <p className="an-call-mail" data-reveal style={css({ "--i": 3 })}>
            <span>{contact.direct}</span>
            <a href={`mailto:${CONTACT.email}`}>{CONTACT.email}</a>
          </p>
        </div>
        <WorkDialog />
      </section>
    </main>
  );
}
