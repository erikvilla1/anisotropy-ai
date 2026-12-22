/** Every word of the public site, in one place (ADR-0228). The home page (app/page.tsx) and its header and footer
 * (components/site-shell.tsx) read their copy from here, so a change of wording, a new service or a new industry is an edit
 * to this file and nothing else. The rules for the words are docs/brain/voice.md's: plain, specific, no number that nothing
 * backs, no customer named.
 *
 * To add a service: add an entry to `services`. `picture` names its photograph in lib/site-media.ts (`servicePictures`); a
 * service without one of its own takes "laminate". To add an industry: add an entry to `industries` the same way. */

export const company = {
  name: "Anisotropy",
  /** The line under the logo in the footer's title block. */
  descriptor: "Composites engineering",
} as const;

/** The page's sections, in order. `nav` puts the section in the menu and the footer. */
export type SectionId = "top" | "repair" | "problem" | "services" | "industries" | "approach" | "team" | "contact";
export type Section = { id: SectionId; label: string; nav?: boolean };
export const sections: readonly Section[] = [
  { id: "top", label: "Overview" },
  { id: "repair", label: "A repair, start to finish" },
  { id: "problem", label: "The problem" },
  { id: "services", label: "Services", nav: true },
  { id: "industries", label: "Industries", nav: true },
  { id: "approach", label: "Approach", nav: true },
  { id: "team", label: "Team", nav: true },
  { id: "contact", label: "Contact", nav: true },
];

export const hero = {
  title: ["Hand us the", "composites", "problem."],
  lede: "Anisotropy is an engineering team that works only on composite structures. We find the damage, size it, design the repair and show the analysis behind it, for aerospace and defense.",
  primary: { label: "Let's work", href: "#contact" },
  /** The word of the sign in the first window's corner that the page goes on. It is not a link. */
  scroll: "Scroll",
  /** What the object beside the title is, for a reader who cannot see it. */
  object: "The Anisotropy mark, a triangle of three beams, in woven carbon fiber",
} as const;

/** A title's last words, which the page sets in the colours of an analysis's scale (ADR-0228 amendment 9): each title
 * below that has an `accent` ends with exactly those words. */
export const accentOf = (title: string, accent: string): readonly [string, string] => {
  if (!accent || !title.endsWith(accent)) return [title, ""];
  return [title.slice(0, title.length - accent.length).trimEnd(), accent];
};

/** The picture beside the problem's statement and beside each of its lines (lib/site-media.ts has the pictures). */
export type ProblemPicture = "direction" | "damage" | "indication" | "waiting" | "defend";
export const problem = {
  title: "Composites do not behave like metal.",
  accent: "like metal.",
  lede: "Their strength depends on direction. Their damage hides under the surface. And the repair manual rarely covers the damage you actually have. That direction-dependence has a name, and we took it.",
  picture: "direction",
  /** A headache a client brings, what we do about it, and the picture that stands beside it. */
  headaches: [
    {
      pain: "Damage turned up, and the repair manual stops short of it.",
      relief: "We design the repair for the damage you have, and write up why it holds.",
      picture: "damage",
    },
    {
      pain: "The scan shows an indication. Nobody can say whether it matters.",
      relief: "We size it, model it and tell you what it means for the part.",
      picture: "indication",
    },
    {
      pain: "Your stress group is booked and the part is waiting.",
      relief: "Composites are all we do, so your problem is not queued behind someone else's.",
      picture: "waiting",
    },
    {
      pain: "You got an answer, but not one you can defend.",
      relief: "Every number we hand over traces to an equation, a material source or a test.",
      picture: "defend",
    },
  ],
} as const satisfies { title: string; accent: string; lede: string; picture: ProblemPicture; headaches: readonly { pain: string; relief: string; picture: ProblemPicture }[] };

export type PictureId = "step-patch" | "wing" | "nde" | "laminate";
export type Service = {
  id: string;
  /** The short tag over the name. */
  tag: string;
  name: string;
  text: string;
  /** What the client gets back. */
  deliverables: readonly string[];
  picture: PictureId;
  /** What the photograph shows, in a line under it. */
  caption: string;
};

/** The services. Not final: the list is the lead's to settle, and this array is where it is settled. */
export const services: readonly Service[] = [
  {
    id: "step-patch",
    tag: "Bonded repair",
    name: "Step-patch repair",
    text: "Stepped and scarf repairs for damaged laminates. We set the cutout and the step geometry, lay out the patch ply by ply and analyze the bondline that has to carry the load.",
    deliverables: ["Repair design", "Ply-by-ply patch schedule", "Bondline stress analysis"],
    picture: "step-patch",
    caption: "A stepped cutout in a carbon laminate: one ledge for every ply.",
  },
  {
    id: "wing-repair",
    tag: "Structures",
    name: "Wing and structural repair",
    text: "Damage on wing skins, control surfaces and fins, assessed against what the structure has to carry. You get a repair that fits the part and its loads, not a generic patch.",
    deliverables: ["Damage assessment", "Repair drawing", "Substantiating analysis"],
    picture: "wing",
    caption: "A wing box with its skin cut away: ribs, spars and stringers.",
  },
  {
    id: "nde",
    tag: "NDE",
    name: "Nondestructive evaluation",
    text: "Finding and sizing what the surface hides: delaminations, disbonds, porosity. We turn the inspection into an engineering answer, not just a picture.",
    deliverables: ["Inspection planning", "Defect sizing", "Disposition support"],
    picture: "nde",
    caption: "An ultrasonic probe on a carbon panel: seeing under the surface.",
  },
];

