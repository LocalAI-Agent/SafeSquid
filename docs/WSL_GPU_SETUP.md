# WSL2 GPU 配置指南

## 问题诊断

```bash
# 检查 GPU 状态
nvidia-smi
# 输出：Failed to initialize NVML: GPU access blocked by the operating system
```

---

## 解决方案

### 方案 1：重启 WSL（推荐先试）

```bash
# 在 Windows PowerShell（管理员）中运行
wsl --shutdown

# 等待 10 秒后重新启动 WSL
wsl

# 验证 GPU
nvidia-smi
```

**预期输出**:
```
+-----------------------------------------------------------------------------+
| NVIDIA-SMI 5xx.xx   Driver Version: 5xx.xx   CUDA Version: 12.x            |
|-------------------------------+----------------------+----------------------+
| GPU  Name        Persistence-M| Bus-Id        Disp.A | Volatile Uncorr. ECC |
| Fan  Temp  Perf  Pwr:Usage/Cap|         Memory-Usage | GPU-Util  Compute M. |
|===============================+======================+======================|
|   0  NVIDIA GeForce ...  Off  | 00000000:01:00.0 Off |                  N/A |
+-------------------------------+----------------------+----------------------+
```

---

### 方案 2：检查 Windows 端 NVIDIA 驱动

1. **在 Windows 中运行**:
   ```powershell
   nvidia-smi
   ```

2. **如果 Windows 中也失败**:
   - 重新安装 NVIDIA 驱动
   - 下载：https://www.nvidia.com/Download/index.aspx

3. **安装 WSL 专用驱动组件**:
   ```powershell
   # 在 Windows PowerShell 中
   wsl --update
   ```

---

### 方案 3：配置 WSL 使用 GPU

创建/编辑 `/etc/wsl.conf`:

```bash
sudo nano /etc/wsl.conf
```

添加以下内容:

```ini
[boot]
systemd=true

[nvidia]
enabled=true
```

然后重启 WSL:

```bash
# Windows PowerShell
wsl --shutdown
wsl
```

---

### 方案 4：Docker 容器中的 GPU

如果在 Docker 中运行，需要使用 `--gpus all`:

```bash
docker run --gpus all -it your-image
```

---

## 验证 GPU 可用

```bash
# 1. 检查设备文件
ls -la /dev/nvidia*

# 2. 运行 nvidia-smi
nvidia-smi

# 3. 测试 PyTorch GPU
python -c "import torch; print(f'CUDA: {torch.cuda.is_available()}')"
```

---

## 运行 Qwen2.5-3B 测试

### GPU 模式（推荐）

```bash
# 安装 GPU 版 torch
source .venv/bin/activate
uv pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# 运行测试
python test_qwen_ner_full.py
```

**预期时间**:
- 模型加载：30-60 秒（GPU）
- 单次推理：2-5 秒

---

### CPU 模式（备选）

```bash
# 安装 CPU 版 torch
source .venv/bin/activate
uv pip install torch --index-url https://download.pytorch.org/whl/cpu

# 运行测试
python test_qwen_ner_full.py
```

**预期时间**:
- 模型加载：60-120 秒（CPU）
- 单次推理：30-60 秒

---

## 常见问题

### Q: `wsl --shutdown` 后仍然无法使用 GPU

**A**: 检查 Windows 任务管理器，确保没有程序占用 GPU。

### Q: Docker 中无法使用 GPU

**A**: 安装 NVIDIA Container Toolkit:
```bash
# Ubuntu
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -s -L https://nvidia.github.io/libnvidia-container/gpgkey | sudo apt-key add -
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit
sudo systemctl restart docker
```

### Q: 内存不足 (OOM)

**A**: Qwen2.5-3B 需要约 6GB GPU 内存。使用量化版本:
```python
model = AutoModelForCausalLM.from_pretrained(
    "Qwen/Qwen2.5-3B-Instruct",
    load_in_4bit=True,  # 4-bit 量化
    device_map="auto",
)
```

---

## 性能对比

| 设备 | 模型加载 | 单次推理 | 推荐度 |
|------|---------|---------|--------|
| **GPU (RTX 3060)** | 30s | 2-5s | ⭐⭐⭐⭐⭐ |
| **GPU (RTX 4090)** | 20s | 1-2s | ⭐⭐⭐⭐⭐ |
| **CPU (8 核)** | 120s | 30-60s | ⭐⭐ |

---

**更新时间**: 2026-03-26  
**适用系统**: WSL2 + Windows 10/11
