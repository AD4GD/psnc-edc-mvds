import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useInfiniteQuery, useQuery } from "../../api/apiContext";
import type { CatalogueArea, CatalogueOffering } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { countryName, formatDateTime, mediaTypeLabel } from "../../components/format";
import { onRequest } from "../../components/offeringScope";
import { ParticipantPicker, type PickerOption } from "../../components/ParticipantPicker";
import { useDebounced } from "../../components/useDebounced";
import { Badge, Empty, ErrorText, Icon, PageHeader } from "../../components/ui";
import { AreaFilterPanel, AreaFilterToggle } from "./CatalogueAreaFilter";
import { CatalogueGate } from "./CatalogueGate";

const PAGE_SIZE = 12;
const KEYWORDS_ON_CARD = 3;

export function OfferingBadges({ offering }: { offering: CatalogueOffering }) {
  return (
    <span className="ptf-badges ptf-badges-tight">
      {offering.visibility.openToAllMembers ? <Badge tone="neutral">All participants</Badge> : <Badge tone="info">Restricted</Badge>}
      {onRequest(offering) && (
        <Badge tone="warning" title="The provider decides on each request (12.7)">
          On request
        </Badge>
      )}
    </span>
  );
}

function placeholderKind(offering: CatalogueOffering): { icon: string; label: string } {
  const types = offering.mediaTypes.join(" ");
  if (/tiff|geo|shp|kml/.test(types)) return { icon: "map", label: "Geospatial data" };
  if (/csv|spreadsheet|excel/.test(types)) return { icon: "table_chart", label: "Tabular data" };
  if (/json|xml/.test(types)) return { icon: "data_object", label: "Structured data" };
  return { icon: "dataset", label: "Dataset" };
}

function OfferingPlaceholder({ offering }: { offering: CatalogueOffering }) {
  const { icon, label } = placeholderKind(offering);
  return (
    <div className="ptf-offering-media ptf-offering-placeholder" aria-hidden="true">
      <span className="ptf-offering-placeholder-icon">
        <Icon name={icon} />
      </span>
      <span className="ptf-offering-placeholder-label">{label}</span>
    </div>
  );
}

function OfferingImage({ offering }: { offering: CatalogueOffering }) {
  const [failed, setFailed] = useState(false);
  if (!offering.image || failed) return <OfferingPlaceholder offering={offering} />;
  return (
    <div className="ptf-offering-media">
      <img src={offering.image} alt="" loading="lazy" decoding="async" onError={() => setFailed(true)} />
    </div>
  );
}

function OfferingCard({ offering: o }: { offering: CatalogueOffering }) {
  const hidden = o.keywords.length - KEYWORDS_ON_CARD;
  return (
    <Link to={`/catalogue/${o.id}`} className="ptf-offering">
      <OfferingImage offering={o} />
      <div className="ptf-offering-body">
        <h2 className="ptf-offering-title">{o.title}</h2>
        <p className="ptf-offering-meta">
          <Icon name="business" />
          <span>{o.provider.name}</span>
        </p>
        {o.spatial && (
          <p className="ptf-offering-meta">
            <Icon name="location_on" />
            <span>{o.spatial}</span>
          </p>
        )}
        <p className="ptf-offering-description">{o.description}</p>
        {o.keywords.length > 0 && (
          <ul className="ptf-offering-keywords" aria-label="Keywords">
            {o.keywords.slice(0, KEYWORDS_ON_CARD).map((k) => (
              <li key={k} className="ptf-chip">
                {k}
              </li>
            ))}
            {hidden > 0 && <li className="ptf-chip">+{hidden}</li>}
          </ul>
        )}
        <div className="ptf-offering-footer">
          <span>{o.mediaTypes.map(mediaTypeLabel).join(", ")}</span>
          <OfferingBadges offering={o} />
        </div>
      </div>
    </Link>
  );
}

function GhostCard() {
  return (
    <li aria-hidden="true">
      <div className="ptf-offering ptf-offering-ghost">
        <div className="ptf-offering-media ptf-skeleton" />
        <div className="ptf-offering-body">
          <span className="ptf-skeleton ptf-skeleton-title" />
          <span className="ptf-skeleton ptf-skeleton-line ptf-skeleton-short" />
          <span className="ptf-skeleton ptf-skeleton-line" />
          <span className="ptf-skeleton ptf-skeleton-line" />
          <span>
            <span className="ptf-skeleton ptf-skeleton-chip" />
            <span className="ptf-skeleton ptf-skeleton-chip" />
          </span>
          <div className="ptf-offering-footer">
            <span className="ptf-skeleton" />
            <span className="ptf-skeleton" />
          </div>
        </div>
      </div>
    </li>
  );
}

