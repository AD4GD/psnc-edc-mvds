/** The colour tokens every page uses (see src/styles/base.css). */
export interface ThemeColors {
  primary: string;
  primaryHover: string;
  primarySoft: string;
  onPrimary: string;
  link: string;
  heading: string;
  text: string;
  muted: string;
  background: string;
  surface: string;
  surfaceAlt: string;
  border: string;
  /** The light band behind page titles and the home masthead. */
  band: string;
}

export type SchemeId = "pcss" | "ceads" | "sage";

// PCSS follows pcss.pl: #0067A4 for headings and buttons, light blue bands, a light grey footer. The other schemes
// darken their brand greens until white text on them stays readable.
export const SCHEMES: Record<SchemeId, ThemeColors> = {
  pcss: {
    primary: "#0067a4",
    primaryHover: "#00548a",
    primarySoft: "#e6f0f7",
    onPrimary: "#ffffff",
    link: "#0067a4",
    heading: "#0067a4",
    text: "#1d1f22",
    muted: "#5b6573",
    background: "#f3f6f9",
    surface: "#ffffff",
    surfaceAlt: "#eaeaec",
    band: "#e2f1fd",
    border: "#dde2e8",
  },
  ceads: {
    primary: "#2b7a3b",
    primaryHover: "#22652f",
    primarySoft: "#e8f3ea",
    onPrimary: "#ffffff",
    link: "#1f6e33",
    heading: "#1f6e33",
    text: "#1c2420",
    muted: "#59695f",
    background: "#f3f6f3",
    surface: "#ffffff",
    surfaceAlt: "#e5ece6",
    band: "#e4f1e6",
    border: "#d8e2da",
  },
  sage: {
    primary: "#0f7b5f",
    primaryHover: "#0b624c",
    primarySoft: "#e3f3ee",
    onPrimary: "#ffffff",
    link: "#0c6650",
    heading: "#0c6650",
    text: "#1b2622",
    muted: "#56685f",
    background: "#f2f6f4",
    surface: "#ffffff",
    surfaceAlt: "#e2ebe7",
    band: "#ddf0e7",
    border: "#d6e2dc",
  },
};

/**
 * Selected by `brand.id` in app.config.json (default `pcss`). The defaults come from
 * /brand/<id>/brand.json, and any field in the `brand` block of app.config.json overrides them.
 */
export interface BrandConfig {
  id: string;
  name: string;
  subtitle?: string;
  documentTitle?: string;
  logo: string;
  // "wordmark" is a wide logo that carries the name, "mark" a square emblem shown next to the name
  logoShape?: "wordmark" | "mark";
  favicon?: string;
  scheme?: SchemeId;
  colors?: Partial<ThemeColors>;
  /** HTML shown at the top of the home page; see README, "Landing page". */
  landingHtml?: string;
}

export const DEFAULT_BRAND_ID = "pcss";

export function brandColors(brand: BrandConfig): ThemeColors {
  const scheme = brand.scheme && brand.scheme in SCHEMES ? brand.scheme : DEFAULT_BRAND_ID;
  return { ...SCHEMES[scheme as SchemeId], ...brand.colors };
}
