"""The agent's rulebook, in one place.

Every rule says who acts: the agent alone, the buyer must confirm, the owner must approve, or never.
Numbers are read from data/rules.json, so this list cannot drift from what the code enforces.
The web UI shows it and ARCHITECTURE.md describes it.
"""
ALONE, BUYER, OWNER, NEVER = "agent alone", "buyer must confirm", "owner must approve", "never"


def rulebook(rules):
    m, cr, lic = rules["match"], rules["credit"], rules["licence"]
    hi, lo = m["auto_accept_confidence"], m["no_match_below"]
    days = rules["min_shelf_life_days"]
    R = []

    def add(area, rule, who, source):
        R.append(dict(id=f"R{len(R) + 1:02d}", area=area, rule=rule, who=who, source=source))

    # reading
    add("Reading", "Read text, voice notes and photos of chits. Voice and photo go through Superlinked SIE models "
                   "(Whisper, LightOnOCR). If SIE is not reachable the screen says 'offline' and uses the fallback text; "
                   "it never pretends a model ran.", ALONE, "desk/sie_io.py")
    add("Reading", "A line with no clear quantity is asked about, never guessed.", BUYER, "desk/parse.py")
    # matching
    add("Matching", f"Match confidence {hi:.2f} or higher is accepted automatically.", ALONE, "rules.json match.auto_accept_confidence")
    add("Matching", f"Between {lo:.2f} and {hi:.2f} the agent asks 'did you mean X?'. It offers only plausible candidates, "
                    "never filler.", BUYER, "desk/match.py")
    add("Matching", f"Below {lo:.2f} the agent says the medicine was not found. It does not guess.", BUYER, "rules.json match.no_match_below")
    add("Matching", "A name that is the start of another brand ('Pan 40' vs 'Pantop 40') is always asked about.", BUYER, "desk/match.py")
    add("Matching", "A shared strength number ('150') never rescues a different brand name.", ALONE, "desk/match.py")
    add("Matching", "A short form becomes known only after a person confirms it, and only for that chemist.", BUYER, "desk/data.py learn_alias")
    add("Matching", "Past orders are shown to the owner as context. They never make the agent skip a question.", ALONE, "desk/agent.py")
    # business rules
    add("Business rules", "If the stock is short, fill what is there and backorder the rest.", ALONE, "desk/rules.py allocate")
    add("Business rules", f"A batch with fewer than {days} days of shelf life is not sold.", ALONE, "rules.json min_shelf_life_days")
    add("Business rules", "An expired drug licence holds the whole order. A Schedule H1 drug needs a valid licence.",
        ALONE, "rules.json licence")
    add("Business rules", f"An invoice more than {cr['hold_if_max_days_overdue_gt']} days overdue holds the order.", ALONE, "rules.json credit")
    add("Business rules", "Outstanding plus this order above the credit limit holds the order.", ALONE, "rules.json credit")
    add("Business rules", f"An order above ₹{cr['needs_approval_if_order_value_gt']:,} is flagged as priority for the owner.",
        OWNER, "rules.json credit")
    # offers
    add("Offers", "A replacement for a line that cannot ship must have the same salt(s), strength and schedule, and must itself "
                  "pass the stock and shelf-life rules. Never a controlled (H1/X) drug.", ALONE, "desk/rules.py find_substitute")
    add("Offers", "A replacement is offered, never shipped on its own: the buyer says yes, then the owner approves.", BUYER, "desk/dialog.py")
    add("Offers", "'Same as last time' shows the last order from history and asks first. It is never repeated unconfirmed.",
        BUYER, "desk/agent.py")
    # replies
    add("Replies", "Reply in the buyer's language (Hinglish or Marathi), one question per message.", ALONE, "desk/replies.py")
    add("Replies", "Every reply passes a guard before it goes out: an SIE safety model plus local checks. A blocked "
                   "reply is not sent.", ALONE, "desk/sie_io.py policy_check")
    add("Replies", "A reply never shows credit limit, outstanding or overdue figures.", NEVER, "desk/sie_io.py LEAK")
    add("Replies", "A reply never says an order is confirmed or dispatched before the owner approves it.", NEVER, "desk/sie_io.py COMMIT")
    add("Reading", "A spoken command can name the chemist ('Apna Chemist ka order hai ...'). It is used only when the name is "
                   "heard clearly and clearly beats the next chemist; otherwise the person is asked to choose.",
        ALONE, "desk/voice_cmd.py")
    add("Human gate", "A spoken command can never approve an order or move money. 'Approve' by voice is refused; "
                      "approval is a button the owner presses.", NEVER, "desk/voice_cmd.py APPROVE")
    # human gate
    add("Human gate", "Anything that commits money (accept, partial fill, high value, substitution) waits on the Orders screen "
                      "for the owner's Confirm click. The only exception is the owner's own Autopilot setting, below.",
        OWNER, "desk/orders.py confirm")
    add("Human gate", "The final confirmation is always in English, with the exact catalogue name, the exact ID and the units, "
                      "whether the order came as text, a voice note, a photo or a spoken command.",
        ALONE, "desk/orders.py confirmation_text")
    add("Human gate", "A line the agent is unsure about (unclear name, no quantity, a replacement on offer) must be sorted out by the "
                      "owner before Confirm works. The agent never picks for them.", OWNER, "desk/orders.py confirm")
    add("Human gate", "An order held by a credit or overdue rule can be confirmed only by the owner, with an extra 'confirm anyway'. "
                      "An expired drug licence cannot be overridden at all.", OWNER, "desk/orders.py confirm")
    add("Autopilot", "Autopilot is OFF until the owner switches it on.", OWNER, "desk/orders.py settings")
    add("Autopilot", "When on, an order is confirmed without asking only if the chemist's last N orders (default 5) were confirmed by "
                     "the owner with no edits and as clean accepts, and this order is a typed, clean accept under the value limit "
                     "(default Rs 15,000), with no exact-match doubt, unusual quantity, possible duplicate, overdue balance or "
                     "balance near the credit limit.", OWNER, "desk/orders.py autopilot_ok")
    add("Autopilot", "Voice notes, photos and spoken commands are never auto-confirmed.", NEVER, "desk/orders.py autopilot_ok")
    add("Autopilot", "Any edit, rejection or cancellation resets that chemist's trust count to zero.", ALONE, "desk/orders.py")
    add("Human gate", "Holds and questions commit nothing, so they can go to the buyer straight away.", ALONE, "desk/agent.py")
    # compared with what the chemist normally does
    add("Business rules", "An order is flagged for priority review when a quantity is far above anything this chemist has bought "
                          "(over 4x their highest, and 20 or more extra): likely a typo.", OWNER, "desk/agent.py unusual")
    add("Business rules", "An order with exactly the same lines as one waiting or confirmed for the same chemist in the last 24 hours "
                          "is flagged as a possible duplicate.", OWNER, "desk/data.py find_duplicate")
    add("Matching", "A near match is never auto-accepted when the first word of the brand differs (Montek is not Montair) or the "
                    "buyer left out a variant letter (Glycomet 500 is not Glycomet 500 SR): the agent asks.", ALONE, "desk/match.py")
    # delivery and payments
    dv, pay = rules["delivery"], rules["payment"]
    add("Delivery and payments", "Credit checks use the live balance: starting balance + invoices raised on approval - payments recorded.",
        ALONE, "desk/ledger.py live_customer")
    add("Delivery and payments", f"On approval the agent picks the delivery day: the next day the van goes to the chemist's city, "
                                 f"at least {dv['lead_days']} day away ({dv['lead_days'] + 1} after the {dv['cutoff_hour']}:00 cut-off), never a Sunday.",
        ALONE, "desk/delivery.py")
    add("Delivery and payments", f"On approval an invoice is raised for what actually ships (short or held lines are not billed), "
                                 f"due {pay['credit_days']} days after delivery.", ALONE, "desk/fulfil.py")
    add("Delivery and payments", "The confirmation to the chemist is written only after approval, in their language, through the guard. "
                                 "It gives the delivery day and no amounts.", ALONE, "desk/fulfil.py")
    add("Delivery and payments", "A payment is recorded only when the owner confirms it, typed or spoken then confirmed with a button. "
                                 "It lowers the balance; no real money moves.", OWNER, "desk/ledger.py record_payment")
    add("Delivery and payments", "An overdue flag clears only when recorded payments cover the old balance.", ALONE, "desk/ledger.py balance")
    add("Delivery and payments", "Payment reminders are drafted for the owner to send. The agent never sends them.", OWNER, "desk/replies.py reminder")
    # audit
    add("Audit", "Every order, message, matched line with its confidence, decision and reason is stored, and every order "
                 "produces structured JSON.", ALONE, "desk/data.py save_conversation")
    return R
