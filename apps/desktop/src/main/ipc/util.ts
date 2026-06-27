import type { SidecarManager } from "../sidecar/manager";

/** POST JSON 到引擎的简写。 */
export function postJson<T = unknown>(
  sidecar: SidecarManager,
  path: string,
  body: unknown,
): Promise<T> {
  return sidecar.json<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
