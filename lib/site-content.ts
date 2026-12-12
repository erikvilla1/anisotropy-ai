/** Every word of the public site, in one place (ADR-0228). The home page (app/page.tsx) and its header and footer
 * (components/site-shell.tsx) read their copy from here, so a change of wording, a new service or a new industry is an edit
 * to this file and nothing else. The rules for the words are docs/brain/voice.md's: plain, specific, no number that nothing
 * backs, no customer named.
 *
 * To add a service: add an entry to `services`. `figure` picks the drawing beside it (components/site/figures); a service
 * without a drawing of its own takes "laminate". To add an industry: add an entry to `industries` the same way. */

export const company = {
  name: "Anisotropy",
  /** The line under the logo in the footer's title block and in the page's description. */
  descriptor: "Composites engineering",
  location: "San Diego, CA",
} as const;

/** The page's sections, in order. Each is one ply of the page's layup (components/site/layup-rail.tsx): eight sections, laid up
 * balanced and symmetric, [0/+45/90/−45]s. `nav` puts the section in the header. */
export type SectionId = "top" | "problem" | "services" | "repair" | "industries" | "approach" | "team" | "contact";
export type Section = { id: SectionId; label: string; angle: 0 | 45 | 90 | -45; nav?: boolean };
export const sections: readonly Section[] = [
  { id: "top", label: "Overview", angle: 0 },
  { id: "problem", label: "The problem", angle: 45 },
  { id: "services", label: "Services", angle: 90, nav: true },
  { id: "repair", label: "Repair, step by step", angle: -45 },
  { id: "industries", label: "Industries", angle: -45, nav: true },
  { id: "approach", label: "Approach", angle: 90, nav: true },
  { id: "team", label: "Team", angle: 45, nav: true },
  { id: "contact", label: "Contact", angle: 0, nav: true },
];

export const hero = {
  eyebrow: "Composites engineering",
  title: ["Hand us the", "composites problem."],
  lede: "Anisotropy is an engineering team that works only on composite structures. We find the damage, size it, design the repair and show the analysis behind it, for aerospace and defense.",
  primary: { label: "Talk to an engineer", href: "#contact" },
  secondary: { label: "See what we do", href: "#services" },
  /** The four beats the figure plays, each a word of the line under it and a caption on the figure. */
  beats: [
    { word: "Inspect", caption: "Indication found between plies 3 and 4" },
    { word: "Analyze", caption: "Stress around the crack front, ply by ply" },
    { word: "Repair", caption: "Stepped cutout, one ledge per ply" },
    { word: "Prove", caption: "Patch bonded, re-inspected, loads carried" },
  ],
  figure: "Laminate in section, eight plies",
} as const;

export const problem = {
  title: "Composites do not behave like metal.",
  lede: "Their strength depends on direction. Their damage hides under the surface. And the repair manual rarely covers the damage you actually have. That direction-dependence has a name, and we took it.",
  /** A headache a client brings, and what we do about it. */
  headaches: [
    {
      pain: "Damage turned up, and the repair manual stops short of it.",
      relief: "We design the repair for the damage you have, and write up why it holds.",
    },
    {
      pain: "The scan shows an indication. Nobody can say whether it matters.",
      relief: "We size it, model it and tell you what it means for the part.",
    },
    {
      pain: "Your stress group is booked and the part is waiting.",
      relief: "Composites are all we do, so your problem is not queued behind someone else's.",
    },
    {
      pain: "You got an answer, but not one you can defend.",
      relief: "Every number we hand over traces to an equation, a material source or a test.",
    },
  ],
} as const;

export type FigureId = "step-patch" | "wing" | "nde" | "laminate";
export type Service = {
  id: string;
  /** The short tag over the name. */
  tag: string;
  name: string;
  text: string;
  /** What the client gets back. */
  deliverables: readonly string[];
  figure: FigureId;
  /** The figure's caption. */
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
    figure: "step-patch",
    caption: "Stepped repair, plan view. Each ring is one ply.",
  },
  {
    id: "wing-repair",
    tag: "Structures",
    name: "Wing and structural repair",
    text: "Damage on wing skins, control surfaces and fins, assessed against what the structure has to carry. You get a repair that fits the part and its loads, not a generic patch.",
    deliverables: ["Damage assessment", "Repair drawing", "Substantiating analysis"],
    figure: "wing",
    caption: "Wing box, skin panel between ribs.",
  },
  {
    id: "nde",
    tag: "NDE",
    name: "Nondestructive evaluation",
    text: "Finding and sizing what the surface hides: delaminations, disbonds, porosity. We turn the inspection into an engineering answer, not just a picture.",
    deliverables: ["Inspection planning", "Defect sizing", "Disposition support"],
    figure: "nde",
    caption: "Ultrasonic C-scan with its A-scan trace.",
  },
];

export const servicesIntro = {
  title: "What we take on.",
  lede: "Three kinds of work today. The list grows with the problems clients bring, so if yours is composite and structural, ask.",
} as const;

export const repair = {
  title: "A step-patch repair, start to finish.",
  lede: "The work we are asked about most, drawn in section. Scroll to follow one repair from the first scan to the last calculation.",
  steps: [
    { name: "Map the damage", text: "Inspection sets the boundary: how wide, how deep, which plies." },
    { name: "Step the cutout", text: "Damaged material comes out one ply at a time, leaving a ledge on every ply to bond to." },
    { name: "Lay up the patch", text: "Repair plies go back in the orientation of the plies they replace, over a film of adhesive." },
    { name: "Cure and inspect", text: "Heat and vacuum consolidate the patch. A second inspection checks the bond." },
    { name: "Show it holds", text: "Analysis of the stepped bondline shows where the load transfers, step by step." },
  ],
} as const;

export type IndustryFigure = "aircraft" | "satellite" | "fin";
export type Industry = { id: string; name: string; text: string; parts: readonly string[]; figure: IndustryFigure };
/** What the two pictures of an industry are called under them: the render of the structure, and our drawing of its
 * composite parts. */
export const industryCaptions = { render: "Studio render", drawing: "Composite parts, drawn" } as const;
export const industriesIntro = {
  title: "Aerospace and defense, where composites carry the load.",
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
  /** Said of the team as a whole, as the lead gave it on 2026-11-14 (components/team-band.tsx), and of no one by name. */
  text: "Trained in structures and mechanics: two are pursuing PhDs in structural engineering, two hold a BS in structural engineering and one a BS in mechanical engineering. Between them they cover modeling and validation, fabrication and mechanical testing, and the software that connects them.",
  cohort: "Part of the Fall 2026 Launchpad cohort",
} as const;

export const contact = {
  title: "Bring us the headache.",
  lede: "Tell us about the part, the damage or the deadline. It goes straight to an engineer.",
  help: "The part and its material, what was found and how, and what you need back.",
  submit: "Open in your email app",
} as const;

/** The band of carbon fiber that closes the problem: the company's name, explained by the material itself. */
export const material = {
  word: "an·i·sot·ro·py",
  kind: "noun",
  meaning: "Having properties that depend on direction.",
  text: "Carbon fiber carries load along the fiber and very little across it. Every laminate, and every repair to one, is designed around that.",
  along: "Along the fiber",
  across: "Across the fiber",
  caption: "Unidirectional carbon fiber, close up",
} as const;

export const footer = {
  /** The way in for the team: the internal software, behind the sign-in. */
  teamLogin: { label: "Team login", href: "/login" },
  note: "The drawings and renders on this site are made to explain the work. None shows a customer's part.",
} as const;
