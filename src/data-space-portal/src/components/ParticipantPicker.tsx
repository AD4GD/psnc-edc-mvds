import { useEffect, useId, useState } from "react";
import { useQuery } from "../api/apiContext";
import type { HubApi } from "../api/HubApi";
import type { Page } from "../api/types";
import { Icon } from "./ui";

export interface PickerOption {
  value: string;
  label: string;
  detail?: string;
}

const SHOWN = 8;

/** A search field offering the matching participants, in place of a select that would list them all. */
export function ParticipantPicker({
  value,
  onChange,
  search,
  placeholder = "Type part of the name",
}: {
  value: PickerOption | null;
  onChange: (option: PickerOption | null) => void;
  search: (hub: HubApi, q: string, limit: number) => Promise<Page<PickerOption>>;
  placeholder?: string;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  useEffect(() => {
    const timer = setTimeout(() => setQ(text.trim()), 250);
    return () => clearTimeout(timer);
  }, [text]);
  const results = useQuery((hub) => (open ? search(hub, q, SHOWN) : Promise.resolve(null)), [open, q]);
  const options = results.data?.items ?? [];

  // An input comes first, so that clicking the field's label focuses it rather than pressing the clear button.
  if (value) {
    return (
      <span className="ptf-picker">
        <input className="ptf-input" readOnly value={value.detail ? `${value.label} (${value.detail})` : value.label} />
        <button type="button" className="ptf-picker-clear" aria-label={`Remove ${value.label}`} onClick={() => onChange(null)}>
          <Icon name="close" />
        </button>
      </span>
    );
  }

  const choose = (option: PickerOption) => {
    onChange(option);
    setText("");
    setOpen(false);
  };
  const status = !results.data
    ? "Searching…"
    : options.length === 0
      ? "No participant matches."
      : results.data.total > options.length
        ? `${options.length} of ${results.data.total} shown. Type more of the name to narrow the list.`
        : null;

  return (
    <span className="ptf-picker">
      <input
        className="ptf-input"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={open && options[active] ? `${id}-${active}` : undefined}
        value={text}
        placeholder={placeholder}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
            setActive((a) => Math.min(a + 1, options.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && open && options[active]) {
            e.preventDefault();
            choose(options[active]);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && (
        <ul id={`${id}-list`} role="listbox" className="ptf-picker-list">
          {options.map((o, i) => (
            <li
              key={o.value}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setActive(i)}
              onClick={() => choose(o)}
            >
              <span>{o.label}</span>
              {o.detail && <span className="ptf-picker-detail">{o.detail}</span>}
            </li>
          ))}
          {status && (
            <li role="presentation" className="ptf-picker-note">
              {status}
            </li>
          )}
        </ul>
      )}
    </span>
  );
}
