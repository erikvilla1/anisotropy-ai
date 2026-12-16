import { Fragment, type CSSProperties, type ReactNode } from "react";
import { ArrowDown, ArrowRight } from "lucide-react";
import { StageObject } from "@/components/site/hero";
import { Opening } from "@/components/site/opening";
import { ArriveAtPlace } from "@/components/site/arrive-at-place";
import { SiteMotion } from "@/components/site/motion";
import { RepairSequence } from "@/components/site/repair-sequence";
import { Industries } from "@/components/site/industries";
import { SiteContactForm } from "@/components/site/contact-form";
import { LoopVideo } from "@/components/site/loop-video";
import { CONTACT } from "@/lib/contact-mail";
import { approach, contact, hero, industriesIntro, material, problem, repair, sections, services, servicesIntro, teamIntro, type SectionId } from "@/lib/site-content";
import { basementMark, carbonTows, fieldLines, labMicroscopy, portraits, problemPictures, servicePictures, type Render } from "@/lib/site-media";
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
 * in). The title's element carries the sentence whole as its name (`aria-label`), and these pieces are kept from a
 * reader that speaks the page, so it is said once and in one breath. */
function Words({ text }: { text: string }) {
  return (
    <span aria-hidden="true">
      {text.split(" ").map((word, index) => (
        <Fragment key={`${index}-${word}`}>
          {index > 0 ? " " : null}
          <span className="an-word" style={css({ "--w": index })}>
            <span>{word}</span>
          </span>
        </Fragment>
      ))}
    </span>
  );
}

/** A section's head: the label, then the title with the lede beside it. */
function Head({ id, title, lede }: { id: SectionId; title: string; lede: string }) {
  return (
    <header className="an-head">
      <Label id={id} />
      <h2 className="an-title" id={`an-${id}-title`} data-reveal="words" aria-label={title}>
        <Words text={title} />
      </h2>
      <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
        {lede}
      </p>
    </header>
  );
}

/** The picture beside the problem's statement or beside one of its lines, on the section's black. */
function ProblemFigure({ render, name }: { render: Render; name: string }) {
  return (
    <figure className="an-problem-figure" data-picture={name} data-reveal="picture">
      <div className="an-picture">
        <LoopVideo render={render} />
      </div>
    </figure>
  );
}

/** The band that closes the first stage: carbon fiber, edge to edge and moving under its light, with the word the company
 * is named for. The picture is generated (lib/site-media.ts). */
function FiberBand() {
  return (
    <figure className="an-band">
      <div className="an-band-picture">
        <LoopVideo render={carbonTows} />
      </div>
      <div className="an-band-inner an-wrap">
        <p className="an-band-word" data-reveal="words" aria-label={material.word}>
          <Words text={material.word} />
        </p>
        <div className="an-band-words" data-reveal style={css({ "--i": 1 })}>
          <p className="an-band-kind">{material.kind}</p>
          <p className="an-band-meaning">{material.meaning}</p>
          <p className="an-band-text">{material.text}</p>
        </div>
      </div>
      <figcaption className="an-sr">{material.caption}</figcaption>
    </figure>
  );
}

/** The public site's one page (ADR-0228, redrawn in its amendment 1 from the logo out; amendments 2 to 7 are the lead's
 * later reviews): who Anisotropy is, what it takes on and for whom, read top to bottom. lib/site-content.ts holds every word and
 * the sections' order.
 *
 *   the stage        the statement beside the logo's triangle in carbon fiber; then, on black, the problem's statement
 *                    and its four lines one at a time, each with a picture of its own beside it
 *   the band         carbon fiber, edge to edge, and the word the company is named for
 *   services         what we take on, each with its photograph, on the photographs' own black
 *   the repair       one step-patch repair in five pictures, played by the scroll
 *   industries       aerospace and defense: aircraft, spacecraft, fins, on black; the ground comes back to paper after
 *   approach         how an engagement runs, our own software, our own lab
 *   team             the five engineers, as a plain list
 *   contact          the form that writes an email
 *
 * A server component: the parts that move are client components of their own (components/site). */
