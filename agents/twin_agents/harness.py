"""Run one agent on the GitHub Copilot SDK against the twin's MCP door (a), and record it.

The agent starts in an empty working and settings folder, is shown only the twin's named
reading tools, and every other tool or permission is refused and recorded. Tool answers come
back whole (large_output disabled), never as a file to open. The harness numbers each tool
call (seq from 1) and tells the agent that number with the answer, so the agent can cite it.

Provider and model are chosen by environment variables (see ``provider_settings``):
- default: the signed-in GitHub Copilot account, model ``claude-sonnet-5.5``;
- ``TWIN_AGENT_PROVIDER=foundry``: a deployment in Microsoft Foundry, through the SDK's
  "bring your own key" provider settings (copilot/session.py, ``ProviderConfig``), with a token
  of the Azure command line sign-in. First run against a real deployment on 16 November 2026.

Every run must fit the ledger. The harness reads the ledger's own limits (``ledger_limits``) and
never hands the model a reading the ledger could not keep: such a tool call is answered with a
short refusal that says how large the answer was and what to ask instead, and that refusal is
what the record holds as the tool's answer. Nothing is cut short silently.
"""
import asyncio
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
DOOR = ROOT / "backend" / "twin" / "twin_mcp.py"
SERVER = "twin"
DEFAULT_MODEL = "claude-sonnet-5.5"
# Door (a) only: named readings. Door (b) (twin_select, twin_model) is never given to agents.
DOOR_A_TOOLS = ("twin_results", "twin_alarms", "twin_scope", "twin_trace", "twin_lot_status", "twin_events",
                "twin_cleans", "twin_dairy",
                "twin_pallet", "twin_truck", "twin_dictionary", "twin_plant", "twin_samples", "twin_cases",
                "twin_parties", "twin_customers", "twin_farms", "twin_cold_store", "twin_proposals",
                "twin_decisions", "twin_inbox",
                "twin_notice", "twin_lab", "twin_cold_pallets", "twin_moves", "twin_clean_sheets",
                "twin_case_record",   # the quality system's case record; given only to the chat agent (issue 68)
                "twin_procedure")     # one section of a controlled document; given only to the chat agent (task 2N)
# Measured on 16 November 2026: the deployment accepts a token of this audience and of
# https://ai.azure.com alike. One is enough; this one is kept.
FOUNDRY_SCOPE = "https://cognitiveservices.azure.com/.default"
REFUSAL = "Only the twin's reading tools are allowed."
# What to ask instead when a reading is too large for the record, per tool.
NARROWER = {
    "twin_scope": 'the brief form (brief="1")',
    "twin_trace": "fewer lots in one call (one to three)",
    "twin_events": "one subject and a shorter interval (from, to)",
    "twin_cleans": "a shorter interval (from, to)",
    "twin_results": "one sample (sample)",
    "twin_plant": "a shorter window (window_days)",
    "twin_dairy": "fewer days (days)",
}
NARROWER_DEFAULT = "the brief form where the tool has one, a shorter interval, fewer lots or one subject"
# Share of the ledger's body limit that the tool calls of one run may fill. The rest is for the
# instructions, the task, the agent's answer, the refusals and the findings. An assumption, not a
# limit of the ledger: each of those other parts has its own limit there.
TOOL_CALLS_SHARE = 0.75
# The runtime keeps a conversation under a token limit of its own (128,000 for the Foundry
# deployment, as the runtime reported on 16 November 2026) and starts to replace earlier messages
# by a summary at a share of it, whatever `infinite_sessions` says (the SDK's default
# `background_compaction_threshold`, 0.80; seen: started at 105,513 tokens, not at 87,184). After
# that the agent no longer holds the answers it read and reads them again: measured, one run made
# 23 readings and used 483,898 tokens that way. So a reading that would take the conversation past
# that share is withheld too. Characters per token is an estimate: 3.0 was measured on the twin's
# JSON answers with gpt-6-luna (440,651 characters, 147,000 tokens); 2.5 leaves a margin.
COMPACTION_SHARE = 0.80
CHARS_PER_TOKEN = 2.5
# Wave 6 (issue #15): the agent's one second chance. It gets what is left of the run's timeout, and is not asked
# when less than this is left. No reading is allowed in it.
SECOND_MIN_SECONDS = 60
SECOND_NO_TOOL = "No reading in the second chance: answer from the readings you have already made."


