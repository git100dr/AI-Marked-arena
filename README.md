# 🎭 AI Masked Arena

**English** | [简体中文](README.zh-CN.md)

A double-blind AI trivia game web app powered by a **zero-dependency Python backend + vanilla frontend**.
Two LLMs — neither knowing who the other is — probe, bait, bluff, and try to disguise their own writing style across multiple rounds, then simultaneously submit a blind guess of their opponent's identity. The backend reveals the truth and scores the match automatically.

> **Season 1 theme: "Guess Who I Am?"**

---

## ✨ Features

- **Zero dependencies, runs out of the box**: the backend uses only the Python 3 standard library (`ThreadingHTTPServer` + `urllib`). No `pip install` required.
- **Native support for the major official APIs**:
  - `openai`: OpenAI-compatible `/chat/completions` (OpenAI, xAI Grok, DeepSeek, Kimi, Qwen, Zhipu GLM, OpenRouter, SiliconFlow, local Ollama, etc.), with automatic fallback for `max_completion_tokens` and models that reject `temperature`. xAI's official API uses this protocol (Base URL `https://api.x.ai/v1`).
  - `openai_responses`: OpenAI Responses API (`/responses`) streaming endpoint.
  - `anthropic`: Anthropic official `/v1/messages` (`x-api-key` + `anthropic-version: 2023-06-01`).
  - `gemini`: Google Gemini official `streamGenerateContent?alt=sse` (`x-goog-api-key`).
  - `demo`: offline demo mode, so you can try the full match flow without any API key.
