import { useEffect, useRef, useState } from "react";
import { Bot, Loader2, MessagesSquare, Mic, Play, RotateCcw, SendHorizontal, ShieldAlert, ShieldCheck, Square } from "lucide-react";
import { api, inr, type Balance, type ConvPayload, type Guarded, type Meta, type VoiceHeard } from "../api";
import { startRecording, type Recording } from "../recorder";
import { Card, ChannelIcon, DecisionBanner, Empty, JsonBlock, Reasons, SampleCard, Segmented } from "../components";

type Src = "sample" | "typed" | "voice";
const QUICK = ["haan", "nahi", "1", "2", "skip"];

export default function Chat({ meta, onChange, toast }: {
  meta: Meta; onChange: () => void; toast: (msg: string, kind?: "ok" | "err") => void;
}) {
  const [src, setSrc] = useState<Src>("sample");
  const [orderId, setOrderId] = useState(meta.orders.find((o) => o.order_id === "O02")?.order_id ?? meta.orders[0]?.order_id);
  const [customerId, setCustomerId] = useState(meta.customers[0]?.customer_id ?? "");
  const [raw, setRaw] = useState("Pan 40 chahiye 10 strip aur Dolo 650 ke 20 patte");
  const [conv, setConv] = useState<ConvPayload | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [queued, setQueued] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  // voice command
  const [lang, setLang] = useState("");
  const [typedSaid, setTypedSaid] = useState("");
  const [heard, setHeard] = useState<VoiceHeard | null>(null);
  const [voiceCid, setVoiceCid] = useState("");
  const [voiceBody, setVoiceBody] = useState("");
  const [recording, setRecording] = useState<Recording | null>(null);
  const [payAmount, setPayAmount] = useState("");
  const [payMode, setPayMode] = useState("");
  const [paid, setPaid] = useState<(Guarded & { balance: Balance }) | null>(null);
  const [bal, setBal] = useState<Balance | null>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [conv?.turns.length]);

  const listen = async (file?: File) => {
    setBusy(true);
    try {
      const fd = new FormData();
      if (file) fd.append("file", file);
      fd.append("typed", file ? "" : typedSaid);
      fd.append("language", lang);
      const h = await api.voice(fd);
      setHeard(h);
      setVoiceCid(h.customer?.customer_id ?? h.alternatives[0]?.customer_id ?? meta.customers[0]?.customer_id ?? "");
      setVoiceBody(h.body);
      setPayAmount(h.payment?.amount ? String(h.payment.amount) : "");
      setPayMode(h.payment?.mode ?? "");
      setPaid(null);
      setBal(null);
      if (h.intent === "balance" && h.customer) setBal((await api.ledger(h.customer.customer_id)).balance);
      setConv(null);
    } catch (e) {
      toast((e as Error).message, "err");
    } finally {
      setBusy(false);
    }
  };

  const toggleMic = async () => {
    if (recording) {
      const r = recording;
      setRecording(null);
      try { await listen(await r.stop()); } catch (e) { toast((e as Error).message, "err"); }
      return;
    }
    try { setRecording(await startRecording()); } catch { toast("Microphone not available. Allow it in the browser, or type what you said.", "err"); }
  };

  const recordPayment = async () => {
    const n = Number(payAmount.replace(/,/g, ""));
    if (!voiceCid || !(n > 0)) { toast("Say or type an amount more than zero", "err"); return; }
    try {
      setPaid(await api.pay({ customer_id: voiceCid, amount: n, mode: payMode, note: "recorded by voice command" }));
      toast(`Recorded ${inr(n)}`);
      onChange();
    } catch (e) { toast((e as Error).message, "err"); }
  };

  const start = async () => {
    setBusy(true);
    try {
      setConv(await api.startChat(
        src === "sample" ? { order_id: orderId }
          : src === "typed" ? { customer_id: customerId, raw }
          : { customer_id: voiceCid, raw: voiceBody, source: `voice command (${heard?.source ?? "voice"})` }));
      setQueued(false);
    } catch (e) {
      toast((e as Error).message, "err");
    } finally {
      setBusy(false);
    }
  };

  const say = async (text: string) => {
    if (!conv || !text.trim()) return;
    setBusy(true);
    setInput("");
    try {
      const next = await api.reply(conv.conversation_id, text);
      setConv(next);
      if (next.turns.length !== conv.turns.length) onChange();
    } catch (e) {
      toast((e as Error).message, "err");
    } finally {
      setBusy(false);
    }
  };

  const enqueue = async () => {
    if (!conv) return;
    try {
      await api.enqueue({ conversation_id: conv.conversation_id });
      setQueued(true);
      toast("Sent to the approval queue");
      onChange();
    } catch (e) {
      toast((e as Error).message, "err");
    }
  };

  const r = conv?.result;
  const customer = r ? r.customer : "";

  return (
    <div className="split">
      <div className="col-left">
        <Card title="Start a conversation" icon={<MessagesSquare size={18} />}>
          <p className="muted small">
            The agent asks the buyer when it is not sure. Answer as the buyer: <i>haan / nahi</i>, a number, or the
            right name. A confirmed short form is remembered for that chemist.
          </p>
          <Segmented<Src> value={src} onChange={setSrc}
            options={[{ value: "sample", label: "Sample order" }, { value: "typed", label: "Type a message" },
              { value: "voice", label: "Voice command" }]} />
          {src === "sample" ? (
            <div className="sample-list short">
              {meta.orders.map((o) => (
                <SampleCard key={o.order_id} o={o} active={o.order_id === orderId} onClick={() => setOrderId(o.order_id)} />
              ))}
            </div>
          ) : src === "voice" ? (
            <div className="form">
              <p className="muted small">
                Say who the order is from, then the order: <i>"Apna Chemist ka order hai. Dolo 650 ke bees patte."</i>{" "}
                Marathi works too. You can also say a payment ("Apna Chemist ne bees hazaar UPI se diye") or ask "Om Chemist ka kitna baaki hai". Voice never approves an order; approval stays a button.
              </p>
              <label>
                Language spoken
                <select value={lang} onChange={(e) => setLang(e.target.value)}>
                  <option value="">Auto-detect</option>
                  <option value="hi">Hindi / Hinglish</option>
                  <option value="mr">Marathi</option>
                </select>
              </label>
              <button className={`btn ${recording ? "danger" : ""}`} type="button" disabled={busy} onClick={toggleMic}>
                {recording ? <><Square size={16} /> Stop and listen</> : <><Mic size={16} /> Record</>}
              </button>
              <label>
                …or type what you said (works without SIE)
                <input value={typedSaid} onChange={(e) => setTypedSaid(e.target.value)} />
              </label>
              <button className="btn" type="button" disabled={busy || !typedSaid.trim()} onClick={() => listen()}>Listen to text</button>
              {heard && (
                <div className="heard">
                  <div><b>Heard:</b> {heard.transcript || "nothing"} <span className="muted small">({heard.source})</span></div>
                  {heard.status === "refused" ? (
                    <div className="note bad">{heard.note}</div>
                  ) : (
                    <>
                      <div className={`note ${heard.status === "matched" ? "ok" : "warn"}`}>
                        {heard.status === "matched" && heard.customer
                          ? `Chemist: ${heard.customer.name} (confidence ${heard.customer.confidence.toFixed(2)})`
                          : heard.note}
                      </div>
                      <label>
                        Chemist
                        <select value={voiceCid} onChange={(e) => setVoiceCid(e.target.value)}>
                          {meta.customers.map((c) => (
                            <option key={c.customer_id} value={c.customer_id}>{c.customer_id} · {c.name} ({c.language})</option>
                          ))}
                        </select>
                      </label>
                      {heard.intent === "payment" && (
                        <>
                          <div className="note warn">Payment received, not an order. Check the amount, then record it.</div>
                          <label>Amount (₹)
                            <input inputMode="numeric" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} />
                          </label>
                          <label>Paid by
                            <select value={payMode} onChange={(e) => setPayMode(e.target.value)}>
                              {["", "UPI", "Cash", "Cheque", "Bank transfer"].map((m) => <option key={m} value={m}>{m || "Not said"}</option>)}
                            </select>
                          </label>
                          <button className="btn primary" type="button" disabled={!!paid} onClick={recordPayment}>Record payment</button>
                          {paid && (
                            <div className="note ok">
                              Recorded. {paid.balance.name} now owes {inr(paid.balance.outstanding)}
                              {paid.balance.overdue_cleared ? " and the overdue balance is cleared." : "."}
                            </div>
                          )}
                        </>
                      )}
                      {heard.intent === "balance" && bal && (
                        <div className="note ok">
                          {bal.name}: owes {inr(bal.outstanding)} of a {inr(bal.credit_limit)} limit ({inr(bal.headroom)} room left)
                          {bal.overdue_days ? `, ${bal.overdue_days} days overdue.` : ", nothing overdue."}
                        </div>
                      )}
                      {heard.intent === "order" && (
                        <label>
                          Order text
                          <textarea rows={3} value={voiceBody} onChange={(e) => setVoiceBody(e.target.value)} />
                        </label>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="form">
              <label>
                Chemist
                <select value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
                  {meta.customers.map((c) => (
                    <option key={c.customer_id} value={c.customer_id}>{c.customer_id} · {c.name} ({c.language})</option>
                  ))}
                </select>
              </label>
              <label>
                Message
                <textarea rows={4} value={raw} onChange={(e) => setRaw(e.target.value)} />
              </label>
            </div>
          )}
          <button className="btn primary block"
            disabled={busy || (src === "voice" && (!heard || heard.status === "refused" || heard.intent !== "order" || !voiceBody.trim()))} onClick={start}>
            {conv ? <RotateCcw size={18} /> : <Play size={18} />} {conv ? "Restart conversation" : "Start conversation"}
          </button>
        </Card>
      </div>

      <div className="col-right">
        {!conv ? (
          <Card>
            <Empty icon={<Bot size={36} />} title="No conversation yet">
              Try sample <b>O02</b> ("Pan 40"): the agent is unsure between two brands and asks the buyer.
            </Empty>
          </Card>
        ) : (
          <div className="stack">
            <div className="phone">
              <div className="phone-head">
                <div className="avatar">{customer.slice(0, 1)}</div>
                <div>
                  <div className="phone-name">{customer}</div>
                  <div className="phone-sub">{r!.language} · {conv.open ? "waiting for reply…" : "conversation complete"}</div>
                </div>
              </div>
              <div className="phone-body">
                {conv.turns.map((t, i) => {
                  const buyer = t.who === "buyer";
                  const g = t.meta.guard;
                  const blocked = g && !g.passed;
                  return (
                    <div key={i} className={`bubble ${buyer ? "in" : "out"} ${blocked ? "blocked" : ""}`}>
                      {buyer && (t.meta.channel === "voice" || t.meta.channel === "photo") && (
                        <div className="bubble-cap">
                          <ChannelIcon channel={t.meta.channel} />
                          {t.meta.channel === "voice" ? "Voice note, transcribed" : "Photo of the chit, read by OCR"} · {t.meta.source}
                        </div>
                      )}
                      {blocked && <div className="bubble-cap bad"><ShieldAlert size={12} /> Blocked by the guard, not sent</div>}
                      <div className="bubble-text">{t.text}</div>
                      {!buyer && g && g.passed && (
                        <div className="bubble-meta"><ShieldCheck size={12} /> guard passed{g.model_source ? ` · ${g.model_source}` : ""}</div>
                      )}
                    </div>
                  );
                })}
                {busy && <div className="bubble out typing"><Loader2 className="spin" size={14} /> thinking…</div>}
                <div ref={endRef} />
              </div>
              {conv.open ? (
                <>
                  <div className="quick">
                    {QUICK.map((q) => <button key={q} disabled={busy} onClick={() => say(q)}>{q}</button>)}
                  </div>
                  <form className="phone-input" onSubmit={(e) => { e.preventDefault(); say(input); }}>
                    <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Reply as the buyer…" disabled={busy} autoFocus />
                    <button className="send" disabled={busy || !input.trim()}><SendHorizontal size={18} /></button>
                  </form>
                </>
              ) : (
                <div className="phone-done">Nothing more to ask. Final decision below.</div>
              )}
            </div>

            {!conv.open && r && (
              <>
                <DecisionBanner r={r} />
                <Card title="Why">
                  <Reasons reasons={r.reasons} />
                  {r.requires_human_approval && r.guard.passed && (
                    <div className="actions">
                      <button className="btn primary" disabled={queued} onClick={enqueue}>
                        <SendHorizontal size={16} /> {queued ? "Queued for approval" : "Send to owner for approval"}
                      </button>
                    </div>
                  )}
                </Card>
                <JsonBlock data={conv.json} />
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
