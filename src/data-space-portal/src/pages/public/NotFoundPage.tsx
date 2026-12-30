import { Link } from "react-router-dom";
import { Notice, PageHeader } from "../../components/ui";

export function NotFoundPage() {
  return (
    <div className="page">
      <PageHeader title="Page not found" />
      <Notice tone="warning">
        This page does not exist. <Link to="/">Go to the home page</Link>
      </Notice>
    </div>
  );
}
