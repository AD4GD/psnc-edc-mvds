-- Tests the geometries of one dataset against a query area for the geo:* catalog filters (see README).
-- footprint: the JSON-LD node(s) holding the dataset's location; every WKT literal found anywhere below
-- it is used, e.g. both a dcat:bbox and a dcat:centroid. A literal that does not parse is skipped, so one
-- bad dataset cannot fail the whole catalog query.
-- relation: intersects | within (the dataset lies inside the area) | covers (the dataset covers the area).
-- Plain PL/pgSQL, so creating it does not need PostGIS; calling it does.
CREATE OR REPLACE FUNCTION edc_fc_geo_match(relation TEXT, footprint JSONB, area TEXT) RETURNS BOOLEAN
    LANGUAGE plpgsql
    IMMUTABLE AS
$$
DECLARE
    target  geometry := ST_GeomFromText(area, 4326);
    shapes  geometry[] := '{}';
    dataset geometry;
    wkt     TEXT;
BEGIN
    FOR wkt IN SELECT value #>> '{}'
               FROM jsonb_path_query(footprint, 'lax $.** ? (@.type() == "string")') AS value
        LOOP
            -- GeoSPARQL literals may start with a <CRS-IRI>; CRS84 (lon lat) is assumed either way
            CONTINUE WHEN wkt !~* '^\s*(<[^>]*>\s*)?(MULTI)?(POINT|LINESTRING|POLYGON)\s*(Z|M|ZM)?\s*\(';
            BEGIN
                -- longitudes beyond 180 (0..360 style) are folded back to -180..180
                shapes := shapes || ST_WrapX(ST_GeomFromText(regexp_replace(wkt, '^\s*<[^>]*>\s*', ''), 4326), 180, -360);
            EXCEPTION
                WHEN OTHERS THEN NULL;
            END;
        END LOOP;

    IF cardinality(shapes) = 0 THEN
        RETURN FALSE;
    END IF;
    dataset := ST_Collect(shapes);

    RETURN CASE relation
               WHEN 'intersects' THEN ST_Intersects(dataset, target)
               WHEN 'within' THEN ST_Within(dataset, target)
               WHEN 'covers' THEN ST_Covers(dataset, target)
        END;
END;
$$;
