/** The ways the words a question turns on are mistyped, read as meant (ADR-0099 amendment 4): "whcih ply fails first", "wher is the max
 * shear". Only the reading uses them; the message is kept as typed. */
const TYPOS: [RegExp, string][] = [
  [/\b(?:whcih|wich|whihc|whitch|wihch|hwich)\b/gi, "which"], [/\b(?:wher|whre|wehre)\b/gi, "where"], [/\b(?:waht|wht|whta|wat)\b/gi, "what"],
  [/\b(?:fials|failes|fale)\b/gi, "fails"], [/\b(?:fial|fai|faill)\b/gi, "fail"], [/\bteh\b/gi, "the"], [/\b(?:frist|fisrt|firts)\b/gi, "first"],
  [/\b(?:tnesion|tensoin|tenson|tensin)\b/gi, "tension"], [/\b(?:marix|matirx|martix)\b/gi, "matrix"], [/\b(?:cupon|copuon|cuopon)\b/gi, "coupon"], [/\bdose(?=\s+(?:it|the|this|my)\b)/gi, "does"], [/\b(?:guage|gague)\b/gi, "gauge"],
  [/\b(?:trsut|turst|tust)\b/gi, "trust"], [/\b(?:acurate|accurrate|accuarte|acurrate)\b/gi, "accurate"],
  [/\b(?:convereged|convered|conveged)\b/gi, "converged"],
];
export const spelled = (text: string): string => TYPOS.reduce((out, [typo, word]) => out.replace(typo, word), text);
