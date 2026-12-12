import type { CSSProperties, ReactNode } from "react";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { Hero } from "@/components/site/hero";
import { Opening } from "@/components/site/opening";
import { ArriveAtPlace } from "@/components/site/arrive-at-place";
import { SiteMotion } from "@/components/site/motion";
import { LayupRail } from "@/components/site/layup-rail";
import { RepairSequence } from "@/components/site/repair-sequence";
import { Industries } from "@/components/site/industries";
import { SiteContactForm } from "@/components/site/contact-form";
import { LoopVideo } from "@/components/site/loop-video";
import { NdeFigure, StepPatchPlan, WingFigure } from "@/components/site/figures/service-figures";
import { CONTACT } from "@/lib/contact-mail";
import { approach, contact, industriesIntro, material, problem, repair, sections, services, servicesIntro, teamIntro, type FigureId, type SectionId } from "@/lib/site-content";
import { basementMark, carbonTows, labMicroscopy, portraits } from "@/lib/site-media";
import { team } from "@/lib/team";
import "@/app/site.css";

const two = (n: number) => String(n).padStart(2, "0");
const plyLabel = (angle: number) => `${angle === 45 ? "+" : angle < 0 ? "−" : ""}${Math.abs(angle)}°`;
const css = (vars: Record<string, string | number>) => vars as CSSProperties;

/** A section's kicker: its number and name at the left of a hairline, its ply at the right. */
function Kicker({ id }: { id: SectionId }) {
  const index = sections.findIndex((section) => section.id === id);
  const section = sections[index];
  return (
    <p className="an-kicker an-mono" data-reveal>
      <b>{two(index)}</b>
      <span>{section.label}</span>
      <span className="an-ply">
        Ply {two(index + 1)} · {plyLabel(section.angle)}
        <i className="an-ply-glyph" aria-hidden="true" style={css({ "--angle": section.angle })} />
      </span>
    </p>
  );
}

/** A section's head: the kicker, then the title with the lede beside it. */
function Head({ id, title, lede }: { id: SectionId; title: string; lede: string }) {
  return (
    <>
      <Kicker id={id} />
      <div className="an-head">
        <h2 className="an-title" id={`an-${id}-title`} data-reveal>
          {title}
        </h2>
        <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
          {lede}
        </p>
      </div>
    </>
  );
}

/** A drawing in its plate, with its number and caption. */
function Plate({ number, caption, ratio, children }: { number: number; caption: string; ratio?: string; children: ReactNode }) {
  return (
    <figure className="an-plate" data-reveal style={css({ "--i": 1 })}>
      <div className="an-plate-stage" style={ratio ? css({ "--ratio": ratio }) : undefined}>
        {children}
      </div>
      <figcaption className="an-mono">
        <b>Fig. {two(number)}</b>
        <span>{caption}</span>
      </figcaption>
    </figure>
  );
}

/* The fibers in the band's picture run 43 degrees below the page's horizontal (measured from the picture), and the two
 * arrows are drawn to that: a long one along the fiber, a short one across it. */
const FIBER = (43 * Math.PI) / 180;
const ALONG = { x: Math.cos(FIBER), y: Math.sin(FIBER) };
const ACROSS = { x: Math.sin(FIBER), y: -Math.cos(FIBER) };
const at = (origin: number, unit: number, length: number) => (origin + unit * length).toFixed(1);

/** The band that closes the problem: carbon fiber, edge to edge, with the word the company is named for and the two
 * directions that make it true. The picture is generated (lib/site-media.ts); a loop of it plays when there is one. */
