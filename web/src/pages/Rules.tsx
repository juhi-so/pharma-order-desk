import { useEffect, useState } from "react";
import { Bot, Database, ShieldCheck, UserCheck } from "lucide-react";
import { api, type Rule } from "../api";
import { Card } from "../components";

const STEPS = [
  { t: "Read", p: "Text as is. Voice notes and handwritten chits become text.", m: "SIE · Whisper large-v3-turbo · LightOnOCR-3-4B" },
  { t: "Parse", p: "Hinglish and Marathi: Devanagari digits, number words, units, no-quantity lines.", m: "Python parser" },
  { t: "Match", p: "Each name to a catalogue SKU with a confidence. Unsure means ask, unknown means say so.", m: "Fuzzy + prefix checks · SIE Qwen3-Reranker-4B in the uncertain band" },
  { t: "Check rules", p: "Stock, 90-day shelf life, licence, credit limit, overdue, value. Plain code, plain reasons.", m: "data/rules.json" },
  { t: "Decide", p: "hold > ask > high value > partial > accept. Offers: replacement, same-as-last-time.", m: "desk/agent.py" },
  { t: "Message to the store", p: "Optional draft in the store's own language. Blocked if unsafe. Never sent for you.", m: "SIE gliguard-300M + local policy" },
  { t: "Owner confirms", p: "An English checklist (exact name, ID, units) waits for one Confirm click. Autopilot, if you switch it on, only skips the click for trusted, clean orders.", m: "Orders screen", human: true },
  { t: "Remember", p: "Every order, message and match is logged. Confirmed short forms are kept per chemist.", m: "SQLite · learned aliases" },
];
const WHO: Record<Rule["who"], string> = {
  "agent alone": "alone", "buyer must confirm": "buyer", "owner must approve": "owner", never: "never",
};

export default function Rules() {
  const [rules, setRules] = useState<Rule[]>([]);
  useEffect(() => { api.rulebook().then((r) => setRules(r.rules)).catch(() => {}); }, []);
  const areas = [...new Set(rules.map((r) => r.area))];

  return (
    <div className="stack">
      <Card title="The steps from order to delivery" icon={<Bot size={18} />}>
        <div className="flow">
          {STEPS.map((s, i) => (
            <div key={s.t} className={`flow-step ${s.human ? "human" : ""}`}>
              <span className="n">{i + 1}</span>
              <h4>{s.t}</h4>
              <p>{s.p}</p>
              <span className="model">{s.m}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="stats">
        <div className="stat"><span>Agent decides alone</span><strong>{rules.filter((r) => r.who === "agent alone").length}</strong></div>
        <div className="stat"><span>The store must confirm</span><strong>{rules.filter((r) => r.who === "buyer must confirm").length}</strong></div>
        <div className="stat"><span>Owner must approve</span><strong>{rules.filter((r) => r.who === "owner must approve").length}</strong></div>
        <div className="stat"><span>Never does</span><strong>{rules.filter((r) => r.who === "never").length}</strong></div>
      </div>

      {areas.map((a) => (
        <Card key={a} title={a} icon={a === "Human gate" ? <UserCheck size={18} /> : a === "Audit" ? <Database size={18} /> : <ShieldCheck size={18} />}>
          {rules.filter((r) => r.area === a).map((r) => (
            <div className="rule-row" key={r.id}>
              <span className="rule-id">{r.id}</span>
              <div>
                <div>{r.rule}</div>
                <div className="rule-src">{r.source}</div>
              </div>
              <span className={`who ${WHO[r.who]}`}>{r.who}</span>
            </div>
          ))}
        </Card>
      ))}
    </div>
  );
}
