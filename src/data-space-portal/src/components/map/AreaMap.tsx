import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { Bbox } from "../../api/types";
import { useConfig } from "../../config/ConfigContext";

export type DrawTool = "point" | "box";
export type DrawnShape = { kind: "point"; lon: number; lat: number } | { kind: "box"; bbox: Bbox };

const OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const EUROPE: Bbox = [-11, 34, 35, 64];
const MIN_BOX_PIXELS = 8;

/** Four decimals, about 10 m. */
const round = (v: number) => Math.round(v * 1e4) / 1e4;
const clamp = (v: number, limit: number) => Math.min(limit, Math.max(-limit, v));
const lonOf = (p: L.LatLng) => round(clamp(p.lng, 180));
const latOf = (p: L.LatLng) => round(clamp(p.lat, 90));

const latLngBounds = ([west, south, east, north]: Bbox) => L.latLngBounds([south, west], [north, east]);
const bboxOf = (b: L.LatLngBounds): Bbox => [lonOf(b.getSouthWest()), latOf(b.getSouthWest()), lonOf(b.getNorthEast()), latOf(b.getNorthEast())];

function shapeLayer(area: DrawnShape): L.Layer {
  return area.kind === "point"
    ? L.circleMarker([area.lat, area.lon], { radius: 7, className: "ptf-map-point", interactive: false })
    : L.rectangle(latLngBounds(area.bbox), { className: "ptf-map-box", interactive: false });
}

export interface AreaMapProps {
  label: string;
  area: DrawnShape | null;
  /** While set, the next click (point) or drag (box) on the map draws a shape and calls `onDraw`. */
  tool?: DrawTool | null;
  onDraw?: (shape: DrawnShape) => void;
  onCancel?: () => void;
  /** Called with the visible extent after every move of the map. */
  onView?: (bbox: Bbox) => void;
  className?: string;
}

export function AreaMap({ label, area, tool = null, onDraw, onCancel, onView, className }: AreaMapProps) {
  const config = useConfig().map;
  const tiles = config?.tiles ?? OSM_TILES;
  const attribution = config?.attribution ?? OSM_ATTRIBUTION;
  const view = config?.view ?? EUROPE;
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const initialArea = useRef(area);
  const callbacks = useRef({ onDraw, onCancel, onView });
  useEffect(() => {
    callbacks.current = { onDraw, onCancel, onView };
  });

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const map = L.map(el, { minZoom: 2, maxBounds: [[-90, -180], [90, 180]], maxBoundsViscosity: 1, zoomSnap: 0.5 });
    map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
    L.tileLayer(tiles, { attribution, noWrap: true, maxZoom: 19 }).addTo(map);
    const start = initialArea.current;
    if (start?.kind === "point") map.setView([start.lat, start.lon], 8);
    else map.fitBounds(latLngBounds(start?.bbox ?? view), { padding: [24, 24] });
    const report = () => callbacks.current.onView?.(bboxOf(map.getBounds()));
    map.on("moveend", report);
    report();
    const resize = new ResizeObserver(() => map.invalidateSize());
    resize.observe(el);
    mapRef.current = map;
    return () => {
      resize.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, [tiles, attribution, view]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !area) return;
    const layer = shapeLayer(area).addTo(map);
    return () => {
      layer.remove();
    };
  }, [area]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !tool) return;
    const el = map.getContainer();
    let drag: { start: L.LatLng; startPoint: L.Point; preview: L.Rectangle } | null = null;

    const down = (e: PointerEvent) => {
      if (e.button !== 0 || (e.target as Element).closest(".leaflet-control")) return;
      e.preventDefault();
      e.stopPropagation();
      const at = map.mouseEventToLatLng(e);
      if (tool === "point") {
        callbacks.current.onDraw?.({ kind: "point", lon: lonOf(at), lat: latOf(at) });
        return;
      }
      el.setPointerCapture(e.pointerId);
      const preview = L.rectangle(L.latLngBounds(at, at), { className: "ptf-map-box", interactive: false }).addTo(map);
      drag = { start: at, startPoint: map.mouseEventToContainerPoint(e), preview };
    };
    const move = (e: PointerEvent) => drag?.preview.setBounds(L.latLngBounds(drag.start, map.mouseEventToLatLng(e)));
    const end = (e: PointerEvent) => {
      if (!drag) return;
      const { start, startPoint, preview } = drag;
      drag = null;
      preview.remove();
      if (e.type === "pointercancel" || map.mouseEventToContainerPoint(e).distanceTo(startPoint) < MIN_BOX_PIXELS) return;
      const bbox = bboxOf(L.latLngBounds(start, map.mouseEventToLatLng(e)));
      if (bbox[0] < bbox[2] && bbox[1] < bbox[3]) callbacks.current.onDraw?.({ kind: "box", bbox });
    };
    // Keyboard users move the map with the arrow keys and mark its centre with Enter.
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") callbacks.current.onCancel?.();
      if (e.key === "Enter" && tool === "point" && document.activeElement === el) {
        const at = map.getCenter();
        callbacks.current.onDraw?.({ kind: "point", lon: lonOf(at), lat: latOf(at) });
      }
    };

    map.dragging.disable();
    map.doubleClickZoom.disable();
    map.boxZoom.disable();
    el.classList.add("ptf-map-drawing");
    el.addEventListener("pointerdown", down, true);
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
    document.addEventListener("keydown", key);
    return () => {
      drag?.preview.remove();
      el.removeEventListener("pointerdown", down, true);
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", end);
      el.removeEventListener("pointercancel", end);
      document.removeEventListener("keydown", key);
      el.classList.remove("ptf-map-drawing");
      map.dragging.enable();
      map.doubleClickZoom.enable();
      map.boxZoom.enable();
    };
  }, [tool]);

  return <div ref={containerRef} className={`ptf-map${className ? ` ${className}` : ""}`} role="region" aria-label={label} />;
}