function FiberBand() {
  const [cx, cy] = [150, 150];
  return (
    <figure className="an-band" data-reveal>
      <div className="an-band-picture">
        <LoopVideo render={carbonTows} />
      </div>
      <svg className="an-band-axes" viewBox="0 0 300 300" aria-hidden="true">
        <defs>
          <marker id="an-axis-green" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M1 1 9 5 1 9" style={{ stroke: "#38c880" }} />
          </marker>
          <marker id="an-axis-ink" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M1 1 9 5 1 9" />
          </marker>
        </defs>
        <line className="is-along" x1={at(cx, ALONG.x, -128)} y1={at(cy, ALONG.y, -128)} x2={at(cx, ALONG.x, 128)} y2={at(cy, ALONG.y, 128)} markerStart="url(#an-axis-green)" markerEnd="url(#an-axis-green)" />
        <line x1={at(cx, ACROSS.x, -46)} y1={at(cy, ACROSS.y, -46)} x2={at(cx, ACROSS.x, 46)} y2={at(cy, ACROSS.y, 46)} markerStart="url(#an-axis-ink)" markerEnd="url(#an-axis-ink)" />
        <circle cx={cx} cy={cy} r="3" style={{ fill: "#000", stroke: "#38c880", strokeWidth: 1.25 }} />
        <text className="is-along" x={at(cx, ALONG.x, 128)} y={at(cy, ALONG.y, 128)} dx="14" dy="4">
          {material.along}
        </text>
        <text x={at(cx, ACROSS.x, 46)} y={at(cy, ACROSS.y, 46)} dx="12" dy="-2">
          {material.across}
        </text>
      </svg>
      <div className="an-band-inner an-wrap">
        <div className="an-band-words">
          <p className="an-band-word">
            {material.word}
            <span className="an-mono">{material.kind}</span>
          </p>
          <p className="an-band-meaning">{material.meaning}</p>
          <p className="an-band-text">{material.text}</p>
        </div>
        <figcaption className="an-mono an-band-caption">
          <b>Fig. 02</b> {material.caption}
        </figcaption>
      </div>
    </figure>
  );
}

const SERVICE_FIGURES: Record<FigureId, () => ReactNode> = { "step-patch": StepPatchPlan, wing: WingFigure, nde: NdeFigure, laminate: StepPatchPlan };

/** The public site's one page (ADR-0228): who Anisotropy is, what it takes on and for whom, read top to bottom in eight
 * sections, each one ply of the page's layup (lib/site-content.ts holds every word and the sections' order).
 *
 *   00 the hero            the statement, and a laminate in section that is inspected, analyzed, repaired and proved
 *   01 the problem         why composites are hard, and four headaches with what we do about each
 *   02 services            what we take on, each with its drawing
 *   03 the repair          one step-patch repair, played by the scroll
 *   04 industries          aerospace and defense: aircraft, spacecraft, fins
 *   05 approach            how an engagement runs, our own software, our own lab
 *   06 team                the five engineers
 *   07 contact             the form that writes an email
 *
 * A server component: the parts that move are client components of their own (components/site). */
