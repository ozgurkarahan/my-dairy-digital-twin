# Security

My Dairy Digital Twin is a proof of concept on synthetic data. It was not built, hardened or reviewed
for production use, and it holds no real company's, farm's or person's data. Run it on your own machine,
with synthetic data only.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting: the repository's **Security** tab, then
**Report a vulnerability**. Do not open a public issue for a security problem. This is a personal
sample: I read reports when I can, and there is no response-time commitment.

## What the design relies on

- **Code sets the lot list.** Only the rule (`backend/twin/twin_rules.py`) sets lot membership. The
  agents have no writing tool: they read through the named read tools of a local stdio MCP server
  (`backend/twin/twin_mcp.py`), and the Incident Supervisor, which is code, writes their records. The
  Supervisor refuses a statement that quotes a time, date, number or id absent from the readings it
  cites. It checks quotes, not reasoning.
- **A person decides.** Confirming a laboratory e-mail's match, signing a scope version and approving
  each kind of action need a named person. Nothing is sent: an action is a recorded decision.
- **No keys.** The model is called with a Microsoft Entra ID token from your own `az` sign-in. The
  Foundry resource that `infra/` creates has keys disabled, and the agents' harness refuses to start
  when `TWIN_AGENT_API_KEY` is set.
- **No secrets in the repository.** The Teams door reads its token from the process environment at
  each call, never from a file, and never logs it.

## Known limits that matter for security

- **Names are typed, not authenticated.** Anyone at the keyboard can sign or approve under any name and
  role, the signature included.
- **Loopback only, not isolated.** The twin server binds to 127.0.0.1, but any program on the same
  machine can call it: a POST without an `Origin` header is accepted on the older writes, and the
  Supervisor's routes can be called by hand. Do not expose its port to a network.
- **The model endpoint is reachable from the internet.** It accepts only Microsoft Entra ID tokens of
  a principal that holds a role on the resource; private networking is not configured.
- **The Teams door needs a dev tunnel** (preview, not for production) from the developer
  machine. A holder of a valid token for the blueprint's audience can set the sender fields, and
  replayed activities are not refused.
- **Free-text input.** Laboratory e-mails are untrusted text; a person confirms each match before a
  result is registered. In the solution Prompt shields screen the e-mail first; this repository has none.
- **Not done on purpose:** hardening against a local attacker, limits against misuse, and an
  independent security review of the latest changes.
