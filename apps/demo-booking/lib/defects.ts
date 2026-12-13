import defects from "./defects.json";

export type DefectCategory = "functional" | "console_network" | "validation_ux";

export type Defect = {
  id: string;
  category: DefectCategory;
  route: string;
  difficulty: "easy" | "medium" | "hard";
  hint: string;
  expected: string;
};

export const DEFECTS = defects as Defect[];