class AgentTimeout(Exception):
    """The model did not finish within the timeout. The partial record is attached."""

    def __init__(self, message, partial):
        super().__init__(message)
        self.partial = partial


def runner_name():
    try:
        return "github-copilot-sdk " + version("github-copilot-sdk")
    except PackageNotFoundError:
        return "github-copilot-sdk (version unknown)"


def door_python():
    # The door needs the `mcp` package, installed for the system Python, not in the SDK's venv.
    return os.environ.get("TWIN_DOOR_PYTHON") or shutil.which("python") or "python"


def ledger_limits():
    """The ledger's limits for one agent run, read from the server's own code (one source):
    characters of one tool answer, number of tool calls, bytes of the whole posted record."""
    folder = str(ROOT / "backend" / "twin")
    if folder not in sys.path:
        sys.path.append(folder)
    import twin_server
    return {"answer_chars": twin_server.AGENT_TOOL_ANSWER_LIMIT, "tool_calls": twin_server.AGENT_TOOL_CALLS_LIMIT,
            "body_bytes": twin_server.AGENT_BODY_LIMIT}


_TOKEN = {"value": None, "until": 0.0}


def _az_token(_args=None):
    """Bearer token for Foundry from the Azure command line sign-in (az login). No key stored.

    The runtime asks before every model call (measured) and `az` takes seconds to start (2.8 s and
    6.8 s measured), so the token is kept in memory until five minutes before it expires. `az` is
    asked a second time when it fails to start or does not answer in a minute: both were seen once
    on 16 November 2026, while four agent runs started at the same time."""
    if _TOKEN["value"] and time.time() < _TOKEN["until"]:
        return _TOKEN["value"]
    az = shutil.which("az") or shutil.which("az.cmd") or "az"
    command = [az, "account", "get-access-token", "--scope", FOUNDRY_SCOPE,
               "--query", "[accessToken, expires_on]", "-o", "json"]
    for attempt in (1, 2):
        try:
            out = subprocess.run(command, capture_output=True, text=True, timeout=60, check=True)
            break
        except (OSError, subprocess.SubprocessError):
            if attempt == 2:
                raise
    token, expires = json.loads(out.stdout)
    _TOKEN["value"] = token
    _TOKEN["until"] = (float(expires) if expires else time.time() + 600) - 300
    return token


def provider_settings(model=None, env=None):
    """(provider label, model, ProviderConfig or None) from environment variables.

    TWIN_AGENT_PROVIDER   github-copilot (default) or foundry
    TWIN_AGENT_MODEL      model name (Copilot) or the model's well-known id (Foundry)
    Foundry only:
    TWIN_AGENT_BASE_URL   the Foundry resource's host, https://<name>.openai.azure.com (required).
                          With type openai: the full https://<name>.openai.azure.com/openai/v1/
    TWIN_AGENT_PROVIDER_TYPE   azure (default), openai or anthropic: the SDK's ProviderConfig.type
    TWIN_AGENT_DEPLOYMENT      deployment name sent on the wire (ProviderConfig.wire_model)
    TWIN_AGENT_WIRE_API        responses (default for azure and openai) or completions
    TWIN_AGENT_API_VERSION     Azure API version (optional; the SDK uses the versionless v1 route)

    Sign-in: a bearer token of the Azure command line (`az login`, done by the owner; the harness
    never signs in). A key is refused: the Foundry resource has keys disabled, so a key can never
    work there, and no key belongs in a file or a window's environment.
    """
    env = os.environ if env is None else env
    label = env.get("TWIN_AGENT_PROVIDER", "github-copilot").strip() or "github-copilot"
    model = model or env.get("TWIN_AGENT_MODEL") or DEFAULT_MODEL
    if label == "github-copilot":
        return label, model, None
    if label != "foundry":
        raise ValueError("TWIN_AGENT_PROVIDER must be github-copilot or foundry, not %r" % label)
    base_url = env.get("TWIN_AGENT_BASE_URL")
    if not base_url:
        raise ValueError("TWIN_AGENT_PROVIDER=foundry needs TWIN_AGENT_BASE_URL")
    if env.get("TWIN_AGENT_API_KEY"):
        raise ValueError("TWIN_AGENT_API_KEY is set. The Foundry resource has keys disabled (Entra ID only), "
                         "so a key cannot work. Remove the variable; the harness uses the `az` sign-in.")
    kind = env.get("TWIN_AGENT_PROVIDER_TYPE") or "azure"
    config = {"type": kind, "base_url": base_url, "model_id": model}
    if env.get("TWIN_AGENT_DEPLOYMENT"):
        config["wire_model"] = env["TWIN_AGENT_DEPLOYMENT"]
    # An OpenAI deployment in Foundry refuses function tools on chat completions when the model
    # reasons (measured 16 November 2026, HTTP 400); the Responses route takes them.
    wire_api = env.get("TWIN_AGENT_WIRE_API") or ("responses" if kind in ("azure", "openai") else None)
    if wire_api:
        config["wire_api"] = wire_api
    if env.get("TWIN_AGENT_API_VERSION"):
        config["azure"] = {"api_version": env["TWIN_AGENT_API_VERSION"]}
    config["bearer_token_provider"] = _az_token
    return label, model, config


