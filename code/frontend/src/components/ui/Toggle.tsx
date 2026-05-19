import type { ReactNode } from "react";

interface ToggleProps {
  icon: ReactNode;
  label: string;
  checked: boolean;
  onChange: () => void;
}

export function Toggle({ icon, label, checked, onChange }: ToggleProps) {
  return (
    <div className="toggle-row">
      <div className="t-left">
        {icon}
        <span className="t-text">{label}</span>
      </div>
      <button
        className={`switch ${checked ? "on" : ""}`}
        role="switch"
        aria-checked={checked}
        onClick={onChange}
      >
        <span className="knob" />
      </button>
    </div>
  );
}
