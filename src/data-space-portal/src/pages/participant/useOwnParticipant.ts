import { useQuery } from "../../api/apiContext";
import { useSession } from "../../auth/authContext";

export function useOwnParticipant() {
  const session = useSession();
  const id = session?.participantId ?? "";
  return { id, participant: useQuery((hub) => hub.getParticipant(id), [id]) };
}
