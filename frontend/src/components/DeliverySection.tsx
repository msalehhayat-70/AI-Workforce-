import { useEffect, useId, useState } from "react";

import { getDeliveryOptions } from "../api/approvals";
import { parseOptions, type DeliveryChoice, type DeliveryOptions } from "../lib/approvals";

/** "Natija bhejna hai?" Sirf wahi channel dikhte hain jo server par configured hain. Bhejna hamesha approval ke baad. */
export function DeliverySection({ onChange, error }: { onChange: (c: DeliveryChoice) => void; error: string | null }) {
  const id = useId();
  const [opts, setOpts] = useState<DeliveryOptions | null>(null);
  const [kind, setKind] = useState<DeliveryChoice["kind"]>("none");
  const [to, setTo] = useState("");

  useEffect(() => {
    let live = true;
    getDeliveryOptions()
      .then((o) => {
        if (!live) return;
        setOpts(o);
        setTo(o.emailDefault ?? "");
      })
      .catch(() => live && setOpts(parseOptions(null)));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    onChange(kind === "email" ? { kind, to } : kind === "webhook" ? { kind } : { kind: "none" });
  }, [kind, to, onChange]);

  if (!opts || (!opts.email && !opts.webhook)) return null; // kuch configured nahi: section hi nahi dikhta

  return (
    <fieldset className="field delivery" aria-describedby={`${id}-h`}>
      <legend className="field-label">Send the result</legend>
      <div className="delivery-options">
        <label className="choice"><input type="radio" name={`${id}-k`} checked={kind === "none"} onChange={() => setKind("none")} /> Don’t send it anywhere</label>
        {opts.email && <label className="choice"><input type="radio" name={`${id}-k`} checked={kind === "email"} onChange={() => setKind("email")} /> Email it to me</label>}
        {opts.webhook && <label className="choice"><input type="radio" name={`${id}-k`} checked={kind === "webhook"} onChange={() => setKind("webhook")} /> Send it to my webhook</label>}
      </div>
      {kind === "email" && (
        <div className="field field-narrow">
          <label htmlFor={`${id}-to`}>Email address</label>
          <input id={`${id}-to`} type="email" autoComplete="email" value={to} onChange={(e) => setTo(e.target.value)} aria-invalid={error ? true : undefined} />
        </div>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
      <p id={`${id}-h`} className="field-hint">Nothing is sent until you read the finished result and approve it on the Approvals page.</p>
    </fieldset>
  );
}