export function SiteHome() {
  return (
    <main id="main" className="an-site">
      <Opening />
      <SiteMotion />
      <ArriveAtPlace />

      <div className="an-stage">
        <StageObject />

        <section className="an-hero" id="top" aria-labelledby="an-hero-title">
          <div className="an-hero-inner">
            <h1 className="an-hero-title" id="an-hero-title">
              {hero.title.map((line, index) => (
                <span key={line} className="an-hero-line" style={css({ "--i": index })}>
                  <span>{line} </span>
                </span>
              ))}
            </h1>
            <p className="an-hero-lede">{hero.lede}</p>
            <div className="an-hero-actions">
              <a className="an-button" href={hero.primary.href}>
                {hero.primary.label} <ArrowRight size={18} aria-hidden="true" />
              </a>
            </div>
          </div>
        </section>

        {/* in the first window's bottom right corner: a sign that the page goes on, and nothing to press */}
        <p className="an-scroll" aria-hidden="true">
          <span>{hero.scroll}</span>
          <ArrowDown size={16} />
        </p>

        {/* on the pictures' black: the statement and each line has a picture of its own beside it (the lead's choice of
            2026-12-14, ADR-0228 amendment 7) */}
        <section className="an-problem an-night" id="problem" aria-labelledby="an-problem-title">
          <div className="an-problem-say">
            <div className="an-problem-words">
              <Label id="problem" />
              <h2 className="an-title" id="an-problem-title" data-reveal="words" aria-label={problem.title} style={css({ "--i": 1 })}>
                <Words text={problem.title} />
              </h2>
              <p className="an-lede" data-reveal style={css({ "--i": 2 })}>
                {problem.lede}
              </p>
            </div>
            <ProblemFigure render={problemPictures[problem.picture]} name={problem.picture} />
          </div>
          <div className="an-problem-list">
            {/* the section's label again, where the lines stand in a frame of their own (app/site.css, the held stage) */}
            <div className="an-problem-again" aria-hidden="true">
              <Label id="problem" />
            </div>
            <ol className="an-headaches">
              {problem.headaches.map((item, index) => (
                <li key={item.pain} className="an-headache" style={css({ "--k": index })}>
                  <ProblemFigure render={problemPictures[item.picture]} name={item.picture} />
                  <div className="an-headache-words" data-reveal>
                    <p className="an-pain">{item.pain}</p>
                    <p className="an-relief">
                      <ArrowRight size={18} aria-hidden="true" />
                      <span>{item.relief}</span>
                    </p>
                  </div>
                </li>
              ))}
            </ol>
            {/* where one line stands at a time (the held stage): which of them it is */}
            <p className="an-problem-count" aria-hidden="true">
              {problem.headaches.map((item, index) => (
                <span key={item.pain} style={css({ "--k": index })} />
              ))}
            </p>
          </div>
        </section>
      </div>

      <FiberBand />

      <section className="an-section an-services-section an-night" id="services" aria-labelledby="an-services-title">
        <div className="an-wrap">
          <Head id="services" title={servicesIntro.title} lede={servicesIntro.lede} />
          <div className="an-services">
            {services.map((service, index) => {
              const picture = servicePictures[service.picture];
              return (
                <article className="an-service" key={service.id} id={service.id}>
                  <figure className="an-service-picture" data-reveal="picture">
                    <div className="an-picture">
                      <LoopVideo render={picture} />
                    </div>
                    <figcaption>{service.caption}</figcaption>
                  </figure>
                  <div className="an-service-words" data-reveal style={css({ "--i": 1 })}>
                    <p className="an-service-tag">
                      <b>{two(index + 1)}</b>
                      <span>{service.tag}</span>
                    </p>
                    <h3>{service.name}</h3>
                    <p className="an-service-text">{service.text}</p>
                    <p className="an-deliverables-label">What you get back</p>
                    <ul className="an-deliverables">
                      {service.deliverables.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      <section className="an-repair" id="repair" aria-labelledby="an-repair-title">
        <RepairSequence>
          <Label id="repair" />
          <h2 className="an-title" id="an-repair-title">
            {repair.title}
          </h2>
          <p className="an-lede">{repair.lede}</p>
        </RepairSequence>
      </section>

      <section className="an-section an-industries-section an-night" id="industries" aria-labelledby="an-industries-title">
        <div className="an-wrap">
          <Head id="industries" title={industriesIntro.title} lede={industriesIntro.lede} />
        </div>
        <Industries />
      </section>

      <section className="an-section an-approach-section" id="approach" aria-labelledby="an-approach-title">
        <div className="an-wrap">
          <Head id="approach" title={approach.title} lede={approach.lede} />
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
            <div className="an-software" data-reveal>
              <img className="an-software-field" src={fieldLines.src} width={fieldLines.width} height={fieldLines.height} alt="" loading="lazy" decoding="async" />
              <div className="an-software-words">
                <h3>{approach.software.title}</h3>
                <p>{approach.software.text}</p>
              </div>
            </div>
            <figure className="an-lab" data-reveal="picture" style={css({ "--i": 1 })}>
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
              <Words text={teamIntro.title} />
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

      <section className="an-contact" id="contact" aria-labelledby="an-contact-title">
        <div className="an-contact-card">
          <span className="an-contact-field" aria-hidden="true" />
          <div className="an-contact-lead">
            <p className="an-label" data-reveal>
              <i className="an-label-mark" aria-hidden="true" />
              <span>Contact</span>
            </p>
            <h2 className="an-contact-title" id="an-contact-title" data-reveal="words" aria-label={contact.title}>
              <Words text={contact.title} />
            </h2>
            <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
              {contact.lede}
            </p>
            <p className="an-contact-mail" data-reveal style={css({ "--i": 2 })}>
              <span>Or write to us directly</span>
              <a href={`mailto:${CONTACT.email}`}>{CONTACT.email}</a>
            </p>
          </div>
          <div className="an-contact-form" data-reveal style={css({ "--i": 1 })}>
            <SiteContactForm to={CONTACT.email} />
          </div>
        </div>
      </section>
    </main>
  );
}