def short_tool_name(name):
    for prefix in (SERVER + "-", SERVER + "__"):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def answer_text(result):
    """The whole tool answer as text, as the model received it."""
    if isinstance(result, dict):
        for key in ("textResultForLlm", "text_result_for_llm"):
            if isinstance(result.get(key), str):
                return result[key]
    if isinstance(result, str):
        return result
    return json.dumps(result, default=str)


def withheld(tool, chars, limit):
    """What the agent gets, and the record keeps, instead of a reading too large for the ledger."""
    return ("ANSWER WITHHELD BY THE HARNESS. The answer of %s was %d characters. One reading in the run's "
            "record holds at most %d characters, so nothing of this answer was given to you and it is "
            "evidence of nothing. Ask again for less: %s."
            % (tool, chars, limit, NARROWER.get(tool, NARROWER_DEFAULT)))


def record_full(tool, chars, used, budget):
    """The same, when the run's readings together have filled the record."""
    return ("ANSWER WITHHELD BY THE HARNESS. The answer of %s was %d characters. The readings of this run "
            "already fill %d of the %d bytes its record can hold, so nothing of this answer was given to "
            "you and it is evidence of nothing. Read nothing large again; answer from what you have read "
            "and say what you did not read." % (tool, chars, used, budget))


def no_room(tool, chars, held, room):
    """The same, when the answer would take the conversation past what the runtime keeps whole.
    ``held`` and ``room``: tokens the conversation holds, and tokens it may hold."""
    return ("ANSWER WITHHELD BY THE HARNESS. The answer of %s was %d characters, about %d tokens. This "
            "conversation holds about %d tokens and keeps what you read only up to %d, so the answer "
            "would not fit: nothing of it was given to you and it is evidence of nothing. About %d "
            "characters of answers still fit. Ask for something that small (%s), or read nothing more: "
            "answer from what you have read and say what you did not read."
            % (tool, chars, chars / CHARS_PER_TOKEN, held, room, max(0, room - held) * CHARS_PER_TOKEN,
               NARROWER.get(tool, NARROWER_DEFAULT)))


def replaced_result(result, text):
    """A tool result of the same form as ``result`` whose text is ``text`` and nothing else."""
    if isinstance(result, dict):
        key = "text_result_for_llm" if "text_result_for_llm" in result else "textResultForLlm"
        kept = {k: v for k, v in result.items() if k in ("resultType", "result_type")}
        return {**kept, key: text}
    return text


def over_budget(max_calls):
    """What the agent is told when it asks for a reading past its module's own budget (``MAX_CALLS``)."""
    return ("This question allows %d readings and you have made them all. Call no more tools: answer now "
            "from what you have read, or return no finding when what you read does not hold the answer."
            % max_calls)


