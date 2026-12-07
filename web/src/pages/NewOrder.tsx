import { useEffect, useState } from "react";
import { FilePlus2, Loader2, Mic, Square } from "lucide-react";
import { api, inr, type Balance, type Guarded, type Meta, type VoiceHeard } from "../api";
import { startRecording, type Recording } from "../recorder";
import { Card, SampleCard, SampleMedia, Segmented } from "../components";

type Src = "text" | "voice" | "photo" | "say" | "sample";
type Toast = (m: string, k?: "ok" | "err") => void;

export default function NewOrder({ meta, onChange, toast, onOpen }: {
  meta: Meta; onChange: () => void; toast: Toast; onOpen: (orderId: string, initial?: Awaited<ReturnType<typeof api.newOrder>>) => void;
}) {
  const [src, setSrc] = useState<Src>("text");
  const [customerId, setCustomerId] = useState(meta.customers[0]?.customer_id ?? "");
  const [raw, setRaw] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [sampleId, setSampleId] = useState(meta.orders[0]?.order_id ?? "");
  const [busy, setBusy] = useState(false);
  const [rec, setRec] = useState<Recording | null>(null);
  // spoken command
  const [lang, setLang] = useState("");
  const [typedSaid, setTypedSaid] = useState("");
  const [heard, setHeard] = useState<VoiceHeard | null>(null);
  const [sayCid, setSayCid] = useState("");
  const [sayBody, setSayBody] = useState("");
  const [payAmount, setPayAmount] = useState("");
  const [payMode, setPayMode] = useState("");
  const [paid, setPaid] = useState<(Guarded & { balance: Balance }) | null>(null);
  const [bal, setBal] = useState<Balance | null>(null);

  useEffect(() => { setFile(null); }, [src]);

  const submit = async (fd: FormData) => {
    setBusy(true);
    try {
      const v = await api.newOrder(fd);
      onChange();
      onOpen(v.order_id, v);
      if (src === "text") setRaw("");
      setFile(null);
    } catch (e) { toast((e as Error).message, "err"); } finally { setBusy(false); }
  };

  const readOrder = () => {
    const fd = new FormData();
    if (src === "sample") fd.append("sample_id", sampleId);
    else if (src === "say") {
      fd.append("customer_id", sayCid); fd.append("channel", "voice");
      fd.append("heard_text", sayBody); fd.append("heard_source", `spoken command (${heard?.source ?? "voice"})`);
      fd.append("source_label", "spoken command");
    } else {
      fd.append("customer_id", customerId); fd.append("channel", src);
      if (src === "text") fd.append("raw", raw);
      else if (file) fd.append("file", file);
    }
    return submit(fd);
  };

  const listen = async (f?: File) => {
    setBusy(true);
    try {
      const fd = new FormData();
      if (f) fd.append("file", f);
      fd.append("typed", f ? "" : typedSaid);
      fd.append("language", lang);
      const h = await api.voice(fd);
      setHeard(h);
      setSayCid(h.customer?.customer_id ?? h.alternatives[0]?.customer_id ?? meta.customers[0]?.customer_id ?? "");
      setSayBody(h.body);
      setPayAmount(h.payment?.amount ? String(h.payment.amount) : "");
      setPayMode(h.payment?.mode ?? "");
      setPaid(null); setBal(null);
      if (h.intent === "balance" && h.customer) setBal((await api.ledger(h.customer.customer_id)).balance);
    } catch (e) { toast((e as Error).message, "err"); } finally { setBusy(false); }
  };

  const toggleMic = async (forNote: boolean) => {
    if (rec) {
      const r = rec; setRec(null);
      try {
        const f = await r.stop();
        if (forNote) setFile(f); else await listen(f);
      } catch (e) { toast((e as Error).message, "err"); }
      return;
    }
    try { setRec(await startRecording()); } catch { toast("Microphone not available. Allow it in the browser, or upload a file or type instead.", "err"); }
  };

  const recordPayment = async () => {
    const n = Number(payAmount.replace(/,/g, ""));
    if (!sayCid || !(n > 0)) { toast("Say or type an amount more than zero", "err"); return; }
    try {
      setPaid(await api.pay({ customer_id: sayCid, amount: n, mode: payMode, note: "recorded by voice command" }));
      toast(`Recorded ${inr(n)}`); onChange();
    } catch (e) { toast((e as Error).message, "err"); }
  };

  const chemistPicker = (value: string, set: (v: string) => void, label = "Which store is this order from?") => (
    <label>
      {label}
      <select value={value} onChange={(e) => set(e.target.value)}>
        {meta.customers.map((c) => <option key={c.customer_id} value={c.customer_id}>{c.name}, {c.city} ({c.customer_id})</option>)}
      </select>
    </label>
  );

  const canRead =
    src === "text" ? raw.trim().length > 0
      : src === "sample" ? !!sampleId
      : src === "say" ? !!heard && heard.status !== "refused" && heard.intent === "order" && !!sayBody.trim()
      : !!file;

  const sample = meta.orders.find((o) => o.order_id === sampleId);

  return (
    <div className="split">
      <div className="col-left" style={{ position: "static" }}>
        <Card title="1 · How did this order reach you?" icon={<FilePlus2 size={18} />}>
          <Segmented<Src> value={src} onChange={setSrc}
            options={[{ value: "text", label: "Text" }, { value: "voice", label: "Voice note" }, { value: "photo", label: "Photo" },
              { value: "say", label: "Say it" }, { value: "sample", label: "Demo" }]} />

          {src === "text" && (
            <div className="form">
              {chemistPicker(customerId, setCustomerId)}
              <label>Paste or type the order, in any language
                <textarea rows={5} value={raw} onChange={(e) => setRaw(e.target.value)} placeholder="e.g. Dolo 650 ke 20 patte aur Cetzine 10 patte" />
              </label>
            </div>
          )}

          {(src === "voice" || src === "photo") && (
            <div className="form">
              {chemistPicker(customerId, setCustomerId)}
              <label>{src === "voice" ? "Upload the voice note (m4a, mp3, wav, ogg)" : "Upload the photo of the order chit (jpg, png)"}
                <input type="file" accept={src === "voice" ? ".m4a,.mp3,.wav,.ogg,.mp4,audio/*" : ".jpg,.jpeg,.png,image/*"} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
              {src === "voice" && (
                <button className={`btn ${rec ? "danger" : ""}`} type="button" onClick={() => toggleMic(true)}>
                  {rec ? <><Square size={16} /> Stop recording</> : <><Mic size={16} /> …or record it now</>}
                </button>
              )}
              {file && <div className="note ok">Ready: {file.name}</div>}
            </div>
          )}

          {src === "say" && (
            <div className="form">
              <p className="muted small">
                Speak to the agent as the owner: who the order is from, then the order. <i>“Apna Chemist ka order hai. Dolo 650 ke bees patte.”</i> Marathi works too.
                You can also say a payment (“Apna Chemist ne bees hazaar UPI se diye”) or ask a balance (“Om Chemist ka kitna baaki hai”).
                Speaking never confirms an order; you always confirm on the next screen.
              </p>
              <label>Language you speak
                <select value={lang} onChange={(e) => setLang(e.target.value)}>
                  <option value="">Detect automatically</option><option value="hi">Hindi / Hinglish</option><option value="mr">Marathi</option>
                </select>
              </label>
              <button className={`btn ${rec ? "danger" : ""}`} type="button" disabled={busy} onClick={() => toggleMic(false)}>
                {rec ? <><Square size={16} /> Stop and listen</> : <><Mic size={16} /> Record</>}
              </button>
              <label>…or type what you would say (works without a microphone)
                <input value={typedSaid} onChange={(e) => setTypedSaid(e.target.value)} />
              </label>
              <button className="btn" type="button" disabled={busy || !typedSaid.trim()} onClick={() => listen()}>Listen to this text</button>
              {heard && (
                <div className="heard">
                  <div><b>Heard:</b> {heard.transcript || "nothing"} <span className="muted small">({heard.source})</span></div>
                  {heard.status === "refused" ? <div className="note bad">{heard.note}</div> : (
                    <>
                      <div className={`note ${heard.status === "matched" ? "ok" : "warn"}`}>
                        {heard.status === "matched" && heard.customer ? `Store: ${heard.customer.name} (confidence ${heard.customer.confidence.toFixed(2)})` : heard.note}
                      </div>
                      {chemistPicker(sayCid, setSayCid, "Store (change it if the agent got it wrong)")}
                      {heard.intent === "payment" && (<>
                        <div className="note warn">This was a payment received, not an order. Check the amount, then record it.</div>
                        <label>Amount (₹)<input inputMode="numeric" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} /></label>
                        <label>Paid by
                          <select value={payMode} onChange={(e) => setPayMode(e.target.value)}>
                            {["", "UPI", "Cash", "Cheque", "Bank transfer"].map((m) => <option key={m} value={m}>{m || "Not said"}</option>)}
                          </select>
                        </label>
                        <button className="btn primary" type="button" disabled={!!paid} onClick={recordPayment}>Record payment</button>
                        {paid && <div className="note ok">Recorded. {paid.balance.name} now owes {inr(paid.balance.outstanding)}{paid.balance.overdue_cleared ? " and the overdue balance is cleared." : "."}</div>}
                      </>)}
                      {heard.intent === "balance" && bal && (
                        <div className="note ok">{bal.name} owes {inr(bal.outstanding)} of a {inr(bal.credit_limit)} limit ({inr(bal.headroom)} room left)
                          {bal.overdue_days ? `, ${bal.overdue_days} days overdue.` : ", nothing overdue."}</div>
                      )}
                      {heard.intent === "order" && (
                        <label>The order the agent will read<textarea rows={3} value={sayBody} onChange={(e) => setSayBody(e.target.value)} /></label>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          {src === "sample" && (
            <div className="form">
              <p className="muted small">Ready-made demo orders: messy names, voice notes, photos, Marathi, and rule holds.</p>
              <div className="sample-list short">
                {meta.orders.map((o) => <SampleCard key={o.order_id} o={o} active={o.order_id === sampleId} onClick={() => setSampleId(o.order_id)} />)}
              </div>
              {sample && <SampleMedia o={sample} />}
            </div>
          )}

          <button className="btn primary block" disabled={busy || !canRead} onClick={readOrder}>
            {busy ? <Loader2 className="spin" size={18} /> : <FilePlus2 size={18} />} Read the order and show me the checklist
          </button>
        </Card>
      </div>

      <div className="col-right">
        <Card title="2 · What happens next">
          <ol className="steps">
            <li><b>The agent reads the order</b> in whatever form it came: typed text, a forwarded WhatsApp message, a voice note, a photo of a chit, or your own spoken command. Hindi, Hinglish and Marathi are understood.</li>
            <li><b>You get a plain English checklist</b>: store, exact medicine name, catalogue ID and number of units. Anything unclear is flagged for you to pick, never guessed.</li>
            <li><b>You press Confirm.</b> The invoice is raised, the delivery day is picked from the city's route days, and the store's balance is updated. The order appears under <b>Orders</b> and <b>Deliveries</b>.</li>
            <li><b>Autopilot (optional, off by default).</b> After a store's orders have been confirmed several times in a row without any change from you, clean orders from that store are confirmed automatically. Anything unusual still waits for you.</li>
          </ol>
        </Card>
      </div>
    </div>
  );
}
