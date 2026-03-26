# SafeSquid 依赖安装指南

## 快速安装

### 1. 基础依赖（必需）

```bash
# 激活虚拟环境（如果有）
source venv/bin/activate

# 安装 SafeSquid 核心
pip install -e .
```

### 2. ML 依赖（用于 NER 脱敏）

```bash
# 安装 transformers 和 torch（支持本地 NER 模型）
pip install -e ".[ml]"

# 或手动安装
pip install transformers torch sentencepiece protobuf
```

### 3. 测试依赖

```bash
# 安装测试框架和工具
pip install pytest pytest-asyncio pytest-cov aiohttp httpx
```

### 4. 可选：vLLM（本地大模型推理）

```bash
# 安装 vLLM（需要 CUDA 11.8+）
pip install vllm

# 下载 Qwen2.5-3B-Instruct 模型
python -c "
from huggingface_hub import snapshot_download
snapshot_download('Qwen/Qwen2.5-3B-Instruct', local_dir='./models/Qwen2.5-3B-Instruct')
"
```

---

## 完整安装命令

```bash
# 1. 升级 pip
pip install --upgrade pip

# 2. 安装核心依赖
pip install pyyaml pydantic langgraph openai httpx click python-dotenv

# 3. 安装 ML 依赖
pip install transformers torch sentencepiece

# 4. 安装测试依赖
pip install pytest pytest-asyncio pytest-cov aiohttp

# 5. 安装项目
pip install -e .
```

---

## 验证安装

```bash
# 验证核心模块
python -c "from safesquid import Sanitizer, AgentLoop; print('✅ Core OK')"

# 验证 ML 模块
python -c "from transformers import pipeline; print('✅ ML OK')"

# 验证测试模块
python -c "import aiohttp, pytest; print('✅ Test OK')"
```

---

## 环境要求

### 最低要求
- Python 3.10+
- 2GB RAM
- 1GB 磁盘空间

### 推荐配置（ML 模式）
- Python 3.10+
- 8GB+ RAM
- CUDA 11.8+ GPU（可选，用于加速推理）
- 10GB 磁盘空间

### vLLM 要求
- CUDA 11.8+
- 8GB+ GPU 显存
- Linux 系统

---

## 常见问题

### 1. transformers 安装失败

```bash
# 使用国内镜像
pip install transformers -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 2. torch 安装失败

```bash
# CPU 版本（无 GPU）
pip install torch --index-url https://download.pytorch.org/whl/cpu

# CUDA 11.8 版本
pip install torch --index-url https://download.pytorch.org/whl/cu118
```

### 3. vLLM 安装失败

```bash
# vLLM 需要较新版本的 CUDA
pip install vllm  # 自动检测 CUDA 版本

# 或使用预编译 wheel
pip install https://github.com/vllm-project/vllm/releases/download/v0.4.0/vllm-0.4.0-cp310-cp310-manylinux1_x86_64.whl
```

---

## 配置环境变量

```bash
# 设置 API Keys（根据需要）
export OPENAI_API_KEY="your-openai-key"
export ZHIPU_API_KEY="your-zhipu-key"
export GEMINI_API_KEY="your-gemini-key"

# 设置 vLLM 服务地址
export VLLM_BASE_URL="http://localhost:8000/v1"
```

---

## 运行测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定测试
pytest tests/test_local_llm_sanitization.py -v
pytest tests/test_cloud_agent_loop.py -v

# 生成覆盖率报告
pytest --cov=safesquid --cov-report=html
```

---

## 启动 vLLM 服务（可选）

```bash
# 启动 Qwen2.5-3B-Instruct 模型
python -m vllm.entrypoints.openai.api_server \
    --model ./models/Qwen2.5-3B-Instruct \
    --host 0.0.0.0 \
    --port 8000 \
    --tensor-parallel-size 1 \
    --gpu-memory-utilization 0.5
```

---

## 使用示例

```python
from safesquid import Sanitizer

# 使用 NER 脱敏（需要 transformers）
s = Sanitizer(mode="ner")
text = "联系 zhang@gmail.com"
sanitized, mapping = s.sanitize(text)
print(sanitized)  # 联系 [EMAIL:1]
```
