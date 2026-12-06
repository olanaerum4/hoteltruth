/** Operator details shown in the legal pages. Set these in the environment before launch. */
export const legal = {
  name: process.env.LEGAL_NAME || "Postkite",
  /** e.g. "Postkite AS, org.nr 123 456 789, Storgata 1, 0155 Oslo, Norway" */
  details: process.env.LEGAL_DETAILS || "",
  email: process.env.CONTACT_EMAIL || "support@postkite.net",
  country: process.env.LEGAL_COUNTRY || "Norway",
  updated: "6 December 2026",
};
