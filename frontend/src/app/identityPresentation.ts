import type { PrincipalView } from "../types/contracts";

/**
 * Format the authenticated Principal label shown by the Finance application.
 *
 * The input supplies only display metadata and the Finance authorization role.
 * App Platform identities may omit email by contract, so the function returns a
 * stable non-identity fallback without changing Principal state, performing I/O,
 * or treating mutable display metadata as an authorization value.
 */
export function formatPrincipalLabel(
  identity: Pick<PrincipalView, "email" | "role">,
): string {
  return `${identity.email ?? "App Platform member"} · ${identity.role}`;
}
