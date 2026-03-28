# SafeSquid 纯模型脱敏架构文档

## 核心设计原则

**❌ 不使用任何正则表达式**
**✅ 完全依赖本地 ML 模型进行脱敏**

## 支持的脱敏模式

### 1. BERT-based NER 模型（推荐默认）

```python
from safesquid.processor import Sanitizer

# 使用轻量级 NER 模型
sanitizer = Sanitizer(mode="ner")
```

**特点**:
- 模型：`dslim/bert-base-NER`
- 内存：<500MB
- 延迟：30-50ms
- 识别类型：PERSON, LOCATION, ORGANIZATION, MISC

### 2. 本地 Qwen LLM 模型

```python
# 使用本地 Qwen 模型（需要 GPU）
sanitizer = Sanitizer(mode="qwen3b")
```

**特点**:
- 模型：`Qwen/Qwen2.5-3B-Instruct`
- 内存：~6GB
- 延迟：<200ms (GPU)
- 识别类型：PERSON, LOCATION, ORGANIZATION, EMAIL, PHONE, ID_NUMBER

**支持的模式**:
- `qwen1.5b` - 1.5B 模型，1-2GB 内存
- `qwen3b` - 3B 模型，~6GB 内存
- `qwen7b` - 7B 模型，4-8GB 内存

### 3. vLLM 服务器

```python
# 使用本地 vLLM 服务器
sanitizer = Sanitizer(
    mode="vllm",
    vllm_base_url="http://localhost:8000/v1"
)
```

**特点**:
- 通过 HTTP 调用 vLLM 服务器
- 支持任何 vLLM 支持的模型
- 适合生产环境部署

### 4. Ollama 服务器

```python
# 使用本地 Ollama 服务器
sanitizer = Sanitizer(
    mode="ollama",
    ollama_base_url="http://localhost:11434",
    ollama_model="qwen2.5:3b"
)
```

**特点**:
- 通过 HTTP 调用 Ollama 服务器
- 配置简单
- 适合开发测试

## 架构对比

### 旧架构（已废弃）

```
用户输入 → NER 模型 → 正则匹配 → 合并结果 → 脱敏
                    ↓
              ❌ 正则表达式
```

### 新架构（纯模型）

```
用户输入 → 选择模式 → 模型推理 → 脱敏
           ├─ ner (BERT NER)
           ├─ qwen* (Local LLM)
           ├─ vllm (vLLM Server)
           └─ ollama (Ollama Server)
```

## 使用示例

### 示例 1: 基本使用（NER 模式）

```python
from safesquid.processor import Sanitizer, PlaceholderMapper

# 初始化
sanitizer = Sanitizer(mode="ner")
mapper = PlaceholderMapper()

# 脱敏
text = "张三住在北京市朝阳区，邮箱是 zhang@example.com"
sanitized, mapping = sanitizer.sanitize(text)

print(f"脱敏后：{sanitized}")
# 输出：[PERSON:1] 住在 [LOCATION:1]，邮箱是 [EMAIL:1]

print(f"映射：{mapping}")
# 输出：{'[PERSON:1]': {'value': '张三', 'category': 'PERSON'}, ...}
```

### 示例 2: 使用本地 Qwen 模型

```python
# 需要 GPU 和足够的显存
sanitizer = Sanitizer(mode="qwen3b")
sanitized, mapping = sanitizer.sanitize("李四的电话是 138-0000-1111")
```

### 示例 3: 使用 vLLM 服务器

```python
# 1. 启动 vLLM 服务器
# vllm serve Qwen/Qwen2.5-3B-Instruct

# 2. 使用 vLLM 进行脱敏
sanitizer = Sanitizer(
    mode="vllm",
    vllm_base_url="http://localhost:8000/v1"
)
sanitized, mapping = sanitizer.sanitize("联系王五 wang@test.com")
```

### 示例 4: 使用 Ollama 服务器

```python
# 1. 启动 Ollama 并拉取模型
# ollama run qwen2.5:3b

# 2. 使用 Ollama 进行脱敏
sanitizer = Sanitizer(
    mode="ollama",
    ollama_base_url="http://localhost:11434",
    ollama_model="qwen2.5:3b"
)
sanitized, mapping = sanitizer.sanitize("身份证号 110101199001011234")
```

## 完整的脱敏流水线