/** Calls `onReached` when the element comes within a screen of the viewport, and again after each load while it stays there. */
function useApproach(onReached: () => void, enabled: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || !enabled) return;
    const observer = new IntersectionObserver((entries) => entries.some((e) => e.isIntersecting) && onReached(), { rootMargin: "0px 0px 100% 0px" });
    observer.observe(el);
    return () => observer.disconnect();
  }, [onReached, enabled]);
  return ref;
}

function CatalogueList() {
  const session = useSession();
  const [text, setText] = useState("");
  const q = useDebounced(text.trim());
  const [provider, setProvider] = useState<PickerOption | null>(null);
  const [keyword, setKeyword] = useState("");
  const [area, setArea] = useState<CatalogueArea | null>(null);
  const [mapOpen, setMapOpen] = useState(false);
  const mapPanelId = useId();
  const keywords = useQuery((hub) => hub.listCatalogueKeywords(), []);
  const offerings = useInfiniteQuery(
    (hub, range) => hub.listCatalogue({ q: q || undefined, providerId: provider?.value, keyword: keyword || undefined, area: area ?? undefined, ...range }),
    [q, provider?.value, keyword, area],
    PAGE_SIZE,
  );
  const { items, total, loading, error, hasMore } = offerings;
  const end = useApproach(offerings.loadMore, hasMore && !loading && !error);
  const ghosts = loading ? Math.min(PAGE_SIZE, total === undefined ? 8 : total - items.length) : 0;

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Catalogue"
        subtitle="Offerings of the participants, collected from their connectors by the catalogue service. Select an offering to see its policies and how to request it."
      />
      <div className="ptf-filters">
        <input
          className="ptf-input"
          type="search"
          aria-label="Search the catalogue"
          placeholder="Search by title, description, keyword or provider"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <ParticipantPicker
          value={provider}
          onChange={setProvider}
          placeholder="Provider"
          search={(hub, query, limit) =>
            hub.listDirectory({ q: query, limit }).then((page) => ({
              total: page.total,
              items: page.items.map((e) => ({ value: e.participantId, label: e.name, detail: countryName(e.country) })),
            }))
          }
        />
        <select className="ptf-input" aria-label="Keyword" value={keyword} onChange={(e) => setKeyword(e.target.value)}>
          <option value="">All keywords</option>
          {(keywords.data ?? []).map((k) => (
            <option key={k.value} value={k.value}>
              {k.value} ({k.offerings})
            </option>
          ))}
        </select>
        <AreaFilterToggle area={area} open={mapOpen} panelId={mapPanelId} onToggle={() => setMapOpen((open) => !open)} onClear={() => setArea(null)} />
      </div>
      {mapOpen && <AreaFilterPanel id={mapPanelId} area={area} onChange={setArea} />}
      {total !== undefined && (
        <p className="ptf-muted ptf-catalogue-summary">
          {total === 1 ? "1 offering" : `${total} offerings`}.
          {items[0] && ` The catalogue service last collected the catalogues on ${formatDateTime(items[0].indexedAt)}.`}{" "}
          {session
            ? "A restricted offering is listed only for the participants its provider admits."
            : "Offerings restricted to some participants are listed only for them after signing in."}
        </p>
      )}
      {!loading && !error && items.length === 0 ? (
        <Empty>No offering matches the filter.</Empty>
      ) : (
        <ul className="ptf-catalogue-grid" aria-busy={loading}>
          {items.map((o) => (
            <li key={o.id}>
              <OfferingCard offering={o} />
            </li>
          ))}
          {Array.from({ length: ghosts }, (_, i) => (
            <GhostCard key={`ghost-${i}`} />
          ))}
        </ul>
      )}
      <div ref={end} />
      {error && (
        <div className="ptf-stack" style={{ marginTop: 16 }}>
          <ErrorText error={error} />
          <div>
            <button className="btn btn-secondary" onClick={offerings.retry}>
              Try again
            </button>
          </div>
        </div>
      )}
      {!hasMore && items.length > PAGE_SIZE && <p className="ptf-catalogue-end">All {total} offerings are shown.</p>}
      <p className="ptf-sr-only" aria-live="polite">
        {total !== undefined && !loading ? `${items.length} of ${total} offerings shown.` : ""}
      </p>
    </div>
  );
}

export function CataloguePage() {
  return (
    <CatalogueGate>
      <CatalogueList />
    </CatalogueGate>
  );
}
