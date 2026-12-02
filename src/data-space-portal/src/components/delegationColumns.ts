import type { Delegation } from "../api/types";
import type { Column } from "./Table";

export const delegationScopeColumns: Column<Delegation>[] = [
  { header: "Permitted actions", cell: (d) => d.scope.actions.join(", ") },
  { header: "Data category", cell: (d) => d.scope.data.category ?? "—" },
  { header: "Offerings", cell: (d) => d.scope.data.offerings?.join(", ") || "—" },
  { header: "Providers", cell: (d) => (d.scope.providers === "any" ? "Any provider" : d.scope.providers.join(", ")) },
  { header: "On behalf of", cell: (d) => d.onBehalfOf ?? "—" },
];