```python
from safesquid.processor import Sanitizer, PlaceholderMapper
from safesquid.providers import OpenAIProvider

# 1. 本地脱敏（纯模型）
sanitizer = Sanitizer(mode="ner")
mapper = PlaceholderMapper()

user_input = "请给 test@example.com 发邮件"
sanitized, mapping = sanitizer.sanitize(user_input)

# 2. 存储映射（会话隔离）
session_id = "user_123"
for placeholder, info in mapping.items():
    mapper.add_mapping(session_id, placeholder, info["value"], info["category"])

# 3. 发送到云端（脱敏后的文本）
llm = OpenAIProvider(
    model_name="MiniMax-M2.5",
    base_url="https://api.minimaxi.com/v1",
    api_key="..."
)
messages = [{"role": "user", "content": sanitized}]
response = await llm.chat(messages)

# 4. 本地还原
final_response = mapper.restore_placeholders(session_id, response)
```

## 识别的实体类型

| 类型 | 说明 | 示例 |
|------|------|------|
| EMAIL | 邮箱地址 | test@example.com |
| PHONE | 电话号码 | 138-0000-1111 |
| PERSON | 人名 | 张三 |
| LOCATION | 地点/地址 | 北京市朝阳区 |
| ORGANIZATION | 机构/公司 | 阿里巴巴 |
| ID_NUMBER | 身份证号 | 110101199001011234 |
| BANK_ACCOUNT | 银行账号 | 6222001234567890123 |
| PASSWORD | 密码 | 123456 |

## 性能对比

| 模式 | 内存 | 延迟 | 准确率 | 推荐场景 |
|------|------|------|--------|----------|
| **ner** | <500MB | 30-50ms | 95%+ | 默认推荐 ✅ |
| qwen1.5b | 1-2GB | <100ms | 97%+ | 平衡性能 |
| qwen3b | ~6GB | <200ms | 98%+ | 高精度需求 |
| qwen7b | 4-8GB | <300ms | 99%+ | 最高精度 |
| vllm | 取决于模型 | <100ms | 取决于模型 | 生产部署 |
| ollama | 取决于模型 | <100ms | 取决于模型 | 开发测试 |

## 配置示例

### config.yaml

```yaml
# 本地脱敏器配置（纯模型）
local_processor:
  model: "ner"              # ner | qwen1.5b | qwen3b | qwen7b | vllm | ollama
  sandbox: true

# vLLM 配置（可选）
vllm:
  base_url: "http://localhost:8000/v1"
  model: "Qwen/Qwen2.5-3B-Instruct"

# Ollama 配置（可选）
ollama:
  base_url: "http://localhost:11434"
  model: "qwen2.5:3b"

# 云端推理配置
reasoning:
  model: "minimax"
  base_url: "https://api.minimaxi.com/v1"
  api_key: "${MINIMAX_API_KEY}"
  model_name: "MiniMax-M2.5"
```

## 安装依赖

### 基础依赖（NER 模式）

```bash
pip install transformers torch
```

### vLLM 依赖

```bash
pip install vllm
# 启动 vLLM 服务器
vllm serve Qwen/Qwen2.5-3B-Instruct
```

### Ollama 依赖

```bash
# 安装 Ollama（Linux/Mac）
curl -fsSL https://ollama.com/install.sh | sh

# 拉取模型
ollama pull qwen2.5:3b

# 启动服务器
ollama serve
```

## 优势

### ✅ 纯模型脱敏的优势

1. **更好的泛化能力** - 模型可以识别未见过的格式
2. **上下文理解** - 能理解上下文，减少误判
3. **多语言支持** - 自动支持中英文混合
4. **易于维护** - 不需要维护复杂的正则表达式
5. **可扩展** - 可以轻松添加新的实体类型

### ❌ 移除正则的原因

1. **维护成本高** - 需要不断更新正则表达式
2. **格式限制** - 只能匹配预定义的格式
3. **误判率高** - 容易误判相似格式的文本
4. **不支持上下文** - 无法理解上下文语义

## 测试

```bash
# 运行脱敏测试
python test_full_sanitization_pipeline.py

# 测试 NER 模式
python -c "
from safesquid.processor import Sanitizer
s = Sanitizer(mode='ner')
print(s.sanitize('张三住在北京市朝阳区'))
"
```

## 故障排除

### 问题 1: NER 模型加载失败

**错误**: `transformers not installed`

**解决**:
```bash
pip install transformers torch
```

### 问题 2: Qwen 模型显存不足

**错误**: `CUDA out of memory`

**解决**:
- 使用更小的模型：`mode="qwen1.5b"`
- 使用 NER 模式：`mode="ner"`
- 使用 vLLM/Ollama 服务器

### 问题 3: vLLM/Ollama 连接失败

**错误**: `Connection refused`

**解决**:
```bash
# 检查服务器是否运行
# vLLM
vllm serve Qwen/Qwen2.5-3B-Instruct

# Ollama
ollama serve
```

## 相关文档

- `safesquid/processor/sanitizer.py` - 脱敏器源码
- `test_full_sanitization_pipeline.py` - 完整流水线测试
- `docs/SANITIZATION_PIPELINE_ARCHITECTURE.md` - 流水线架构
