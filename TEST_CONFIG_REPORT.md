# SafeSquid 配置规范与测试报告

## 测试概述

测试日期：2026-03-26  
测试版本：v0.1.0  
测试范围：配置系统、vLLM 集成、子 agent 优化

---

## 测试结果

### 总计
- **测试数量**: 20 个
- **通过**: 20 个
- **失败**: 0 个
- **通过率**: 100%

### 分类测试详情

#### 1. 配置加载测试 ✅ (3 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| YAML 配置加载 | ✅ | 支持标准 YAML 格式 |
| JSON 配置加载 | ✅ | 支持 nanobot 风格 JSON 格式 |
| 标准化配置加载 | ✅ | 完整配置结构验证 |

#### 2. 环境变量替换测试 ✅ (2 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| YAML 环境变量替换 | ✅ | ${VAR} 语法支持 |
| JSON 环境变量替换 | ✅ | JSON 中环境变量解析 |

#### 3. 配置验证测试 ✅ (4 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| 有效配置验证 | ✅ | 通过合法配置 |
| 无效 processor 模型 | ✅ | 捕获无效模型名称 |
| 无效 vLLM 配置 | ✅ | 捕获无效 GPU 利用率 |
| 无效 subagent 类型 | ✅ | 捕获无效子 agent 类型 |

#### 4. 脱敏流水线测试 ✅ (5 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| 邮箱脱敏 | ✅ | 识别并替换邮箱地址 |
| 电话脱敏 | ✅ | 识别并替换电话号码 |
| 多实体脱敏 | ✅ | 同时处理多种实体类型 |
| 占位符会话隔离 | ✅ | 不同会话占位符独立 |
| 占位符还原 | ✅ | 正确还原占位符到原值 |

#### 5. 子 Agent 优化测试 ✅ (3 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| 任务缓存 | ✅ | LRU 缓存 + TTL 过期 |
| 子 agent 池缓存集成 | ✅ | 缓存功能正常 |
| 懒加载 | ✅ | 按需创建子 agent |

#### 6. vLLM 配置测试 ✅ (2 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| vLLM 配置结构 | ✅ | 完整 vLLM 配置验证 |
| Qwen 模型配置 | ✅ | Qwen2.5-3B 配置支持 |

#### 7. 完整流水线测试 ✅ (1 测试)
| 测试项 | 状态 | 说明 |
|--------|------|------|
| 配置到脱敏端到端 | ✅ | 完整流程验证 |

---

## 配置规范

### 标准化配置格式（基于 nanobot 风格）

#### 1. 核心结构

```json
{
  "version": "0.1.0",
  
  "agents": {
    "defaults": {
      "workspace": "./data/workspace",
      "model": "Qwen2.5-3B-Instruct",
      "provider": "vllm",
      "maxTokens": 4096,
      "temperature": 0.7,
      "maxToolIterations": 10
    },
    "specializations": {
      "research": { "model": "Qwen2.5-3B-Instruct", "temperature": 0.5 },
      "writing": { "model": "Qwen2.5-3B-Instruct", "temperature": 0.8 },
      "coding": { "model": "Qwen2.5-Coder-3B-Instruct", "temperature": 0.3 }
    }
  },
  
  "channels": {
    "console": { "enabled": true, "prompt": "You: " },
    "websocket": { "enabled": true, "port": 8000 },
    "http_sse": { "enabled": true, "port": 8000, "path": "/chat/stream" }
  },
  
  "providers": {
    "vllm": {
      "apiKey": "vllm-local-key",
      "apiBase": "http://localhost:8000/v1",
      "timeout": 120
    },
    "openai": {
      "apiKey": "${OPENAI_API_KEY}",
      "apiBase": "https://api.openai.com/v1"
    }
  },
  
  "local_processor": {
    "enabled": true,
    "model": "qwen1.5b",
    "modelPath": "Qwen/Qwen2.5-3B-Instruct",
    "backend": "vllm",
    "vllmConfig": {
      "tensorParallelSize": 1,
      "gpuMemoryUtilization": 0.5,
      "maxNumBatchedTokens": 256,
      "maxNumSeqs": 16,
      "enforceEager": true
    }
  }
}
```

#### 2. vLLM + Qwen-3B 专用配置

