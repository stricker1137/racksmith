"use client";

import { useId, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

export function Section({ title, icon, children, open = true }: { title: string; icon: ReactNode; children: ReactNode; open?: boolean }) {
  return <details className="section" open={open || undefined}>
    <summary>{icon}<span>{title}</span><ChevronDown className="chevron" size={16} /></summary>
    <div className="section-content">{children}</div>
  </details>;
}

export function NumberField({ label, value, onChange, min = 0, max, unit, step = 0.125, placeholder }: {
  label: string; value: number | null; onChange: (value: number | null) => void;
  min?: number; max?: number; unit?: string; step?: number; placeholder?: string;
}) {
  const id = useId();
  const [focused, setFocused] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const range = max === undefined ? `at least ${min}` : `from ${min} to ${max}`;
  return <div className="field"><label htmlFor={id}>{label}</label><div className="input-wrap">
    <input id={id} type="number" min={min} max={max} step={step === 1 ? 1 : "any"} inputMode={step === 1 ? "numeric" : "decimal"}
      value={focused ? draft : value ?? ""} placeholder={placeholder}
      aria-invalid={!!error && focused} aria-describedby={error ? `${id}-error` : undefined}
      onFocus={() => { setFocused(true); setDraft(value?.toString() ?? ""); setError(""); }}
      onBlur={() => {
        setFocused(false);
        if (!draft && !error) {
          if (placeholder && value !== null) onChange(null);
          else if (!placeholder) setError("Enter a number.");
        }
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          setDraft(value?.toString() ?? "");
          setError("");
        }
      }}
      onChange={(event) => {
        const input = event.currentTarget;
        const number = input.valueAsNumber;
        setDraft(input.value);
        if (!input.value && !input.validity.badInput) {
          setError("");
        } else if (!Number.isFinite(number)) {
          setError("Enter a number.");
        } else if (number < min || (max !== undefined && number > max)) {
          setError(`Enter a number ${range}${unit ? ` ${unit}` : ""}.`);
        } else if (step === 1 && !Number.isInteger(number)) {
          setError("Enter a whole number.");
        } else {
          setError("");
          if (number !== value) onChange(number);
        }
      }} />
    {unit && <span className="unit" aria-hidden="true">{unit}</span>}
  </div>{error && <small className="field-error" id={`${id}-error`} role="status">
    {error}{value !== null ? ` Still using ${value}${unit ? ` ${unit}` : ""}.` : ""}
  </small>}</div>;
}

export function SelectField<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly (readonly [T, string])[]; onChange: (value: T) => void;
}) {
  return <label className="field"><span>{label}</span><div className="input-wrap">
    <select value={value} onChange={(event) => onChange(event.target.value as T)}>
      {options.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
    </select><ChevronDown className="select-chevron" size={15} />
  </div></label>;
}
