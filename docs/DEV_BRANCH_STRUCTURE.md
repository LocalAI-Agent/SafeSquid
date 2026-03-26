# dev 分支结构说明

## 目录结构

```
SafeOcto/
├── safesquid/                  # 核心代码包
│   ├── agent/                  # Agent 核心
│   ├── processor/              # 本地安全处理器
│   ├── channels/               # 通信渠道
│   ├── memory/                 # 存储层
│   ├── mcp/                    # MCP 集成
│   ├── tools/                  # 内置工具
│   ├── config/                 # 配置管理
│   ├── cli/                    # 命令行工具
│   └── ...                     # 其他模块
│
├── tests/                      # 测试目录
│   ├── unit/                   # 单元测试（快速、独立）
│   │   ├── test_processor.py
│   │   ├── test_memory.py
│   │   ├── test_config.py
│   │   ├── test_config_integration.py
│   │   ├── test_subagent_optimizations.py
│   │   └── ...
│   └── integration/            # 集成测试（多组件协作）
│       ├── test_integration.py
│       ├── test_sanitization_integration.py
│       ├── test_subagent_integration.py
│       ├── test_cloud_agent_loop.py
│       ├── test_local_llm_sanitization.py
│       └── test_streaming.py
│
├── docs/                       # 文档目录
│   ├── ARCHITECTURE.md         # 架构文档（✅ 保留到 main）
│   ├── IMPLEMENTATION_SUMMARY.md
│   ├── SANITIZATION_FLOW.md
│   ├── adr/                    # 架构决策记录
│   │   └── ADR-*.md
│   ├── testing/                # 测试相关文档（❌ 不合并到 main）
│   │   ├── *_TEST_REPORT.md
│   │   ├── INSTALL_GUIDE.md
│   │   ├── SQLITE_LOCK_FIX.md
│   │   └── UV_*.md
│   └── dev/                    # 开发指南（❌ 不合并到 main）
│       ├── STREAMING_GUIDE.md
│       ├── SUBAGENT_OPTIMIZATIONS.md
│       └── TESTING_GUIDE.md
│
├── scripts/                    # 开发脚本（❌ 不合并到 main）
│   ├── configs/                # 测试配置
│   │   └── config.test.vllm.yaml
│   ├── merge-dev-to-main.sh    # 合并脚本
│   ├── install_and_test.sh     # 安装测试脚本
│   └── uv_install_test.sh      # UV 安装脚本
│
├── README.md                   # 项目说明（✅ 保留到 main）
├── QUICKSTART.md               # 快速开始（✅ 保留到 main）
├── pyproject.toml              # 项目配置（✅ 保留到 main）
├── config.example.yaml         # 配置示例（✅ 保留到 main）
└── BRANCHES.md                 # 分支说明（❌ 不合并到 main）
```

---

## 文件分类

### ✅ 合并到 main 的文件

**核心代码**:
- `safesquid/` - 所有核心模块
- `safesquid/agent/loop_streaming.py` - 流式 Agent
- `safesquid/agent/orchestrator.py` - 任务协调器
- `safesquid/channels/http_sse.py` - HTTP SSE 渠道
- `safesquid/core/` - 核心流式系统

**基本文档**:
- `README.md`
- `QUICKSTART.md`
- `docs/ARCHITECTURE.md`
- `docs/IMPLEMENTATION_SUMMARY.md`
- `docs/SANITIZATION_FLOW.md`
- `docs/adr/` - 架构决策记录

**配置文件**:
- `pyproject.toml`
- `config.example.yaml`

---

### ❌ 不合并到 main 的文件

**测试文件**:
- `tests/` - 所有测试文件

**测试文档**:
- `docs/testing/` - 测试报告
- `docs/dev/` - 开发指南

**开发工具**:
- `scripts/` - 所有脚本
- `uv.lock` - UV 锁定文件
- `config.test.vllm.yaml` - 测试配置

**其他**:
- `BRANCHES.md` - 分支说明

---

## 测试分类

### 单元测试（tests/unit/）

**特点**:
- ⚡ 快速（<100ms/测试）
- 🔒 独立（不依赖外部服务）
- 🎯 覆盖单一模块

**示例**:
```python
# tests/unit/test_processor.py
def test_email_sanitization():
    sanitizer = Sanitizer()
    result = sanitizer.sanitize("test@example.com")
    assert "[EMAIL:" in result
```

### 集成测试（tests/integration/）

