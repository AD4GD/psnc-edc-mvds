import type { BrandConfig } from "./brand";

// The palette and the skin hang off these body classes (index.css, brand.css).
export function applyBrand(brand: BrandConfig | undefined): void {
  if (!brand) {
    return;
  }
  document.body.classList.add("branded", `brand-${brand.id}`);
  if (brand.documentTitle) {
    document.title = brand.documentTitle;
  }
  if (brand.favicon) {
    const icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (icon) {
      icon.type = "image/png";
      icon.href = brand.favicon;
    }
  }
}
