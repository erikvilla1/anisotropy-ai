/** The workspace's sections (ADR-0124): FEA, CAD and Laminate, in that order, each a tile on `/workspace` and a page of its own on the
 * shared shell. FEA opens blank and the chat or a pick sets it up for one kind of work, a coupon test today (`FEA_KINDS`). Each title is
 * the section's one name, written the same on its tile, its header, its project rows and its assistant (audit fea-screens-10). CAD is
 * a section again on the founder's word (ADR-0124, reversing decision D5 of ADR-0091 amendment 2), and makes a coupon or a plate from a
 * template since ADR-0149. */

export type WorkspaceId = "fea" | "cad" | "laminate";

export type Workspace = {
  id: WorkspaceId;
  title: string;
  eyebrow: string;
  /** One line under the title: what goes in and what comes out. */
  detail: string;
  href: string;
  /** Being built: the tile says so, and the page opens with what is there. */
  planned?: boolean;
};

export const WORKSPACE_ROOT = "/workspace";

export const WORKSPACES: readonly Workspace[] = [
  { id: "fea", title: "FEA", eyebrow: "FINITE ELEMENTS", detail: "Set up, solve and read a model ply by ply. Starts blank: say what you want to analyse.",
    href: `${WORKSPACE_ROOT}/fea` },
  { id: "cad", title: "CAD", eyebrow: "GEOMETRY", detail: "Make the part from a template and change its sizes by hand or by asking, then analyse it in FEA.",
    href: `${WORKSPACE_ROOT}/cad` },
  { id: "laminate", title: "Laminate", eyebrow: "LAMINATE", detail: "ABD matrices, strains, ply stresses and first-ply failure for a laminate under loads.",
    href: `${WORKSPACE_ROOT}/laminate` },
];

export function workspace(id: WorkspaceId): Workspace {
  const found = WORKSPACES.find((w) => w.id === id);
  if (!found) throw new Error(`no workspace ${id}`);
  return found;
}

/** The kinds of work an FEA project is set up for (ADR-0124). "none" is a project not set up yet; a project kept before there were
 * kinds is a coupon. */
export type FeaAnalysis = "none" | "coupon";

/** The wing's page (ADR-0118), a page of the FEA section since the wing joined it (ADR-0118 amendment 1). */
export const WING_HREF = `${WORKSPACE_ROOT}/wing`;

/** The wing on the CAD page (ADR-0156): the same wing project as its FEA page, its shape changed by hand or by asking. */
export const WING_CAD_HREF = `${WORKSPACE_ROOT}/cad/wing`;

/** The repair's page (ADR-0135), a page of the FEA section like the wing's. */
export const REPAIR_HREF = `${WORKSPACE_ROOT}/repair`;
/** The bonded joint's page (ADR-0184), a page of the FEA section like the repair's: two parts bonded along a stepped lap. */
export const JOINT_HREF = `${WORKSPACE_ROOT}/joint`;
/** The bolted joint's and the bolted patch's page (ADR-0236): a conversation, each answer worked by hand. */
export const BOLTED_HREF = `${WORKSPACE_ROOT}/bolted`;
/** The flush scarf repair's and the scarf joint's page (ADR-0243 amendment 3): a conversation, each answer worked by hand. */
export const SCARF_HREF = `${WORKSPACE_ROOT}/scarf`;
/** The page of a laminate worked by hand (ADR-0247): a conversation, each answer by laminate theory. */
export const PLIES_HREF = `${WORKSPACE_ROOT}/plies`;
/** The bonded joint on the CAD page (ADR-0184 amendment 35): the same joint its FEA page holds, its sizes changed on its drawing. */
export const JOINT_CAD_HREF = `${WORKSPACE_ROOT}/cad/joint`;
/** The patch repair on the CAD page (ADR-0157): the same repair the repair's FEA page holds, shaped by typed changes. */
export const REPAIR_CAD_HREF = `${WORKSPACE_ROOT}/cad/repair`;

/** Any part brought in as a STEP file (ADR-0172): read into its walls, planned from a sentence and solved, on a page of the FEA section.
 * Reached by one entry, "Bring a part (STEP)", on the workspace's start and beside the FEA import. */
export const PART_HREF = `${WORKSPACE_ROOT}/part`;
export const PART_ENTRY = "Bring a part (STEP)";
/** The part's page as its own title names it (app/workspace/part/page.tsx, written there as text for the site's title reader), and an
 * answer that opens it ("Opens Part analysis"). */
export const PART_TITLE = "Part analysis";

/** A kind of FEA work. A coupon is set up in the FEA project itself; a wing is a project of its own kind (ADR-0122) worked on its own
 * page, `href`, under FEA (ADR-0118 amendment 1); a stepped patch repair is worked on its own page too, kept in the browser as its
 * repair file (ADR-0135). */
export type FeaKindId = Exclude<FeaAnalysis, "none"> | "wing" | "repair" | "joint" | "bolted" | "scarf" | "plies";
export type FeaKind = { id: FeaKindId; title: string; detail: string; href?: string };
export const FEA_KINDS: readonly FeaKind[] = [
  { id: "coupon", title: "Coupon test", detail: "A test coupon in tension, compression, shear or bending, or a plate held on its edges under a load, set up from its material and layup." },
  { id: "wing", title: "Wing analysis", detail: "A composite wing over its flight envelope: every case's margins, stiffness and mass as you change it.", href: WING_HREF },
  { id: "repair", title: "Patch repair", detail: "A stepped patch bonded to a laminate: the bondline's stresses by hand as you change it, and its slice solved on request.", href: REPAIR_HREF },
  { id: "joint", title: "Bonded joint", detail: "Two parts bonded along a stepped lap: each adhesive's shear stress and the adherends' forces by hand as you change it.", href: JOINT_HREF },
  { id: "bolted", title: "Bolted joint", detail: "Plates or a patch held by rows of bolts: the load it fails at, what fails first and how the bolts share the load, by hand.", href: BOLTED_HREF },
  { id: "scarf", title: "Scarf repair", detail: "A laminate cut on a shallow slope with a patch bonded along it: the load it carries, what gives out first and the scarf length a load needs, by hand.", href: SCARF_HREF },
  { id: "plies", title: "Laminate by hand", detail: "A layup stated in values: its stiffness, its strain, the stress in each ply and the load its first ply fails at, by laminate theory.", href: PLIES_HREF },
];

/** The kinds a model reading a question may offer to set up (`/v1/workspace/questions`): those whose page it has been taught. A patch
 * repair is reached by its own fixed words until its chat is built (ADR-0135); a bonded joint by its pick, until its planner is
 * (ADR-0184); a bolted joint, a scarf and a laminate worked by hand by their own words (ADR-0236, ADR-0243, ADR-0247). */
export const ASKED_KINDS: readonly FeaKindId[] = FEA_KINDS.map((k) => k.id).filter((id) => id !== "repair" && id !== "joint" && id !== "bolted" && id !== "scarf" && id !== "plies");
/** The kinds the FEA start's chat offers as words to send: those its reading sets up, every kind since it reads a bonded joint
 * (ADR-0184 amendment 3). */
export const SAID_KINDS: readonly FeaKind[] = FEA_KINDS;

export function feaKind(id: FeaKindId): FeaKind {
  const found = FEA_KINDS.find((k) => k.id === id);
  if (!found) throw new Error(`no kind of FEA work ${id}`);
  return found;
}

/** The FEA page set up for a coupon: the address of every link that promises one (ADR-0124). */
export const COUPON_HREF = `${WORKSPACE_ROOT}/fea?for=coupon`;
