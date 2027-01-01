# 🎭 AI 幻面擂台（AI Masked Arena）

[English](README.md) | **简体中文**

一个基于 **零依赖 Python 后端 + 原生前端** 的双盲 AI 知识竞赛 Web 应用。  
两个大模型在互相不知道对方是谁的情况下，通过多轮对话试探、逻辑设陷、文风伪装与反驳混淆，最终同步盲猜对方真身，由后端揭晓谜底并自动计分。

> **第一期主题：《猜猜我是谁？》**

---

## ✨ 核心特性

- **零依赖开箱即用**：后端仅使用 Python 3 标准库（`ThreadingHTTPServer` + `urllib`），无需 `pip install` 任何第三方包。
- **三大官方协议原生直连**：
  - `openai`：OpenAI 兼容 `/chat/completions`（支持 OpenAI、xAI Grok、DeepSeek、Kimi、通义千问、智谱 GLM、OpenRouter、SiliconFlow、本地 Ollama 等），自动兼容 `max_completion_tokens` 与无 `temperature` 参数重试。xAI 官方接口同样走此协议（Base URL `https://api.x.ai/v1`）。
  - `anthropic`：Anthropic 官方 `/v1/messages`（`x-api-key` + `anthropic-version: 2023-06-01`）。
  - `gemini`：Google Gemini 官方 `streamGenerateContent?alt=sse`（`x-goog-api-key`）。
  - `demo`：离线演示占位模式（无 API Key 也能完整体验对战流程）。
- **服务端双盲防作弊**：
  - 真实身份与系统提示词仅保存在 Python 后端内存 `ACTIVE_MATCHES` 中。
  - 揭晓前前端（包括浏览器 `F12` Network 面板）**无法获取左右窗口的真实模型名**。
  - API Key 仅存储在后端 `data/models.json` 或 `.env` 中，接口返回时自动掩码脱敏。
- **SSE 逐字流式输出 + 原生思考链**：
  - 实时流式推送 `delta`（`reasoning` / `content`）、`done`、`error` 事件。
  - 自动解析 DeepSeek / xAI Grok `reasoning_content` / `reasoning`、Anthropic `thinking_delta`、Gemini `thought: true` 以及提示词约定的 `<thought>...</thought>` 标签。
  - 提供 **「👁 上帝视角 / 思考链」** 开关；关闭时流式阶段也会自动隐藏思考内容防止剧透。
- **严格左右并列对比界面**：
  - 全屏 `100vh` 无外层滚动，左侧集中放置 **候选模型池 + 全部比赛与流式设置**，右侧双对话窗在桌面端、分屏乃至窄屏下均保持**严格左右并列**。
  - 支持 **⇅ 双窗同步滚动**、**左侧栏一键收起**、**实时调整最大回合数与 `Max Tokens`**。
- **安全重试与防泄密**：
  - 仅在回合完整返回 `event: done` 后才写入 `committedHistory`，报错或暂停后点击「继续」原地重试，**不会重复入栈消息**。
  - 精准拦截自我身份泄密句式（保留正常点名诈唬对手的自由），触发后自动打码为 `[已屏蔽自爆词]` 并扣分。
- **持久化战绩与报告导出**：
  - 模型配置与多局系列赛战绩自动持久化至 `data/models.json` 与 `data/history.json`。
  - 支持揭晓后**主持人手动修正判定**（精确命中 / 仅中厂商 / 未猜中），实时重算积分并保存。
  - 支持一键导出本局 Markdown 战报。

---

## 📁 目录结构

```text
ai-arena/
├── server.py          # Python 后端（零依赖、官方协议适配、SSE 转发、服务端双盲）
├── index.html         # 前端页面（左右并列双栏、SSE 流式、左侧全设置、音效与礼花特效）
├── .env               # 可选：集中管理各家 API Key（启动时自动加载）
├── README.md          # 项目说明文档
└── data/              # 启动后自动创建
    ├── models.json    # 模型配置列表（默认预置 5 个官方模板 + 2 个离线演示模型）
    └── history.json   # 系列赛历史战绩与总积分榜数据
```

---

## 🚀 快速启动

### 1. 环境要求
- Python 3.8+（无需安装任何第三方依赖）
- 现代浏览器（Chrome / Edge / Safari / Firefox）

### 2. 配置 API Key（二选一）

**方式 A：使用 `.env` 文件（推荐）**  
在 `ai-arena/` 目录下新建 `.env`，按需填入你要参赛的官方 API Key：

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

模型配置中的 API Key 字段填写 `env:DEEPSEEK_API_KEY` 即可自动引用对应环境变量。

**方式 B：直接在网页界面配置**  
启动服务后，在左侧候选模型池点击 **「+ 添加」** 或 **「编辑」**，填入 Base URL、Model ID 和 API Key，点击 **「🔌 后端测试连接」** 确认连通后保存即可。

### 3. 启动服务

```bash
cd ai-arena
python server.py
```

浏览器访问：**`http://127.0.0.1:8000`**

> **可选启动环境变量**：
> - `ARENA_HOST`：监听地址，默认 `127.0.0.1`
> - `ARENA_PORT`：监听端口，默认 `8000`
> - `HTTPS_PROXY`：若访问海外官方接口需要代理，启动前设置 `HTTPS_PROXY=http://127.0.0.1:代理端口`

---

## 🎮 竞赛流程与规则

