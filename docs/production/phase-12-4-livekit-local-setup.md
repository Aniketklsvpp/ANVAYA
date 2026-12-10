# Phase 12.4 - Secure LiveKit SDK Installation and Local Configuration

## Summary

**SDK setup: VERIFIED. Read-only Cloud authentication: VERIFIED.**

The LiveKit optional dependencies are installed in `voice_agent/.venv`, and the
existing worker/plugin imports succeed. All three required settings were
confirmed present in the target `voice_agent/.env` without displaying their
values. An authenticated, filtered read-only room-list request succeeded. No
credential was displayed or changed.

## Repository protection

- Branch: `integration/full-stack`
- HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- The pre-existing modified and untracked worktree was preserved.
- No branch, commit, database, external resource, or unrelated application was
  changed.
- `voice_agent/.env` is ignored by `.gitignore` and is not tracked.
- There is no `voice_agent/requirements.txt`; the dependency source is
  `voice_agent/pyproject.toml`.

## SDK dependencies and compatibility

`voice_agent/.venv` is Python 3.12. Public PyPI metadata was checked before
installation: the LiveKit Agents and plugin releases below support Python
3.12, and the plugin dependency constraints are compatible with the selected
Agents version. The current manifest already declares the optional `livekit`
extra, so its dependencies were installed into the voice-agent virtual
environment only.

| Package | Installed version |
|---|---:|
| `livekit-agents` | 1.9.1 |
| `livekit-api` | 2.0.1 |
| `livekit-plugins-google` | 1.9.0 |
| `livekit-plugins-deepgram` | 1.9.0 |
| `livekit-plugins-cartesia` | 1.9.1 |
| `livekit-plugins-silero` | 1.9.1 |
| `httpx` | 0.29.0 |

### Manifest change

Added `httpx>=0.28.1,<1.0.0` to the optional `livekit` dependency extra in
`voice_agent/pyproject.toml`. After installing the declared LiveKit extra, an
import smoke check found that `livekit.plugins.google` imports standard
`httpx`, while its dependency metadata supplies `httpx2` instead. The direct,
scoped dependency fixes this Google plugin import failure without changing the
voice agent's existing `httpx2` backend adapter dependency.

The dependency installation was repeated after this manifest change. `pip
check` reports no broken requirements.

## Local configuration

The existing configuration loader reads `voice_agent/.env` and does not
override already-set process environment variables. Existing variable names
are used:

- `LIVEKIT_URL`
- `LIVEKIT_API_KEY`
- `LIVEKIT_API_SECRET`

Presence checks performed through `VoiceAgentConfig.from_env()` after the
user corrected the target file:

| Check | Result |
|---|---|
| URL configured from `voice_agent/.env` / process environment | Yes |
| API key configured from `voice_agent/.env` / process environment | Yes |
| API secret configured from `voice_agent/.env` / process environment | Yes |
| SDK installed | Yes |
| Configuration load successful | Yes |

An earlier follow-up presence check found the target file empty and similarly
named values in repository-root `.env`; those root values were not used or
copied. The user then saved the values in `voice_agent/.env`, where the final
checks confirmed them. No values were printed. Keep them in the ignored file
and out of chat, source control, and logs.

## Worker and read-only API readiness

The installed imports for `livekit.agents`, `Agent`, `AgentSession`,
`WorkerOptions`, and the existing Google, Silero, Deepgram, and Cartesia
plugins all succeed.

The installed `livekit-api` exposes `LiveKitAPI.room.list_rooms(ListRoomsRequest)`.
This is a non-mutating room-list operation and requires the `room_list` grant.
The method and request shape were inspected locally. After confirming all
three configuration values and importing the worker and plugin APIs, the
client made one request filtered to a unique generated room name:

```python
await client.room.list_rooms(
    api.ListRoomsRequest(names=[unique_generated_probe_name])
)
```

Result: **success**, filtered match count `0`. This verifies authenticated
LiveKit Cloud API connectivity and the read-only room-list permission for the
configured key. The filter returned no room metadata; no room, agent, SIP
trunk, dispatch rule, or call was created or changed.

**Read-only connectivity-test readiness: VERIFIED.** This does not establish
SIP readiness, inbound calling, Jio forwarding, or human transfer.

## Regression results

Commands were run from the named project directories after the final
dependency installation.

| Command | Result |
|---|---|
| `voice_agent\.venv\Scripts\python.exe -m pytest -q` (from `C:\ANVAYA\voice_agent`) | **58 passed**, 1 warning, in 1.42s. Existing pytest-asyncio loop-scope and short test-key deprecation/security warnings were emitted. |
| `.venv\Scripts\python.exe -m pytest -q app/tests/test_receptionist.py app/tests/test_backend_hardening.py` (from `C:\ANVAYA\backend`) | **26 passed**, 1 warning, in 19.17s. Existing Starlette 413 status constant deprecation. |
| `.venv\Scripts\python.exe -m pip check` (from `C:\ANVAYA\voice_agent`) | **No broken requirements found.** |
| Local SDK/import and configuration smoke check (from `C:\ANVAYA\voice_agent`) | **Passed**: plugin/worker imports succeeded; configuration loaded; all three target-configuration credential-presence flags were `yes`. |
| Filtered LiveKit Cloud read-only request | **Success**: authenticated `ListRooms` filtered to a unique generated room name; 0 matches. No resource was created or changed. |

## Remaining blockers

1. SIP trunk and dispatch configuration and an authorized telephony route
   remain separate future work.
2. No inbound telephone call, Jio forwarding, human transfer, or deployed
   worker was tested or activated.
