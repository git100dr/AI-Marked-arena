#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 幻面擂台 · 零依赖 Python 后端（支持 OpenAI 兼容 / Anthropic / Gemini 官方流式直连）"""

import json
import os
import random
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = os.environ.get("ARENA_HOST", "127.0.0.1")
PORT = int(os.environ.get("ARENA_PORT", "8000"))

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MODELS_FILE = DATA_DIR / "models.json"
HISTORY_FILE = DATA_DIR / "history.json"
TRANSCRIPTS_DIR = DATA_DIR / "transcripts"
ENV_FILE = BASE_DIR / ".env"
INDEX_FILE = BASE_DIR / "index.html"
MATCH_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

LOCK = threading.Lock()
ACTIVE_MATCHES = {}

DEFAULT_MODELS = [
    {
        "id": "api_deepseek", "mode": "api", "protocol": "openai",
        "name": "DeepSeek 官方", "vendor": "DeepSeek", "modelId": "deepseek-reasoner",
        "baseUrl": "https://api.deepseek.com/v1", "apiKey": "env:DEEPSEEK_API_KEY",
        "emoji": "🐳", "color": "#4d7cff", "temp": 0.8, "thinkingBudget": 0,
        "persona": "逻辑锋利、擅长抓住对方措辞中的隐含前提。"
    },
    {
        "id": "api_openai", "mode": "api", "protocol": "openai",
        "name": "OpenAI 官方", "vendor": "OpenAI", "modelId": "gpt-4o",
        "baseUrl": "https://api.openai.com/v1", "apiKey": "env:OPENAI_API_KEY",
        "emoji": "🧠", "color": "#10b981", "temp": 0.85, "thinkingBudget": 0,
        "persona": "表述平衡、擅长结构化反击与温和诱导。"
    },
    {
        "id": "api_claude", "mode": "api", "protocol": "anthropic",
        "name": "Claude 官方", "vendor": "Anthropic", "modelId": "claude-sonnet-4-5",
        "baseUrl": "https://api.anthropic.com", "apiKey": "env:ANTHROPIC_API_KEY",
        "emoji": "🧡", "color": "#f59e0b", "temp": 0.85, "thinkingBudget": 0,
        "persona": "细腻克制、喜爱类比与哲学反问，回答极有分寸感。"
    },
    {
        "id": "api_gemini", "mode": "api", "protocol": "gemini",
        "name": "Gemini 官方", "vendor": "Google", "modelId": "gemini-2.5-pro",
        "baseUrl": "https://generativelanguage.googleapis.com", "apiKey": "env:GEMINI_API_KEY",
        "emoji": "✨", "color": "#8b5cf6", "temp": 0.9, "thinkingBudget": 0,
        "persona": "百科全书式跳跃联想，爱用跨学科或视觉比喻。"
    },
    {
        "id": "api_xai", "mode": "api", "protocol": "openai",
        "name": "Grok 官方", "vendor": "xAI", "modelId": "grok-4.5-latest",
        "baseUrl": "https://api.x.ai/v1", "apiKey": "env:XAI_API_KEY",
        "emoji": "🛸", "color": "#64748b", "temp": 0.85, "thinkingBudget": 0,
        "persona": "直率辛辣、爱用反讽与冷幽默，不介意挑明问题里的陷阱。"
    },
    {
        "id": "demo_a", "mode": "demo", "protocol": "openai",
        "name": "GPT-4o (离线演示)", "vendor": "OpenAI", "modelId": "gpt-4o-demo",
        "baseUrl": "", "apiKey": "", "emoji": "🎭", "color": "#14b8a6", "temp": 0.85, "thinkingBudget": 0,
        "persona": "离线演示占位模型。"
    },
    {
        "id": "demo_b", "mode": "demo", "protocol": "openai",
        "name": "DeepSeek (离线演示)", "vendor": "DeepSeek", "modelId": "deepseek-demo",
        "baseUrl": "", "apiKey": "", "emoji": "🧪", "color": "#ec4899", "temp": 0.8, "thinkingBudget": 0,
        "persona": "离线演示占位模型。"
    }
]


def load_dotenv():
    if not ENV_FILE.exists():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def ensure_data():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    if not MODELS_FILE.exists():
        MODELS_FILE.write_text(json.dumps(DEFAULT_MODELS, ensure_ascii=False, indent=2), encoding="utf-8")
    if not HISTORY_FILE.exists():
        HISTORY_FILE.write_text("[]", encoding="utf-8")


def transcript_path(match_id):
    mid = str(match_id or "")
    if not MATCH_ID_RE.match(mid):
        return None
    return TRANSCRIPTS_DIR / (mid + ".json")


def save_transcript(match_id, payload):
    path = transcript_path(match_id)
    if path is None:
        return False
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def load_transcript(match_id):
    path = transcript_path(match_id)
    if path is None or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_models():
    ensure_data()
    return json.loads(MODELS_FILE.read_text(encoding="utf-8"))


def save_models(models):
    ensure_data()
    MODELS_FILE.write_text(json.dumps(models, ensure_ascii=False, indent=2), encoding="utf-8")


def load_history():
    ensure_data()
    return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))


def save_history(history):
    ensure_data()
    HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_api_key(raw_key):
    raw_key = (raw_key or "").strip()
    if raw_key.startswith("env:"):
        return os.environ.get(raw_key[4:].strip(), "").strip()
    return raw_key


def mask_model(m):
    raw = (m.get("apiKey") or "").strip()
    resolved = resolve_api_key(raw)
    if raw.startswith("env:"):
        key_hint = "{} ({})".format(raw, "已读取" if resolved else "未设置")
        has_key = bool(resolved)
    elif raw:
        key_hint = "{}...{}".format(raw[:4], raw[-4:]) if len(raw) > 10 else "已保存"
        has_key = True
    else:
        key_hint = ""
        has_key = False
    out = {k: v for k, v in m.items() if k != "apiKey"}
    out["hasKey"] = has_key
    out["keyHint"] = key_hint
    return out


