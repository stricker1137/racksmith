"use client";

import { ClipboardList, Download, FileDown, Hammer, Package, Ruler, ShoppingCart, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { inches, request, saveFile, type Config, type Manifest, type Vec3 } from "../api/model";
import { NumberField, Section, SelectField } from "../configurator/fields";

type CutRow = { number: string; description: string; material: string; quantity: number; size: Vec3; assembly: string };
type Cut = { id: string; description: string; start: number; length: number; kerf: number };
type Board = { feet: number; length: number; offcut: number; cuts: Cut[] };
type Layout = { label: string; count: number; cost: number; utilization: number; waste: number; unfit: string[]; boards: Board[] };
type Panel = { id: string; description: string; x: number; y: number; width: number; height: number; rotated: boolean };
type ShoppingRow = { item: string; quantity: number; unit_price: number; subtotal: number; basis: string };
type Plans = {
  cut_list: CutRow[];
  lumber: Layout;
  comparisons: Layout[];
  plywood: { width: number; height: number; waste: number; sheets: Panel[][]; unfit: string[] };
  shopping: ShoppingRow[];
  total: number;
};

const tabs = [["cuts", "Cut list", Ruler], ["lumber", "Lumber", Hammer], ["plywood", "Plywood", Package],
  ["shopping", "Shopping list", ShoppingCart], ["download", "Downloads", FileDown]] as const;
const palette = ["#bf865d", "#d59b69", "#a5725b", "#c6a571", "#b28e71"];
const cutHeaders = ["Part", "Description", "Material", "Quantity", "Length × Width × Thickness", "Assembly"];
const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const usd = (value: number) => dollars.format(value);
const pct = (value: number) => `${(value * 100).toFixed(1)}%`;

function BoardPlan({ board, index }: { board: Board; index: number }) {
  const [active, setActive] = useState<Cut | null>(null);
  return <div className="diagram">
    <div className="diagram-heading"><strong>Board {index + 1} · {board.feet} ft</strong><span>Offcut {inches(board.offcut)}</span></div>
    <div className="board-strip" aria-label={`Cut diagram for board ${index + 1}`}>
      {board.cuts.map((cut, i) => <button key={cut.id} className="cut-segment" aria-pressed={active?.id === cut.id}
        title={`${cut.id} · ${inches(cut.length)}`} aria-label={`${cut.id}, ${cut.description}, ${inches(cut.length)}`}
        style={{ left: pct(cut.start / board.length), width: pct(cut.length / board.length), backgroundColor: palette[i % palette.length] }}
        onClick={() => setActive(active?.id === cut.id ? null : cut)}>{cut.length / board.length > 0.10 ? cut.id : ""}</button>)}
    </div>
    <p className="diagram-detail">{active ? `${active.id} · ${active.description} · ${inches(active.length)} · Kerf ${inches(active.kerf)}`
      : board.cuts.map((cut) => inches(cut.length)).join(" · ")}</p>
  </div>;
}

function PanelPlan({ panels, width, height, index }: { panels: Panel[]; width: number; height: number; index: number }) {
  const [active, setActive] = useState<Panel | null>(null);
  return <div className="diagram">
    <div className="diagram-heading"><strong>Sheet {index + 1} · 4 × 8 ft</strong><span>{panels.length} panels</span></div>
    <div className="sheet" aria-label={`Cut diagram for sheet ${index + 1}`}>
      {panels.map((panel, i) => <button key={panel.id} className="cut-segment" aria-pressed={active?.id === panel.id}
        title={`${panel.id} · ${inches(panel.width)} × ${inches(panel.height)}`}
        aria-label={`${panel.id}, ${inches(panel.width)} by ${inches(panel.height)}`}
        style={{ left: pct(panel.x / width), top: pct(panel.y / height), width: pct(panel.width / width),
          height: pct(panel.height / height), backgroundColor: palette[i % palette.length] }}
        onClick={() => setActive(active?.id === panel.id ? null : panel)}>{panel.id}</button>)}
    </div>
    <p className="diagram-detail">{active ? `${active.id} · ${inches(active.width)} × ${inches(active.height)} · Starts at ${inches(active.x)}, ${inches(active.y)}`
      : "Select a panel to see its dimensions and sheet position."}</p>
  </div>;
}

export default function BuildPlans({ manifest, config, onStock, busy }: {
  manifest: Manifest | null; config: Config; onStock: (stock: Config["stock"]) => void; busy: boolean;
}) {
  const [tab, setTab] = useState<(typeof tabs)[number][0]>("cuts");
  const [plans, setPlans] = useState<Plans | null>(null);
  const [source, setSource] = useState<Manifest | null>(null);
  const [planError, setPlanError] = useState("");
  const [exportError, setExportError] = useState("");
  const [working, setWorking] = useState("");
  const [comparison, setComparison] = useState<string | null>(null);
  const available = manifest ? plans : null;
  const refreshing = busy || (manifest !== null && source !== manifest);
  const stock = config.stock;

  useEffect(() => {
    if (!manifest) return;
    const controller = new AbortController();
    request<Plans>("/v1/materials", manifest.config, controller.signal)
      .then((data) => { if (!controller.signal.aborted) { setPlans(data); setSource(manifest); setPlanError(""); } })
      .catch((error: Error) => { if (!controller.signal.aborted) { setPlanError(error.message); setSource(manifest); setPlans(null); } });
    return () => controller.abort();
  }, [manifest]);

  async function download(endpoint: string, filename: string) {
    if (!manifest) return;
    setWorking(endpoint);
    setExportError("");
    try {
      saveFile(await request<Blob>(endpoint, manifest.config), filename);
    } catch (error) {
      setExportError(error instanceof Error ? error.message : "The file could not be generated.");
    } finally {
      setWorking("");
    }
  }

  function downloadButton(endpoint: string, filename: string, label: string) {
    return <button key={filename} className="button" disabled={refreshing || !!working || !manifest} onClick={() => download(endpoint, filename)}>
      <Download size={15} />{working === endpoint ? "Preparing…" : label}
    </button>;
  }

  const lumber = available?.comparisons.find((item) => item.label === comparison) ?? available?.lumber;
  return <section id="plans" className="plans-card" aria-label="Build plans">
    <div className="panel-heading">
      <h2><ClipboardList size={19} /> Build plans</h2>
      {available && <strong className="estimate">{refreshing ? "Updating plans…" : `${usd(available.total)} estimate`}</strong>}
    </div>
    <div className="plans-tabs" aria-label="Build plan sections">
      {tabs.map(([key, label, Icon]) => <button key={key} type="button" aria-pressed={tab === key} onClick={() => { setTab(key); setExportError(""); }}>
        <Icon size={16} />{label}
      </button>)}
    </div>
    <div className="plans-content">
      {exportError && <p className="notice error" role="alert"><TriangleAlert size={17} />{exportError}</p>}
      {!available && tab !== "download" && <p className="plan-empty">{manifest
        ? source === manifest && planError ? planError : "Calculating materials…" : "Calculate a rack to see its build plans."}</p>}
      {tab === "cuts" && available && <>
        <div className="plan-heading"><div><h3>Cut list</h3><p>{available.cut_list.reduce((sum, row) => sum + row.quantity, 0)} wood parts grouped by assembly</p></div>
          {downloadButton("/v1/export/cut-list", "racksmith-cut-list.csv", "Cut list CSV")}</div>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Cut list table">
          <table className="cut-table" role="table"><thead><tr>{cutHeaders.map((header) => <th key={header}>{header}</th>)}</tr></thead>
            <tbody role="rowgroup">{available.cut_list.map((row) => <tr role="row" key={row.number}>
              {[row.number, row.description, row.material === "lumber" ? "2×4" : "¾″ plywood", row.quantity,
                row.size.map((size) => inches(size)).join(" × "), row.assembly].map((value, i) => <td role="cell" key={cutHeaders[i]}>
                  <span className="cell-label" aria-hidden="true">{cutHeaders[i]}</span>{value}
                </td>)}
            </tr>)}</tbody></table></div>
      </>}
      {tab === "lumber" && <>
        <div className="plan-heading"><div><h3>Lumber cutting plan</h3>
          {lumber && <p>{lumber.count} boards · {pct(lumber.utilization)} utilization · {pct(lumber.waste)} waste</p>}</div>
          {downloadButton("/v1/export/lumber", "racksmith-lumber.csv", "Recommended plan CSV")}</div>
        <div className="option-list">
          <NumberField label="Saw kerf" min={0} max={0.5} value={stock.kerf} unit="in" step={0.03125}
            onChange={(kerf) => { if (kerf !== null) onStock({ ...stock, kerf }); }} />
          <SelectField label="Optimize for" value={stock.objective} options={[["cost", "Estimated cost"], ["waste", "Material waste"]]}
            onChange={(objective) => onStock({ ...stock, objective })} />
          <fieldset><legend>Allowed board lengths</legend>{[8, 10, 12].map((length) => <label key={length}>
            <input type="checkbox" checked={stock.lengths.includes(length)}
              disabled={stock.lengths.length === 1 && stock.lengths.includes(length)}
              onChange={(event) => { setComparison(null); onStock({ ...stock, lengths: event.target.checked
                ? [...stock.lengths, length] : stock.lengths.filter((value) => value !== length) }); }} /> {length} ft</label>)}</fieldset>
        </div>
        {available && lumber && <>
          <div className="comparison">
            <button aria-pressed={comparison === null} onClick={() => setComparison(null)}>Recommended</button>
            {available.comparisons.map((item) => <button aria-pressed={comparison === item.label} key={item.label} onClick={() => setComparison(item.label)}>
              <strong>{item.label}</strong><span>{item.count} boards · {usd(item.cost)} · {pct(item.waste)} waste</span>
            </button>)}
          </div>
          {!!lumber.unfit.length && <p className="notice error" role="alert">Cuts exceed the selected stock length. Unplaced parts {lumber.unfit.join(", ")}.</p>}
          <div className="diagrams">{lumber.boards.map((board, index) => <BoardPlan key={`${lumber.label}-${index}-${board.cuts[0]?.id}`} board={board} index={index} />)}</div>
        </>}
      </>}
      {tab === "plywood" && <>
        <div className="plan-heading"><div><h3>Plywood cutting plan</h3>
          {available && <p>{available.plywood.sheets.length} sheets · {pct(available.plywood.waste)} estimated waste</p>}</div>
          {downloadButton("/v1/export/plywood", "racksmith-plywood.csv", "Sheet layouts CSV")}</div>
        <div className="option-list">
          <NumberField label="Saw kerf" min={0} max={0.5} value={stock.kerf} unit="in" step={0.03125}
            onChange={(kerf) => { if (kerf !== null) onStock({ ...stock, kerf }); }} />
          <label className="toggle-row"><span>Keep grain along panel length</span><input type="checkbox" checked={stock.grain_locked}
            onChange={(event) => onStock({ ...stock, grain_locked: event.target.checked })} /></label>
        </div>
        {available && <>
          {!!available.plywood.unfit.length && <p className="notice error" role="alert">Panels exceed sheet dimensions. Unplaced parts {available.plywood.unfit.join(", ")}.</p>}
          {!available.plywood.sheets.length && <p className="plan-empty">This rack has no plywood panels.</p>}
          <div className="diagrams sheets">{available.plywood.sheets.map((panels, index) =>
            <PanelPlan key={`${index}-${panels[0]?.id}`} panels={panels} width={available.plywood.width} height={available.plywood.height} index={index} />)}</div>
        </>}
      </>}
      {tab === "shopping" && <>
        <div className="plan-heading"><div><h3>Shopping list</h3>
          {available && <p>Estimated material cost {usd(available.total)}</p>}</div>
          {downloadButton("/v1/export/shopping", "racksmith-shopping.csv", "Shopping list CSV")}</div>
        <Section title="Edit unit prices" icon={<ShoppingCart size={16} />} open={false}>
          <div className="price-grid">
            {([["board_8", "8 ft board"], ["board_10", "10 ft board"], ["board_12", "12 ft board"], ["plywood", "Plywood sheet"],
              ["screw", "Screw"], ["anchor", "Anchor"], ["tote", "Tote"]] as const).map(([key, label]) =>
              <NumberField key={key} label={label} unit="$" step={0.01} max={10000} value={stock.prices[key]}
                onChange={(value) => { if (value !== null) onStock({ ...stock, prices: { ...stock.prices, [key]: value } }); }} />)}
            <NumberField label="Totes already owned" step={1} max={120} value={stock.owned_totes}
              onChange={(value) => { if (value !== null) onStock({ ...stock, owned_totes: value }); }} />
          </div>
        </Section>
        {available && <>
          {(available.lumber.unfit.length > 0 || available.plywood.unfit.length > 0) && <p className="notice error" role="alert">
            The estimate excludes unplaced pieces. Check your stock and cutting plans before buying materials.</p>}
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Shopping list table"><table className="shopping-table">
            <thead><tr><th>Item</th><th>Qty</th><th>Unit price</th><th>Subtotal</th></tr></thead><tbody>
              {available.shopping.map((row) => <tr key={row.item}><td>{row.item}{row.basis && <small>{row.basis}</small>}</td>
                <td>{row.quantity}</td><td>{usd(row.unit_price)}</td><td>{usd(row.subtotal)}</td></tr>)}</tbody>
          </table></div>
        </>}
      </>}
      {tab === "download" && <>
        <div className="plan-heading"><div><h3>Download your design</h3><p>Construction drawings, material schedules, and editable CAD files.</p></div></div>
        <div className="downloads">
          {downloadButton("/v1/export/plans", "racksmith-construction-plans.pdf", "Construction PDF")}
          {downloadButton("/v1/export/cut-list", "racksmith-cut-list.csv", "Cut list CSV")}
          {downloadButton("/v1/export/shopping", "racksmith-shopping.csv", "Shopping list CSV")}
          {downloadButton("/v1/export/lumber", "racksmith-lumber.csv", "Lumber plan CSV")}
          {downloadButton("/v1/export/plywood", "racksmith-plywood.csv", "Plywood plan CSV")}
          {downloadButton("/v1/cad/fcstd", "racksmith.FCStd", "FreeCAD model")}
          {downloadButton("/v1/cad/step", "racksmith.step", "STEP model")}
          <button className="button" onClick={() => saveFile(new Blob([JSON.stringify(config, null, 2)], { type: "application/json" }), "racksmith-design.json")}><Download size={15} />Design JSON</button>
        </div>
      </>}
    </div>
  </section>;
}
