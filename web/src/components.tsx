import { useState, type ReactNode } from "react";
import {
  AlertOctagon, CheckCircle2, ChevronDown, CircleHelp, Clock3, FileText, Image as ImageIcon,
  Mic, ShieldAlert, ShieldCheck, TriangleAlert,
} from "lucide-react";
import { DECISION, inr, type Decision, type Guard, type Line, type Result, type SampleOrder } from "./api";

export function ChannelIcon({ channel, size = 14 }: { channel: string; size?: number }) {
  if (channel === "voice") return <Mic size={size} />;
  if (channel === "photo") return <ImageIcon size={size} />;
  return <FileText size={size} />;
}

const DECISION_ICON: Record<Decision, ReactNode> = {
  accept: <CheckCircle2 size={22} />,
  partial: <TriangleAlert size={22} />,
  ask: <CircleHelp size={22} />,
  hold: <AlertOctagon size={22} />,
  needs_approval: <Clock3 size={22} />,
};

export function DecisionPill({ decision }: { decision: Decision }) {
  const d = DECISION[decision] ?? { label: decision, tone: "gray" };
  return <span className={`pill tone-${d.tone}`}>{d.label}</span>;
}

export function DecisionBanner({ r }: { r: Result }) {
  const d = { ...DECISION[r.decision] };
  const swapped = r.lines.some((l) => l.substitute?.answer === "yes");
  if (swapped && (r.decision === "accept" || r.decision === "partial")) {
    d.hint = "Accepted with a replacement the buyer agreed to. The owner must approve the substitution.";
  } else if (r.decision === "ask" && r.reorder && r.reorder.answer === null) {
    d.hint = "The buyer asked for the same as last time. The agent shows it and asks before repeating it.";
  }
  return (
    <div className={`banner tone-${d.tone}`}>
      <div className="banner-icon">{DECISION_ICON[r.decision]}</div>
      <div className="banner-body">
        <div className="banner-title">{d.label}</div>
        <div className="banner-hint">{d.hint}</div>
      </div>
      {r.order_value > 0 && (
        <div className="banner-value">
          <span>Order value</span>
          <strong>{inr(r.order_value)}</strong>
        </div>
      )}
    </div>
  );
}

