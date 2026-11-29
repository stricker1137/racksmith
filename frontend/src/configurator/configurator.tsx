"use client";

import dynamic from "next/dynamic";
import {
  Box, Check, ChevronDown, CircleHelp, Download, Eye, EyeOff, FolderOpen, Layers3, Maximize, Move,
  Rotate3D, Ruler, Square, TriangleAlert, Wrench,
} from "lucide-react";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { inches, initial, request, saveFile, type Config, type Manifest, type Preset, type PresetId, type SavedConfig, type Tote } from "../api/model";
import type { View, Visibility } from "../viewer/scene";
import { NumberField, Section, SelectField } from "./fields";
import BuildPlans from "../plans/build-plans";

const Scene = dynamic(() => import("../viewer/scene"), { ssr: false, loading: () => <div className="viewer-empty">Starting the 3D viewer…</div> });
const views = [["iso", "Isometric"], ["front", "Front"], ["side", "Side"], ["top", "Top"]] as const;
const storageModes = [["totes", "Totes"], ["mixed", "Mixed"], ["shelves", "Shelves"]] as const;

function copyTote(preset: Preset): Tote {
  const { width, depth, height, body_width, body_depth, lip_width, lip_depth, clearance, lid_height } = preset;
  return { width, depth, height, body_width, body_depth, lip_width, lip_depth, clearance, lid_height };
}

