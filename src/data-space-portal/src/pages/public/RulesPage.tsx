import { Card, PageHeader } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

export function RulesPage() {
  const p = useProfile();

  return (
    <div className="page">
      <PageHeader title="Data space rules" />
      <Card>
        <p>
          {p.dataSpace.name} applies the <strong>PCSS Trust Framework</strong>, version {p.coreVersion}, through its profile{" "}
          <strong>
            {p.dataSpace.id} {p.profileVersion}
          </strong>
          .
        </p>
        <p>
          The framework sets the rules under which organisations in the data space identify one another, are admitted, prove facts about themselves and
          exchange data under agreed policies. The profile records the choices this data space makes within those rules.
        </p>
        {p.frameworkUrl && (
          <p>
            <a href={p.frameworkUrl} target="_blank" rel="noopener noreferrer">
              Read the PCSS Trust Framework
            </a>
          </p>
        )}
      </Card>
    </div>
  );
}