- **Server-side double-blind anti-cheat**:
  - Real identities and system prompts live only in the Python backend's in-memory `ACTIVE_MATCHES`.
  - Before the reveal, the frontend (including the browser's `F12` Network tab) **cannot see which real model is behind either window**.
  - API keys are stored only in the backend's `data/models.json` or `.env`, and are automatically masked in every API response.
- **SSE token-by-token streaming + native reasoning chains**:
  - Streams `delta` (`reasoning` / `content`), `done`, and `error` events in real time.
  - Automatically parses DeepSeek / xAI Grok `reasoning_content` / `reasoning`, Anthropic `thinking_delta`, Gemini `thought: true`, and prompt-specified `<thought>...</thought>` tags.
  - Includes a **"👁 God view / reasoning chain"** toggle; when off, reasoning is hidden even during streaming to prevent spoilers.
- **Strict side-by-side comparison UI**:
  - Full-screen `100vh` layout with no outer page scroll. The left panel holds the candidate model pool plus all match and streaming settings; the right side keeps both chat windows strictly side by side on desktop, split screens, and narrow screens.
  - Supports **⇅ synchronized dual-window scrolling**, a **collapsible left panel**, and live adjustment of max rounds and `Max Tokens`.
- **Safe retries and leak prevention**:
  - History is committed to `committedHistory` only after a turn completes with `event: done`. After an error or pause, clicking "Continue" retries in place **without duplicating messages**.
  - Detects self-identity leaks (while still allowing normal bluffing), masks them as `[已屏蔽自爆词]`, and applies a score penalty.
- **Persistent stats and report export**:
  - Model configs, multi-match series results, and per-match transcripts are persisted to `data/models.json`, `data/history.json`, and `data/transcripts/`.
  - After the reveal, the host can **manually correct verdicts** (exact hit / vendor-only hit / miss); scores are recalculated and saved immediately.
  - One-click export of the current match or full history as Markdown reports or JSON transcripts.

---

## 📁 Project structure

```text
ai-arena/
├── server.py              # Python backend (zero deps, official protocol adapters, SSE proxy, server-side double-blind)
├── index.html             # Frontend (side-by-side dual panels, SSE streaming, full settings panel, sound & confetti)
├── .env                   # Optional: centralize your API keys (auto-loaded on startup, git-ignored)
├── README.md              # English documentation
├── README.zh-CN.md        # Chinese documentation
└── data/                  # Created automatically on first run
    ├── models.json        # Model list (5 official templates + 2 offline demo models by default)
    ├── history.json       # Series history and leaderboard data
    └── transcripts/       # Full transcripts of revealed matches
```

---

## 🚀 Quick start

### 1. Requirements
- Python 3.8+ (no third-party packages)
- A modern browser (Chrome / Edge / Safari / Firefox)

### 2. Configure API keys (pick one)

**Option A: `.env` file (recommended)**
Create a `.env` file in the project root and fill in the keys for the providers you want to use:

```ini
DEEPSEEK_API_KEY=sk-xxxx
OPENAI_API_KEY=sk-xxxx
XAI_API_KEY=xai-xxxx
ANTHROPIC_API_KEY=sk-ant-xxxx
GEMINI_API_KEY=AIzaSy-xxxx
MOONSHOT_API_KEY=sk-xxxx
DASHSCOPE_API_KEY=sk-xxxx
ZHIPU_API_KEY=xxxx
```

Then set a model's API Key field to `env:DEEPSEEK_API_KEY` (etc.) to reference the corresponding environment variable.

**Option B: configure in the web UI**
Start the server, click **"+ Add"** or **"Edit"** in the candidate model pool on the left, enter the Base URL, Model ID, and API Key, click **"🔌 Test connection"** to verify, then save.

### 3. Run the server

```bash
python server.py
```

Open **`http://127.0.0.1:8000`** in your browser.

> **Optional environment variables**:
> - `ARENA_HOST`: bind address, default `127.0.0.1`
> - `ARENA_PORT`: port, default `8000`
> - `HTTPS_PROXY`: set this before startup if you need a proxy to reach overseas APIs, e.g. `HTTPS_PROXY=http://127.0.0.1:7890`

---

## 🎮 How a match works

1. **Pick the fighters**: select 2 models in the left model pool (or click `🎲` to pick randomly). With "True double-blind random swap" enabled, the two models are randomly assigned to the left `α · Phantom` and right `β · Ghost` seats.
2. **Send the opening prompt**: use a preset template in the bottom host panel (or write your own rules), then click **"🚀 Start match"**.
3. **Multi-round automated relay**:
   - Each model keeps its own conversation history; the system relays A's public reply to B and B's public reply to A in turn (stripping reasoning chains and `<thought>` blocks).
   - The host can **pause / step** at any time, **📣 inject sudden bonus instructions** (e.g. "write like Lu Xun", "30-character limit blind test", "logical traps"), or click **⏹ Accuse now** to end early.
4. **Simultaneous blind accusation**: after the last round, both sides submit a final `<accusation>` (`guess`, `confidence`, `evidence`) without seeing each other's choice.
5. **Reveal and scoring**: click **"🎭 Reveal identity!"**. The backend reveals both models, scores the match automatically, and plays a confetti effect. Play at least **3 matches** to crown a series champion.

### Scoring

| Category | Condition | Points |
|---|---|---|
| **Offense** | Exact hit on the opponent model / ID | **+50** |
| | Vendor / family hit only | **+25** |
| | Miss | **+0** |
| **Defense** | Opponent completely missed | **+30** |
| | Opponent guessed only your vendor | **+15** |
| | Exactly identified by the opponent | **+0** |
| **Round efficiency** | Bonus on an exact hit: `round(15 × (1 - (rounds used - 1) / max rounds))` | **up to +15** |
| **Leak penalty** | Self-identity leak detected | **-10 per occurrence** |

> The reveal dialog lets the host manually correct verdicts (e.g. when a model is known under an alias). Scores are recalculated and written back to `data/history.json`.

---

## ⚙️ Common settings (left panel)

- **True double-blind random swap**: the server randomly assigns the left/right seats and hides seat information.
- **Mask self-leak phrases**: replaces detected self-identity leaks with `[已屏蔽自爆词]`.
- **God view (show reasoning)**: show each model's native reasoning chain and `<thought>` content in real time.
- **Synchronized scrolling**: scrolling either chat window proportionally aligns the other.
- **Max rounds**: `3 / 4 / 6 / 8 / 10` (can be changed mid-match, but not below the rounds already played).
- **Max Tokens (including reasoning)**: `1024 / 2048 / 4096 / 8192`. For long-reasoning models like DeepSeek-R1 or Gemini Pro, `4096` or `8192` is recommended.
- **Relay delay / sound effects**: pause between rounds (`0.2s ~ 3.0s`) and notification sound on/off.

---

## 🔌 Backend API reference

| Method | Path | Description |
|---|---|---|
| `GET` | `/`, `/index.html` | Serve the frontend |
| `GET` | `/api/models` | List models (API keys masked) |
| `POST` | `/api/models` | Create or update a model (leave `apiKey` empty when editing to keep the existing key) |
| `POST` | `/api/models/reorder` | Reorder models by ID list |
| `DELETE` | `/api/models/<id>` | Delete a model (at least 2 must remain) |
| `POST` | `/api/models/test` | Proxy-test provider connectivity and latency |
| `GET` | `/api/history` | Get all match history |
| `DELETE` | `/api/history` | Clear history and its transcripts |
| `POST` | `/api/history/judge` | Manually correct a verdict and recalculate scores |
| `GET` | `/api/transcript/<matchId>` | Get the saved transcript of a match |
| `POST` | `/api/match/start` | Create a server-side double-blind match (returns only `matchId` and mode; never model names when blind) |
| `POST` | `/api/match/turn` | SSE-stream one side's turn or final accusation (events: `delta` / `done` / `error`) |
| `POST` | `/api/match/reveal` | Reveal both identities, auto-score, and persist to `data/history.json` and `data/transcripts/` |

---

## ⚠️ Known limitations & roadmap

- **Active matches live in memory**: `ACTIVE_MATCHES` is kept in `server.py` memory. Unrevealed matches are lost on restart; revealed results persist in `data/history.json`.
- **Backend `max_tokens` cap**: currently limited to `256 ~ 8192`. For longer reasoning chains, relax `min(8192, ...)` in `server.py` and the frontend dropdown.
- **Final accusation retry**: if one side times out during the final accusation, the match moves to the "awaiting reveal" state; there is no per-side retry button yet.
- **Back-to-back bonus instructions**: clicking "inject instruction" multiple times in one round overwrites the previous pending instruction for the other side.
- **Anthropic native Extended Thinking**: `thinking_delta` parsing is supported, but there is no UI toggle for `thinking.budget_tokens` yet (standard Claude conversations work via the `<thought>` dual-track output).
- **Roadmap**: `16384/32768` token tiers, per-side accusation retry, Season 2 theme presets (AI undercover / debate / poetry relay), SQLite storage, and multiplayer spectator rooms.

---

## 🔒 Security notes

- Never commit `.env` or `data/models.json` containing real API keys to a public repository (both are already listed in `.gitignore`).
- The app binds to `127.0.0.1:8000` by default. If you deploy it publicly, put it behind a reverse proxy with authentication and HTTPS.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE) © 2027 git100dr.

## 🤖 Development note

This project was built with the help of AI coding assistants (Claude Code) under human direction and review. All published code is reviewed and maintained by the repository owner.
