import { useRef } from "react";
import { Icon } from "./ui";

/** Page numbers to show: the first, the last and the neighbours of the current one, with gaps as null. A gap of one page shows that page. */
function pageNumbers(current: number, count: number): (number | null)[] {
  const shown = [...new Set([0, current - 1, current, current + 1, count - 1])].filter((n) => n >= 0 && n < count).sort((a, b) => a - b);
  return shown.flatMap((n, i) => {
    const gap = i > 0 ? n - shown[i - 1] : 1;
    return gap === 1 ? [n] : gap === 2 ? [n - 1, n] : [null, n];
  });
}

export function Pager({ offset, limit, total, onChange }: { offset: number; limit: number; total: number; onChange: (offset: number) => void }) {
  const ref = useRef<HTMLElement>(null);
  if (total <= limit) return null;
  const count = Math.ceil(total / limit);
  const current = Math.min(Math.floor(offset / limit), count - 1);
  const go = (page: number) => {
    onChange(page * limit);
    const card = ref.current?.closest(".ptf-card") ?? ref.current;
    if (card && card.getBoundingClientRect().top < 0) card.scrollIntoView({ block: "start", behavior: "smooth" });
  };
  return (
    <nav ref={ref} className="ptf-pager" aria-label="Pages">
      <span className="ptf-pager-range">
        {current * limit + 1}–{Math.min(total, (current + 1) * limit)} of {total}
      </span>
      <span className="ptf-pager-pages">
        <button type="button" className="ptf-pager-button" aria-label="Previous page" disabled={current === 0} onClick={() => go(current - 1)}>
          <Icon name="chevron_left" />
        </button>
        {pageNumbers(current, count).map((n, i) =>
          n === null ? (
            <span key={`gap-${i}`} className="ptf-pager-gap" aria-hidden="true">
              …
            </span>
          ) : (
            <button
              key={n}
              type="button"
              className={`ptf-pager-button${n === current ? " active" : ""}`}
              aria-label={`Page ${n + 1}`}
              aria-current={n === current ? "page" : undefined}
              onClick={() => go(n)}
            >
              {n + 1}
            </button>
          ),
        )}
        <button type="button" className="ptf-pager-button" aria-label="Next page" disabled={current >= count - 1} onClick={() => go(current + 1)}>
          <Icon name="chevron_right" />
        </button>
      </span>
    </nav>
  );
}
