import { Link } from "react-router-dom";
export function Mark({ size = 34 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
    >
      <rect
        x="1"
        y="1"
        width="38"
        height="38"
        rx="11"
        fill="currentColor"
        opacity=".12"
      />
      <path
        d="M9 12.5h18a4.5 4.5 0 0 1 0 9h-6"
        stroke="currentColor"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
      <path
        d="m24 17-4 4.5 4 4.5M9 27.5h8M9 18.5h7"
        stroke="currentColor"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M28.5 27.5h2.5"
        stroke="currentColor"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
export function Brand({ home = "/" }: { home?: string }) {
  return (
    <Link to={home} className="brand">
      <Mark />
      <span>
        Relay<span className="brand-accent">Ledger</span>
      </span>
    </Link>
  );
}
