import { z } from "zod";
import { audit, db, env, hash, live, now } from "./store.js";
import type { Mail } from "./types.js";

db.exec(
  "create table if not exists delivery(mail text primary key, fingerprint text, started text, receipt text)",
);
export class DeliveryError extends Error {}
export function deliveryReady() {
  return Boolean(
    live &&
    env.ADMIN_PIN &&
    env.TRANSPORT === "resend" &&
    env.AUTHORIZE_DELIVERY === "yes" &&
    env.RESEND_API_KEY &&
    z.email().safeParse(env.MAIL_FROM).success,
  );
}
export function record(id: string) {
  return db.prepare("select * from delivery where mail=?").get(id);
}
// A reservation survives a crash between HTTP acceptance and saving the human decision.
// Never retry changed payloads or reuse a key after the provider's 24-hour dedupe window.
export async function dispatch(m: Mail, text: string, recipient: string) {
  if (
    !deliveryReady() ||
    !text.trim() ||
    m.sender !== recipient ||
    m.status === "rejected" ||
    m.final ||
    /[\r\n]/.test(m.subject)
  )
    throw new DeliveryError(
      "Check the recipient, message and delivery configuration.",
    );
  const data = JSON.stringify({
    from: env.MAIL_FROM,
    to: [m.sender],
    subject: "Re: " + m.subject,
    text,
  });
  const fingerprint = hash(data);
  db.prepare("insert or ignore into delivery values(?,?,?,'')").run(
    m.id,
    fingerprint,
    now(),
  );
  const row = record(m.id)!;
  if (row.fingerprint !== fingerprint)
    throw new DeliveryError(
      "A previous attempt exists. Verify its status and retry only the identical reply.",
    );
  if (row.receipt) return String(row.receipt);
  if (Date.now() - Date.parse(String(row.started)) >= 23 * 3600000)
    throw new DeliveryError(
      "Retry window closed. Check the provider log before contacting this customer.",
    );
  try {
    const response = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + env.RESEND_API_KEY,
        "Idempotency-Key": "consultantos-" + m.id,
      },
      body: data,
      signal: AbortSignal.timeout(18000),
      redirect: "error",
    });
    if (!response.ok) {
      if ([400, 401, 403, 422].includes(response.status)) {
        db.prepare("delete from delivery where mail=? and receipt=''").run(
          m.id,
        );
        throw new DeliveryError(
          "The provider rejected the request. Check sender verification and credentials.",
        );
      }
      throw Error();
    }
    const { id } = z
      .object({ id: z.string().min(1) })
      .parse(await response.json());
    db.prepare("update delivery set receipt=? where mail=?").run(id, m.id);
    return id;
  } catch (e) {
    audit("Delivery unconfirmed", m.id);
    if (e instanceof DeliveryError) throw e;
    throw new DeliveryError(
      "Delivery unconfirmed. Check the provider log. Retry only the identical reply within 23 hours.",
    );
  }
}
