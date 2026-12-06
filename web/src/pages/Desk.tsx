import { useRef, useState } from "react";
import { Brain, ClipboardList, Inbox, Loader2, MessageSquareText, Play, Send, Sparkles, Upload } from "lucide-react";
import { api, type Meta, type RunPayload } from "../api";
import {
  Card, ChannelIcon, DecisionBanner, Empty, GuardBadge, JsonBlock, LinesTable, Reasons, SampleCard,
  SampleMedia, Segmented, WhatsAppBubble,
} from "../components";

type Mode = "sample" | "custom";
type Channel = "text" | "voice" | "photo";

export default function Desk({ meta, onChange, toast }: {
  meta: Meta; onChange: () => void; toast: (msg: string, kind?: "ok" | "err") => void;
}) {
  const [mode, setMode] = useState<Mode>("sample");
  const [orderId, setOrderId] = useState(meta.orders[0]?.order_id ?? "");
  const [customerId, setCustomerId] = useState(meta.customers[0]?.customer_id ?? "");
  const [channel, setChannel] = useState<Channel>("text");
  const [raw, setRaw] = useState("Dolo 650 ke 20 patte aur Cetzine 10 patte bhejna");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<RunPayload | null>(null);
  const [queued, setQueued] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const sample = meta.orders.find((o) => o.order_id === orderId);

  const pickFile = (f: File | null) => {
    setFile(f);
    setPreview(f && channel === "photo" ? URL.createObjectURL(f) : null);
  };

  const go = async () => {
    const fd = new FormData();
    if (mode === "sample") fd.append("order_id", orderId);
    else {
      fd.append("customer_id", customerId);
      fd.append("channel", channel);
      if (channel === "text") fd.append("raw", raw);
      else if (file) fd.append("file", file);
    }
    setBusy(true);
    try {
      setRun(await api.process(fd));
      setQueued(false);
    } catch (e) {
      toast((e as Error).message, "err");
    } finally {
      setBusy(false);
    }
  };

  const learn = async (query: string, sku: string, brand: string) => {
    if (!run) return;
    setBusy(true);
    try {
      setRun(await api.learn(run.run_id, query, sku));
      toast(`Remembered: '${query}' means ${brand} for this chemist`);
      onChange();
    } catch (e) {
      toast((e as Error).message, "err");
    } finally {
      setBusy(false);
    }
  };

  const enqueue = async () => {
    if (!run) return;
    try {
      await api.enqueue({ run_id: run.run_id });
      setQueued(true);
      toast("Sent to the approval queue");
      onChange();
    } catch (e) {
      toast((e as Error).message, "err");
    }
  };

  const r = run?.result;
  const asks = r?.lines.filter((l) => l.match.status === "ask") ?? [];
  const canSubmit = mode === "sample" ? !!orderId : channel === "text" ? raw.trim().length > 0 : !!file;

  return (
    <div className="split">
      <div className="col-left">
        <Card title="Incoming order" icon={<Inbox size={18} />}>
          <Segmented<Mode>
            value={mode}
            onChange={setMode}
            options={[
              { value: "sample", label: "Sample orders" },
              { value: "custom", label: "Type or upload" },
            ]}
          />

          {mode === "sample" ? (
            <div className="sample-list">
              {meta.orders.map((o) => (
                <SampleCard key={o.order_id} o={o} active={o.order_id === orderId} onClick={() => setOrderId(o.order_id)} />
              ))}
            </div>
          ) : (
            <div className="form">
              <label>
                Chemist
                <select value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
                  {meta.customers.map((c) => (
                    <option key={c.customer_id} value={c.customer_id}>
                      {c.customer_id} · {c.name} · {c.city} ({c.language})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Channel
                <Segmented<Channel>
                  value={channel}
                  onChange={(c) => { setChannel(c); pickFile(null); }}
                  options={(["text", "voice", "photo"] as Channel[]).map((c) => ({
                    value: c, label: <><ChannelIcon channel={c} /> {c}</>,
                  }))}
                />
              </label>
              {channel === "text" ? (
                <label>
                  WhatsApp message
                  <textarea rows={5} value={raw} onChange={(e) => setRaw(e.target.value)} />
                </label>
              ) : (
                <div className="drop" onClick={() => fileRef.current?.click()}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => { e.preventDefault(); pickFile(e.dataTransfer.files[0] ?? null); }}>
                  <input ref={fileRef} type="file" hidden
                    accept={channel === "voice" ? ".m4a,.mp3,.wav,.ogg,audio/*" : ".jpg,.jpeg,.png,image/*"}
                    onChange={(e) => pickFile(e.target.files?.[0] ?? null)} />
                  {preview ? <img src={preview} alt="" className="media-img" /> : <Upload size={28} />}
                  <div>{file ? file.name : `Drop a ${channel === "voice" ? "voice note" : "photo of the chit"} or click to choose`}</div>
                </div>
              )}
            </div>
          )}

          <button className="btn primary block" disabled={!canSubmit || busy} onClick={go}>
            {busy ? <Loader2 className="spin" size={18} /> : <Play size={18} />}
            {busy ? "Processing…" : "Process order"}
          </button>
        </Card>
      </div>

      <div className="col-right">
        {!r ? (
          <Card>
            <Empty icon={<ClipboardList size={36} />} title="No order processed yet">
              Pick a sample order or type your own, then press <b>Process order</b>. The agent reads it, matches
              each line to the catalogue, checks stock, expiry, licence and credit, and drafts a reply.
            </Empty>
          </Card>
        ) : (
          <div className={`stack ${busy ? "dim" : ""}`}>
            <DecisionBanner r={r} />
            <div className="meta-row">
              <span className="chip"><b>{r.order_id}</b></span>
              <span className="chip">{r.customer}</span>
              <span className="chip"><ChannelIcon channel={r.channel} /> {r.channel}</span>
              <span className="chip">{r.language}</span>
              <span className="chip">input: {r.input_source}</span>
            </div>

            <div className="grid-2">
              <Card title="What came in" icon={<MessageSquareText size={18} />}>
                {mode === "sample" && sample && sample.order_id === r.order_id && <SampleMedia o={sample} />}
                <WhatsAppBubble side="in" text={r.input_text} />
              </Card>
              <Card title="Why" icon={<Brain size={18} />}>
                <Reasons reasons={r.reasons} />
              </Card>
            </div>

            <Card title="Structured lines" icon={<ClipboardList size={18} />}>
              <LinesTable lines={r.lines} />
            </Card>

            {asks.length > 0 && (
              <Card title="Owner: confirm what the buyer meant" icon={<Sparkles size={18} />} className="highlight">
                <p className="muted small">Your choice is remembered for this chemist, so the agent will not ask again.</p>
                {asks.map((l) => {
                  const opts = (l.match.plausible?.length ? l.match.plausible : l.match.alternatives.slice(0, 1)).slice(0, 3);
                  return (
                    <div className="ask-row" key={l.key}>
                      <span>'<b>{l.query}</b>' means</span>
                      {opts.map((a) => (
                        <button key={a.sku} className="btn outline sm" disabled={busy} onClick={() => learn(l.query, a.sku, a.brand)}>
                          {a.brand} <span className="muted small">{Math.round(a.score * 100)}%</span>
                        </button>
                      ))}
                    </div>
                  );
                })}
              </Card>
            )}

            <Card title={`Reply to buyer (${r.language})`} icon={<Send size={18} />}>
              <div className="wa">
                <WhatsAppBubble text={r.reply} />
              </div>
              <GuardBadge g={r.guard} />
              <div className="actions">
                {r.requires_human_approval && r.guard.passed ? (
                  <button className="btn primary" disabled={queued} onClick={enqueue}>
                    <Send size={16} /> {queued ? "Queued for approval" : "Send to owner for approval"}
                  </button>
                ) : (r.decision === "hold" || r.decision === "ask") && r.guard.passed ? (
                  <div className="note">This reply can go out now: it does not commit any money.</div>
                ) : null}
              </div>
            </Card>

            <JsonBlock data={run!.json} />
          </div>
        )}
      </div>
    </div>
  );
}
