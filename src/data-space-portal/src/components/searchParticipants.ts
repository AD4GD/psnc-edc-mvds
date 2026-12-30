import type { HubApi } from "../api/HubApi";
import type { Page } from "../api/types";
import { countryName } from "./format";
import type { PickerOption } from "./ParticipantPicker";

/** Participants in the directory other than the excluded ones, with the DID as the value. */
export function searchOthers(...excludedIds: string[]) {
  return async (hub: HubApi, q: string, limit: number): Promise<Page<PickerOption>> => {
    // Enough more than shown, so that leaving out the excluded entries still fills the list.
    const page = await hub.listDirectory({ q, limit: limit + excludedIds.length });
    const others = page.items.filter((e) => !excludedIds.includes(e.participantId));
    return {
      total: page.total - (page.items.length - others.length),
      items: others.slice(0, limit).map((e) => ({ value: e.did, label: e.name, detail: countryName(e.country) })),
    };
  };
}
