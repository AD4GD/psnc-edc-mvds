/**
 * Stylised agricultural data network, grown from the CEADS mark aesthetic.
 * Kept identical to the connector dashboard hero art.
 */
export function CeadsNetworkArt() {
  return (
    <div className="hero-art" aria-hidden="true">
      <svg viewBox="0 0 460 360" xmlns="http://www.w3.org/2000/svg" role="img">
        <g fill="none" stroke="#2e6b45" strokeWidth="1.4" opacity="0.85">
          <path d="M230 350 C 230 250, 215 210, 180 180" />
          <path d="M230 350 C 230 250, 245 210, 285 175" />
          <path d="M230 300 C 230 240, 250 220, 300 210" />
          <path d="M230 300 C 230 250, 205 225, 150 220" />
          <path d="M230 250 C 230 200, 250 180, 330 140" />
          <path d="M230 250 C 230 210, 210 185, 130 150" />
          <path d="M230 210 L 230 90" />
        </g>

        {/* leaves */}
        <g fill="#3a9b4e" opacity="0.9">
          <path d="M198 214 c -26 -6 -46 4 -52 22 c 22 4 42 -4 52 -22 z" />
          <path d="M262 214 c 26 -6 46 4 52 22 c -22 4 -42 -4 -52 -22 z" />
          <path d="M214 168 c -22 -10 -42 -4 -50 12 c 20 8 40 4 50 -12 z" />
        </g>

        {/* connective network lines */}
        <g fill="none" stroke="#4f97f0" strokeWidth="1.2" opacity="0.5">
          <line x1="130" y1="150" x2="80" y2="110" />
          <line x1="330" y1="140" x2="390" y2="120" />
          <line x1="300" y1="210" x2="360" y2="245" />
          <line x1="150" y1="220" x2="90" y2="250" />
          <line x1="230" y1="90" x2="285" y2="55" />
          <line x1="230" y1="90" x2="175" y2="55" />
        </g>

        {/* nodes */}
        <g>
          <circle cx="230" cy="90" r="14" fill="#35a04a" />
          <circle cx="285" cy="55" r="10" fill="#2f7fbf" />
          <circle cx="175" cy="55" r="8" fill="#7bc043" />
          <circle cx="330" cy="140" r="12" fill="#2f7fbf" />
          <circle cx="390" cy="120" r="7" fill="none" stroke="#3a9b4e" strokeWidth="2" />
          <circle cx="130" cy="150" r="11" fill="#3a9b4e" />
          <circle cx="80" cy="110" r="7" fill="none" stroke="#4f97f0" strokeWidth="2" />
          <circle cx="300" cy="210" r="10" fill="#35a04a" />
          <circle cx="360" cy="245" r="8" fill="#2f7fbf" />
          <circle cx="150" cy="220" r="10" fill="#2f7fbf" />
          <circle cx="90" cy="250" r="6" fill="none" stroke="#7bc043" strokeWidth="2" />
        </g>
      </svg>
    </div>
  );
}
