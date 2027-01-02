import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";

const GAP_TO_INPUT = 4;
const GAP_TO_SCREEN_EDGE = 12;

/** Drop-down with search by typing. Text that does not point at one option does not stay. */
export function SearchSelect({ label, value, options, optionLabel, onChange }: {
  label: string;
  value: string;
  options: string[];
  optionLabel: (value: string) => string;
  onChange: (value: string) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<CSSProperties>({});
  const [active, setActive] = useState(0);
  // null until something is typed: then the whole list shows, with the chosen option marked
  const [text, setText] = useState<string | null>(null);

  const matching = (typed: string) => {
    const at = (o: string) => optionLabel(o).toLowerCase().indexOf(typed.trim().toLowerCase());
    return options.filter((o) => at(o) >= 0).sort((a, b) => Number(at(a) > 0) - Number(at(b) > 0));
  };
  const withCode = (typed: string, among: string[]) => among.findIndex((o) => o.toLowerCase() === typed.trim().toLowerCase());
  const shown = text === null ? options : matching(text);

  useEffect(() => {
    if (open) list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  // The list is placed on the screen, not in the page: a dialog would cut it off. So it does not follow the input.
  useEffect(() => {
    if (!open) return;
    const moved = (e: Event) => {
      if (e.target !== list.current && e.target !== input.current) setOpen(false);
    };
    window.addEventListener("scroll", moved, true);
    window.addEventListener("resize", moved);
    return () => {
      window.removeEventListener("scroll", moved, true);
      window.removeEventListener("resize", moved);
    };
  }, [open]);

  const show = () => {
    if (open || !input.current) return;
    const { left, width, bottom } = input.current.getBoundingClientRect();
    setPlace({ left, width, top: bottom + GAP_TO_INPUT, maxHeight: window.innerHeight - bottom - GAP_TO_INPUT - GAP_TO_SCREEN_EDGE });
    setActive(options.indexOf(value));
    setOpen(true);
  };

  const close = () => {
    setOpen(false);
    setText(null);
  };

  const pick = (option: string) => {
    onChange(option);
    close();
  };

  const search = (typed: string) => {
    show();
    setText(typed);
    setActive(Math.max(0, withCode(typed, matching(typed))));
  };

  const leave = () => {
    const found = text?.trim() ? options[withCode(text, options)] ?? (shown.length === 1 ? shown[0] : undefined) : undefined;
    if (found) pick(found);
    else close();
  };

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) show();
      else setActive((a) => Math.min(shown.length - 1, Math.max(0, a + (e.key === "ArrowDown" ? 1 : -1))));
    } else if (e.key === "Enter" && open) {
      e.preventDefault();
      if (shown[active]) pick(shown[active]);
    } else if (e.key === "Escape") {
      close();
    }
  };

  return (
    <div className="form-field search-select">
      <label htmlFor={id}>{label}</label>
      <input ref={input} id={id} role="combobox" aria-expanded={open} aria-controls={`${id}-list`} aria-autocomplete="list"
        aria-activedescendant={open && shown[active] ? `${id}-${active}` : undefined}
        value={text ?? optionLabel(value)} autoComplete="off" autoCorrect="off" autoCapitalize="none" spellCheck={false}
        onFocus={(e) => e.currentTarget.select()} onClick={show} onKeyDown={onKeyDown}
        onChange={(e) => search(e.target.value)} onBlur={leave} />
      {open && (
        // keeps the focus in the input, otherwise its blur would close the list before the click
        <ul ref={list} id={`${id}-list`} role="listbox" aria-label={label} style={place} onMouseDown={(e) => e.preventDefault()}>
          {shown.map((o, i) => (
            <li key={o} id={`${id}-${i}`} role="option" aria-selected={o === value} className={i === active ? "active" : undefined} onClick={() => pick(o)}>
              {optionLabel(o)}
            </li>
          ))}
          {shown.length === 0 && <li className="text-muted">Nothing found</li>}
        </ul>
      )}
    </div>
  );
}
