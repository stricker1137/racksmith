"use client";

import { useState, type ReactNode } from "react";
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
  const [focused, setFocused] = useState(false);
  const [draft, setDraft] = useState("");
  return <label className="field"><span>{label}</span><div className="input-wrap">
    <input type="number" min={min} max={max} step={step} inputMode={step === 1 ? "numeric" : "decimal"}
      value={focused ? draft : value ?? ""} placeholder={placeholder}
      onFocus={() => { setFocused(true); setDraft(value?.toString() ?? ""); }}
      onBlur={() => {
        setFocused(false);
        if (!draft && placeholder) onChange(null);
      }}
      onChange={(event) => {
        const input = event.currentTarget;
        setDraft(input.value);
        if (Number.isFinite(input.valueAsNumber)) onChange(input.valueAsNumber);
        else if (placeholder) onChange(null);
      }} />
    {unit && <span className="unit" aria-hidden="true">{unit}</span>}
  </div></label>;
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
