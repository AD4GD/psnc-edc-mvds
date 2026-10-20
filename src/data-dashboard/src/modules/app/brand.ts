export interface BrandLink {
  label: string;
  url: string;
  icon?: string;
}

export interface BrandCapability {
  icon: string;
  label: string;
  link: string;
}

export interface BrandPriority {
  icon: string;
  title: string;
  description: string;
  tone: 'green' | 'teal' | 'lime' | 'blue';
}

export interface BrandLanding {
  // browser tab and toolbar title of the landing page
  routeTitle: string;
  heading: string;
  // rendered on its own line under the heading, in the accent colour
  headingAccent?: string;
  headingSuffix?: string;
  lead?: string;
  intro: string;
  body?: string;
  heroImage: string;
  capabilitiesTitle: string;
  prioritiesTitle: string;
  priorityColumns?: number;
  links: { about?: BrandLink; documentation?: BrandLink; onboarding?: BrandLink; website?: BrandLink };
  learnMore: { title: string; body: string };
  footer: { title: string; body: string };
  capabilities: BrandCapability[];
  priorities: BrandPriority[];
}

// Selected by `brand.id` in app.config.json; the defaults come from assets/brand/<id>/brand.json
// and anything else in the `brand` block of app.config.json overrides them.
export interface BrandConfig {
  id: string;
  name?: string;
  subtitle?: string;
  // replaces the page title set in index.html
  documentTitle?: string;
  logo?: string;
  // "mark" is a square emblem shown next to the name, "wordmark" is a wide logo that carries it
  logoShape?: 'mark' | 'wordmark';
  favicon?: string;
  // without a landing the stock "Getting Started" page stays
  landing?: BrandLanding;
}