export const servicesIntro = {
  title: "What we take on.",
  accent: "take on.",
  lede: "Three kinds of work today. The list grows with the problems clients bring, so if yours is composite and structural, ask.",
} as const;

export type RepairPicture = "scan" | "cutout" | "patch" | "inspect" | "analysis";
export const repair = {
  title: "A step-patch repair, start to finish.",
  accent: "start to finish.",
  lede: "The work we are asked about most. Scroll to follow one repair from the first scan to the last calculation.",
  steps: [
    { name: "Map the damage", text: "Inspection sets the boundary: how wide, how deep, which plies.", picture: "scan" },
    { name: "Step the cutout", text: "Damaged material comes out one ply at a time, leaving a ledge on every ply to bond to.", picture: "cutout" },
    { name: "Lay up the patch", text: "Repair plies go back in the orientation of the plies they replace, over a film of adhesive.", picture: "patch" },
    { name: "Cure and inspect", text: "Heat and vacuum consolidate the patch. A second inspection checks the bond.", picture: "inspect" },
    { name: "Show it holds", text: "Analysis of the stepped bondline shows where the load transfers, step by step.", picture: "analysis" },
  ],
  /** Under the last picture, where the colours are a calculation and not a photograph. */
  analysisNote: "Stress around a cutout, from the classical solution. Illustrative.",
} as const satisfies { title: string; accent: string; lede: string; steps: readonly { name: string; text: string; picture: RepairPicture }[]; analysisNote: string };

export type IndustryFigure = "aircraft" | "satellite" | "fin";
export type Industry = { id: string; name: string; text: string; parts: readonly string[]; figure: IndustryFigure };
export const industriesIntro = {
  title: "Aerospace and defense, where composites carry the load.",
  accent: "carry the load.",
  lede: "One sector, on purpose. These are the structures we take on.",
} as const;
export const industries: readonly Industry[] = [
  {
    id: "aircraft",
    name: "Fixed-wing aircraft",
    text: "Wing skins, control surfaces and access panels on fighter and trainer airframes.",
    parts: ["Wing skin", "Control surface", "Access panel"],
    figure: "aircraft",
  },
  {
    id: "space",
    name: "Satellites and spacecraft",
    text: "Bus panels, reflectors and deployable structures, where mass and stiffness decide the design.",
    parts: ["Reflector", "Bus panel", "Array substrate"],
    figure: "satellite",
  },
  {
    id: "fins",
    name: "Fins and control surfaces",
    text: "Fins for rockets, missiles and uncrewed aircraft: thin sections, high loads and no room for a bad bond.",
    parts: ["Skin", "Core", "Root fitting"],
    figure: "fin",
  },
];

export const approach = {
  title: "You get an answer you can check.",
  accent: "you can check.",
  lede: "A small team, one material class and a method that shows its working.",
  steps: [
    { name: "Scope", text: "A call about the part, the damage or the question. We say plainly whether we can help." },
    { name: "Assess", text: "We go through the drawings, the inspection data and the loads, and ask for what is missing." },
    { name: "Analyze", text: "Laminate theory and finite element models, checked against hand calculations and test data." },
    { name: "Deliver", text: "A report with the method, the assumptions and every reference, written to be reviewed." },
  ],
  software: {
    title: "Our own software, under the hood.",
    text: "We build the analysis software we work with: laminate analysis, finite element models and repair studies in one place. It stays in-house for now. You get the results, with the working shown.",
  },
  lab: {
    caption: "A fractured coupon from our own lab, under the microscope.",
    text: "We test what we model.",
  },
} as const;

export const teamIntro = {
  title: "Five engineers who only do composites.",
  accent: "only do composites.",
  /** Said of the team as a whole, as the lead gave it on 2026-11-14 (components/team-band.tsx), and of no one by name. */
  text: "Trained in structures and mechanics: two are pursuing PhDs in structural engineering, two hold a BS in structural engineering and one a BS in mechanical engineering. Between them they cover modeling and validation, fabrication and mechanical testing, and the software that connects them.",
  cohort: "Part of the Fall 2026 Launchpad cohort",
} as const;

export const contact = {
  title: "Bring us the headache.",
  accent: "the headache.",
  lede: "Tell us about the part, the damage or the deadline. It goes straight to an engineer.",
  help: "The part and its material, what was found and how, and what you need back.",
  submit: "Open in your email app",
  /** The line over the address, for a visitor who would sooner write than fill a form in. */
  direct: "Or write to us directly",
} as const;

/** The company's name, explained by the material itself: the words under the logo's triangle, on the screen the hero
 * opens into. */
export const material = {
  word: "an·i·sot·ro·py",
  kind: "noun",
  meaning: "Having properties that depend on direction.",
  text: "Carbon fiber carries load along the fiber and very little across it. Every laminate, and every repair to one, is designed around that.",
  along: "Along the fiber",
  across: "Across the fiber",
  caption: "Unidirectional carbon fiber, close up",
} as const;

/** The header's two controls: the button that opens the page's sections as a panel, and its word once the panel is open. */
export const menu = { open: "Menu", close: "Close" } as const;

export const footer = {
  /** The way in for the team: the internal software, behind the sign-in. */
  teamLogin: { label: "Team login", href: "/login" },
  note: "The pictures on this site are renders made to explain the work. None shows a customer's part or a real aircraft.",
} as const;
