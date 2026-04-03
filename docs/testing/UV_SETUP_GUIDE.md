# SafeSquid UV 环境配置指南

## 快速开始

### 1. 安装 uv

```bash
# Linux/macOS
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# 或使用 pip
pip install uv
```

### 2. 创建虚拟环境

```bash
cd /root/SafeOcto

# 创建 Python 3.10 虚拟环境
uv venv --python 3.10

# 激活虚拟环境
source .venv/bin/activate
```

### 3. 安装依赖

```bash
# 安装核心包
uv pip install -e .

# 安装测试依赖
uv pip install pytest pytest-asyncio pytest-cov aiohttp

# 安装 ML 依赖（可选，用于 NER 脱敏）
uv pip install transformers torch sentencepiece protobuf

# 或一次性安装所有
uv pip install -e ".[ml,test]"
```

### 4. 运行测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定测试
pytest tests/test_config_integration.py -v
pytest tests/test_subagent_optimizations.py -v

# 生成覆盖率报告
pytest --cov=safesquid --cov-report=html
```

---

## 一键安装测试脚本

```bash
# 基础安装和测试
chmod +x uv_install_test.sh
./uv_install_test.sh

# 包含 ML 依赖的完整安装
./uv_install_test.sh --with-ml
```

---

## UV 命令参考

### 虚拟环境管理

```bash
# 创建虚拟环境
uv venv --python 3.10

# 指定 Python 版本
uv venv --python 3.11

# 查看虚拟环境信息
uv venv --show
```

### 包管理

```bash
# 安装包
uv pip install package-name

# 安装可编辑包
uv pip install -e .

# 安装带 extra 的包
uv pip install -e ".[ml,test]"

# 生成 requirements.txt
uv pip compile pyproject.toml -o requirements.txt

# 同步依赖（类似 pip sync）
uv pip sync requirements.txt
```

### 运行脚本

```bash
# 使用虚拟环境中的 Python
uv run python script.py

# 或直接使用激活的环境
source .venv/bin/activate
python script.py
```

---

## pyproject.toml 配置说明

### 核心依赖

```toml
[project]
dependencies = [
    "pydantic>=2.0",      # 数据验证
    "pyyaml>=6.0",        # YAML 配置
    "langgraph>=0.0.1",   # Agent 图
    "openai>=1.0",        # LLM 客户端
    "sqlite-vec>=0.1.0",  # 向量搜索
    "httpx>=0.25",        # HTTP 客户端
    "python-dotenv>=1.0", # 环境变量
    "click>=8.0",         # CLI
]
```

### 可选依赖

```toml
[project.optional-dependencies]
# ML 依赖（用于 NER 脱敏）
ml = [
    "transformers>=4.30",
    "torch>=2.0",
    "sentencepiece>=0.1.99",
    "protobuf>=3.20",
]

# 测试依赖
test = [
    "pytest>=7.0",
    "pytest-asyncio>=0.21",
    "pytest-cov>=4.0",
    "aiohttp>=3.9",
]

# 开发依赖
dev = [
    "pytest>=7.0",
    "pytest-asyncio>=0.21",
    "pytest-cov>=4.0",
    "aiohttp>=3.9",
    "black>=23.0",
    "ruff>=0.1.0",
    "mypy>=1.0",
]
```

### 依赖分组（UV 推荐）

```toml
[dependency-groups]
dev = [...]
test = [...]
ml = [...]
```

---

## 测试环境配置

### 最小测试环境

```bash
# 只安装核心和测试依赖
uv pip install -e .
uv pip install pytest pytest-asyncio aiohttp
```

### 完整测试环境

```bash
# 包含 ML 依赖
uv pip install -e ".[ml,test]"
```

### 验证安装

```bash
# 验证核心模块
python -c "from safesquid import Sanitizer; print('✅ Core OK')"

# 验证测试模块
python -c "import pytest, aiohttp; print('✅ Test OK')"

# 验证 ML 模块（如果安装了）
python -c "from transformers import pipeline; print('✅ ML OK')"
```

---

## 常见问题

### 1. uv 安装失败

```bash
# 使用国内镜像
export UV_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"

# 或手动下载安装
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

### 2. 虚拟环境创建失败

```bash
# 清除并重新创建
rm -rf .venv
UV_VENV_CLEAR=1 uv venv --python 3.10
```

### 3. 依赖冲突

```bash
# 使用最新兼容版本
uv pip install --resolution highest

# 或锁定特定版本
uv pip install package==1.0.0
```

### 4. 下载速度慢

```bash
# 使用清华镜像
export UV_INDEX_URL="https://pypi.tuna.tsinghua.edu.cn/simple"

# 或在命令中指定
uv pip install -i https://pypi.tuna.tsinghua.edu.cn/simple package
```

---

## 环境对比

| 特性 | uv | pip | conda |
|------|-----|-----|-------|
| 安装速度 | ⚡⚡⚡ 极快 | ⚡⚡ 快 | ⚡ 慢 |
| 依赖解析 | ✅ 优秀 | ✅ 好 | ⚠️ 一般 |
| 磁盘占用 | 💚 小 | 💚 小 | 💜 大 |
| Python 管理 | ✅ 内置 | ❌ 需 pyenv | ✅ 内置 |
| 兼容性 | ✅ PyPI | ✅ PyPI | ⚠️ conda-forge |

---

## 项目结构

```
SafeOcto/
├── .venv/                  # UV 虚拟环境
├── pyproject.toml          # 项目配置（含依赖）
├── requirements.txt        # 锁定的依赖（可选）
├── uv_install_test.sh      # UV 安装测试脚本
├── tests/                  # 测试文件
│   ├── test_config_integration.py
│   ├── test_subagent_optimizations.py
│   ├── test_local_llm_sanitization.py
│   └── test_cloud_agent_loop.py
└── ...
```

---

## 性能对比

### 安装速度

```bash
# uv（约 5-10 秒）
time uv pip install -e ".[ml,test]"

# pip（约 30-60 秒）
time pip install -e ".[ml,test]"
```

### 测试速度

```bash
# 使用 uv 环境（约 2-5 秒）
time uv run pytest tests/

# 使用激活的环境（相同）
source .venv/bin/activate
time pytest tests/
```

---

## 最佳实践

1. **使用 dependency-groups** 而不是 tool.uv.dev-dependencies（新标准）
2. **定期更新锁定的依赖**: `uv pip compile pyproject.toml -o requirements.txt`
3. **使用 .python-version 文件** 指定 Python 版本
4. **在 CI/CD 中使用 uv** 加速依赖安装

---

## 参考链接

- [UV 官方文档](https://docs.astral.sh/uv/)
- [pyproject.toml 规范](https://peps.python.org/pep-0621/)
- [dependency-groups 规范](https://peps.python.org/pep-0735/)