class _Recorder:
    def __init__(self, allowed, limits=None, max_calls=None):
        """``max_calls``: the agent module's own budget of tool calls (for example chat.MAX_CALLS); None
        keeps the ledger's limit. It can only lower that limit, never raise it."""
        self.allowed = set(allowed)
        self.limits = limits or ledger_limits()
        self.max_calls = max_calls if max_calls and max_calls < self.limits["tool_calls"] else None
        self.budget = int(self.limits["body_bytes"] * TOOL_CALLS_SHARE)
        self.started = self.used = 0
        self.token_limit, self.held = None, 0.0      # the runtime's limit and what the conversation holds
        self.tool_calls, self.refused, self.usage, self.notices = [], [], [], []
        self.final = None
        self.closed = False          # wave 6: set when the second chance starts; no reading after that
        self.second = None           # wave 6: what the second chance asked and what came back (converse)

    def is_door_tool(self, name):
        return short_tool_name(name) in self.allowed

    def on_pre_tool_use(self, data, _context):
        name = data.get("toolName", "")
        if not self.is_door_tool(name):
            self.refused.append({"tool": name, "args": data.get("toolArgs"), "reason": REFUSAL})
            return {"permissionDecision": "deny", "permissionDecisionReason": REFUSAL}
        if self.closed:
            self.refused.append({"tool": short_tool_name(name), "args": data.get("toolArgs"), "reason": SECOND_NO_TOOL})
            return {"permissionDecision": "deny", "permissionDecisionReason": SECOND_NO_TOOL}
        if self.max_calls is not None and self.started >= self.max_calls:
            reason = over_budget(self.max_calls)
            self.refused.append({"tool": short_tool_name(name), "args": data.get("toolArgs"), "reason": reason})
            return {"permissionDecision": "deny", "permissionDecisionReason": reason}
        if self.started >= self.limits["tool_calls"]:
            reason = ("This run has made the %d readings its record can hold. Call no more tools: answer now "
                      "from what you have read and say what you did not read." % self.limits["tool_calls"])
            self.refused.append({"tool": short_tool_name(name), "args": data.get("toolArgs"), "reason": reason})
            return {"permissionDecision": "deny", "permissionDecisionReason": reason}
        self.started += 1
        return {"permissionDecision": "allow"}

    def on_post_tool_use(self, data, _context):
        seq = len(self.tool_calls) + 1
        args = data.get("toolArgs")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                pass
        tool, result = short_tool_name(data.get("toolName", "")), data.get("toolResult")
        call = {"seq": seq, "tool": tool, "args": args, "answer": answer_text(result)}
        chars, note, where = len(call["answer"]), None, "the ledger"
        room = self.token_limit * COMPACTION_SHARE if self.token_limit else None
        if chars > self.limits["answer_chars"]:
            note = withheld(tool, chars, self.limits["answer_chars"])
        elif self.used + len(json.dumps(call)) > self.budget:
            note = record_full(tool, chars, self.used, self.budget)
        elif room and self.held + chars / CHARS_PER_TOKEN > room:
            note, where = no_room(tool, chars, self.held, room), "the conversation"
        if note:
            call["answer"] = note
            self.refused.append({"tool": tool, "seq": seq, "reason": "The answer (%d characters) was not given "
                                 "to the agent and is not in the record: it would not fit %s. The agent was "
                                 "told so and what to ask instead." % (chars, where)})
        else:
            self.held += chars / CHARS_PER_TOKEN
        self.used += len(json.dumps(call))
        self.tool_calls.append(call)
        if note:
            return {"modifiedResult": replaced_result(result, note),
                    "additionalContext": "This call is seq %d. Its answer was withheld: do not cite it." % seq}
        return {"additionalContext": "This tool answer is evidence seq %d. Cite it as seq %d." % (seq, seq)}

    def on_permission_request(self, request, _invocation):
        from copilot.generated.rpc import PermissionDecisionApproveOnce, PermissionDecisionReject
        kind = type(request).__name__
        if kind == "PermissionRequestMcp":
            return PermissionDecisionApproveOnce()
        self.refused.append({"permission": kind, "reason": REFUSAL})
        return PermissionDecisionReject(feedback=REFUSAL)

    def on_event(self, event):
        kind = getattr(getattr(event, "type", None), "value", None) or str(getattr(event, "type", ""))
        data = getattr(event, "data", None)
        if kind == "assistant.usage":
            self.usage.append({k: getattr(data, k, None) for k in ("model", "input_tokens", "output_tokens", "cost")})
            duration = getattr(data, "duration", None)
            self.usage[-1]["seconds"] = round(duration.total_seconds(), 1) if duration is not None else None
        elif kind == "session.usage_info":
            # Sent by the runtime with each model call: the tokens the conversation holds and its limit.
            self.token_limit = getattr(data, "token_limit", None)
            self.held = float(getattr(data, "current_tokens", None) or 0)
        elif kind in ("session.truncation", "session.compaction_start", "session.context_cleared"):
            # The runtime removed or summarised part of the conversation: the agent no longer holds
            # every answer it read. Said in the record, so a reader knows why it read a thing twice.
            self.refused.append({"runtime": kind, "after_seq": len(self.tool_calls), "reason": (
                "After reading %d the runtime started to remove or summarise earlier messages: the "
                "conversation held %s tokens and its limit is %s. From here the agent may no longer hold "
                "every answer it had read."
                % (len(self.tool_calls), getattr(data, "current_tokens", None) or "an unknown number of",
                   getattr(data, "token_limit", None) or self.token_limit))})
            self.notices.append({"event": kind, "after_seq": len(self.tool_calls), "detail": str(data)[:400]})
        # assistant.turn_retry: the runtime gave up a model call and tried again (issue #41).
        elif kind in ("session.error", "session.warning", "assistant.turn_retry"):
            self.notices.append({"event": kind, "after_seq": len(self.tool_calls), "detail": str(data)[:400]})