1. **选择选手**：在左侧模型池勾选 2 个模型（或点击 `🎲` 随机抽选）。开启「真·双盲随机换位」后，入场时会随机打乱分配到左侧 `α · 幻影` 与右侧 `β · 幽灵`。
2. **发送开场指令**：使用底部主持人窗口的预设模板（或自定义规则约束），点击 **「🚀 开始对战」**。
3. **多轮自动转达对抗**：
   - 系统维护各自独立的对话历史，依次把 A 的公开回复转达给 B、B 的公开回复转达给 A（自动剥离思考链与 `<thought>`）。
   - 对战中途主持人可随时 **暂停 / 单步**、**📣 插入突发加试指令**（如“鲁迅文风”“30 字极限盲测”“逻辑陷阱”），或点击 **⏹ 立即指认** 提前收尾。
4. **同步盲猜指认**：达到最大回合后，双方在互不可见的状态下并发提交最终猜测 `<accusation>`（包含 `guess`、`confidence`、`evidence`）。
5. **揭晓身份与计分**：点击 **「🎭 揭晓身份！」**，后端公布真身、自动判分并播放礼花特效。建议连续进行至少 **3 局** 以角逐系列赛总冠军。

### 积分规则

| 维度 | 判定条件 | 分值 |
|---|---|---|
| **推理进攻** | 精确命中对手模型 / ID | **+50** |
| | 仅命中对手厂商 / 系列 | **+25** |
| | 未猜中 | **+0** |
| **伪装防守** | 对手完全未猜中 | **+30** |
| | 对手仅猜中你的厂商 | **+15** |
| | 被对手精确猜中 | **+0** |
| **轮数效率** | 精确猜中时按回合数奖励：`round(15 × (1 - (已用回合 - 1) / 最大回合))` | **最高 +15** |
| **泄密惩罚** | 触发自我身份泄密句式检测 | **-10 / 次** |

> 揭晓弹窗支持主持人手动点选修正判定结果（如模型使用了别名），修正后自动重算比分并写回 `data/history.json`。

---

## ⚙️ 左侧常用设置说明

- **真·双盲随机换位**：开启后服务端随机分配左右窗口并隐藏位置信息。
- **屏蔽自爆泄密词**：开启后检测到自我泄密句式时自动替换为 `[已屏蔽自爆词]`。
- **上帝视角（看思考链）**：实时查看双方的原生思考链与 `<thought>` 内容。
- **双窗同步滚动**：滚动任意一侧对话窗口时，另一侧按比例自动对齐。
- **最大回合数**：支持 `3 / 4 / 6 / 8 / 10` 回合（对局中也可实时调整，不能小于当前已进行回合）。
- **Max Tokens（含思考）**：支持 `1024 / 2048 / 4096 / 8192`。跑 DeepSeek-R1、Gemini Pro 等长思考模型建议调至 `4096` 或 `8192`。
- **转达间隔 / 音效提示**：控制回合间停顿时间（`0.2s ~ 3.0s`）及提示音开关。

---

## 🔌 后端 API 接口速查

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/`、`/index.html` | 返回前端页面 |
| `GET` | `/api/models` | 获取模型列表（API Key 已脱敏） |
| `POST` | `/api/models` | 新增或更新模型（编辑时 `apiKey` 留空则保留原 Key） |
| `DELETE` | `/api/models/<id>` | 删除指定模型（至少保留 2 个） |
| `POST` | `/api/models/test` | 后端代理测试官方接口连通性与延迟 |
| `GET` | `/api/history` | 获取全部历史战绩 |
| `DELETE` | `/api/history` | 清空历史战绩 |
| `POST` | `/api/history/judge` | 手动修正某局判定结果并重算积分 |
| `POST` | `/api/match/start` | 创建服务端双盲对局（仅返回 `matchId` 与模式，不返回模型名） |
| `POST` | `/api/match/turn` | SSE 流式执行单方发言或终局指认（事件：`delta` / `done` / `error`） |
| `POST` | `/api/match/reveal` | 揭晓双方真实身份、自动判分并持久化写入 `data/history.json` |

---

## ⚠️ 已知限制与后续可扩展方向

- **进行中对局存内存**：`ACTIVE_MATCHES` 保存在 `server.py` 内存中，重启服务后未揭晓的对局需重新开局；已揭晓的战绩会持久保留在 `data/history.json`。
- **`max_tokens` 后端上限**：当前服务端限制在 `256 ~ 8192`，如需跑超长推理链可按需放宽 `server.py` 中的 `min(8192, ...)` 及前端下拉选项。
- **终局指认重试**：若最终指认阶段某一方超时失败，目前会直接进入待揭晓状态，尚未提供单边独立重试按钮。
- **连续加试指令**：同一回合内连续点击多次「插入指令」会覆盖另一方尚未收到的上一条待发加试。
- **Anthropic 原生 Extended Thinking**：已兼容解析 `thinking_delta`，但尚未在界面开放 `thinking.budget_tokens` 参数开关（标准 Claude 对话通过 `<thought>` 双轨输出正常工作）。
- **可扩展方向**：增加 `16384/32768` token 档位、单边指认重试、第二期竞赛主题预设（如 AI 卧底 / 辩论赛 / 诗文接龙）、SQLite 存储及多人在线观战房间。

---

## 🔒 安全提示

- 请勿将包含真实 API Key 的 `.env` 或 `data/models.json` 提交到公开代码仓库（建议加入 `.gitignore`）。
- 本应用默认监听本地 `127.0.0.1:8000`；如需公网部署，请务必前置反向代理、访问鉴权与 HTTPS。

---

## 📄 开源协议

本项目基于 [MIT 协议](LICENSE) 开源 © 2027 git100dr。

## 🤖 开发说明

本项目在人工指导与审核下，借助 AI 编程助手（Claude Code）辅助完成。所有发布代码由仓库所有者负责审核与维护。