**特点**:
- 🔗 多组件协作
- 🌐 可能依赖外部服务
- ⏱️ 较慢（>100ms/测试）

**示例**:
```python
# tests/integration/test_cloud_agent_loop.py
@pytest.mark.integration
async def test_agent_with_memory():
    agent = AgentLoop(memory_manager=memory)
    response = await agent.run("Hello", session_id="test")
    assert len(response) > 0
```

---

## 使用脚本合并

### 合并 dev 到 main

```bash
# 切换到 main
git checkout main

# 运行合并脚本（自动排除测试文件）
./scripts/merge-dev-to-main.sh

# 验证
ls tests/              # 应该不存在
ls docs/testing/       # 应该不存在
```

### 脚本自动排除的文件

```bash
# 测试目录
tests/

# 测试文档
docs/testing/
docs/dev/

# 开发工具
scripts/
uv.lock
config.test.vllm.yaml

# 其他
BRANCHES.md
```

---

## 开发工作流

### 1. 开发新功能

```bash
# 切换到 dev 分支
git checkout dev

# 创建功能分支
git checkout -b feature/new-feature

# 开发和测试
vim safesquid/new_module.py
vim tests/unit/test_new_module.py

# 运行测试
pytest tests/unit/test_new_module.py -v

# 提交
git add .
git commit -m "feat: add new module"
```

### 2. 合并到 dev

```bash
# 切换回 dev
git checkout dev

# 合并功能分支
git merge feature/new-feature

# 运行完整测试
pytest tests/ -v

# 推送到远程
git push origin dev
```

### 3. 发布到 main

```bash
# 切换到 main
git checkout main

# 使用脚本合并（排除测试）
./scripts/merge-dev-to-main.sh

# 推送
git push origin main
```

---

## 测试标记使用

在编写测试时使用标记来分类：

```python
import pytest

@pytest.mark.unit
def test_fast_unit():
    """标记为单元测试"""
    pass

@pytest.mark.integration
async def test_integration():
    """标记为集成测试"""
    pass

@pytest.mark.slow
def test_slow_test():
    """标记为慢速测试"""
    pass

@pytest.mark.llm
def test_requires_llm():
    """标记为需要 LLM API"""
    pass
```

运行特定标记的测试：

```bash
# 只运行单元测试
pytest -m unit -v

# 只运行集成测试
pytest -m integration -v

# 跳过慢速测试
pytest -m "not slow" -v
```

---

## 文件统计

| 类别 | 文件数 | 合并到 main |
|------|--------|-----------|
| 核心代码 | ~60 | ✅ |
| 单元测试 | ~10 | ❌ |
| 集成测试 | ~7 | ❌ |
| 基本文档 | ~5 | ✅ |
| 测试文档 | ~9 | ❌ |
| 开发脚本 | ~4 | ❌ |
| **总计** | **~95** | **~65** |

---

## 优势

### 组织结构优势

1. **清晰的测试分离**
   - 单元测试 vs 集成测试
   - 快速反馈 vs 全面验证

2. **文档分类**
   - 用户文档（main）
   - 开发文档（dev）
   - 测试报告（dev）

3. **工具隔离**
   - 开发脚本不影响生产
   - 测试配置独立管理

### 合并流程优势

1. **自动化过滤**
   - 脚本自动排除测试文件
   - 减少人为错误

2. **可追溯**
   - 所有测试在 git 历史中
   - dev 分支保持完整

3. **灵活性**
   - 可以随时访问 dev 分支的测试
   - main 分支保持简洁

---

## 最佳实践

### 1. 测试文件命名

```bash
# ✅ 好的命名
tests/unit/test_processor.py
tests/integration/test_cloud_agent_loop.py

# ❌ 避免的命名
tests/processor_test.py  # 不一致
tests/test.py           # 太泛
```

### 2. 文档组织

```bash
# ✅ 用户文档放根目录
README.md
QUICKSTART.md

# ✅ 技术文档放 docs/
docs/ARCHITECTURE.md
docs/adr/

# ✅ 测试文档放 docs/testing/
docs/testing/FINAL_TEST_REPORT.md

# ✅ 开发文档放 docs/dev/
docs/dev/STREAMING_GUIDE.md
```

### 3. 脚本组织

```bash
# ✅ 合并脚本
scripts/merge-dev-to-main.sh

# ✅ 安装脚本
scripts/install_and_test.sh

# ✅ 测试配置
scripts/configs/config.test.vllm.yaml
```

---

**更新时间**: 2026-03-26  
**分支版本**: dev v0.1.1