def cost_fields(provider, usage):
    """Contract: cost in euros when the provider reports a price, otherwise null with a note."""
    if provider == "github-copilot":
        premium = sum(u.get("cost") or 0 for u in usage)
        return None, ("Copilot subscription: no price per call is reported (usage counted %g premium "
                      "requests over %d model calls)." % (premium, len(usage)))
    return None, "The provider reported no price per call; cost is computed from its price list, not here."


def _content(reply):
    data = getattr(reply, "data", None)
    return getattr(data, "content", None) if data is not None else None


async def converse(session, prompt, timeout, check, rec, second=None, clock=time.monotonic):
    """The conversation of one run; returns the agent's answer (the first one that can be read, or the last).

    The agent answers freely; the caller's ``check`` then reads the answer. If the check names a fault (for
    example text that is not valid JSON), the agent gets one turn to send the same answer again in the right
    form. A schema-bound answer through the SDK was tried on 15 Nov 2026 and dropped: it came back as an empty
    placeholder.

    Wave 6 (issue #15): ``second`` is optional, function(answer text, tool calls) -> (message, statements) or
    None. When it returns a message, the agent gets that one message (its second chance) on the same
    conversation, with no reading allowed and only what is left of ``timeout``. The second answer is NOT the
    returned answer: it is kept in ``rec.second`` for the caller, which checks it with the same checks. The turn
    is not asked when less than SECOND_MIN_SECONDS are left or the conversation has no room for it; a timeout
    in it keeps the first answer. Any other error is raised as before."""
    started = clock()
    reply = await session.send_and_wait(prompt, timeout=timeout)
    text = _content(reply)
    if check is not None:
        fault = check(text or "")
        if fault:
            rec.refused.append({"answer_fault": fault, "action": "asked once to send it again"})
            reply = await session.send_and_wait(
                "Your answer could not be read: %s. Send the same answer again, as one valid JSON "
                "object of the shape in your instructions and nothing else. Call no tool." % fault,
                timeout=timeout)
            text = _content(reply)
            if check(text or ""):
                return text                      # still unreadable: the run fails as before, no second chance
    turn = second(text or "", list(rec.tool_calls)) if second is not None else None
    if not turn:
        return text
    message, statements = turn
    left = timeout - (clock() - started)
    room = rec.token_limit * COMPACTION_SHARE if rec.token_limit else None
    asked = {"second_chance": "asked", "statements": list(statements), "message": message}
    if left < SECOND_MIN_SECONDS:
        rec.second = {"second_chance": "not asked", "statements": list(statements), "why": "time"}
    elif room and rec.held + len(message) / CHARS_PER_TOKEN > room:
        rec.second = {"second_chance": "not asked", "statements": list(statements), "why": "room"}
    else:
        rec.closed = True
        t1 = clock()
        try:
            answer = _content(await session.send_and_wait(message, timeout=left)) or ""
            asked["seconds"], asked["answer"] = round(clock() - t1, 1), answer
        except TimeoutError:
            asked["seconds"] = round(clock() - t1, 1)
            asked["answer"], asked["fault"] = None, "time"
        rec.second = asked
    return text


