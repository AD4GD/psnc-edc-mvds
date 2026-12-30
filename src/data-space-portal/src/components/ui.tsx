import { cloneElement, isValidElement, useId, useState, type ReactElement, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import type { QueryResult } from "../api/apiContext";
import type { TimingValue } from "../api/types";
import { FrameworkMessage } from "./framework";
import { timingText } from "./format";

export type Tone = "neutral" | "info" | "success" | "warning" | "danger";

const TONE_ICONS: Record<Tone, string> = {
  neutral: "info",
  info: "info",
  success: "check_circle",
  warning: "warning",
  danger: "error",
};

export function Icon({ name }: { name: string }) {
  return (
    <span className="material-icons-outlined" aria-hidden="true">
      {name}
    </span>
  );
}

const AREAS: Record<string, { label: string; to: string }> = {
  authority: { label: "Governing authority", to: "/authority" },
  issuer: { label: "Issuer", to: "/issuer/verification" },
  participant: { label: "Participant", to: "/participant" },
  community: { label: "Community", to: "/community/members" },
};

/** Home › area › parent page › this page, from the route and the page's `back` link. */
function Breadcrumbs({ title, back }: { title: ReactNode; back?: { to: string; label: string } }) {
  const { pathname } = useLocation();
  const area = AREAS[pathname.split("/")[1]];
  const crumbs: { label: string; to: string }[] = [{ label: "Home", to: "/" }];
  if (area && area.to !== pathname) crumbs.push(area);
  if (back && back.to !== area?.to) crumbs.push(back);
  if (pathname === "/") return null;
  return (
    <ol className="ptf-breadcrumbs">
      {crumbs.map((c) => (
        <li key={c.to}>
          <Link to={c.to}>{c.label}</Link>
        </li>
      ))}
      <li aria-current="page">{title}</li>
    </ol>
  );
}

export function PageHeader({
  title,
  subtitle,
  status,
  actions,
  back,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  status?: ReactNode;
  actions?: ReactNode;
  back?: { to: string; label: string };
}) {
  return (
    <header className="ptf-page-header">
      <div className="ptf-page-header-main">
        <Breadcrumbs title={title} back={back} />
        <div className="ptf-title-row">
          <h1>{title}</h1>
          {status}
        </div>
        {subtitle && <p className="subtitle">{subtitle}</p>}
      </div>
      {actions && (
        <div className="ptf-page-header-side">
          <div className="ptf-actions">{actions}</div>
        </div>
      )}
    </header>
  );
}

export function Card({
  title,
  actions,
  children,
  tone,
  boxed,
  className,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  tone?: Tone;
  /** A discrete item in a list, such as a credential. */
  boxed?: boolean;
  className?: string;
}) {
  return (
    <section className={`ptf-card${boxed ? " ptf-box" : ""}${tone ? ` ptf-card-${tone}` : ""}${className ? ` ${className}` : ""}`}>
      {(title || actions) && (
        <div className="ptf-card-head">
          {title && (
            <h2 className="ptf-card-title">
              {tone && <Icon name={TONE_ICONS[tone]} />}
              {title}
            </h2>
          )}
          {actions && <div className="ptf-actions">{actions}</div>}
        </div>
      )}
      <div className="ptf-card-body">{children}</div>
    </section>
  );
}

export interface FigureItem {
  label: string;
  value: ReactNode;
  icon: string;
  to?: string;
  danger?: boolean;
}

/** Large figures in a row, as "PCSS w liczbach" on pcss.pl. */
export function Figures({ items }: { items: FigureItem[] }) {
  return (
    <div className="figures">
      {items.map((f) => {
        const body = (
          <>
            <Icon name={f.icon} />
            <span className="figure-value">{f.value}</span>
            <span className="figure-label">{f.label}</span>
          </>
        );
        const className = `figure${f.danger ? " figure-danger" : ""}`;
        return f.to ? (
          <Link key={f.label} to={f.to} className={className}>
            {body}
          </Link>
        ) : (
          <div key={f.label} className={className}>
            {body}
          </div>
        );
      })}
    </div>
  );
}

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span className={`ptf-badge ptf-badge-${tone}`} title={title}>
      {children}
    </span>
  );
}