export function SiteHome() {
  return (
    <main id="main" className="an-site">
      <Opening />
      <SiteMotion />
      <ArriveAtPlace />
      <LayupRail />
      <Hero />

      <section className="an-section" id="problem" aria-labelledby="an-problem-title">
        <div className="an-wrap">
          <Kicker id="problem" />
          <div className="an-problem-grid">
            <div className="an-problem-lead">
              <h2 className="an-title" id="an-problem-title" data-reveal>
                {problem.title}
              </h2>
              <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
                {problem.lede}
              </p>
            </div>
            <ol className="an-headaches">
              {problem.headaches.map((item) => (
                <li key={item.pain} className="an-headache" data-reveal>
                  <span className="an-mono an-headache-n" />
                  <p>
                    <span className="an-pain">{item.pain}</span>
                  </p>
                  <p className="an-relief">
                    <ArrowRight size={18} aria-hidden="true" />
                    <span>{item.relief}</span>
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </div>
        <FiberBand />
      </section>

      <section className="an-section" id="services" aria-labelledby="an-services-title">
        <div className="an-wrap">
          <Head id="services" title={servicesIntro.title} lede={servicesIntro.lede} />
          <div className="an-services">
            {services.map((service, index) => {
              const Figure = SERVICE_FIGURES[service.figure];
              return (
                <article className="an-service" key={service.id} id={service.id}>
                  <div data-reveal>
                    <p className="an-mono an-service-tag">
                      <b>{two(index + 1)}</b>
                      <span>{service.tag}</span>
                    </p>
                    <h3>{service.name}</h3>
                    <p className="an-service-text">{service.text}</p>
                    <p className="an-mono an-deliverables-label">What you get back</p>
                    <ul className="an-deliverables an-mono">
                      {service.deliverables.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <Plate number={index + 3} caption={service.caption}>
                    <Figure />
                  </Plate>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      <section className="an-section" id="repair" aria-labelledby="an-repair-title">
        <div className="an-wrap">
          <Head id="repair" title={repair.title} lede={repair.lede} />
        </div>
        <RepairSequence />
      </section>

      <section className="an-section" id="industries" aria-labelledby="an-industries-title">
        <div className="an-wrap">
          <Head id="industries" title={industriesIntro.title} lede={industriesIntro.lede} />
          <Industries />
        </div>
      </section>

      <section className="an-section" id="approach" aria-labelledby="an-approach-title">
        <div className="an-wrap">
          <Head id="approach" title={approach.title} lede={approach.lede} />
          <ol className="an-process">
            {approach.steps.map((step, index) => (
              <li key={step.name} data-reveal style={css({ "--i": index })}>
                <span className="an-mono">{two(index + 1)}</span>
                <h3>{step.name}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
          <div className="an-proof">
            <div className="an-software" data-reveal>
              <div>
                <h3>{approach.software.title}</h3>
                <p>{approach.software.text}</p>
              </div>
              <p className="an-mono an-software-foot">
                <span>In-house · proprietary</span>
                <span>Laminate · FE · repair</span>
              </p>
            </div>
            <figure className="an-lab" data-reveal style={css({ "--i": 1 })}>
              <img src={labMicroscopy.src} width={labMicroscopy.width} height={labMicroscopy.height} alt="Microscope image of a fractured composite test coupon" loading="lazy" decoding="async" />
              <figcaption>
                <strong>{approach.lab.text}</strong>
                <span className="an-mono">{approach.lab.caption}</span>
              </figcaption>
            </figure>
          </div>
        </div>
      </section>

      <section className="an-section" id="team" aria-labelledby="an-team-title">
        <div className="an-wrap">
          <Head id="team" title={teamIntro.title} lede={teamIntro.text} />
          <p className="an-cohort an-mono" data-reveal>
            <img src={basementMark.src} width={basementMark.width} height={basementMark.height} alt="UC San Diego, The Basement" loading="lazy" decoding="async" />
            <span>{teamIntro.cohort}</span>
          </p>
          <ul className="an-team-grid">
            {team.map((person, index) => {
              const portrait = person.photo ? portraits[person.photo] : undefined;
              const angle = sections[index % sections.length].angle;
              return (
                <li key={person.name} className="an-person" data-reveal style={css({ "--i": index, "--angle": angle })}>
                  <div className="an-person-frame">
                    {portrait ? <img src={portrait.src} width={portrait.width} height={portrait.height} alt={`Portrait of ${person.name}`} loading="lazy" decoding="async" /> : null}
                    <span className="an-mono an-person-ply" aria-hidden="true">
                      {plyLabel(angle)}
                    </span>
                  </div>
                  <h3>
                    {person.linkedin ? (
                      <a href={person.linkedin} target="_blank" rel="noopener noreferrer" aria-label={`${person.name} on LinkedIn (opens in a new tab)`}>
                        {person.name} <ArrowUpRight size={15} aria-hidden="true" />
                      </a>
                    ) : (
                      person.name
                    )}
                  </h3>
                  <p className="an-mono">{person.title}</p>
                </li>
              );
            })}
          </ul>
        </div>
      </section>

      <section className="an-section an-contact" id="contact" aria-labelledby="an-contact-title">
        <div className="an-wrap">
          <Kicker id="contact" />
          <div className="an-contact-grid">
            <div className="an-contact-lead">
              <h2 className="an-contact-title" id="an-contact-title" data-reveal>
                {contact.title}
              </h2>
              <p className="an-lede" data-reveal style={css({ "--i": 1 })}>
                {contact.lede}
              </p>
              <p className="an-contact-mail" data-reveal style={css({ "--i": 2 })}>
                <span className="an-mono">Or write to us directly</span>
                <a href={`mailto:${CONTACT.email}`}>{CONTACT.email}</a>
              </p>
            </div>
            <div data-reveal style={css({ "--i": 1 })}>
              <SiteContactForm to={CONTACT.email} />
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