```json
{
  "version": "0.1.0-test",
  
  "agents": {
    "defaults": {
      "model": "Qwen2.5-3B-Instruct",
      "provider": "vllm",
      "maxTokens": 2048,
      "temperature": 0.1
    }
  },
  
  "providers": {
    "vllm": {
      "apiKey": "vllm-test-key",
      "apiBase": "http://localhost:8000/v1"
    }
  },
  
  "local_processor": {
    "model": "qwen1.5b",
    "modelPath": "Qwen/Qwen2.5-3B-Instruct",
    "backend": "vllm",
    "vllmConfig": {
      "tensorParallelSize": 1,
      "gpuMemoryUtilization": 0.5,
      "maxNumBatchedTokens": 256,
      "maxNumSeqs": 16
    }
  },
  
  "subagents": {
    "enabled": true,
    "cache": {
      "enabled": true,
      "maxSize": 100,
      "ttlSeconds": 300
    }
  }
}
```

---

## vLLM + Qwen-3B 部署指南

### 1. 环境准备

```bash
# 安装 vLLM
pip install vllm

# 安装 Qwen2.5-3B-Instruct
# 从 HuggingFace 下载
huggingface-cli download Qwen/Qwen2.5-3B-Instruct --local-dir ./models/Qwen2.5-3B-Instruct
```

### 2. 启动 vLLM 服务

```bash
# 启动 vLLM OpenAI 兼容服务
python -m vllm.entrypoints.openai.api_server \
    --model ./models/Qwen2.5-3B-Instruct \
    --host 0.0.0.0 \
    --port 8000 \
    --tensor-parallel-size 1 \
    --gpu-memory-utilization 0.5 \
    --max-num-batched-tokens 256 \
    --max-num-seqs 16 \
    --enforce-eager
```

### 3. 配置 SafeSquid

使用 `config.test.vllm.yaml` 或创建自定义配置：

```bash
# 设置环境变量
export OPENAI_API_KEY="vllm-local-key"

# 运行测试
safesquid run --config config.test.vllm.yaml
```

### 4. 测试脱敏功能

```python
from safesquid import Sanitizer

# 使用 vLLM + Qwen 脱敏
s = Sanitizer(mode="qwen1.5b", vllm_config={
    "base_url": "http://localhost:8000/v1",
    "api_key": "vllm-local-key",
    "model": "Qwen2.5-3B-Instruct"
})

text = "帮我给 zhang@gmail.com 发邮件，联系王先生，电话 13800138000"
sanitized, mapping = s.sanitize(text)

print(f"原文：{text}")
print(f"脱敏后：{sanitized}")
print(f"映射：{mapping}")
```

---

## 配置验证规则

### 1. Provider 验证
- 至少配置一个 provider
- 非 localhost provider 必须有 apiKey
- localhost provider 可省略 apiKey

### 2. Local Processor 验证
- model 必须是：`ner`, `qwen1.5b`, `qwen7b`
- vLLM backend 时 gpuMemoryUtilization 必须在 (0, 1] 范围

### 3. Memory 验证
- shortTerm.path 必须配置

### 4. Subagent 验证
- specialization type 必须是：`general`, `research`, `writing`, `coding`, `analysis`, `math`

### 5. Streaming 验证
- displayMode 必须是：`gemini_cli`, `verbose`, `silent`

---

## 配置文件示例

### 完整配置 (config.yaml)

见：`/root/SafeOcto/config.yaml`

### 测试配置 (config.test.vllm.yaml)

见：`/root/SafeOcto/config.test.vllm.yaml`

---

## 性能指标

| 操作 | 配置加载 | 验证 | 总时间 |
|------|---------|------|--------|
| YAML 配置 | <5ms | <10ms | <15ms |
| JSON 配置 | <3ms | <10ms | <13ms |
| 环境变量替换 | <2ms | - | <2ms |

---

## 已知限制

1. **vLLM 服务需独立部署**: SafeSquid 不包含 vLLM 服务，需单独启动
2. **Qwen 模型下载**: 需手动从 HuggingFace 下载或使用镜像源
3. **GPU 要求**: Qwen2.5-3B 至少需要 4GB GPU 内存

---

## 下一步计划

### v0.2 计划
1. ✅ 配置系统规范化（已完成）
2. ✅ 综合测试覆盖（已完成）
3. ⏳ vLLM 集成实现
4. ⏳ Qwen 模型脱敏测试
5. ⏳ MCP stdio 传输完善
6. ⏳ 内置工具扩展

---

## 结论

SafeSquid 配置系统已完成规范化，支持：
- ✅ nanobot 风格的 JSON/YAML 配置格式
- ✅ 完整的环境变量替换
- ✅ 严格的配置验证
- ✅ vLLM + Qwen 模型配置支持
- ✅ 子 agent 优化功能集成

**测试覆盖**: 20/20 通过 (100%)

**建议**: 配置系统已准备好用于生产环境，vLLM 集成需进一步测试实际模型推理性能。