export function KeyValues({ rows }: { rows: [ReactNode, ReactNode][] }) {
  return (
    <dl className="ptf-kv">
      {rows.map(([k, v], i) => (
        <div key={i} className="ptf-kv-row">
          <dt>{k}</dt>
          <dd>{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Notice({ tone = "info", title, children }: { tone?: Tone; title?: ReactNode; children?: ReactNode }) {
  return (
    <div className={`ptf-notice ptf-notice-${tone}`} role={tone === "danger" ? "alert" : undefined}>
      <Icon name={TONE_ICONS[tone]} />
      <div className="ptf-notice-content">
        {title && <strong>{title}</strong>}
        {children && <div>{children}</div>}
      </div>
    </div>
  );
}

export function ErrorText({ error }: { error?: string | null }) {
  return error ? (
    <Notice tone="danger">
      <FrameworkMessage text={error} />
    </Notice>
  ) : null;
}

/** Confirms, next to its button, that an action succeeded. */
export function SuccessMark({ children }: { children: ReactNode }) {
  return (
    <span className="ptf-success-mark" role="status">
      <Icon name="check_circle" />
      {children}
    </span>
  );
}

/** Reports, next to its button, that an action ran but its outcome is negative. */
export function FailureMark({ children }: { children: ReactNode }) {
  return (
    <span className="ptf-success-mark ptf-failure-mark" role="status">
      <Icon name="error" />
      {children}
    </span>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="ptf-loading">
      <div className="spinner" />
      <span>{label}</span>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="ptf-empty">{children}</p>;
}

/** Renders the loading and error states of a query, and its data once loaded. */
export function QueryView<T>({ query, children }: { query: QueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.data === undefined) {
    return query.error ? <ErrorText error={query.error} /> : <Loading />;
  }
  return (
    <>
      {query.error && <ErrorText error={query.error} />}
      {children(query.data)}
    </>
  );
}

export function Mono({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <code className="ptf-mono" title={title ?? (typeof children === "string" ? children : undefined)}>
      {children}
    </code>
  );
}

export function Field({
  label,
  hint,
  children,
  error,
  wide,
  required,
  info,
}: {
  label: ReactNode;
  hint?: ReactNode;
  children: ReactNode;
  error?: string;
  /** Takes the whole row of a form grid. */
  wide?: boolean;
  required?: boolean;
  /** An explanation shown from an info icon next to the label. */
  info?: ReactNode;
}) {
  const control =
    required && isValidElement(children) && typeof children.type === "string"
      ? cloneElement(children as ReactElement<{ "aria-required"?: boolean }>, { "aria-required": true })
      : children;
  return (
    <label className={wide ? "ptf-field ptf-field-wide" : "ptf-field"}>
      <span className="ptf-field-label">
        {label}
        {required && <RequiredMark />}
        {info && <InfoTip>{info}</InfoTip>}
      </span>
      {control}
      {hint && <span className="ptf-field-hint">{hint}</span>}
      {error && (
        <span className="text-error">
          <FrameworkMessage text={error} />
        </span>
      )}
    </label>
  );
}

/** Shows on hover and on focus, so it also opens by keyboard and by tapping. */
export function InfoTip({ children }: { children: ReactNode }) {
  const id = useId();
  return (
    <span className="ptf-info">
      <button
        type="button"
        className="ptf-info-button"
        aria-label="More information"
        aria-describedby={id}
        onKeyDown={(e) => e.key === "Escape" && e.currentTarget.blur()}
      >
        <Icon name="info" />
      </button>
      <span role="tooltip" id={id} className="ptf-tooltip">
        {children}
      </span>
    </span>
  );
}

/** Screen readers get `aria-required` on the control instead. */
export function RequiredMark() {
  return (
    <span className="ptf-required" aria-hidden="true">
      *
    </span>
  );
}

export function Modal({ title, onClose, children, actions, wide }: { title: ReactNode; onClose: () => void; children: ReactNode; actions?: ReactNode; wide?: boolean }) {
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className={`modal ptf-modal${wide ? " ptf-modal-wide" : ""}`} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <h3>{title}</h3>
        <div className="ptf-modal-body">{children}</div>
        {actions && <div className="modal-actions">{actions}</div>}
      </div>
    </div>
  );
}

export function Timing({ value }: { value: TimingValue }) {
  return (
    <span className="ptf-timing">
      {timingText(value)}
      {value.provisional && (
        <span className="ptf-provisional" title="Placeholder value: not yet set by the governing authority (core Annex B)">
          provisional
        </span>
      )}
    </span>
  );
}

export function Tabs<K extends string>({ tabs, active, onChange }: { tabs: { key: K; label: ReactNode }[]; active: K; onChange: (key: K) => void }) {
  return (
    <div className="ptf-tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.key} role="tab" aria-selected={t.key === active} className={`ptf-tab${t.key === active ? " active" : ""}`} onClick={() => onChange(t.key)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Radio({
  name,
  checked,
  onChange,
  label,
  hint,
  disabled,
}: {
  name: string;
  checked: boolean;
  onChange: () => void;
  label: ReactNode;
  hint?: ReactNode;
  disabled?: boolean;
}) {
  return (
    <label className="ptf-radio">
      <input type="radio" name={name} checked={checked} onChange={onChange} disabled={disabled} />
      <span>
        <strong>{label}</strong>
        {hint && <span className="ptf-radio-hint">{hint}</span>}
      </span>
    </label>
  );
}

/** A modal that asks for a mandatory reason before running an action. */
export function ReasonDialog({
  title,
  description,
  label = "Reason",
  confirmLabel,
  tone = "primary",
  optional,
  busy,
  error,
  onConfirm,
  onClose,
  children,
}: {
  title: string;
  description?: ReactNode;
  label?: string;
  confirmLabel: string;
  tone?: "primary" | "danger";
  optional?: boolean;
  busy: boolean;
  error?: string | null;
  onConfirm: (reason: string) => void;
  onClose: () => void;
  children?: ReactNode;
}) {
  const [reason, setReason] = useState("");
  return (
    <Modal
      title={title}
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            className={`btn ${tone === "danger" ? "btn-danger" : "btn-primary"}`}
            disabled={busy || (!optional && !reason.trim())}
            onClick={() => onConfirm(reason.trim())}
          >
            {busy ? "Working…" : confirmLabel}
          </button>
        </>
      }
    >
      {description && <div className="ptf-modal-description">{description}</div>}
      {children}
      <Field label={label} required={!optional}>
        <textarea rows={4} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
      </Field>
      <ErrorText error={error} />
    </Modal>
  );
}
