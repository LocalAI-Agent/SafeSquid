# SafeSquid – 个人智能助理框架

> **OpenClaw 的隐私增强版本**
> 
> 在 OpenClaw 的基础上，专注于解决**用户隐私数据泄露**问题
> 
> **敏感信息本地脱敏 · 内置工具本地执行 · 云端模型推理**

---

## 快速了解

### 这是什么？

SafeSquid 是一个开源的 AI 个人助理框架，核心目标是**解决 OpenClaw 等现有框架的隐私泄露问题**。

**核心理念**：
- 📍 敏感信息（邮箱、电话、地址等）在**本地识别并脱敏**
- 🔒 内置工具（文件、日历等）在**本地沙箱执行**
- 🧠 核心推理交给**云端模型**（OpenAI/vLLM/Ollama）
- 🔌 通过 MCP 协议连接**云端服务**（邮件 API、搜索 API 等）

### 和 OpenClaw 的区别

| 功能 | OpenClaw | SafeSquid（本项目） |
|------|----------|---------------------|
| 敏感信息处理 | 直接发送给云端模型 | 本地脱敏后发送占位符 |
| 工具执行 | 全部本地 | 内置工具本地 + MCP 服务可连云端 |
| 记忆系统 | 六层记忆 | 完全兼容 OpenClaw |
| 部署方式 | Python 环境 | 单二进制 + 轻量配置 |

---

## 整体架构

```
用户输入
   │
   ▼
┌─────────────────────────────────────────┐
│  本地安全处理器                          │
│  - 敏感信息识别（本地 NER 模型）          │
│  - 替换为占位符 [EMAIL:1], [PHONE:1]    │
│  - 占位符映射临时存储于内存              │
└─────────────────────────────────────────┘
   │
   │ 脱敏后的输入
   ▼
┌─────────────────────────────────────────┐
│  核心推理引擎（云端模型）                │
│  - ReAct 循环（LangGraph）               │
│  - 记忆系统（OpenClaw 兼容）             │
│  - 工具调用决策                          │
└─────────────────────────────────────────┘
   │
   │ 工具调用请求
   ▼
┌─────────────────────────────────────────┐
│  工具执行                                │
│  - 内置工具：本地沙箱执行                │
│  - MCP 服务：还原占位符 → 调用云端 API    │
│  - 返回结果二次脱敏                      │
└─────────────────────────────────────────┘
   │
   ▼
用户响应
```

---

## 核心功能

### 1. 敏感信息本地脱敏

**问题**：OpenClaw 直接将用户输入发送给云端模型，可能泄露隐私。

**SafeSquid 方案**：
```
用户输入："帮我给 zhang@gmail.com 发邮件"
         │
         ▼ 本地 NER 模型识别
         │
输出："帮我给 [EMAIL:1] 发邮件"
      （占位符映射存储于内存，TTL 30 分钟）
```

**支持的敏感类型**：
| 类型 | 示例 | 脱敏后 |
|------|------|--------|
| 邮箱 | `user@example.com` | `[EMAIL:1]` |
| 电话 | `13800138000` | `[PHONE:1]` |
| 地址 | `北京市朝阳区 xx 路` | `[ADDRESS:1]` |
| 人名 | `张三` | `[PERSON:1]` |
| 身份证 | `110101199001011234` | `[ID:1]` |

**脱敏模型选择**：
| 模式 | 模型 | 内存占用 | 延迟 | 适用设备 |
|------|------|---------|------|---------|
| 轻量级 | `dslim/bert-base-NER` | < 500MB | < 100ms | 低配设备 |
| 标准级 | `Qwen2.5-1.5B` | 1-2GB | < 300ms | 主流设备 |
| 高精度 | `Qwen2.5-7B` | 4-8GB | < 500ms | 高配设备 |

### 2. 内置工具本地执行

**问题**：文件操作、日历管理等敏感工具不应离开本地。

**SafeSquid 方案**：
- 内置工具（文件系统、本地日历、本地搜索）在**沙箱中执行**
- 限制文件系统访问范围
- 限制网络访问（除非用户明确授权）

### 3. MCP 服务云端调用

**问题**：某些服务必须连接云端 API（如发送邮件、网络搜索）。

**SafeSquid 方案**：
- 通过 **MCP 协议**连接云端服务
- 占位符在本地还原后调用云端 API
- 云端 API 返回结果经过**二次脱敏**后才发送给推理引擎

### 4. OpenClaw 兼容记忆系统

完全兼容 OpenClaw 的六层记忆设计：
- **短期记忆**：SQLite 存储会话历史
- **长期记忆**：向量数据库（SQLite-vec / Chroma）
- **用户画像**：SQLite + JSON
- **知识库**：文件 + 向量索引
- **交互历史**：SQLite
- **偏好学习**：SQLite 统计计数器

---

## 项目结构

参考 nanobot 的模块化设计，结合 SafeSquid 的隐私保护特性：

```
SafeSquid/
├── agent/              # 🧠 核心推理引擎
│   ├── loop.py         #    Agent 循环（LLM ↔ 工具执行）
│   ├── context.py      #    Prompt 构建器
│   ├── memory.py       #    持久化记忆（OpenClaw 兼容）
│   ├── skills.py       #    技能加载器
│   ├── subagent.py     #    后台任务执行
│   └── tools/          #    内置工具（含沙箱执行）
├── processor/          # 🔒 本地安全处理器（SafeSquid 核心）
│   ├── sanitizer.py    #    敏感信息识别与脱敏
│   ├── mapper.py       #    占位符映射管理
│   ├── executor.py     #    内置工具执行入口
│   └── audit.py        #    审计日志
├── skills/             # 🎯 技能包（内置/社区/用户）
├── channels/           # 📱 聊天渠道集成（支持插件）
├── bus/                # 🚌 消息路由
├── cron/               # ⏰ 定时任务
├── heartbeat/          # 💓 主动唤醒
├── providers/          # 🤖 LLM 供应商（OpenAI/vLLM/Ollama）
├── session/            # 💬 会话管理
├── mcp/                # 🔌 MCP 集成（可连接云端）
│   ├── client.py
│   └── servers.yaml
├── memory/             # 💾 存储层
│   ├── sqlite/
│   └── vector/
├── config/             # ⚙️ 配置管理
└── cli/                # 🖥️ 命令行工具
```

