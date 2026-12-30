import { lazy, Suspense } from "react";
import type { AreaMapProps } from "./AreaMap";

const AreaMap = lazy(() => import("./AreaMap").then((m) => ({ default: m.AreaMap })));

/** The map with Leaflet loaded on first use. */
export function LazyAreaMap(props: AreaMapProps) {
  return (
    <Suspense fallback={<div className={`ptf-map ptf-skeleton${props.className ? ` ${props.className}` : ""}`} />}>
      <AreaMap {...props} />
    </Suspense>
  );
}