async def _run(system, prompt, door_args_env, model, timeout, tools, check, max_calls=None, second=None):
    from copilot import CopilotClient

    provider, model, provider_config = provider_settings(model)
    allowed = tuple(tools or DOOR_A_TOOLS)
    unknown = set(allowed) - set(DOOR_A_TOOLS)
    if unknown:
        raise ValueError("Not door (a) tools: %s" % sorted(unknown))
    rec = _Recorder(allowed, max_calls=max_calls)
    door = {"type": "stdio", "command": door_python(), "args": ["-B", str(DOOR)], "tools": ["*"], "timeout": 120000}
    if door_args_env:
        door["env"] = dict(door_args_env)
    started = datetime.now(timezone.utc)
    t0 = time.monotonic()
    work = tempfile.mkdtemp(prefix="twin-agent-")       # empty: no project files, no user settings
    client = CopilotClient(working_directory=work, use_logged_in_user=True, log_level="error")
    error = None
    try:
        options = dict(
            model=model,
            on_permission_request=rec.on_permission_request,
            system_message={"mode": "replace", "content": system},
            mcp_servers={SERVER: door},
            hooks={"on_pre_tool_use": rec.on_pre_tool_use, "on_post_tool_use": rec.on_post_tool_use},
            on_event=rec.on_event,
            working_directory=work,
            config_directory=work,                       # no user-level settings, so no other MCP servers
            available_tools=[SERVER + "-" + t for t in allowed],
            large_output={"enabled": False},             # answers come back whole, never as a file
            infinite_sessions={"enabled": False},        # asked for; the runtime compacts all the same near
                                                         # its token limit (measured): see COMPACTION_SHARE
            skip_custom_instructions=True, enable_config_discovery=False, enable_skills=False,
            enable_file_hooks=False, enable_session_store=False,
        )
        if provider_config is not None:
            options["provider"] = provider_config
        session = await client.create_session(**options)
        try:
            rec.final = await converse(session, prompt, timeout, check, rec, second)
        except TimeoutError as exc:
            error = AgentTimeout(str(exc), None)
        finally:
            try:
                await session.disconnect()
            except Exception:   # noqa: BLE001 - closing must not hide the run's own outcome
                pass
    finally:
        try:
            await client.stop()
        except Exception:   # noqa: BLE001
            pass
        shutil.rmtree(work, ignore_errors=True)
    cost, note = cost_fields(provider, rec.usage)
    models = sorted({u["model"] for u in rec.usage if u.get("model")})
    record = {
        "runner": runner_name(), "provider": provider, "model": ", ".join(models) or model,
        "system": system, "prompt": prompt, "answer": rec.final or "",
        "input_tokens": sum(u.get("input_tokens") or 0 for u in rec.usage),
        "output_tokens": sum(u.get("output_tokens") or 0 for u in rec.usage),
        "cost": cost, "cost_note": note,
        "wall_started": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_seconds": round(time.monotonic() - t0, 1),
        "tool_calls": rec.tool_calls, "refused": rec.refused,
        "_model_calls": len(rec.usage), "_notices": rec.notices,
        "_usage": [(u.get("input_tokens"), u.get("output_tokens")) for u in rec.usage],
        "_call_seconds": [u.get("seconds") for u in rec.usage],
        "_second": rec.second,
    }
    if error is not None:
        error.partial = record
        raise error
    return record


def run_agent(system, prompt, *, door_args_env=None, model=None, timeout=600.0, tools=None, check=None,
              max_calls=None, second=None):
    """Run one agent and return the contract's record fields (agents/README.md).

    ``door_args_env``: extra environment variables for the door process (for example TWIN_ROOT).
    ``tools``: door (a) tool names this agent may see (default: all of door (a)).
    ``check``: optional function(answer text) -> fault text or None; a fault gives the agent one more turn.
    ``max_calls``: the agent's own budget of tool calls (a module's ``MAX_CALLS``); the call past it is
    refused with ``over_budget``. None: the ledger's limit (60) only.
    ``second``: optional, the agent's one second chance (wave 6, see ``converse``); what it asked and what came
    back is under ``_second`` (None when it was not offered), for the Supervisor to check and record.
    Raises AgentTimeout (with the partial record) when the model does not finish in time.
    The keys ``_model_calls``, ``_usage`` (tokens in and out of each model call) and ``_notices``
    (what the runtime reported about the conversation: a cut, a fault) are for the caller's log
    only; they are not contract fields.
    """
    return asyncio.run(_run(system, prompt, door_args_env, model, timeout, tools, check, max_calls, second))
