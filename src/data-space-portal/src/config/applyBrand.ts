import { brandColors, type BrandConfig, type ThemeColors } from "./brand";

const kebab = (key: string) => key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`);

/** Sets the colour tokens of src/styles/base.css, the favicon and the document title. */
export function applyBrand(brand: BrandConfig): void {
  const root = document.documentElement;
  const colors = brandColors(brand);
  for (const key of Object.keys(colors) as (keyof ThemeColors)[]) {
    root.style.setProperty(`--color-${kebab(key)}`, colors[key]);
  }
  root.dataset.brand = brand.id;
  document.title = brand.documentTitle ?? `${brand.name} Data Space Portal`;
  if (brand.favicon) {
    const icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (icon) {
      icon.type = brand.favicon.endsWith(".svg") ? "image/svg+xml" : "image/png";
      icon.href = brand.favicon;
    }
  }
}
