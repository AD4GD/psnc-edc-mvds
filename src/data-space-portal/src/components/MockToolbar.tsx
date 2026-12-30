import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { errorMessage } from "../api/apiContext";
import { useMock } from "../auth/authContext";
import { useConfig } from "../config/ConfigContext";
import { MOCK_BRAND_KEY } from "../config/loadConfig";
import type { ProfileOverrides } from "../mock/profile";
import { FrameworkMessage } from "./framework";
import { Modal, Notice } from "./ui";
import { groupUsers, landingFor } from "./navigation";

const BRANDS = [
  { id: "pcss", label: "PCSS (default)" },
  { id: "ceads", label: "CEADS" },
  { id: "sage", label: "SAGE" },
];

// The brand is resolved before the first render (main.tsx), so a change reloads the page.
function switchBrand(id: string): void {
  try {
    localStorage.setItem(MOCK_BRAND_KEY, id);
  } catch {
    return;
  }
  window.location.reload();
}

/** Shown only with `useMocks`: switches the user, flips profile options and simulates outside events. */
export function MockToolbar() {
  const mock = useMock();
  const { brand } = useConfig();
  const navigate = useNavigate();
  const [showProfile, setShowProfile] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  if (!mock) return null;

  const switchTo = (id: string) => {
    mock.switchTo(id);
    const user = mock.users.find((u) => u.id === id);
    navigate(landingFor(user?.session ?? null));
  };

  const simulate = async () => {
    setMessage(null);
    try {
      const id = await mock.simulateCommunityRegistration();
      setMessage({ tone: "success", text: `The community platform submitted a member registration (${id}). It is now in the issuer's verification queue.` });
    } catch (err) {
      setMessage({ tone: "danger", text: errorMessage(err) });
    }
  };

  const set = (patch: Partial<ProfileOverrides>) => mock.setOverrides({ ...mock.overrides, ...patch });

  return (
    <>
      <div className="mock-bar">
        <span className="mock-bar-label">Mock data</span>
        <label className="ptf-muted" htmlFor="mock-user">
          Acting as
        </label>
        <select id="mock-user" className="ptf-input" value={mock.currentUserId} onChange={(e) => switchTo(e.target.value)}>
          {groupUsers(mock.users).map(([group, users]) => (
            <optgroup key={group} label={group}>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.label} — {u.detail}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        <label className="ptf-muted" htmlFor="mock-brand">
          Brand
        </label>
        <select id="mock-brand" className="ptf-input" value={brand.id} onChange={(e) => switchBrand(e.target.value)}>
          {BRANDS.map((b) => (
            <option key={b.id} value={b.id}>
              {b.label}
            </option>
          ))}
        </select>
        <button className="btn btn-secondary" onClick={() => setShowProfile(true)}>
          Profile options
        </button>
        <button className="btn btn-secondary" onClick={simulate}>
          Simulate a community registration
        </button>
        <button
          className="btn btn-secondary"
          onClick={() => {
            if (window.confirm("Reset all mock data to the seed?")) mock.reset();
          }}
        >
          Reset data
        </button>
      </div>
      {message && (
        <div className="mock-notice">
          <Notice tone={message.tone}>
            <FrameworkMessage text={message.text} />{" "}
            <button className="btn btn-secondary btn-sm" onClick={() => setMessage(null)}>
              Dismiss
            </button>
          </Notice>
        </div>
      )}
      {showProfile && (
        <Modal
          title="Profile options"
          onClose={() => setShowProfile(false)}
          actions={
            <button className="btn btn-primary" onClick={() => setShowProfile(false)}>
              Done
            </button>
          }
        >
          <p className="ptf-modal-description">
            The mock serves the CEADS profile 0.2. These options change the profile parameters the portal adapts to.
          </p>
          <label className="ptf-check">
            <input type="checkbox" checked={mock.overrides.delegation} onChange={(e) => set({ delegation: e.target.checked })} />
            <span>
              <strong>P23 Delegation enabled</strong>
              <br />
              <span className="ptf-muted">CEADS: not enabled; no CEADS scenario requires it yet.</span>
            </span>
          </label>
          <label className="ptf-check">
            <input type="checkbox" checked={mock.overrides.accessAuthorization} onChange={(e) => set({ accessAuthorization: e.target.checked })} />
            <span>
              <strong>P28 Access authorization</strong>
              <br />
              <span className="ptf-muted">CEADS: enabled, with the policy, registry and credential mechanisms. The hub receives access requests.</span>
            </span>
          </label>
          <label className="ptf-check">
            <input
              type="checkbox"
              checked={mock.overrides.accessAuthorization && mock.overrides.passingOn}
              disabled={!mock.overrides.accessAuthorization}
              onChange={(e) => set({ passingOn: e.target.checked })}
            />
            <span>
              <strong>P28 Passing on</strong>
              <br />
              <span className="ptf-muted">CEADS: permitted. The holder may admit others where the provider's approval allows it.</span>
            </span>
          </label>
          <label className="ptf-check">
            <input type="checkbox" checked={mock.overrides.communityRegistration} onChange={(e) => set({ communityRegistration: e.target.checked })} />
            <span>
              <strong>P26 Community registration</strong>
              <br />
              <span className="ptf-muted">CEADS: data sharing initiatives appointed by the consortium; the issuer repeats the register lookup.</span>
            </span>
          </label>
          <div className="ptf-field">
            <span className="ptf-field-label">P25 Natural persons</span>
            <select className="ptf-input" value={mock.overrides.naturalPersons} onChange={(e) => set({ naturalPersons: e.target.value as ProfileOverrides["naturalPersons"] })}>
              <option value="throughCommunity">Admitted only through a community (CEADS)</option>
              <option value="direct">Admitted, also through the onboarding portal</option>
              <option value="notAdmitted">Not admitted (core default)</option>
            </select>
          </div>
          <label className="ptf-check">
            <input type="checkbox" checked={mock.overrides.catalogue} onChange={(e) => set({ catalogue: e.target.checked })} />
            <span>
              <strong>P27 Catalogue service</strong>
              <br />
              <span className="ptf-muted">CEADS: operated. Without it, the portal has no catalogue page.</span>
            </span>
          </label>
          <label className="ptf-check">
            <input
              type="checkbox"
              checked={mock.overrides.catalogue && mock.overrides.catalogueForVisitors}
              disabled={!mock.overrides.catalogue}
              onChange={(e) => set({ catalogueForVisitors: e.target.checked })}
            />
            <span>
              <strong>P27 Public listing</strong>
              <br />
              <span className="ptf-muted">Visitors who are not signed in see the offerings open to all participants. CEADS: open decision.</span>
            </span>
          </label>
        </Modal>
      )}
    </>
  );
}
