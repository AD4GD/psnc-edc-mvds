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
  /** Table headers, hovered rows and quiet panels. */
  surfaceAlt: string;
  border: string;
  /** The dark panel of the home page masthead, under white text. */
  hero: string;
}

export type SchemeId = "pcss" | "ceads" | "sage";

// PCSS takes #0067A4 (headings and buttons) from pcss.pl and the deep logo blue, the tint and the
// rules from the PCSS Trust Framework site. The other schemes darken their brand greens until white
// text on them stays readable.
export const SCHEMES: Record<SchemeId, ThemeColors> = {
  pcss: {
    primary: "#0067a4",
    primaryHover: "#00558a",
    primarySoft: "#e7f1f8",
    onPrimary: "#ffffff",
    link: "#0067a4",
    heading: "#0067a4",
    text: "#1b2430",
    muted: "#4d5b6e",
    background: "#f4f7fb",
    surface: "#ffffff",
    surfaceAlt: "#f4f7fb",
    border: "#dfe5ee",
    hero: "#01387d",
  },
  ceads: {
    primary: "#2b7a3b",
    primaryHover: "#22652f",
    primarySoft: "#e8f3ea",
    onPrimary: "#ffffff",
    link: "#1f6e33",
    heading: "#1f6e33",
    text: "#1c2420",
    muted: "#4f5f55",
    background: "#f4f7f4",
    surface: "#ffffff",
    surfaceAlt: "#f4f7f4",
    border: "#dbe5dd",
    hero: "#1d4f28",
  },
  sage: {
    primary: "#0f7b5f",
    primaryHover: "#0b624c",
    primarySoft: "#e3f3ee",
    onPrimary: "#ffffff",
    link: "#0c6650",
    heading: "#0c6650",
    text: "#1b2622",
    muted: "#4e6159",
    background: "#f3f7f5",
    surface: "#ffffff",
    surfaceAlt: "#f3f7f5",
    border: "#d8e4de",
    hero: "#0b4a3b",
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
  /** Shown in the home page masthead; the top bar `logo` may be the operator's instead. */
  dataSpaceLogo?: string;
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
