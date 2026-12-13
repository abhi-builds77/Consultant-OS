import { expect, test, vi } from "vitest";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import type { Mail } from "../src/types.js";
test("recipient, opt-in, ambiguous delivery and restart-safe idempotency", async () => {
  vi.stubEnv("MODE", "live");
  vi.stubEnv("STATE_DIR", mkdtempSync(tmpdir() + "/transport-"));
  vi.stubEnv("ADMIN_PIN", "test");
  vi.stubEnv("AUTHORIZE_DELIVERY", "no");
  vi.stubEnv("TRANSPORT", "resend");
  vi.stubEnv("RESEND_API_KEY", "fixture");
  vi.stubEnv("MAIL_FROM", "support@example.test");
  const { dispatch, deliveryReady } = await import("../src/transport.js");
  const m = {
    sender: "customer@example.test",
    id: "one",
    subject: "Question",
    status: "review",
    final: "",
  } as Mail;
  const network = vi
    .spyOn(global, "fetch")
    .mockRejectedValueOnce(Error("timeout"))
    .mockResolvedValue(new Response(JSON.stringify({ id: "accepted" })));
  try {
    expect(deliveryReady()).toBe(false);
    await expect(dispatch(m, "Approved", m.sender)).rejects.toThrow();
    vi.stubEnv("AUTHORIZE_DELIVERY", "yes");
    await expect(
      dispatch(m, "Approved", "wrong@example.test"),
    ).rejects.toThrow();
    expect(network).not.toHaveBeenCalled();
    await expect(dispatch(m, "Approved", m.sender)).rejects.toThrow(
      "unconfirmed",
    );
    await expect(dispatch(m, "Changed", m.sender)).rejects.toThrow(
      "previous attempt",
    );
    expect(await dispatch(m, "Approved", m.sender)).toBe("accepted");
    expect(await dispatch(m, "Approved", m.sender)).toBe("accepted");
    expect(network).toHaveBeenCalledTimes(2);
    expect(network.mock.calls[0][1]?.headers).toMatchObject({
      "Idempotency-Key": "consultantos-one",
    });
    expect(network.mock.calls[0][1]?.body).toBe(network.mock.calls[1][1]?.body);
  } finally {
    network.mockRestore();
    vi.unstubAllEnvs();
  }
});