export function Card({ title, icon, actions, children, className = "" }: {
  title?: ReactNode; icon?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          <h3>{icon}{title}</h3>
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function Confidence({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone = value >= 0.85 ? "green" : value >= 0.4 ? "amber" : "red";
  return (
    <div className="conf">
      <div className="conf-bar"><div className={`conf-fill tone-${tone}`} style={{ width: `${pct}%` }} /></div>
      <span>{pct}%</span>
    </div>
  );
}

const MATCH_LABEL: Record<string, [string, string]> = {
  matched: ["Matched", "green"],
  ask: ["Unsure", "blue"],
  no_match: ["Not found", "red"],
};
const FULFIL_LABEL: Record<string, [string, string]> = {
  ok: ["In stock", "green"],
  partial: ["Partial", "amber"],
  held_expiry: ["Near expiry", "red"],
  out_of_stock: ["Out of stock", "red"],
};

export function LinesTable({ lines }: { lines: Line[] }) {
  if (!lines.length) return <p className="muted">No order lines could be read from the message.</p>;
  return (
    <div className="table-wrap">
      <table className="lines">
        <thead>
          <tr>
            <th>Buyer wrote</th><th className="num">Qty</th><th>Matched to</th><th>Confidence</th>
            <th>Match</th><th>Stock</th><th className="num">Filled</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l, i) => {
            const [ml, mt] = MATCH_LABEL[l.match.status] ?? [l.match.status, "gray"];
            const shown = l.substitute?.answer === "yes" ? l.substitute.allocation : l.allocation;
            const fl = shown ? FULFIL_LABEL[shown.status] ?? [shown.status, "gray"] : null;
            return (
              <tr key={i}>
                <td>
                  <span className="mono">{l.query}</span>
                  {l.match.via === "learned short form" && <span className="tag">remembered</span>}
                  {l.from_history && <span className="tag">last order</span>}
                </td>
                <td className="num">{l.qty_missing ? <span className="pill tone-blue">?</span> : l.qty}</td>
                <td>
                  {l.match.brand ?? <span className="muted">—</span>}
                  {l.substitute && (
                    <div className={`sub-note ${l.substitute.answer ?? "open"}`}>
                      {l.substitute.answer === "yes" ? "Replaced by " : l.substitute.answer === "no" ? "Replacement declined: " : "Offered instead: "}
                      <strong>{l.substitute.brand}</strong>
                      {l.substitute.pack_differs && " (pack differs)"}
                    </div>
                  )}
                </td>
                <td><Confidence value={l.match.confidence} /></td>
                <td><span className={`pill tone-${mt}`}>{ml}</span></td>
                <td>{fl ? <span className={`pill tone-${fl[1]}`} title={shown!.reason}>{fl[0]}</span> : <span className="muted">—</span>}</td>
                <td className="num">{shown ? shown.filled : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function Reasons({ reasons }: { reasons: string[] }) {
  const list = reasons.length ? reasons : ["All lines matched with high confidence and every rule passed."];
  return (
    <ul className="reasons">
      {list.map((r, i) => <li key={i}>{r}</li>)}
    </ul>
  );
}

export function GuardBadge({ g }: { g: Guard }) {
  return (
    <div className={`guard ${g.passed ? "ok" : "bad"}`}>
      {g.passed ? <ShieldCheck size={16} /> : <ShieldAlert size={16} />}
      <span>{g.passed ? "Guard passed" : "Guard blocked this message"}</span>
      <span className="muted small">
        model: {g.model_verdict} ({g.model_source})
        {g.policy_problems.length > 0 && ` · policy: ${g.policy_problems.join(", ")}`}
      </span>
    </div>
  );
}

export function WhatsAppBubble({ text, side = "out", meta }: { text: string; side?: "in" | "out"; meta?: ReactNode }) {
  return (
    <div className={`bubble ${side}`}>
      <div className="bubble-text">{text}</div>
      {meta && <div className="bubble-meta">{meta}</div>}
    </div>
  );
}

export function JsonBlock({ data }: { data: unknown }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={`collapse ${open ? "open" : ""}`}>
      <button className="collapse-head" onClick={() => setOpen(!open)}>
        <ChevronDown size={16} /> Structured JSON
      </button>
      {open && <pre className="json">{JSON.stringify(data, null, 2)}</pre>}
    </div>
  );
}

export function SampleCard({ o, active, onClick }: { o: SampleOrder; active: boolean; onClick: () => void }) {
  return (
    <button className={`sample ${active ? "active" : ""}`} onClick={onClick}>
      <div className="sample-top">
        <span className="sample-id">{o.order_id}</span>
        <span className={`chan chan-${o.channel}`}><ChannelIcon channel={o.channel} size={12} />{o.channel}</span>
        <span className="lang">{o.language}</span>
      </div>
      <div className="sample-cust">{o.customer}</div>
      <div className="sample-prev">{o.preview}</div>
    </button>
  );
}

export function Segmented<T extends string>({ value, options, onChange }: {
  value: T; options: { value: T; label: ReactNode }[]; onChange: (v: T) => void;
}) {
  return (
    <div className="segmented">
      {options.map((o) => (
        <button key={o.value} className={o.value === value ? "on" : ""} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function SampleMedia({ o }: { o: SampleOrder }) {
  if (!o.has_media) return null;
  const src = `/api/samples/${o.order_id}/media`;
  return o.channel === "photo"
    ? <img className="media-img" src={src} alt={`Order chit ${o.order_id}`} />
    : <audio className="media-audio" controls src={src} />;
}

export function Empty({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty-icon">{icon}</div>
      <h4>{title}</h4>
      {children && <p>{children}</p>}
    </div>
  );
}
