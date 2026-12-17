import { defectActive } from "./mode";

export { defectActive };

/** Returns the clean behavior unless this defect is active in defective mode. */
export function applyDefect<T>(id: string, clean: T, defective: T): T {
  return defectActive(id) ? defective : clean;
}
