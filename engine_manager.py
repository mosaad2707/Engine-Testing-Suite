"""
Enhanced Engine Manager with cross-platform support and model management
"""

import subprocess
import sys
import platform
import asyncio
import time
import requests
import json
import gc
import signal
import psutil
from pathlib import Path
from typing import Dict, Optional, List
import shutil

class EngineManager:
    def __init__(self, config: Dict):
        self.config = config
        self.system = platform.system().lower()
        self.engines_dir = Path("engines")
        self.models_dir = Path("models")
        self.models_dir.mkdir(exist_ok=True)
        self.engines_dir.mkdir(exist_ok=True)
        self.processes = {}  # Track running processes
        self.model_registry = self._load_model_registry()
        
    def _load_model_registry(self) -> Dict:
        """Load model registry to track downloaded models"""
        registry_file = self.models_dir / "model_registry.json"
        if registry_file.exists():
            try:
                with open(registry_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def _save_model_registry(self):
        """Save model registry"""
        registry_file = self.models_dir / "model_registry.json"
        with open(registry_file, 'w') as f:
            json.dump(self.model_registry, f, indent=2)
    
    def _get_model_path(self, model_name: str, engine_type: str) -> Path:
        """Get or create model path"""
        # Create engine-specific subdirectory
        engine_dir = self.models_dir / engine_type
        engine_dir.mkdir(exist_ok=True)
        
        # Clean model name for filesystem
        safe_name = model_name.replace(':', '_').replace('/', '_').replace('\\', '_')
        return engine_dir / safe_name
    
    def _is_model_downloaded(self, model_name: str, engine_type: str) -> bool:
        """Check if model is already downloaded"""
        model_path = self._get_model_path(model_name, engine_type)
        key = f"{engine_type}:{model_name}"
        
        if key in self.model_registry:
            # Check if file still exists
            if Path(self.model_registry[key]).exists():
                return True
        
        # Check for common model files
        if model_path.exists():
            # Check for non-empty directory or file
            if model_path.is_dir():
                # Check if directory has content
                try:
                    if any(model_path.iterdir()):
                        self.model_registry[key] = str(model_path)
                        self._save_model_registry()
                        return True
                except:
                    pass
            elif model_path.is_file() and model_path.stat().st_size > 0:
                self.model_registry[key] = str(model_path)
                self._save_model_registry()
                return True
        
        return False
    
    async def setup_engine(self, engine_name: str, engine_config: Dict, hardware_info: Dict) -> Dict:
        """Setup a specific inference engine with cross-platform support"""
        
        setup_methods = {
            "ollama": self._setup_ollama,
            "vllm": self._setup_vllm,
            "llama.cpp": self._setup_llamacpp
        }
        
        if engine_name in setup_methods:
            return await setup_methods[engine_name](engine_config, hardware_info)
        else:
            return {
                "status": "unsupported",
                "message": f"Engine {engine_name} is not supported",
                "engine": engine_name
            }
    
    async def _setup_ollama(self, config: Dict, hardware_info: Dict) -> Dict:
        """Setup Ollama with cross-platform support"""
        print("  📦 Checking Ollama installation...")
        
        # Check if Ollama is installed
        ollama_path = None
        if self.system == "windows":
            # Windows paths
            possible_paths = [
                Path("C:\\Program Files\\Ollama\\ollama.exe"),
                Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe"
            ]
            for path in possible_paths:
                if path.exists():
                    ollama_path = path
                    break
        else:
            # Unix-like systems
            try:
                result = subprocess.run(["which", "ollama"], capture_output=True, text=True)
                if result.returncode == 0:
                    ollama_path = Path(result.stdout.strip())
            except:
                pass
        
        if not ollama_path:
            print("  ⚠️  Ollama not found, attempting to install...")
            return await self._install_ollama(config)
        
        print(f"  ✅ Ollama found at {ollama_path}")
        
        # Start Ollama service
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=5)
            if response.status_code == 200:
                print("  ✅ Ollama service is running")
            else:
                await self._start_ollama_service(ollama_path)
        except:
            await self._start_ollama_service(ollama_path)
        
        # Check/Download models
        models_status = await self._setup_ollama_models(config.get("models", []))
        
        return {
            "status": "ready",
            "engine": "ollama",
            "port": config.get("port", 11434),
            "api_url": "http://localhost:11434",
            "type": "rest",
            "models_status": models_status,
            "message": "Ollama is ready for testing"
        }
    
    async def _start_ollama_service(self, ollama_path: Path):
        """Start Ollama service"""
        print("  🔄 Starting Ollama service...")
        
        if self.system == "windows":
            # Start as detached process on Windows
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            process = subprocess.Popen(
                [str(ollama_path), "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        else:
            # Unix-like systems
            process = subprocess.Popen(
                [str(ollama_path), "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )
        
        self.processes["ollama"] = process
        await asyncio.sleep(5)  # Wait for service to start
    
    async def _setup_ollama_models(self, models: List[str]) -> Dict:
        """Setup Ollama models with download tracking"""
        models_status = {}
        
        for model in models:
            print(f"    📦 Checking model: {model}")
            
            # Check if already in registry
            if self._is_model_downloaded(model, "ollama"):
                print(f"      ✅ Model already downloaded")
                models_status[model] = "downloaded"
                continue
            
            # Download model
            print(f"      📥 Downloading model...")
            try:
                if self.system == "windows":
                    # Use PowerShell for Windows
                    cmd = f"ollama pull {model}"
                    process = subprocess.Popen(
                        ["powershell", "-Command", cmd],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                else:
                    process = subprocess.Popen(
                        ["ollama", "pull", model],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                
                # Monitor download
                stdout, stderr = process.communicate(timeout=300)  # 5 minute timeout
                
                if process.returncode == 0:
                    print(f"      ✅ Model downloaded successfully")
                    # Register model
                    key = f"ollama:{model}"
                    # For Ollama, models are stored in ~/.ollama/models
                    if self.system == "windows":
                        model_path = Path.home() / ".ollama" / "models"
                    else:
                        model_path = Path.home() / ".ollama" / "models"
                    
                    self.model_registry[key] = str(model_path)
                    self._save_model_registry()
                    models_status[model] = "downloaded"
                else:
                    print(f"      ⚠️  Download may have issues: {stderr[:100]}")
                    models_status[model] = "failed"
                    
            except subprocess.TimeoutExpired:
                print(f"      ⚠️  Download timed out")
                models_status[model] = "timeout"
            except Exception as e:
                print(f"      ❌ Download failed: {e}")
                models_status[model] = "error"
        
        return models_status
    
    async def _setup_vllm(self, config: Dict, hardware_info: Dict) -> Dict:
        """Setup vLLM with cross-platform support"""
        print("  📦 Checking vLLM setup...")
        
        # Check system compatibility
        if self.system == "darwin":
            return {
                "status": "ready" if self._check_vllm_install() else "failed",
                "engine": "vllm",
                "message": "vLLM on macOS has limited support (CPU only)",
                "port": config.get("port", 8000),
                "api_url": "http://localhost:8000",
                "type": "openai"
            }
        
        # For Linux/Windows
        if not self._check_vllm_install():
            print("  ⚠️  vLLM not installed, attempting to install...")
            await self._install_vllm()
        
        # Setup models
        models_status = await self._setup_vllm_models(config.get("models", []))
        
        return {
            "status": "ready",
            "engine": "vllm",
            "port": config.get("port", 8000),
            "api_url": "http://localhost:8000",
            "type": "openai",
            "models_status": models_status,
            "message": "vLLM is ready (requires model loading)"
        }
    
    def _check_vllm_install(self) -> bool:
        """Check if vLLM is installed"""
        try:
            import vllm
            return True
        except ImportError:
            return False
    
    async def _install_vllm(self):
        """Install vLLM with cross-platform support"""
        print("    📦 Installing vLLM...")
        
        try:
            # Base installation
            if self.system == "windows":
                install_cmd = [sys.executable, "-m", "pip", "install", "vllm"]
            else:
                # On Unix-like systems, try to install with CUDA support if available
                install_cmd = [sys.executable, "-m", "pip", "install", "vllm"]
            
            result = subprocess.run(install_cmd, capture_output=True, text=True)
            
            if result.returncode == 0:
                print("    ✅ vLLM installed successfully")
                return True
            else:
                print(f"    ⚠️  Installation issues: {result.stderr[:100]}")
                return False
                
        except Exception as e:
            print(f"    ❌ Installation failed: {e}")
            return False
    
    async def _setup_vllm_models(self, models: List[str]) -> Dict:
        """Setup vLLM models with HuggingFace cache reuse"""
        models_status = {}
        
        for model in models:
            print(f"    📦 Checking model: {model}")
            
            # Check HuggingFace cache
            hf_cache = self._get_huggingface_cache()
            model_found = False
            
            if hf_cache:
                # Look for model in cache
                model_safe = model.replace('/', '--')
                for cache_dir in hf_cache:
                    cache_path = Path(cache_dir)
                    if cache_path.exists():
                        # Check for model files
                        for item in cache_path.rglob(f"*{model_safe}*"):
                            if item.is_file() and item.stat().st_size > 0:
                                model_found = True
                                break
                    if model_found:
                        break
            
            if model_found:
                print(f"      ✅ Model found in cache")
                models_status[model] = "cached"
            else:
                print(f"      ⚠️  Model not in cache, will download on first use")
                models_status[model] = "not_cached"
        
        return models_status
    
    def _get_huggingface_cache(self) -> List[Path]:
        """Get HuggingFace cache directories"""
        cache_dirs = []
        
        # Common cache locations
        if self.system == "windows":
            cache_dirs.append(Path.home() / ".cache" / "huggingface")
            cache_dirs.append(Path(os.environ.get("LOCALAPPDATA", "")) / "huggingface")
        else:
            cache_dirs.append(Path.home() / ".cache" / "huggingface")
            cache_dirs.append(Path("/tmp/huggingface"))
        
        return [d for d in cache_dirs if d.exists()]
    
    async def _setup_llamacpp(self, config: Dict, hardware_info: Dict) -> Dict:
        """Setup llama.cpp with cross-platform support"""
        print("  📦 Setting up llama.cpp...")
        
        engine_dir = self.engines_dir / "llama.cpp"
        engine_dir.mkdir(exist_ok=True)
        
        # Check if already built
        if self.system == "windows":
            server_path = engine_dir / "build" / "bin" / "Release" / "server.exe"
        else:
            server_path = engine_dir / "build" / "bin" / "server"
        
        if server_path.exists():
            print("  ✅ llama.cpp is already built")
        else:
            print("  🛠️  Building llama.cpp...")
            success = await self._build_llamacpp(engine_dir, hardware_info)
            if not success:
                return {
                    "status": "failed",
                    "engine": "llama.cpp",
                    "message": "Failed to build llama.cpp"
                }
        
        # Setup models
        models_status = await self._setup_llamacpp_models(config.get("models", []))
        
        return {
            "status": "ready",
            "engine": "llama.cpp",
            "port": config.get("port", 8080),
            "server_path": str(server_path),
            "type": "llamacpp",
            "models_status": models_status,
            "message": "llama.cpp server is ready"
        }
    
    async def _build_llamacpp(self, engine_dir: Path, hardware_info: Dict) -> bool:
        """Build llama.cpp for current platform"""
        repo_path = engine_dir / "llama.cpp"
        
        # Clone repository if needed
        if not repo_path.exists():
            print("    📥 Cloning llama.cpp repository...")
            clone_cmd = ["git", "clone", "https://github.com/ggerganov/llama.cpp.git", str(repo_path)]
            result = subprocess.run(clone_cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                print(f"    ❌ Failed to clone: {result.stderr[:100]}")
                return False
        
        # Build based on platform
        print("    🔨 Building llama.cpp...")
        
        if self.system == "windows":
            # Windows build with CMake
            build_dir = repo_path / "build"
            build_dir.mkdir(exist_ok=True)
            
            cmake_cmd = ["cmake", "-B", str(build_dir), "-S", str(repo_path)]
            build_cmd = ["cmake", "--build", str(build_dir), "--config", "Release"]
            
            for cmd in [cmake_cmd, build_cmd]:
                result = subprocess.run(cmd, cwd=repo_path, capture_output=True, text=True)
                if result.returncode != 0:
                    print(f"    ❌ Build step failed: {result.stderr[:100]}")
                    return False
        else:
            # Unix-like build with make
            build_cmd = ["make", "-j", str(hardware_info['cpu']['cores_logical'])]
            result = subprocess.run(build_cmd, cwd=repo_path, capture_output=True, text=True)
            
            if result.returncode != 0:
                print(f"    ❌ Build failed: {result.stderr[:100]}")
                return False
        
        print("    ✅ Build completed")
        return True
    
    async def _setup_llamacpp_models(self, models: List[str]) -> Dict:
        """Setup llama.cpp models with GGUF file management"""
        models_status = {}
        gguf_dir = self.models_dir / "gguf"
        gguf_dir.mkdir(exist_ok=True)
        
        for model in models:
            print(f"    📦 Checking model: {model}")
            
            # Check if GGUF file exists
            model_path = gguf_dir / model
            
            if model_path.exists() and model_path.stat().st_size > 0:
                print(f"      ✅ GGUF file already exists")
                models_status[model] = "downloaded"
                # Register model
                key = f"llama.cpp:{model}"
                self.model_registry[key] = str(model_path)
                self._save_model_registry()
            else:
                print(f"      ⚠️  GGUF file not found: {model}")
                print(f"      💡 Please download GGUF files from HuggingFace:")
                print(f"      💡 Example: https://huggingface.co/TheBloke/{model.replace('.gguf', '')}")
                models_status[model] = "missing"
        
        return models_status
    
    async def cleanup_engine(self, engine_name: str):
        """Cleanup engine resources and kill server"""
        print(f"  🧹 Cleaning up {engine_name}...")
        
        # Kill running process
        if engine_name in self.processes:
            process = self.processes[engine_name]
            try:
                if self.system == "windows":
                    subprocess.run(["taskkill", "/F", "/PID", str(process.pid)], 
                                 capture_output=True)
                else:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
            except:
                pass
            
            del self.processes[engine_name]
        
        # Clear caches and trigger garbage collection
        if engine_name == "vllm":
            await self._cleanup_vllm_cache()
        elif engine_name == "ollama":
            await self._cleanup_ollama_cache()
        
        # Force garbage collection
        gc.collect()
        
        print(f"  ✅ {engine_name} cleanup complete")
    
    async def _cleanup_vllm_cache(self):
        """Clean vLLM cache if possible"""
        try:
            import vllm
            # Try to clear KV cache if vLLM provides such functionality
            # This is engine-specific and may not be available
            pass
        except:
            pass
    
    async def _cleanup_ollama_cache(self):
        """Clean Ollama temporary files"""
        try:
            # Ollama doesn't have a direct cache clearing mechanism
            # We can try to unload models
            async with aiohttp.ClientSession() as session:
                models_response = await session.get("http://localhost:11434/api/tags")
                if models_response.status == 200:
                    models_data = await models_response.json()
                    for model in models_data.get("models", []):
                        # Unload model (if Ollama supports it in future)
                        pass
        except:
            pass
    
    def get_vram_usage(self) -> Dict:
        """Get current VRAM/GPU memory usage"""
        vram_info = {"total_gb": 0, "used_gb": 0, "free_gb": 0}
        
        try:
            if self.system == "darwin":
                # macOS - use system_profiler
                cmd = ["system_profiler", "SPDisplaysDataType", "-json"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    if "SPDisplaysDataType" in data:
                        for display in data["SPDisplaysDataType"]:
                            vram = display.get("spdisplays_vram", "0")
                            if "GB" in vram:
                                vram_info["total_gb"] = float(vram.replace("GB", "").strip())
                            elif "MB" in vram:
                                vram_info["total_gb"] = float(vram.replace("MB", "").strip()) / 1024
            
            elif self.system == "windows":
                # Windows - use wmic or dxdiag (limited info)
                try:
                    cmd = ["wmic", "path", "win32_VideoController", "get", "AdapterRAM"]
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    if result.returncode == 0:
                        lines = result.stdout.strip().split('\n')
                        if len(lines) > 1:
                            # Convert bytes to GB
                            vram_bytes = int(lines[1].strip())
                            vram_info["total_gb"] = vram_bytes / (1024 ** 3)
                except:
                    pass
            
            else:
                # Linux - try nvidia-smi
                try:
                    cmd = ["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"]
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    if result.returncode == 0:
                        line = result.stdout.strip()
                        if line:
                            total_mb, used_mb = map(float, line.split(','))
                            vram_info["total_gb"] = total_mb / 1024
                            vram_info["used_gb"] = used_mb / 1024
                            vram_info["free_gb"] = (total_mb - used_mb) / 1024
                except:
                    pass
        
        except Exception as e:
            print(f"  ⚠️  Could not get VRAM info: {e}")
        
        return vram_info