export default function Configurator() {
  const [config, setConfig] = useState<Config>(initial);
  const [presets, setPresets] = useState<Record<PresetId, Preset>>({});
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [importError, setImportError] = useState("");
  const [benchError, setBenchError] = useState("");
  const [fittingBench, setFittingBench] = useState(false);
  const [retry, setRetry] = useState(0);
  const [view, setView] = useState<View>("iso");
  const [fitKey, setFitKey] = useState(0);
  const [ortho, setOrtho] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [visible, setVisible] = useState<Visibility>({ framing: true, plywood: true, totes: true });
  const file = useRef<HTMLInputElement>(null);
  const guide = useRef<HTMLDialogElement>(null);
  const skipDebounce = useRef(true);
  const lastWorking = useRef<Config | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    request<Record<PresetId, Preset>>("/v1/presets", undefined, controller.signal).then(setPresets).catch(() => {});
    return () => controller.abort();
  }, [retry]);

  useEffect(() => {
    const controller = new AbortController();
    const delay = skipDebounce.current ? 0 : 190;
    skipDebounce.current = false;
    const timer = window.setTimeout(async () => {
      setBusy(true);
      setError("");
      try {
        const next = await request<Manifest>("/v1/design", config, controller.signal);
        if (!controller.signal.aborted) {
          lastWorking.current = next.config;
          setManifest(next);
          if (config.version !== next.config.version) {
            setConfig((current) => current === config ? next.config : current);
          }
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setManifest(null);
          setError(err instanceof TypeError ? "The design service is unavailable. Check the connection and try again."
            : err instanceof Error ? err.message : "The design could not be calculated.");
        }
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    }, delay);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [config, retry]);

  function update(patch: Partial<Config>) {
    setBusy(true);
    setConfig((current) => ({ ...current, ...patch }));
  }

  function number<Key extends keyof Config>(key: Key, value: number | null) {
    if (value !== null) update({ [key]: value });
  }

  const preset = presets[config.preset];
  const presetOptions: [PresetId, string][] = Object.entries(presets).map(([id, entry]) => [id, entry.label]);
  if (!presets[config.preset] && config.preset !== "custom") presetOptions.push([config.preset, "Loading tote presets…"]);
  presetOptions.push(["custom", "Custom container"]);
  const currentTote = config.tote ?? (preset && copyTote(preset));
  const hasTotes = config.storage !== "shelves";
  const hasShelves = config.storage !== "totes";
  const toteDepth = currentTote?.[config.orientation === "short" ? "depth" : "width"];
  const mixedShelfDepth = config.shelves.mixed_depth ?? null;
  const displayedMixedDepth = mixedShelfDepth !== null && toteDepth !== undefined ? Math.min(mixedShelfDepth, toteDepth) : mixedShelfDepth;
  const offerLowerBench = hasTotes && (Boolean(benchError) || (config.bench.enabled && (config.bench.height > 42 || Boolean(error))));
  const selectedPart = manifest?.parts.find((part) => part.id === selected);
  const dimensions = manifest?.dimensions;

  function changePreset(id: PresetId) {
    if (id === "custom" && !currentTote) return;
    update({ preset: id, tote: id === "custom" ? currentTote : null, gap_override: null, fit_verified: false });
  }

  function changeTote(key: keyof Tote, value: number | null) {
    if (value !== null && currentTote) update({ tote: { ...currentTote, [key]: value }, fit_verified: false });
  }

  async function fitBench(lower = false) {
    setBenchError("");
    setFittingBench(true);
    try {
      const fitted = await request<Manifest>(`/v1/workbench-fit?lower=${lower}`, config);
      setConfig((current) => current === config ? fitted.config : current);
    } catch (err) {
      setBenchError(err instanceof TypeError ? "The design service is unavailable. Try fitting the worktop again."
        : err instanceof Error ? err.message : "The worktop could not be fitted.");
    } finally {
      setFittingBench(false);
    }
  }

  function restoreDesign() {
    if (!lastWorking.current) return;
    setBenchError("");
    setBusy(true);
    setConfig(lastWorking.current);
    setRetry((id) => id + 1);
  }

  async function loadDesign(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0];
    event.target.value = "";
    if (!picked) return;
    setImportError("");
    try {
      if (picked.size > 32768) throw new Error("The configuration exceeds 32 KB.");
      const saved = JSON.parse(await picked.text()) as SavedConfig | null;
      if (!saved || (saved.version !== 1 && saved.version !== 2)) throw new Error("Choose a Racksmith configuration file.");
      const validated = await request<Manifest>("/v1/design", saved);
      setConfig(validated.config);
      setManifest(validated);
    } catch (err) {
      setImportError(err instanceof SyntaxError ? "Choose a valid Racksmith JSON file."
        : err instanceof Error ? err.message : "The configuration could not be loaded.");
    }
  }

  return <>
    <header className="site-header">
      <div className="wrap header-inner">
        <a className="brand" href="#"><span className="brand-mark"><Box size={23} strokeWidth={2} /></span><span>racksmith<span className="brand-period">.</span></span></a>
        <nav aria-label="Main navigation"><a href="#configurator" className="nav-current">Designer</a><a href="#plans">Build plans</a></nav>
        <div className="header-actions">
          <input accept=".json,application/json" type="file" ref={file} hidden onChange={loadDesign} />
          <button className="button quiet" aria-label="Open design" onClick={() => file.current?.click()}><FolderOpen size={16} /><span>Open<span className="action-suffix"> design</span></span></button>
          <button className="button primary" aria-label="Save design" onClick={() => saveFile(new Blob([JSON.stringify(config, null, 2)], { type: "application/json" }), "racksmith-design.json")}>
            <Download size={16} /><span>Save<span className="action-suffix"> design</span></span>
          </button>
        </div>
      </div>
    </header>
    <main className="wrap main" id="configurator">
      <div className="intro">
        <h1>Storage rack designer</h1>
        <p>Build a rack around your totes, workbench, and the space you have.</p>
      </div>
      {importError && <p className="notice error" role="alert">{importError}</p>}
      <div className="workspace">
        <aside className="config-panel" aria-label="Rack configuration">
          <div className="panel-heading"><h2>Configuration</h2><span className="unit-tag">Imperial · in</span></div>
          <Section title="Storage type" icon={<Layers3 size={17} />}>
            <div className="segments" aria-label="Storage type">
              {storageModes.map(([mode, label]) => <button key={mode} type="button" aria-pressed={config.storage === mode}
                onClick={() => update({ storage: mode })}>{label}</button>)}
            </div>
          </Section>
          {hasTotes && <Section title="Containers" icon={<Box size={17} />}>
            <SelectField<PresetId> label="Tote preset" value={config.preset} options={presetOptions} onChange={changePreset} />
            {currentTote && <div className="tote-details"><span>Overall · W × D × H</span><strong>{currentTote.width} × {currentTote.depth} × {currentTote.height} in</strong></div>}
            <div className="field-grid two">
              <NumberField label="Tote quantity" value={config.quantity} min={1} max={120} step={1} onChange={(value) => number("quantity", value)} />
              <SelectField label="Opening" value={config.orientation} options={[["short", "Short side out"], ["long", "Long side out"]]} onChange={(orientation) => update({ orientation, gap_override: null })} />
            </div>
            <details className="subsection" open={config.preset === "custom" || undefined}>
              <summary>Runner fit and measurements <ChevronDown size={15} /></summary>
              <div className="subsection-content">
                <button className="link-button" onClick={() => guide.current?.showModal()}><CircleHelp size={15} /> Measurement guide</button>
                {currentTote && <div className="field-grid two">
                  {([["width", "Overall width"], ["depth", "Overall depth"], ["height", "Height with lid"],
                    ["body_width", "Body width"], ["body_depth", "Body depth"], ["lip_width", "Lip width"], ["lip_depth", "Lip depth"],
                    ["clearance", "Total clearance"], ["lid_height", "Above support lip"]] as const).map(([key, label]) =>
                    <NumberField key={key} label={label} unit="in" value={currentTote[key]}
                      min={key === "clearance" ? 0 : key === "lid_height" ? 0.000001 : 1}
                      max={key === "clearance" ? 3 : key === "lid_height" ? 4 : 60}
                      onChange={(value) => changeTote(key, value)} />)}
                  <NumberField label="Gap override" min={0.000001} max={65} value={config.gap_override} placeholder="Auto" unit="in"
                    onChange={(gap_override) => update({ gap_override })} />
                </div>}
                {manifest?.runner_gap != null && <div className="tote-details"><span>Runner gap {inches(manifest.runner_gap)}</span><strong>{inches(manifest.bearing ?? 0)} bearing per side</strong></div>}
                <label className="toggle-row"><span>I verified the tote measurements</span><input type="checkbox"
                  checked={config.fit_verified} onChange={(event) => update({ fit_verified: event.target.checked })} /></label>
              </div>
            </details>
          </Section>}
          <Section title="Available space" icon={<Ruler size={17} />}>
            <div className="field-grid three">
              {(["width", "height", "depth"] as const).map((key) => <NumberField key={key} label={key[0].toUpperCase() + key.slice(1)}
                min={1} max={144} value={config[key]} unit="in" onChange={(value) => number(key, value)} />)}
            </div>
            {hasTotes && <SelectField label="Arrangement" value={config.layout}
              options={[["auto", "Automatic"], ["manual", "Manual rows and columns"], ["compact", "Compact layout"], ["low", "Low height"], ["capacity", "Maximum capacity"]]}
              onChange={(layout) => update({ layout })} />}
            {hasTotes && config.layout === "manual" && <div className="field-grid two">
              <NumberField label="Rows" value={config.rows} min={1} max={12} step={1} onChange={(value) => number("rows", value)} />
              <NumberField label="Columns" value={config.columns} min={1} max={16} step={1} onChange={(value) => number("columns", value)} />
            </div>}
          </Section>
          {hasShelves && <Section title="Open shelving" icon={<Layers3 size={17} />}>
            <div className="field-grid two">
              {([["bays", "Shelf bays", 1, 6], ["levels", "Shelves per bay", 1, 10], ["width", "Shelf width", 8, 48],
                ["spacing", "Shelf spacing", 5, 36]] as const).map(([key, label, min, max], index) =>
                <NumberField key={key} label={label} min={min} max={max} unit={index >= 2 ? "in" : undefined} step={index < 2 ? 1 : 0.125}
                  value={config.shelves[key]} onChange={(value) => { if (value !== null) update({ shelves: { ...config.shelves, [key]: value } }); }} />)}
              {config.storage === "mixed"
                ? <NumberField label="Shelf depth" min={1} max={toteDepth} value={displayedMixedDepth} placeholder={toteDepth?.toString() ?? "Auto"}
                    unit="in" onChange={(mixed_depth) => update({ shelves: { ...config.shelves, mixed_depth } })} />
                : <NumberField label="Shelf depth" min={8} max={48} value={config.shelves.depth} unit="in"
                    onChange={(depth) => { if (depth !== null) update({ shelves: { ...config.shelves, depth } }); }} />}
              {config.storage === "mixed" && <SelectField label="Shelf end" value={config.shelves.side} options={[["left", "Left"], ["right", "Right"]]}
                onChange={(side) => update({ shelves: { ...config.shelves, side } })} />}
            </div>
            {config.storage === "mixed" && <>
              <p className="field-note">{mixedShelfDepth === null
                ? `Matches the tote depth${toteDepth !== undefined ? ` of ${toteDepth} in` : ""}. Enter a shallower depth to override it.`
                : displayedMixedDepth === mixedShelfDepth ? "Using your shelf depth override." : "The shelf depth is capped at the current tote depth."}</p>
              {mixedShelfDepth !== null && <button type="button" className="link-button"
                onClick={() => update({ shelves: { ...config.shelves, mixed_depth: null } })}>Match tote depth</button>}
            </>}
          </Section>}
          <Section title="Workbench" icon={<Wrench size={17} />} open={false}>
            <label className="toggle-row"><span>Include plywood worktop</span><input type="checkbox" checked={config.bench.enabled || fittingBench} disabled={fittingBench}
              onChange={(event) => {
                if (event.target.checked) void fitBench();
                else { setBenchError(""); update({ bench: { ...config.bench, enabled: false } }); }
              }} /></label>
            {fittingBench && <p className="field-note" role="status">Fitting a worktop to your storage…</p>}
            {benchError && <p className="field-error" role="alert">{benchError}</p>}
            {config.bench.enabled && <>
              <div className="field-grid two">
                {([["height", "Finished height", 18, 96], ["depth", "Workbench depth", 12, 96], ["overhang", "Top overhang", 0, 3]] as const)
                  .map(([key, label, min, max]) => <NumberField key={key} label={label} min={min} max={max} unit="in" value={config.bench[key]}
                    onChange={(value) => { if (value !== null) update({ bench: { ...config.bench, [key]: value } }); }} />)}
              </div>
              <p className="field-note">Finished depth includes coverage over the rear braces.</p>
              <button type="button" className="button" disabled={fittingBench} onClick={() => fitBench()}>Refit worktop</button>
            </>}
            {offerLowerBench && <>
              <button type="button" className="button" disabled={fittingBench} onClick={() => fitBench(true)}>Fit a lower bench</button>
              <p className="field-note">A lower bench may fit fewer totes.</p>
            </>}
          </Section>
        </aside>
        <section className="preview-card" aria-label="Rack preview">
          <div className="panel-heading viewer-heading"><h2><Box size={18} /> 3D preview</h2>
            <span className={error ? "status problem" : "status"} role="status">
              {error ? <TriangleAlert size={14} /> : busy ? <span className="spinner" /> : <Check size={15} />}
              {error ? "Needs attention" : busy ? "Updating" : "Ready"}
            </span>
          </div>
          <div className="viewport">
            {manifest ? <Scene manifest={manifest} view={view} fitKey={fitKey} orthographic={ortho} visible={visible} selected={selected} onSelect={setSelected} />
              : <div className="viewer-empty">{error ? <><TriangleAlert size={24} /><span role="alert">{error}</span>
                {lastWorking.current && <button className="button viewer-button" onClick={restoreDesign}>Restore last working design</button>}
                {!lastWorking.current && <button className="button viewer-button" onClick={() => setRetry((id) => id + 1)}>Recalculate</button>}
              </> : "Calculating your rack…"}</div>}
            {manifest && <>
              <div className="view-buttons" aria-label="Camera views">
                {views.map(([mode, title]) => <button type="button" key={mode} aria-pressed={view === mode}
                  onClick={() => { setView(mode); setFitKey((id) => id + 1); }}>{title}</button>)}
              </div>
              <div className="view-tools">
                <button className="icon-button" title="Fit to screen" aria-label="Fit to screen" onClick={() => setFitKey((id) => id + 1)}><Maximize size={17} /></button>
                <button className="icon-button" title={ortho ? "Use perspective camera" : "Use orthographic camera"}
                  aria-label="Orthographic camera" aria-pressed={ortho} onClick={() => setOrtho(!ortho)}>{ortho ? <Square size={17} /> : <Box size={17} />}</button>
              </div>
              {selectedPart && <button className="part-detail" onClick={() => setSelected(null)} title="Clear selection">
                <strong>{selectedPart.description} · {selectedPart.id}</strong><span>{selectedPart.dimensions.map((x) => inches(x)).join(" × ")}</span>
              </button>}
              {!selectedPart && <div className="view-hints"><Rotate3D size={15} /><span>Drag to orbit</span><Move size={14} /><span>Scroll or pinch to zoom</span></div>}
            </>}
          </div>
          <div className="viewer-footer">
            {(["framing", "plywood", "totes"] as const).map((key) => <button key={key} className="visibility" aria-pressed={visible[key]}
              onClick={() => setVisible({ ...visible, [key]: !visible[key] })}>
              {visible[key] ? <Eye size={15} /> : <EyeOff size={15} />} {key[0].toUpperCase() + key.slice(1)}
            </button>)}
          </div>
          <dl className="metrics" aria-label="Overall rack dimensions">
            {(["Width", "Height", "Depth"] as const).map((key, i) => <div key={key}><dt>{key}</dt><dd>{dimensions ? inches(dimensions[i]) : "—"}</dd></div>)}
            <div><dt>{hasTotes ? "Tote slots" : "Shelves"}</dt><dd>{manifest ? hasTotes ? manifest.capacity : config.shelves.bays * config.shelves.levels : "—"}</dd></div>
          </dl>
        </section>
      </div>
      {manifest?.warnings.map((warning) => <p key={warning} className="notice"><TriangleAlert size={17} />{warning}</p>)}
      <BuildPlans manifest={manifest} config={config} onStock={(stock) => update({ stock })} busy={busy} />
    </main>
    <footer className="site-footer"><div className="wrap"><strong>Racksmith</strong><span>Parametric storage rack plans</span></div></footer>
    <dialog ref={guide} className="guide">
      <div className="panel-heading"><h2>Measure your tote</h2><button className="button quiet" onClick={() => guide.current?.close()}>Close</button></div>
      <div className="guide-content">
        <div className="guide-figure" aria-hidden="true"><div className="guide-lid" /><div className="guide-lip" /><div className="guide-body" />
          <div className="guide-runner left" /><div className="guide-runner right" />
          <span className="guide-label overall">Overall width</span><span className="guide-label lip">Support span</span><span className="guide-label body">Body width</span>
        </div>
        <ol>
          <li><strong>Overall width, depth, and height.</strong> Measure across the widest points of the closed lid and from the bottom to the top.</li>
          <li><strong>Body width and depth.</strong> Measure the widest part of the body immediately below the supporting lip. Include ribs or handles that pass between runners.</li>
          <li><strong>Lip support span.</strong> Measure between the two outside edges of the flat underside that will rest on the runners. Repeat along both axes if you may rotate the tote.</li>
          <li><strong>Height above the support lip.</strong> Measure vertically from the bearing surface to the top of the closed lid.</li>
          <li><strong>Total slide clearance.</strong> Add clearance for both sides. The clear opening equals body width plus clearance. Bearing per side is half the difference between lip span and the opening.</li>
        </ol>
      </div>
    </dialog>
  </>;
}
