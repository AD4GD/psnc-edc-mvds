export interface BrandLink {
  label: string;
  url: string;
  icon?: string;
}

export interface BrandPriority {
  icon: string;
  title: string;
  description: string;
  tone: "green" | "teal" | "lime" | "blue";
}

export interface BrandStep {
  title: string;
  description: string;
}

export interface BrandLanding {
  // "Join the <accent> Data Space": the heading is built around the accent word
  headingAccent: string;
  lead?: string;
  intro: string;
  body: string;
  heroImage: string;
  prioritiesTitle: string;
  priorityColumns?: number;
  links: { about: BrandLink; documentation: BrandLink; website: BrandLink; onboarding?: BrandLink };
  learnMore: { title: string; body: string };
  footer: { title: string; body: string };
  priorities: BrandPriority[];
  steps: BrandStep[];
}

// Selected by `brand.id` in app.config.json; the defaults come from /brand/<id>/brand.json and
// anything else in the `brand` block of app.config.json overrides them.
export interface BrandConfig {
  id: string;
  name: string;
  subtitle?: string;
  documentTitle?: string;
  logo: string;
  // "mark" is a square emblem shown next to the name, "wordmark" is a wide logo that carries it
  logoShape?: "mark" | "wordmark";
  favicon?: string;
  // without a landing the stock home page stays
  landing?: BrandLanding;
}
