import { useId, useState } from "react";

/** Drop-down with search by typing. Text that does not point at one option does not stay. */
export function SearchSelect({ label, value, options, optionLabel, onChange }: {
  label: string;
  value: string;
  options: string[];
  optionLabel: (value: string) => string;
  onChange: (value: string) => void;
}) {
  const id = useId();
  // null when not searching: browsers list only options that match the field's text, so it is empty while one is searched
  const [text, setText] = useState<string | null>(null);

  const search = (typed: string) => {
    setText(typed);
    const picked = options.find((o) => optionLabel(o) === typed);
    if (picked) onChange(picked);
  };

  // Only on leaving: "in" is India's code, but also the start of Indonesia.
  const leave = () => {
    const wanted = (text ?? "").trim().toLowerCase();
    const matching = options.filter((o) => optionLabel(o).toLowerCase().includes(wanted));
    const found = options.find((o) => o.toLowerCase() === wanted) ?? (matching.length === 1 ? matching[0] : undefined);
    if (wanted && found) onChange(found);
    setText(null);
  };

  return (
    <div className="form-field">
      <label htmlFor={id}>{label}</label>
      <input id={id} list={`${id}-options`} value={text ?? optionLabel(value)} placeholder={optionLabel(value)}
        autoComplete="off" autoCorrect="off" autoCapitalize="none" spellCheck={false}
        onFocus={() => setText("")} onChange={(e) => search(e.target.value)} onBlur={leave} />
      <datalist id={`${id}-options`}>{options.map((o) => <option key={o} value={optionLabel(o)} />)}</datalist>
    </div>
  );
}
