import { useParams } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import { MeasureDetail } from "../../components/MeasureDetail";
import { MEASURE_LABELS } from "../../components/format";
import { PageHeader, QueryView } from "../../components/ui";

export function MeasurePage() {
  const { measureId = "" } = useParams();
  const measure = useQuery((hub) => hub.getMeasure(measureId), [measureId]);

  return (
    <div className="page">
      <QueryView query={measure}>
        {(m) => (
          <>
            <PageHeader title={MEASURE_LABELS[m.type]} back={{ to: "/participant", label: "Overview" }} section="3.7" />
            <MeasureDetail measure={m} viewer="participant" />
          </>
        )}
      </QueryView>
    </div>
  );
}