---

## 快速开始

### 系统要求

| 组件 | 最低要求 | 推荐配置 |
|------|---------|---------|
| 内存 | 2GB | 8GB+ |
| CPU | 2 核心 | 4 核心+ |
| 存储 | 1GB | 5GB+ |

### 安装

```bash
# 方式 1：pip 安装（开发版）
pip install -e .

# 方式 2：下载预编译二进制（推荐）
curl -LO https://github.com/safe-squid/SafeSquid/releases/latest/download/safesquid-linux-amd64
chmod +x safesquid-linux-amd64
./safesquid-linux-amd64 --config ./config.yaml
```

### 配置示例

```yaml
# config.yaml

# 本地安全处理器
local_processor:
  # 脱敏模型选择：ner（轻量级）/ qwen1.5b / qwen7b
  model: "ner"
  sandbox: true

# 核心推理引擎
reasoning:
  model: "openai"
  base_url: "https://api.openai.com/v1"
  api_key: ${OPENAI_API_KEY}
  model_name: "gpt-4o"

# 工具配置
tools:
  # 内置工具（本地执行）
  builtin:
    sandbox: true
  
  # MCP 服务（可连接云端）
  mcp_servers:
    - type: "sse"
      url: "https://api.example.com/mcp"
      headers:
        Authorization: "Bearer ${MCP_API_KEY}"

# 记忆系统
memory:
  short_term:
    backend: sqlite
    path: "./data/short_term.db"
  long_term:
    backend: sqlite_vec
    path: "./data/long_term.db"
```

### 启动

```bash
./safesquid-linux-amd64 --config ./config.yaml
```

---

## 安全设计

### 信任边界

```
┌─────────────────────────────────────────┐
│     可信区域（本地设备）                 │
│  ┌───────────┐  ┌───────────┐          │
│  │ 本地安全  │  │ 内置工具  │          │
│  │ 处理器    │  │ 执行器    │          │
│  └───────────┘  └───────────┘          │
│                                         │
│  ═══════════════════════════════════    │
│           信任边界                      │
│  ═══════════════════════════════════    │
│                                         │
│  ┌───────────┐  ┌───────────┐          │
│  │ 云端模型  │  │ MCP 云端   │          │
│  │ API       │  │ 服务      │          │
│  └───────────┘  └───────────┘          │
└─────────────────────────────────────────┘
```

### 攻击场景与缓解

| 攻击场景 | 缓解措施 |
|---------|---------|
| **Prompt Injection** | 本地模型二次校验输出 |
| **MCP 服务劫持** | TLS 认证 + 响应 schema 验证 + 熔断 |
| **技能投毒** | 静态分析 + 沙箱执行 + 用户确认 |
| **占位符碰撞** | 会话级隔离 |
| **凭证泄露** | 环境变量存储 + 最小权限 |

---

## 扩展开发

### 编写自定义技能

1. 创建文件夹 `skills/user/my_skill/`
2. 编写 `SKILL.md`：
```yaml
name: "my_skill"
description: "我的自定义技能"
permissions: ["calendar:read"]
tools:
  - name: "calendar_list_events"
    type: "private"
```

3. 如需脚本执行，提供 `execute.py`（在沙箱中运行）

### 接入 MCP 服务

```yaml
# config.yaml
mcp_servers:
  - type: "sse"
    url: "https://your-mcp-server.com"
    headers:
      Authorization: "Bearer your-api-key"
```

---

## 版本规划

### v0.1（当前 - 开发中）
- [x] 基础架构设计
- [x] 本地脱敏模块（NER + LLM 双模式）
- [x] OpenClaw 兼容记忆系统
- [x] 项目结构（参考 nanobot）
- [ ] MCP 客户端
- [ ] 内置工具（文件系统、日历）
- [ ] channels 插件系统

### v0.2
- [ ] 技能市场（社区技能安全审核）
- [ ] Web UI
- [ ] 语音唤醒
- [ ] subagent 后台任务

### v1.0（商业版规划）
- [ ] 多用户支持
- [ ] 端到端加密同步（可选）
- [ ] 企业级审计日志
- [ ] 更多 MCP 服务器
- [ ] bus 消息路由优化

---

## 贡献指南

欢迎任何人贡献代码、技能、文档！

```bash
# 开发环境搭建
git clone https://github.com/safe-squid/SafeSquid.git
cd SafeSquid
pip install -e ".[dev]"

# 运行测试
pytest

# 提交 PR
git checkout -b feature/your-feature
git commit -m "feat: add your feature"
git push origin feature/your-feature
```

---

## 许可证

- **开源版**：AGPL-3.0（个人使用免费）
- **商业版**：联系作者获取商业授权

---

## 讨论

- 问题反馈：[GitHub Issues](https://github.com/safe-squid/SafeSquid/issues)
- 社区讨论：[Discussions](https://github.com/safe-squid/SafeSquid/discussions)

---

**SafeSquid – 让 OpenClaw 真正保护你的隐私。**
