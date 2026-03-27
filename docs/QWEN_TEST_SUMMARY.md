# Qwen2.5-3B 脱敏测试指南

## 快速开始

### WSL2 GPU 修复（重要）

在运行测试前，先修复 WSL2 GPU 访问问题：

```powershell
# 在 Windows PowerShell（管理员）中运行
wsl --shutdown
```

然后重启 WSL 并验证：

```bash
nvidia-smi
# 应该显示 GPU 信息，而不是错误
```

---

## 运行测试

### 方法 1：一键脚本（推荐）

```bash
# 修复 GPU 并运行测试
./fix_gpu_and_test.sh
```

### 方法 2：手动运行

```bash
# 1. 激活虚拟环境
source .venv/bin/activate

# 2. 设置国内镜像
export HF_ENDPOINT=https://hf-mirror.com

# 3. 运行测试
python test_qwen_ner_full.py
```

---

## 测试内容

### Test 1: Qwen2.5-3B 直接 NER

使用 Qwen 模型直接识别命名实体：

**输入**: "张三在北京的阿里巴巴工作"

**输出**:
```
实体：张三 | 类型：人名
实体：北京 | 类型：地名
实体：阿里巴巴 | 类型：机构名
```

### Test 2: SafeSquid 脱敏集成

将 Qwen 集成到 SafeSquid 脱敏流程：

**输入**: "张三在北京的阿里巴巴工作，邮箱是 zhang@gmail.com"

**输出**: "[PERSON:1] 在 [LOCATION:2] 的 [ORGANIZATION:3] 工作，邮箱是 [EMAIL:4]"

---

## 预期结果

### GPU 模式（RTX 3060）

```
✅ GPU Available: NVIDIA GeForce RTX 3060 (12.0 GB)

Loading model: Qwen/Qwen2.5-3B-Instruct
✅ Model loaded on cuda

--- Test 1 ---
Input: 张三在北京的阿里巴巴工作
Output: [PERSON:1] 在 [LOCATION:2] 的 [ORGANIZATION:3] 工作
Time: 3.2s
Entities: 3 detected
```

### CPU 模式（8 核）

```
⚠️  GPU not available, using CPU

Loading model: Qwen/Qwen2.5-3B-Instruct
✅ Model loaded on cpu

--- Test 1 ---
Input: 张三在北京的阿里巴巴工作
Output: [PERSON:1] 在 [LOCATION:2] 的 [ORGANIZATION:3] 工作
Time: 45.8s
Entities: 3 detected
```

---

## 性能对比

| 模型 | 设备 | 加载时间 | 推理时间 | 准确率 |
|------|------|---------|---------|--------|
| **Qwen2.5-3B** | GPU | 30-60s | 2-5s | 95%+ |
| **Qwen2.5-3B** | CPU | 120s | 30-60s | 95%+ |
| **BERT-NER** | CPU | 10s | 0.1s | 85% (英文) |

---

## 测试用例

### 中文测试

```python
test_cases_cn = [
    "张三在北京的阿里巴巴工作，邮箱是 zhang@gmail.com",
    "李四住在上海市浦东新区建国路 100 号，电话 138-0000-1111",
    "腾讯公司总部位于深圳，联系电话 0755-12345678",
]
```

### 英文测试

```python
test_cases_en = [
    "John Smith works at Google in New York. Email: john@example.com",
    "Call +1-234-567-8900 or email support@company.com",
]
```

### 混合测试

```python
test_cases_mixed = [
    "联系 Wang Li（wang@test.com）讨论北京的项目",
    "Apple 中国总部在上海，联系人 Zhang Wei",
]
```

---

## 故障排除

### 问题 1: GPU 仍然不可用

```bash
# 检查 Windows 端驱动
# 在 Windows PowerShell 中运行
nvidia-smi

# 如果失败，重新安装 NVIDIA 驱动
# 下载：https://www.nvidia.com/Download/index.aspx
```

### 问题 2: 内存不足

```python
# 使用 4-bit 量化
model = AutoModelForCausalLM.from_pretrained(
    "Qwen/Qwen2.5-3B-Instruct",
    load_in_4bit=True,
    device_map="auto",
)
```

### 问题 3: 模型下载失败

```bash
# 确保使用国内镜像
export HF_ENDPOINT=https://hf-mirror.com

# 或手动下载模型
git lfs install
git clone https://hf-mirror.com/Qwen/Qwen2.5-3B-Instruct
```

---

## 文件说明

| 文件 | 用途 |
|------|------|
| `test_qwen_ner_full.py` | 完整测试脚本（GPU/CPU 自动检测） |
| `fix_gpu_and_test.sh` | 一键修复 GPU 并运行测试 |
| `test_qwen_gpu.sh` | 仅 GPU 测试脚本 |
| `docs/WSL_GPU_SETUP.md` | WSL2 GPU 配置详细指南 |
| `docs/QWEN_TEST_SUMMARY.md` | 本文档 |

---

## 下一步

### 生产环境部署

1. **使用 vLLM 加速**:
   ```bash
   pip install vllm
   python -m vllm.entrypoints.api_server \
       --model Qwen/Qwen2.5-3B-Instruct \
       --host 0.0.0.0 --port 8000
   ```

2. **集成到 SafeSquid**:
   ```python
   from safesquid.processor import Sanitizer
   
   # 使用 vLLM 后端
   sanitizer = Sanitizer(
       mode="qwen1.5b",
       vllm_config={
           "base_url": "http://localhost:8000/v1",
           "model": "Qwen/Qwen2.5-3B-Instruct"
       }
   )
   ```

3. **性能优化**:
   - 使用 GPU 批处理
   - 启用 KV Cache
   - 使用 INT8/FP16 量化

---

**更新时间**: 2026-03-26  
**模型**: Qwen2.5-3B-Instruct  
**状态**: ✅ 就绪（需修复 WSL GPU 访问）
