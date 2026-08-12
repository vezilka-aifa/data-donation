// Backend-facing dialect values and user-facing group order. Human-readable
// labels belong in the locale catalogs, not in this contract module.
// Keep values synchronized with donations/choices.py.
export const DIALECT_GROUP_DATA = [
  { id: "unknown", values: ["unknown"] },
  { id: "northWest", values: ["tetovski", "vratnicki", "skopskocrnogorski"] },
  { id: "northEast", values: ["kumanovski", "kratovski", "krivopalanecki", "ovcepolski"] },
  { id: "westCentral", values: ["prilepsko_bitolski", "kicevsko_porecki", "skopsko_veleski"] },
  {
    id: "westAndNorthwest",
    values: [
      "gostivarski", "goranski", "rekanski", "galicki", "debarski",
      "drimkolsko_golobrdski", "vevcansko_radoski", "struski", "ohridski",
      "gornoprespanski", "dolnoprespanski",
    ],
  },
  { id: "eastAndSouthEast", values: ["tikvesko_mariovski", "stipsko_kocanski", "strumicki", "malesevsko_pirinski"] },
  { id: "eastAndSouthSouthwest", values: ["nestramsko_kostenarski", "goricki", "kosturski"] },
  { id: "eastAndSouthSoutheast", values: ["solunsko_vodenski", "sersko_dramsko"] },
];

export const DIALECT_VALUES = [
  "standard",
  ...DIALECT_GROUP_DATA.flatMap((group) => group.values),
];
