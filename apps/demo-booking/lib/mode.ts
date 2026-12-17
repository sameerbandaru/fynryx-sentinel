import { DEFECTS } from "./defects";

export const MODE: "clean" | "defective" =
  process.env.NEXT_PUBLIC_DEMO_MODE === "defective" ? "defective" : "clean";

export function defectActive(id: string): boolean {
  return MODE === "defective" && DEFECTS.some((defect) => defect.id === id);
}
