import { useRef, useState } from "react";
import type { Bbox, CatalogueArea } from "../../api/types";
import type { DrawnShape, DrawTool } from "../../components/map/AreaMap";
import { LazyAreaMap } from "../../components/map/LazyAreaMap";
import { Icon } from "../../components/ui";

type Relation = "intersects" | "within";

const HINTS: Record<DrawTool, string> = {
  point: "Click the map to mark the point. Press Escape to cancel.",
  box: "Drag across the map to draw the rectangle. Press Escape to cancel.",
};

function summary(area: CatalogueArea): string {
  if (area.kind === "point") return "Contains the marked point";
  return area.relation === "within" ? "Inside the rectangle" : "Overlaps the rectangle";
}

function explanation(area: CatalogueArea | null): string {
  if (!area) return "Mark a point or draw a rectangle on the map, or move the map to the region and use the visible area.";
  const rule =
    area.kind === "point"
      ? "Shown are the offerings whose area contains the point."
      : area.relation === "within"
        ? "Shown are the offerings whose area lies entirely inside the rectangle."
        : "Shown are the offerings whose area overlaps the rectangle.";
  return `${rule} Offerings that state no area are left out.`;
}

const degrees = (v: number) => `${v.toFixed(4)}°`;

function Coordinates({ area }: { area: CatalogueArea }) {
  const rows: [string, number][] =
    area.kind === "point"
      ? [
          ["Longitude", area.lon],
          ["Latitude", area.lat],
        ]
      : [
          ["West", area.bbox[0]],
          ["South", area.bbox[1]],
          ["East", area.bbox[2]],
          ["North", area.bbox[3]],
        ];
  return (
    <dl className="ptf-area-coords">
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{degrees(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function AreaFilterToggle({ area, open, panelId, onToggle, onClear }: { area: CatalogueArea | null; open: boolean; panelId: string; onToggle: () => void; onClear: () => void }) {
  return (
    <span className="ptf-area-toggle">
      <button type="button" className={`ptf-input ptf-area-toggle-button${area ? " active" : ""}`} aria-expanded={open} aria-controls={panelId} onClick={onToggle}>
        <Icon name="location_on" />
        <span>{area ? summary(area) : "Location"}</span>
        <Icon name={open ? "expand_less" : "expand_more"} />
      </button>
      {area && !open && (
        <button type="button" className="ptf-area-clear" aria-label="Clear the location" onClick={onClear}>
          <Icon name="close" />
        </button>
      )}
    </span>
  );
}

export function AreaFilterPanel({ id, area, onChange }: { id: string; area: CatalogueArea | null; onChange: (area: CatalogueArea | null) => void }) {
  const [tool, setTool] = useState<DrawTool | null>(null);
  const [relation, setRelation] = useState<Relation>(area?.kind === "box" ? area.relation : "intersects");
  const visible = useRef<Bbox | null>(null);
  const showRelation = tool === "box" || (tool === null && area?.kind !== "point");

  const draw = (shape: DrawnShape) => {
    setTool(null);
    onChange(shape.kind === "point" ? shape : { ...shape, relation });
  };
  const changeRelation = (next: Relation) => {
    setRelation(next);
    if (area?.kind === "box") onChange({ ...area, relation: next });
  };
  const searchVisibleArea = () => {
    if (!visible.current) return;
    setTool(null);
    onChange({ kind: "box", bbox: visible.current, relation });
  };
  const toggleTool = (next: DrawTool) => setTool((current) => (current === next ? null : next));

  return (
    <section id={id} className="ptf-card ptf-area-panel" aria-label="Search by location">
      <div className="ptf-card-body">
        <div className="ptf-area-toolbar">
          <div className="ptf-segmented" role="group" aria-label="Mark on the map">
            <button type="button" aria-pressed={tool === "point"} onClick={() => toggleTool("point")}>
              <Icon name="location_on" /> Point
            </button>
            <button type="button" aria-pressed={tool === "box"} onClick={() => toggleTool("box")}>
              <Icon name="crop_square" /> Rectangle
            </button>
            <button type="button" onClick={searchVisibleArea}>
              <Icon name="fit_screen" /> Visible area
            </button>
          </div>
          {showRelation && (
            <label className="ptf-area-relation">
              <span>Offerings that</span>
              <select className="ptf-input" value={relation} onChange={(e) => changeRelation(e.target.value as Relation)}>
                <option value="intersects">overlap the rectangle</option>
                <option value="within">lie inside the rectangle</option>
              </select>
            </label>
          )}
          <button
            type="button"
            className="btn btn-secondary btn-sm ptf-area-reset"
            disabled={!area}
            onClick={() => {
              setTool(null);
              onChange(null);
            }}
          >
            Clear
          </button>
        </div>
        <p className="ptf-muted ptf-area-hint" aria-live="polite">
          {tool ? HINTS[tool] : explanation(area)}
        </p>
        <LazyAreaMap
          label="Map of the search area"
          area={area}
          tool={tool}
          onDraw={draw}
          onCancel={() => setTool(null)}
          onView={(bbox) => {
            visible.current = bbox;
          }}
        />
        {area && <Coordinates area={area} />}
      </div>
    </section>
  );
}
