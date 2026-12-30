import type { Delegation } from "../api/types";
import { scopeText } from "./offeringScope";
import type { Column } from "./Table";

export const delegationScopeColumns: Column<Delegation>[] = [
  { header: "Permitted actions", cell: (d) => d.scope.actions.join(", ") },
  { header: "Offerings", cell: (d) => ("allOfferings" in d.scope.data ? "All offerings of the providers" : scopeText(d.scope.data)) },
  { header: "Providers", cell: (d) => (d.scope.providers === "any" ? "Any provider" : d.scope.providers.join(", ")) },
  { header: "On behalf of", cell: (d) => d.onBehalfOf ?? "—" },
];
