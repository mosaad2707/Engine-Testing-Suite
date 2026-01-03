# 🚀 ELITS - Engine LLM Inference Testing Suite

**ELITS** is a comprehensive, cross-platform testing framework designed to benchmark and evaluate Large Language Model inference engines across diverse hardware configurations. Built for AI engineers, researchers, and system administrators to optimize LLM deployment strategies.

![Python](https://img.shields.io/badge/Python-3.8%2B-green)
![Platform](https://img.shields.io/badge/Platform-Windows%2C%20macOS%2C%20Linux-lightgrey)

## 📋 Table of Contents
- [Features](#features)
- [Supported Platforms](#supported-platforms)
- [Supported Engines](#supported-engines)
- [Quick Start](#quick-start)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [Output & Reports](#output--reports)
- [Resource Management](#resource-management)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## ✨ Features

### 🔧 **Cross-Platform Support**
- **Windows**: Full support with PowerShell integration
- **macOS**: Apple Silicon optimization with Metal API support
- **Linux**: CUDA/ROCm GPU acceleration support
- Unified hardware discovery across all platforms

### 🚀 **Multi-Engine Testing**
- **Ollama**: Local model management with automatic download
- **vLLM**: High-throughput serving with PagedAttention
- **llama.cpp**: CPU-optimized inference with GGUF support
- Extensible architecture for adding new engines

### 📊 **Comprehensive Metrics**
- **Time To First Token (TTFT)**: Initial response latency
- **Tokens Per Second (TPS)**: Generation throughput
- **Total Latency**: End-to-end response time
- **VRAM/GPU Memory Tracking**: Resource utilization monitoring
- **Model Download Status**: Cache management and reuse

### 🧹 **Resource Management**
- **Automatic Cleanup**: Proper server termination and resource release
- **Model Caching**: Avoid redundant downloads with intelligent reuse
- **Garbage Collection**: Memory optimization between tests
- **VRAM Monitoring**: Track GPU memory usage changes

### 📈 **Reporting & Visualization**
- **JSON Reports**: Structured data for programmatic analysis
- **CSV Summaries**: Spreadsheet-friendly performance data
- **Markdown Reports**: Human-readable summaries with metrics
- **Hardware Profiles**: System specification documentation

## 💻 Supported Platforms

| Platform | CPU Support | GPU Support | Notes |
|----------|-------------|-------------|--------|
| **Windows 10/11** | ✅ Full | ✅ NVIDIA (CUDA) | PowerShell integration |
| **macOS 12+** | ✅ Apple Silicon/Intel | ✅ Metal API | Unified memory tracking |
| **Ubuntu 20.04+** | ✅ Full | ✅ NVIDIA/AMD | CUDA/ROCm support |
| **Other Linux** | ✅ Full | ⚠️ Limited | Basic GPU detection |

## 🤖 Supported Inference Engines

| Engine | Platform | GPU Support | Model Formats | Notes |
|--------|----------|-------------|---------------|-------|
| **Ollama** | All | CPU/macOS Metal | Ollama models | Auto-download, local serving |
| **vLLM** | Linux/Windows | NVIDIA CUDA | HuggingFace | High-throughput, PagedAttention |
| **llama.cpp** | All | CPU (GPU via Metal/CUDA) | GGUF | Quantization support, efficient |

## 🚀 Quick Start

### Prerequisites
- Python 3.8 or higher
- 8GB RAM minimum (16GB recommended)
- 10GB free disk space for models

### Basic Installation
```bash
# Clone the repository

# Install dependencies
pip install -r requirements.txt

# Run your first test
python elits_main.py --quick
```

## 📦 Installation

### Full Installation

```bash
# 1. Clone the repository

cd elits

# 2. Create virtual environment (recommended)
python -m venv venv

# On Windows:
venv\Scripts\activate

# On macOS/Linux:
source venv/bin/activate

# 3. Install core dependencies
pip install -r requirements.txt

# 4. Install optional GPU dependencies (if applicable)

# For NVIDIA GPUs on Linux/Windows:
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# For AMD GPUs on Linux:
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/rocm5.6
```

### Platform-Specific Setup

#### **Windows**
```powershell
# Enable script execution if needed
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# Install build tools (if needed)
winget install Microsoft.VisualStudio.2022.BuildTools
```

#### **macOS**
```bash
# Install Homebrew (if not installed)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Install system dependencies
brew install cmake git
```

#### **Linux (Ubuntu/Debian)**
```bash
# Install system dependencies
sudo apt update
sudo apt install -y python3-pip python3-venv git cmake build-essential

# For NVIDIA GPUs
sudo apt install -y nvidia-cuda-toolkit
```

## ⚙️ Configuration

ELITS uses a YAML configuration file (`config.yaml`) for flexible testing scenarios:

### Default Configuration
```yaml
# ELITS Configuration
hardware_scan:
  enabled: true
  generate_report: true

engines:
  - name: ollama
    enabled: true
    port: 11434
    models:
      - qwen2.5:3b
      - phi4-mini:latest

  - name: vllm
    enabled: false  # Disable on macOS by default
    port: 8000
    models:
      - Qwen/Qwen2.5-3B-Instruct

  - name: llama.cpp
    enabled: true
    port: 8080
    models:
      - Qwen2.5-7B-Q4_0.gguf

benchmark:
  iterations: 3
  timeout_seconds: 30
  max_tokens: 512
  temperature: 0.1

prompts_file: prompts.txt
output_dir: results
```

### Customizing Your Configuration

1. **Edit the config file**:
```bash
nano config.yaml
```

2. **Configure engines**:
```yaml
# Enable only specific engines
engines:
  - name: ollama
    enabled: true
    models:
      - llama3.1:8b
      - mistral:7b
      
  - name: vllm
    enabled: false  # Disable if no NVIDIA GPU
```

3. **Adjust benchmark parameters**:
```yaml
benchmark:
  iterations: 5      # More iterations for stable results
  timeout_seconds: 60 # Longer timeout for larger models
  max_tokens: 1024   # Generate more tokens
  temperature: 0.7   # More creative responses
```

4. **Custom prompts**:
Create `prompts.txt` with your test prompts:
```txt
# Technical prompts
Explain the transformer architecture in simple terms.

# Creative prompts
Write a short story about a robot learning to paint.

# Code generation
Write a Python function to validate email addresses.
```

## 📖 Usage

### Basic Testing
```bash
# Run full test suite with default configuration
python elits_main.py

# Quick test with minimal prompts
python elits_main.py --quick

# Use custom configuration file
python elits_main.py --config my_config.yaml

# Skip cleanup for debugging
python elits_main.py --no-cleanup
```

### Advanced Usage

#### **1. Hardware Discovery Only**
```bash
# Just scan hardware without running tests
python -c "
from hardware_discovery import HardwareScanner
import asyncio

async def scan():
    scanner = HardwareScanner()
    hardware = await scanner.scan_all()
    print(json.dumps(hardware, indent=2))

asyncio.run(scan())
"
```

#### **2. Test Specific Engine**
```python
# test_specific_engine.py
import asyncio
from engine_manager import EngineManager
from benchmark_orchestrator import BenchmarkOrchestrator

async def test_ollama():
    config = {
        "benchmark": {
            "timeout_seconds": 30,
            "max_tokens": 512,
            "temperature": 0.1
        },
        "prompts_file": "prompts.txt"
    }
    
    # Setup engine
    engine_mgr = EngineManager(config)
    hardware_info = {"cpu": {"brand": "Test", "cores_logical": 8}}
    engine_status = await engine_mgr.setup_engine("ollama", 
                                                  {"port": 11434, "models": ["llama3.1:8b"]},
                                                  hardware_info)
    
    # Run benchmark
    benchmarker = BenchmarkOrchestrator(config, engine_mgr)
    result = await benchmarker.test_engine(
        "ollama",
        engine_status,
        "llama3.1:8b",
        hardware_info
    )
    
    print(f"Result: {result}")
    
asyncio.run(test_ollama())
```

#### **3. Batch Testing**
```bash
#!/bin/bash
# batch_test.sh - Run multiple configurations

CONFIGS=("config_fast.yaml" "config_accurate.yaml" "config_large.yaml")

for config in "${CONFIGS[@]}"; do
    echo "Testing with $config..."
    python elits_main.py --config "$config"
    echo "Completed $config"
    echo "-------------------"
done
```

## 📊 Output & Reports

ELITS generates comprehensive reports in the `results/` directory:

```
results/
└── 20240115_143022/              # Timestamped run directory
    ├── hardware.json            # Complete hardware specifications
    ├── engines.json             # Engine status and configuration
    ├── benchmarks.json          # Raw benchmark results
    ├── summary.csv              # CSV summary for analysis
    └── report.md               # Markdown report with metrics
```

## 🔧 Resource Management

### Model Caching
ELITS intelligently manages model downloads:

```python
# Model registry tracks downloaded models
{
  "ollama:qwen2.5:3b": "/Users/username/.ollama/models",
  "llama.cpp:Qwen2.5-7B-Q4_0.gguf": "./models/gguf/Qwen2.5-7B-Q4_0.gguf"
}
```

### Automatic Cleanup
After each test run, ELITS:
1. Terminates engine servers
2. Clears temporary caches
3. Forces garbage collection
4. Logs resource usage

### VRAM Monitoring
```bash
# VRAM tracking output
📊 VRAM Δ: +512.3 MB  # Memory increase during test
📊 VRAM Δ: -256.8 MB  # Memory decrease after cleanup
```

## 🐛 Troubleshooting

### Common Issues

#### **1. "Ollama not found" error**
```bash
# Manual Ollama installation
curl -fsSL https://ollama.com/install.sh | sh

# Verify installation
ollama --version
```

#### **2. "No GPU detected" on macOS**
```yaml
# In config.yaml, ensure proper GPU settings:
engines:
  - name: vllm
    enabled: false  # vLLM not recommended on macOS
  - name: ollama
    enabled: true   # Use Ollama with Metal support
```

#### **3. Model download timeout**
```yaml
# Increase timeout in config.yaml
benchmark:
  model_pull_timeout_seconds: 600  # 10 minutes
  timeout_seconds: 120             # 2 minutes per request
```

#### **4. Permission errors on Linux**
```bash
# Fix permission issues
sudo chmod +x elits_main.py
sudo usermod -aG docker $USER  # For Ollama
newgrp docker                   # Reload group
```

#### **5. Python dependency issues**
```bash
# Create fresh virtual environment
python -m venv elits_env
source elits_env/bin/activate  # or .\elits_env\Scripts\activate on Windows
pip install --upgrade pip
pip install -r requirements.txt
```

### Debug Mode
Enable verbose logging for troubleshooting:
```bash
# Set environment variable for debug logging
export ELITS_LOG_LEVEL=DEBUG  # Linux/macOS
set ELITS_LOG_LEVEL=DEBUG     # Windows

# Run with debug output
python elits_main.py --config config.yaml
```