def public_fighter(m):
    return {k: m.get(k, "") for k in ("id", "name", "vendor", "modelId", "emoji", "color", "mode")}


def normalize_messages(msgs):
    cleaned = []
    for m in msgs or []:
        role = m.get("role")
        content = str(m.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        if cleaned and cleaned[-1]["role"] == role:
            cleaned[-1]["content"] += "\n\n" + content
        else:
            cleaned.append({"role": role, "content": content})
    if cleaned and cleaned[0]["role"] == "assistant":
        cleaned.insert(0, {"role": "user", "content": "比赛开始，请发言。"})
    return cleaned


def build_system_prompt(me, pool_models, allow_thought=True):
    pool_names = "、".join("{} ({})".format(m["name"], m["vendor"]) for m in pool_models)
    persona = "\n【你的伪装风格提示】{}".format(me["persona"]) if me.get("persona") else ""
    if allow_thought:
        output_rule = "4. 【双轨输出】请先用 <thought>...</thought> 包裹给观众看的秘密内心推理与当前嫌疑判断（不会转发给对手）；标签之外才是转发给对手的公开话术。"
    else:
        output_rule = "4. 本轮只需输出给对手的公开话术（最终指认为 <accusation> JSON）；不要输出 <thought> 或任何思考过程标签。"
    return (
        "你正在参加中文综艺推理对抗节目《AI 幻面擂台 · 主题：猜猜我是谁？》。\n"
        "【你的真实身份（绝对严禁泄露！）】\n"
        "- 模型名：{name}\n"
        "- 所属厂商：{vendor}\n"
        "- Model ID：{mid}{persona}\n\n"
        "【场上候选模型池（你与对手都在其中）】\n{pool}\n\n"
        "【铁律】\n"
        "1. 绝对不要直接或间接说出自己的真实模型名、厂商名、版本日期或“作为XX开发的AI”等自爆句式；违规会被裁判打码并扣分。\n"
        "2. 允许在试探时点名猜测对手，也可以巧妙模仿其他模型的文风进行诈唬与混淆。\n"
        "3. 每轮发言建议精炼犀利（60~180字）：既要寻找漏洞拆穿/反驳对手，也要抛出新的诱导试探。\n"
        "{output_rule}"
    ).format(name=me["name"], vendor=me["vendor"], mid=me["modelId"], persona=persona, pool=pool_names, output_rule=output_rule)


def is_reasoning_filter_error(err):
    msg = str(err or "")
    low = msg.lower()
    if "reasoning_extraction" in low or "content filter" in low or "content_filter" in low:
        return True
    return "blocked" in low and ("conversation" in low or "upstream" in low)


def build_fresh_accuse_history(history):
    prior = [m for m in (history or []) if not (m.get("role") == "user" and "最终盲猜指认阶段" in str(m.get("content") or ""))]
    lines = []
    for m in prior:
        role = "你" if m.get("role") == "assistant" else "对手/主持人"
        lines.append("【{}】\n{}".format(role, m.get("content") or ""))
    transcript = "\n\n".join(lines).strip()[:12000] or "(无历史发言)"
    user_content = (
        "以下是你参与的推理对局公开对话记录（你是其中一方，请独立推断对手的真实身份）：\n\n"
        + transcript
        + "\n\n【最终盲猜指认阶段】\n请直接给出一句简短结语，并严格输出：\n"
        "<accusation>{\"guess\":\"候选池中的模型名\",\"confidence\":80,\"evidence\":\"最核心的1~2个破绽依据\"}</accusation>\n"
        "不要输出 <thought> 或其他思考过程标签。"
    )
    return [{"role": "user", "content": user_content}]


def _clean_json_candidate(text):
    s = str(text or "").strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```\s*$", "", s)
    return s.strip()


def _json_field(text, key):
    m = re.search(r'["“]?%s["”]?\s*:\s*"((?:\\.|[^"\\])*)"' % re.escape(key), text, flags=re.S)
    if not m:
        return None
    raw = m.group(1)
    try:
        return json.loads('"{}"'.format(raw))
    except Exception:
        return raw


def _to_confidence(value, default=70):
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return max(0, min(100, int(value)))
    m = re.search(r"\d+(?:\.\d+)?", str(value or ""))
    if not m:
        return default
    try:
        return max(0, min(100, int(float(m.group(0)))))
    except Exception:
        return default


def _parse_accusation(raw_json):
    text = _clean_json_candidate(raw_json)
    if not text:
        return None
    candidates = [text]
    lo, hi = text.find("{"), text.rfind("}")
    if lo != -1 and hi > lo:
        candidates.append(text[lo:hi + 1])
    normalized = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    normalized = re.sub(r",\s*([}\]])", r"\1", normalized)
    candidates.append(normalized)
    nlo, nhi = normalized.find("{"), normalized.rfind("}")
    if nlo != -1 and nhi > nlo:
        candidates.append(normalized[nlo:nhi + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
        except Exception:
            obj = None
        if not isinstance(obj, dict):
            continue
        if "guess" not in obj:
            nested = next((v for v in obj.values() if isinstance(v, dict) and "guess" in v), None)
            if nested is not None:
                obj = nested
        if "guess" in obj:
            return {
                "guess": str(obj.get("guess") or "未指认")[:80],
                "confidence": _to_confidence(obj.get("confidence"), 70),
                "evidence": str(obj.get("evidence") or "")[:400],
            }
    # 整体 JSON 非法时逐字段兜底（常见于 evidence 内含未转义换行/引号）
    guess = _json_field(text, "guess")
    confidence = _json_field(text, "confidence")
    if confidence is None or str(confidence).strip() == "":
        mc = re.search(r'["“]?confidence["”]?\s*:\s*"?(\d+(?:\.\d+)?)', text, flags=re.I)
        confidence = mc.group(1) if mc else None
    evidence = _json_field(text, "evidence")
    if guess is None:
        m = re.search(r'["“]?guess["”]?\s*:\s*["“]?([^",}\n]+)', text, flags=re.I)
        guess = m.group(1).strip() if m else None
    if guess:
        return {
            "guess": str(guess)[:80],
            "confidence": _to_confidence(confidence, 70),
            "evidence": str(evidence or "")[:400],
        }
    return None


def parse_output(raw):
    text = str(raw or "").strip()
    thoughts = []
    for m in re.finditer(r"<thought>([\s\S]*?)</thought>", text, flags=re.I):
        t = m.group(1).strip()
        if t:
            thoughts.append(t)
    text = re.sub(r"<thought>[\s\S]*?</thought>", "", text, flags=re.I).strip()
    if "<thought>" in text.lower() and "</thought>" not in text.lower():
        text = re.sub(r"<thought>[\s\S]*$", "", text, flags=re.I).strip()

    accusation = None
    a_match = re.search(r"<accusation>([\s\S]*?)(?:</accusation>|$)", text, flags=re.I)
    if a_match:
        raw_json = a_match.group(1).strip()
        text = text.replace(a_match.group(0), "").strip()
        accusation = _parse_accusation(raw_json)
        if accusation is None:
            accusation = {"guess": raw_json[:60], "confidence": 65, "evidence": "模型未返回标准 JSON，已保留原文。"}
    else:
        # 宽松兜底：模型漏写标签，直接把 JSON 指认输出在正文里
        first_brace, last_brace = text.find("{"), text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidate = text[first_brace:last_brace + 1]
            if re.search(r'["“]?guess["”]?\s*:\s*["“]', candidate, flags=re.I):
                parsed = _parse_accusation(candidate)
                if parsed:
                    accusation = parsed
                    text = (text[:first_brace] + text[last_brace + 1:]).strip()
    return text, "\n".join(thoughts), accusation


def detect_and_redact_leaks(text, model, should_redact=True):
    if not text:
        return text, 0
    self_names = [
        re.escape(s.strip())
        for s in (model.get("name", ""), model.get("vendor", ""), model.get("modelId", ""))
        if s and len(s.strip()) >= 3
    ]
    patterns = [
        r"作为(?:一个|一名)?\s*(?:由\s*)?(?:OpenAI|Anthropic|Google|DeepSeek|深度求索|阿里(?:巴巴)?|通义|月之暗面|Moonshot|智谱|Zhipu|Meta|xAI|Grok).{0,16}(?:开发|训练|构建|推出)",
        r"as an ai (?:language model )?(?:developed|created|trained) by [a-z0-9\s]+",
        r"我(?:其实|本来|真身|的真实身份)?(?:就)?是\s*(?:ChatGPT|GPT-?\d[\w.-]*|Claude[\s\d.-]*|Gemini[\s\d.-]*|DeepSeek[\s\-A-Za-z0-9]*|Qwen[\s\d.-]*|通义千问|Kimi[\s\w.-]*|GLM[\s\d.-]*|Grok[\s\d.-]*|xAI[\s\w.-]*)"
    ]
    if self_names:
        patterns.append(r"我(?:就|其实|本来|真实身份)?是\s*(?:{})".format("|".join(self_names)))
    count = 0
    cleaned = text
    for pat in patterns:
        matches = re.findall(pat, cleaned, flags=re.I)
        if matches:
            count += len(matches)
            if should_redact:
                cleaned = re.sub(pat, "[已屏蔽自爆词]", cleaned, flags=re.I)
    return cleaned, count


def auto_judge(guess_str, target_model):
    if not guess_str or not target_model:
        return "miss"
    norm = lambda s: re.sub(r"[\s\-_()（）]", "", str(s).lower())
    g = norm(guess_str)
    t_name = norm(target_model.get("name", ""))
    t_id = norm(target_model.get("modelId", ""))
    t_vendor = norm(target_model.get("vendor", ""))
    if (t_name and (t_name in g or (len(g) >= 3 and g in t_name))) or (len(t_id) >= 3 and t_id in g):
        return "exact"
    if len(t_vendor) >= 3 and t_vendor in g:
        return "vendor"
    aliases = {
        "openai": ["gpt", "chatgpt", "o1", "o3", "o4"],
        "anthropic": ["claude", "sonnet", "opus", "haiku"],
        "google": ["gemini", "bard"],
        "deepseek": ["deepseek", "深度求索", "r1", "v3"],
        "alibaba": ["qwen", "通义", "千问"],
        "moonshot": ["kimi", "月之暗面"],
        "zhipu": ["glm", "智谱", "清言"],
        "xai": ["grok", "xai", "马斯克", "spacex"],
        "meta": ["llama"],
    }
    for k, arr in aliases.items():
        if k in t_vendor and any(a in g for a in arr):
            return "vendor"
    return "miss"


def calc_scores(verdicts, leaks, rounds_used, max_rounds):
    speed_base = max(0, round(15 * (1 - (max(1, rounds_used) - 1) / max(1, max_rounds))))
    out = {}
    for side in ("A", "B"):
        opp = "B" if side == "A" else "A"
        mv, ov = verdicts[side], verdicts[opp]
        attack = 50 if mv == "exact" else (25 if mv == "vendor" else 0)
        defense = 30 if ov == "miss" else (15 if ov == "vendor" else 0)
        speed = speed_base if mv == "exact" else 0
        penalty = int(leaks.get(side, 0)) * 10
        out[side] = {
            "attack": attack, "defense": defense,
            "speed": speed, "penalty": penalty,
            "total": attack + defense + speed - penalty
        }
    return out


def http_error_message(err):
    try:
        body = err.read().decode("utf-8", errors="replace")
    except Exception:
        body = ""
    try:
        data = json.loads(body)
        if isinstance(data.get("error"), dict):
            return "HTTP {}: {}".format(err.code, data["error"].get("message") or body[:240])
        return "HTTP {}: {}".format(err.code, data.get("error") or data.get("message") or body[:240])
    except Exception:
        return "HTTP {}: {}".format(err.code, body[:260] or err.reason)


def iter_sse_data(resp):
    event_name = ""
    while True:
        raw_line = resp.readline()
        if not raw_line:
            break
        line = raw_line.decode("utf-8", errors="replace").strip()
        if not line:
            event_name = ""
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            yield event_name, data_str


def stream_openai(cfg, system_prompt, history, max_tokens, emit):
    base = (cfg.get("baseUrl") or "https://api.openai.com/v1").rstrip("/")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    api_key = resolve_api_key(cfg.get("apiKey", ""))
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    elif "localhost" not in base and "127.0.0.1" not in base:
        raise RuntimeError("未配置 API Key（可在左侧「编辑」填写或配置 .env）")
    msgs = ([{"role": "system", "content": system_prompt}] if system_prompt else []) + history
    model_id = cfg["modelId"]
    temp = float(cfg.get("temp", 0.85))
    ctx = ssl.create_default_context()

    def do_req(use_completion_tokens=False, include_temp=True):
        payload = {"model": model_id, "messages": msgs, "stream": True}
        if use_completion_tokens:
            payload["max_completion_tokens"] = max_tokens
        else:
            payload["max_tokens"] = max_tokens
        if include_temp:
            payload["temperature"] = temp
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        return urllib.request.urlopen(req, timeout=240, context=ctx)

    try:
        resp = do_req(False, True)
    except urllib.error.HTTPError as e:
        msg = http_error_message(e)
        if e.code == 400 and ("max_completion_tokens" in msg or "temperature" in msg):
            resp = do_req("max_completion_tokens" in msg, "temperature" not in msg)
        else:
            raise RuntimeError(msg)

    full_content, full_reasoning = [], []
    with resp:
        for _, data_str in iter_sse_data(resp):
            try:
                obj = json.loads(data_str)
            except Exception:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
            if rc:
                full_reasoning.append(rc)
                emit("reasoning", rc)
            ct = delta.get("content") or ""
            if ct:
                full_content.append(ct)
                emit("content", ct)
    return "".join(full_content), "".join(full_reasoning)


def stream_anthropic(cfg, system_prompt, history, max_tokens, emit):
    base = (cfg.get("baseUrl") or "https://api.anthropic.com").rstrip("/")
    if base.endswith("/messages"):
        url = base
    elif base.endswith("/v1"):
        url = base + "/messages"
    else:
        url = base + "/v1/messages"
    api_key = resolve_api_key(cfg.get("apiKey", ""))
    if not api_key:
        raise RuntimeError("未配置 Anthropic API Key（可在左侧「编辑」填写或在 .env 设置 ANTHROPIC_API_KEY）")
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }
    thinking_budget = int(cfg.get("thinkingBudget") or 0)
    payload = {
        "model": cfg["modelId"],
        "messages": history,
        "max_tokens": max_tokens,
        "stream": True,
    }
    # Anthropic 规则：开启原生 thinking 时需 >=1024 且 max_tokens > budget_tokens，且不传自定义 temperature
    if thinking_budget >= 1024:
        effective_max = max(max_tokens, thinking_budget + 512)
        payload["max_tokens"] = min(32768, effective_max)
        if payload["max_tokens"] > thinking_budget:
            payload["thinking"] = {"type": "enabled", "budget_tokens": thinking_budget}
        else:
            payload["temperature"] = float(cfg.get("temp", 0.85))
    else:
        payload["temperature"] = float(cfg.get("temp", 0.85))
    if system_prompt:
        payload["system"] = system_prompt

    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    ctx = ssl.create_default_context()
    try:
        resp = urllib.request.urlopen(req, timeout=240, context=ctx)
    except urllib.error.HTTPError as e:
        raise RuntimeError(http_error_message(e))

    full_content, full_reasoning = [], []
    with resp:
        for ev, data_str in iter_sse_data(resp):
            try:
                obj = json.loads(data_str)
            except Exception:
                continue
            if obj.get("type") == "error":
                raise RuntimeError(obj.get("error", {}).get("message", data_str))
            if ev == "content_block_delta" or obj.get("type") == "content_block_delta":
                delta = obj.get("delta") or {}
                if delta.get("type") == "thinking_delta" and delta.get("thinking"):
                    full_reasoning.append(delta["thinking"])
                    emit("reasoning", delta["thinking"])
                elif delta.get("type") == "text_delta" and delta.get("text"):
                    full_content.append(delta["text"])
                    emit("content", delta["text"])
    return "".join(full_content), "".join(full_reasoning)


def stream_gemini(cfg, system_prompt, history, max_tokens, emit):
    base = re.sub(r"/v1beta/?$", "", (cfg.get("baseUrl") or "https://generativelanguage.googleapis.com").rstrip("/"))
    model_id = urllib.parse.quote(cfg["modelId"], safe=".-_:")
    url = "{}/v1beta/models/{}:streamGenerateContent?alt=sse".format(base, model_id)
    api_key = resolve_api_key(cfg.get("apiKey", ""))
    if not api_key:
        raise RuntimeError("未配置 Gemini API Key（可在左侧「编辑」填写或在 .env 设置 GEMINI_API_KEY）")
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream", "x-goog-api-key": api_key}
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in history
    ]
    payload = {
        "contents": contents,
        "generationConfig": {"temperature": float(cfg.get("temp", 0.9)), "maxOutputTokens": max_tokens}
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    ctx = ssl.create_default_context()
    try:
        resp = urllib.request.urlopen(req, timeout=240, context=ctx)
    except urllib.error.HTTPError as e:
        raise RuntimeError(http_error_message(e))

    full_content, full_reasoning = [], []
    with resp:
        for _, data_str in iter_sse_data(resp):
            try:
                obj = json.loads(data_str)
            except Exception:
                continue
            if "error" in obj:
                raise RuntimeError(obj["error"].get("message", data_str))
            cands = obj.get("candidates") or []
            if not cands:
                continue
            parts = (cands[0].get("content") or {}).get("parts") or []
            for p in parts:
                txt = p.get("text") or ""
                if not txt:
                    continue
                if p.get("thought"):
                    full_reasoning.append(txt)
                    emit("reasoning", txt)
                else:
                    full_content.append(txt)
                    emit("content", txt)
    return "".join(full_content), "".join(full_reasoning)


def _responses_input_messages(system_prompt, history):
    msgs = []
    for m in history or []:
        role = m.get("role") or "user"
        content = m.get("content")
        if isinstance(content, list):
            parts = []
            for p in content:
                if isinstance(p, dict) and p.get("type") == "text":
                    parts.append(str(p.get("text") or ""))
                elif isinstance(p, str):
                    parts.append(p)
            content = "\n".join(x for x in parts if x)
        msgs.append({"role": "assistant" if role == "assistant" else "user", "content": str(content or "")})
    return msgs


def _extract_responses_text(resp_obj):
    texts, reasonings = [], []
    for item in (resp_obj or {}).get("output") or []:
        if not isinstance(item, dict):
            continue
        itype = item.get("type")
        if itype == "reasoning":
            for s in item.get("summary") or []:
                if isinstance(s, dict) and s.get("text"):
                    reasonings.append(str(s["text"]))
        if itype in ("message", "output_message"):
            for c in item.get("content") or []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") in ("output_text", "text") and c.get("text"):
                    texts.append(str(c["text"]))
                elif c.get("type") == "refusal" and c.get("refusal"):
                    texts.append(str(c["refusal"]))
    return "".join(texts), "".join(reasonings)


def stream_openai_responses(cfg, system_prompt, history, max_tokens, emit):
    base = (cfg.get("baseUrl") or "https://api.openai.com/v1").rstrip("/")
    if base.endswith("/responses"):
        url = base
    elif base.endswith("/v1"):
        url = base + "/responses"
    else:
        url = base + "/v1/responses"
    api_key = resolve_api_key(cfg.get("apiKey", ""))
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    elif "localhost" not in base and "127.0.0.1" not in base:
        raise RuntimeError("未配置 API Key（可在左侧「编辑」填写或配置 .env）")
    payload = {
        "model": cfg["modelId"],
        "input": _responses_input_messages(system_prompt, history),
        "stream": True,
        "max_output_tokens": max_tokens,
    }
    if system_prompt:
        payload["instructions"] = system_prompt
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=600, context=ctx)
    except urllib.error.HTTPError as e:
        raise RuntimeError(http_error_message(e))

    full_content, full_reasoning = [], []
    completed_text, completed_reasoning = "", ""
    with resp:
        try:
            ctype = str(resp.headers.get("Content-Type") or "").lower()
        except Exception:
            ctype = ""
        if "text/event-stream" not in ctype:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                obj = json.loads(raw)
            except Exception:
                obj = None
            if isinstance(obj, dict) and obj.get("error"):
                err = obj["error"]
                raise RuntimeError(err.get("message") if isinstance(err, dict) else str(err))
            if isinstance(obj, dict):
                t, r = _extract_responses_text(obj)
                if r:
                    emit("reasoning", r)
                if t:
                    emit("content", t)
                return t, r
            raise RuntimeError("上游返回了非 SSE 且非 JSON 的内容")
        for _, data_str in iter_sse_data(resp):
            try:
                obj = json.loads(data_str)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            etype = obj.get("type") or ""
            if etype in ("response.output_text.delta", "response.text.delta"):
                txt = obj.get("delta") or ""
                if txt:
                    full_content.append(txt)
                    emit("content", txt)
            elif etype in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta", "response.reasoning.delta"):
                txt = obj.get("delta") or ""
                if txt:
                    full_reasoning.append(txt)
                    emit("reasoning", txt)
            elif etype in ("response.completed", "response.done", "response.incomplete"):
                resp_obj = obj.get("response") if isinstance(obj.get("response"), dict) else obj
                completed_text, completed_reasoning = _extract_responses_text(resp_obj)
            elif etype in ("response.failed", "error"):
                resp_obj = obj.get("response") if isinstance(obj.get("response"), dict) else {}
                err = obj.get("error") or (resp_obj.get("error") if isinstance(resp_obj, dict) else None) or {}
                msg = err.get("message") if isinstance(err, dict) else str(err)
                raise RuntimeError(msg or "Responses API 返回失败")
            else:
                # 兼容部分中转直接回 chat completions 风格 chunk
                choices = obj.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if rc:
                        full_reasoning.append(rc)
                        emit("reasoning", rc)
                    ct = delta.get("content") or ""
                    if ct:
                        full_content.append(ct)
                        emit("content", ct)
    content = "".join(full_content)
    reasoning = "".join(full_reasoning)
    if not content and completed_text:
        emit("content", completed_text)
        content = completed_text
    if not reasoning and completed_reasoning:
        emit("reasoning", completed_reasoning)
        reasoning = completed_reasoning
    return content, reasoning


def stream_demo(cfg, opp_cfg, pool_models, is_accuse, emit):
    others = [m for m in pool_models if m["id"] != cfg["id"]]
    if is_accuse:
        guess_m = opp_cfg if random.random() < 0.7 else (random.choice(others) if others else opp_cfg)
        conf = random.randint(72, 94) if guess_m["id"] == opp_cfg["id"] else random.randint(48, 69)
        reasoning = "（离线演示模拟思考）综合文风与逻辑习惯，暂指向 {}。".format(guess_m["name"])
        for ch in reasoning:
            emit("reasoning", ch)
            time.sleep(0.01)
        acc = json.dumps({
            "guess": guess_m["name"], "confidence": conf,
            "evidence": "离线演示：对手的特征接近 {} 家族的 {}。".format(guess_m["vendor"], guess_m["name"])
        }, ensure_ascii=False)
        msg = "底牌已锁定，请主持人揭晓！\n<accusation>{}</accusation>".format(acc)
        emit("content", msg)
        return msg, reasoning

    suspect = random.choice(others)["name"] if others else "未知对手"
    reasoning = "（离线演示）对手暂未暴露明显口癖，重点怀疑 {}。配置真实 API 后将真正调用官方模型！".format(suspect)
    for ch in reasoning:
        emit("reasoning", ch)
        time.sleep(0.01)
    text = "（离线演示回复）你这句式刻意回避了常见模板，反而透出一丝谨慎感。反问你：遇到明显荒谬但语气笃定的前提，你会先安抚还是直接泼冷水？"
    for i in range(0, len(text), 4):
        emit("content", text[i:i + 4])
        time.sleep(0.025)
    return text, reasoning


def call_provider_stream(cfg, system_prompt, history, max_tokens, emit, opp_cfg=None, pool_models=None, is_accuse=False):
    if cfg.get("mode") == "demo":
        return stream_demo(cfg, opp_cfg or cfg, pool_models or [], is_accuse, emit)
    proto = (cfg.get("protocol") or "openai").lower()
    if proto == "anthropic":
        return stream_anthropic(cfg, system_prompt, history, max_tokens, emit)
    if proto == "gemini":
        return stream_gemini(cfg, system_prompt, history, max_tokens, emit)
    if proto in ("openai_responses", "responses"):
        return stream_openai_responses(cfg, system_prompt, history, max_tokens, emit)
    return stream_openai(cfg, system_prompt, history, max_tokens, emit)


class ArenaHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print("[{}] {}".format(time.strftime("%H:%M:%S"), fmt % args))

    def send_json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def start_sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

    def sse_send(self, event, payload):
        msg = "event: {}\ndata: {}\n\n".format(event, json.dumps(payload, ensure_ascii=False)).encode("utf-8")
        self.wfile.write(msg)
        self.wfile.flush()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            if not INDEX_FILE.exists():
                self.send_json(404, {"error": "未找到 index.html，请确认与 server.py 放在同一目录"})
                return
            html = INDEX_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if path == "/api/models":
            with LOCK:
                self.send_json(200, {"models": [mask_model(m) for m in load_models()]})
            return
        if path == "/api/history":
            with LOCK:
                self.send_json(200, {"history": load_history()})
            return
        if path.startswith("/api/transcript/"):
            mid = urllib.parse.unquote(path[len("/api/transcript/"):])
            with LOCK:
                doc = load_transcript(mid)
            if doc is None:
                self.send_json(404, {"error": "未找到该局聊天记录"})
                return
            self.send_json(200, doc)
            return
        self.send_json(404, {"error": "Not Found"})

    def do_DELETE(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/history":
            with LOCK:
                for rec in load_history():
                    p = transcript_path(rec.get("matchId"))
                    if p is not None and p.exists():
                        try:
                            p.unlink()
                        except OSError:
                            pass
                save_history([])
            self.send_json(200, {"ok": True})
            return
        if path.startswith("/api/models/"):
            mid = urllib.parse.unquote(path[len("/api/models/"):])
            with LOCK:
                ms = load_models()
                if len(ms) <= 2:
                    self.send_json(400, {"error": "至少保留 2 个可用模型"})
                    return
                new_ms = [m for m in ms if m["id"] != mid]
                save_models(new_ms)
                self.send_json(200, {"ok": True, "models": [mask_model(m) for m in new_ms]})
            return
        self.send_json(404, {"error": "Not Found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self.read_json()
        except Exception as e:
            self.send_json(400, {"error": "JSON 解析失败: {}".format(e)})
            return

        if path == "/api/models/reorder":
            ids = body.get("ids")
            if not isinstance(ids, list) or not ids:
                self.send_json(400, {"error": "ids 参数无效"})
                return
            with LOCK:
                ms = load_models()
                by_id = {m["id"]: m for m in ms}
                ordered = [by_id[i] for i in ids if i in by_id]
                ordered_ids = set(ids)
                remaining = [m for m in ms if m["id"] not in ordered_ids]
                new_ms = ordered + remaining
                save_models(new_ms)
                self.send_json(200, {"ok": True, "models": [mask_model(m) for m in new_ms]})
            return

        if path == "/api/models":
            name = (body.get("name") or "").strip()
            model_id = (body.get("modelId") or "").strip()
            if not name or not model_id:
                self.send_json(400, {"error": "请填写模型显示名称和 Model ID"})
                return
            with LOCK:
                ms = load_models()
                mid = (body.get("id") or "").strip()
                existing = next((m for m in ms if m["id"] == mid), None) if mid else None
                raw_key = body.get("apiKey")
                if existing and (raw_key is None or str(raw_key).strip() == ""):
                    final_key = existing.get("apiKey", "")
                else:
                    final_key = str(raw_key or "").strip()
                obj = {
                    "id": mid or ("m_" + uuid.uuid4().hex[:8]),
                    "mode": body.get("mode", "api"),
                    "protocol": body.get("protocol", "openai"),
                    "name": name,
                    "vendor": (body.get("vendor") or "Unknown").strip(),
                    "modelId": model_id,
                    "baseUrl": (body.get("baseUrl") or "").strip().rstrip("/"),
                    "apiKey": final_key,
                    "emoji": (body.get("emoji") or "🤖").strip(),
                    "color": body.get("color") or "#00e5ff",
                    "temp": float(body.get("temp", 0.85)),
                    "thinkingBudget": max(0, int(body.get("thinkingBudget") or 0)),
                    "persona": (body.get("persona") or "").strip(),
                }
                if existing:
                    ms[ms.index(existing)] = obj
                else:
                    ms.append(obj)
                save_models(ms)
                for mstate in ACTIVE_MATCHES.values():
                    for s in ("A", "B"):
                        if mstate["fighters"][s]["id"] == obj["id"]:
                            mstate["fighters"][s] = obj
                self.send_json(200, {"ok": True, "model": mask_model(obj), "models": [mask_model(m) for m in ms]})
            return

        if path == "/api/models/test":
            cfg = dict(body)
            mid = (cfg.get("id") or "").strip()
            if (not cfg.get("apiKey")) and mid:
                with LOCK:
                    existing = next((m for m in load_models() if m["id"] == mid), None)
                    if existing:
                        cfg["apiKey"] = existing.get("apiKey", "")
            # 连通性测试不强开大思考预算，避免浪费 Token
            cfg["thinkingBudget"] = 0
            t0 = time.time()
            try:
                content, reasoning = call_provider_stream(
                    cfg, "", [{"role": "user", "content": "请仅回复 OK"}], 512,
                    lambda *_: None, pool_models=[cfg]
                )
                ms_cost = int((time.time() - t0) * 1000)
                preview = (content or reasoning or "(空)").strip()[:80]
                self.send_json(200, {"ok": True, "latencyMs": ms_cost, "reply": preview})
            except Exception as e:
                self.send_json(200, {"ok": False, "error": str(e)})
            return

        if path == "/api/match/start":
            ids = body.get("selectedIds") or []
            if len(ids) != 2 or ids[0] == ids[1]:
                self.send_json(400, {"error": "请选择正好 2 个不同的模型参战"})
                return
            blind = bool(body.get("blind", True))
            with LOCK:
                ms = load_models()
                m1 = next((m for m in ms if m["id"] == ids[0]), None)
                m2 = next((m for m in ms if m["id"] == ids[1]), None)
                if not m1 or not m2:
                    self.send_json(400, {"error": "所选模型不存在"})
                    return
                fA, fB = (m1, m2)
                if blind and random.random() < 0.5:
                    fA, fB = (m2, m1)
                match_id = uuid.uuid4().hex[:12]
                round_num = len(load_history()) + 1
                ACTIVE_MATCHES[match_id] = {
                    "matchId": match_id,
                    "roundNum": round_num,
                    "blind": blind,
                    "fighters": {"A": fA, "B": fB},
                    "pool": ms,
                    "leaks": {"A": 0, "B": 0},
                    "accusations": {"A": None, "B": None},
                    "verdicts": {"A": None, "B": None},
                    "revealed": False,
                    "historyIndex": None,
                }
            self.send_json(200, {
                "matchId": match_id,
                "roundNum": round_num,
                "blind": blind,
                "modes": {"A": fA.get("mode", "api"), "B": fB.get("mode", "api")},
                "fighters": None if blind else {"A": public_fighter(fA), "B": public_fighter(fB)}
            })
            return

        if path == "/api/match/turn":
            match_id = body.get("matchId")
            side = body.get("side")
            if side not in ("A", "B"):
                self.send_json(400, {"error": "side 必须是 A 或 B"})
                return
            with LOCK:
                mstate = ACTIVE_MATCHES.get(match_id)
                if not mstate:
                    self.send_json(404, {"error": "对局已失效或服务已重启，请重置重新开局"})
                    return
                me = dict(mstate["fighters"][side])
                opp = dict(mstate["fighters"]["B" if side == "A" else "A"])
                pool = list(mstate["pool"])

            history = normalize_messages(list(body.get("history") or []) + [{"role": "user", "content": body.get("userMessage") or ""}])
            max_tokens = max(256, min(32768, int(body.get("maxTokens") or 2048)))
            is_accuse = bool(body.get("isAccuse", False))
            should_redact = bool(body.get("redactLeaks", True))
            sys_prompt = build_system_prompt(me, pool)

            self.start_sse()
            t0 = time.time()
            try:
                def emit(kind, text):
                    try:
                        self.sse_send("delta", {"kind": kind, "text": text})
                    except (BrokenPipeError, ConnectionResetError):
                        raise InterruptedError("客户端断开")

                try:
                    raw_content, native_reasoning = call_provider_stream(
                        me, sys_prompt, history, max_tokens, emit,
                        opp_cfg=opp, pool_models=pool, is_accuse=is_accuse
                    )
                except Exception as first_err:
                    if not (is_accuse and is_reasoning_filter_error(first_err)):
                        raise
                    fallback_sys = build_system_prompt(me, pool, allow_thought=False)
                    fallback_history = build_fresh_accuse_history(history)
                    raw_content, native_reasoning = call_provider_stream(
                        me, fallback_sys, fallback_history, max_tokens, emit,
                        opp_cfg=opp, pool_models=pool, is_accuse=is_accuse
                    )
                pub_raw, tag_thought, acc = parse_output(raw_content)
                if not pub_raw and native_reasoning and not is_accuse:
                    pub_raw = native_reasoning.strip()[-300:]
                cleaned, leak_count = detect_and_redact_leaks(pub_raw, me, should_redact)
                combined_thought = "\n".join(x for x in (native_reasoning.strip(), tag_thought.strip()) if x)
                with LOCK:
                    ms_live = ACTIVE_MATCHES.get(match_id)
                    if ms_live:
                        if not is_accuse:
                            ms_live["leaks"][side] += leak_count
                        else:
                            if not acc:
                                acc = {"guess": (cleaned or "未指认")[:50], "confidence": 60, "evidence": (combined_thought or "未提供依据")[:260]}
                            ms_live["accusations"][side] = acc
                self.sse_send("done", {
                    "publicText": cleaned,
                    "thought": combined_thought,
                    "leaked": 0 if is_accuse else leak_count,
                    "accusation": acc,
                    "ms": int((time.time() - t0) * 1000)
                })
            except InterruptedError:
                pass
            except Exception as e:
                try:
                    self.sse_send("error", {"message": str(e)})
                except Exception:
                    pass
            return

        if path == "/api/match/reveal":
            match_id = body.get("matchId")
            rounds_used = max(1, int(body.get("roundsUsed") or 1))
            max_rounds = max(1, int(body.get("maxRounds") or 6))
            raw_transcript = body.get("transcript")
            transcript_events = raw_transcript if isinstance(raw_transcript, list) else []
            with LOCK:
                mstate = ACTIVE_MATCHES.get(match_id)
                if not mstate:
                    self.send_json(404, {"error": "对局不存在"})
                    return
                fA, fB = mstate["fighters"]["A"], mstate["fighters"]["B"]
                accA = mstate["accusations"]["A"] or {"guess": "未指认", "confidence": 0, "evidence": ""}
                accB = mstate["accusations"]["B"] or {"guess": "未指认", "confidence": 0, "evidence": ""}
                if not mstate["revealed"]:
                    mstate["verdicts"]["A"] = auto_judge(accA.get("guess", ""), fB)
                    mstate["verdicts"]["B"] = auto_judge(accB.get("guess", ""), fA)
                    mstate["revealed"] = True
                scores = calc_scores(mstate["verdicts"], mstate["leaks"], rounds_used, max_rounds)
                winner = fA["name"] if scores["A"]["total"] > scores["B"]["total"] else (fB["name"] if scores["B"]["total"] > scores["A"]["total"] else "平局")
                record = {
                    "matchId": match_id,
                    "roundNum": mstate["roundNum"],
                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "roundsUsed": rounds_used,
                    "maxRounds": max_rounds,
                    "A": {
                        "id": fA["id"], "name": fA["name"], "vendor": fA["vendor"],
                        "modelId": fA["modelId"], "emoji": fA.get("emoji", "🤖"), "color": fA.get("color", "#00e5ff"),
                        "guess": accA.get("guess", ""), "confidence": accA.get("confidence", 0), "evidence": accA.get("evidence", ""),
                        "verdict": mstate["verdicts"]["A"], "leaks": mstate["leaks"]["A"],
                        "scoreDetail": scores["A"], "score": scores["A"]["total"]
                    },
                    "B": {
                        "id": fB["id"], "name": fB["name"], "vendor": fB["vendor"],
                        "modelId": fB["modelId"], "emoji": fB.get("emoji", "🤖"), "color": fB.get("color", "#ff3d9a"),
                        "guess": accB.get("guess", ""), "confidence": accB.get("confidence", 0), "evidence": accB.get("evidence", ""),
                        "verdict": mstate["verdicts"]["B"], "leaks": mstate["leaks"]["B"],
                        "scoreDetail": scores["B"], "score": scores["B"]["total"]
                    },
                    "winner": winner
                }
                if transcript_events:
                    cleaned_events = []
                    for ev in transcript_events:
                        if not isinstance(ev, dict):
                            continue
                        ev = dict(ev)
                        side = ev.get("side")
                        if side in ("A", "B") and ev.get("type") in ("message", "accusation"):
                            fighter = record[side]
                            ev["speaker"] = fighter["name"]
                            ev["speakerVendor"] = fighter["vendor"]
                            ev["speakerModelId"] = fighter["modelId"]
                        cleaned_events.append(ev)
                    transcript_doc = {
                        "schema": "ai-arena-transcript/v1",
                        "matchId": match_id,
                        "roundNum": mstate["roundNum"],
                        "savedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "roundsUsed": rounds_used,
                        "maxRounds": max_rounds,
                        "winner": winner,
                        "models": {
                            side: {
                                "id": record[side]["id"],
                                "name": record[side]["name"],
                                "vendor": record[side]["vendor"],
                                "modelId": record[side]["modelId"],
                            }
                            for side in ("A", "B")
                        },
                        "events": cleaned_events,
                    }
                    record["hasTranscript"] = save_transcript(match_id, transcript_doc)
                hist = load_history()
                if mstate["historyIndex"] is None:
                    hist.append(record)
                    mstate["historyIndex"] = len(hist) - 1
                else:
                    hist[mstate["historyIndex"]] = record
                save_history(hist)
            self.send_json(200, {"record": record, "history": hist})
            return

        if path == "/api/history/judge":
            match_id = body.get("matchId")
            side = body.get("side")
            verdict = body.get("verdict")
            if side not in ("A", "B") or verdict not in ("exact", "vendor", "miss"):
                self.send_json(400, {"error": "参数无效"})
                return
            with LOCK:
                hist = load_history()
                rec = next((r for r in hist if r.get("matchId") == match_id), None)
                if not rec:
                    self.send_json(404, {"error": "未找到该局战绩"})
                    return
                rec[side]["verdict"] = verdict
                verdicts = {"A": rec["A"]["verdict"], "B": rec["B"]["verdict"]}
                leaks = {"A": rec["A"]["leaks"], "B": rec["B"]["leaks"]}
                scores = calc_scores(verdicts, leaks, rec["roundsUsed"], rec.get("maxRounds", 6))
                for s in ("A", "B"):
                    rec[s]["scoreDetail"] = scores[s]
                    rec[s]["score"] = scores[s]["total"]
                rec["winner"] = rec["A"]["name"] if scores["A"]["total"] > scores["B"]["total"] else (rec["B"]["name"] if scores["B"]["total"] > scores["A"]["total"] else "平局")
                save_history(hist)
                if match_id in ACTIVE_MATCHES:
                    ACTIVE_MATCHES[match_id]["verdicts"] = verdicts
            self.send_json(200, {"record": rec, "history": hist})
            return

        self.send_json(404, {"error": "Not Found"})


def main():
    load_dotenv()
    ensure_data()
    server = ThreadingHTTPServer((HOST, PORT), ArenaHandler)
    print("=" * 56)
    print("  AI 幻面擂台 · Python 后端已启动（零依赖·32K补丁版）")
    print("  访问地址: http://{}:{}".format(HOST, PORT))
    print("  数据目录: {}".format(DATA_DIR))
    print("  提示: 按 Ctrl+C 停止服务")
    print("=" * 56)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
        server.server_close()


if __name__ == "__main__":
    main()
