"""
Enhanced Benchmark Orchestrator with VRAM tracking and model reuse
"""

import asyncio
import aiohttp
import time
import json
import statistics
import gc
import psutil
import platform  # ADD THIS IMPORT
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
import subprocess
import types

class BenchmarkOrchestrator:
    def __init__(self, config: Dict, model_manager=None):
        self.config = config
        self.model_manager = model_manager
        self.prompts_file = Path(config.get('prompts_file', 'prompts.txt'))
        self.prompts = self._load_prompts()
        self.vram_baseline = {}  # Store baseline VRAM before tests
    
    def _load_prompts(self) -> List[str]:
        """Load prompts from prompts.txt file"""
        prompts = []
        
        if self.prompts_file.exists():
            with open(self.prompts_file, 'r', encoding='utf-8') as f:
                current_prompt = []
                for line in f:
                    line = line.strip()
                    if line.startswith('#') or not line:
                        if current_prompt:
                            prompts.append('\n'.join(current_prompt))
                            current_prompt = []
                    else:
                        current_prompt.append(line)
                
                if current_prompt:
                    prompts.append('\n'.join(current_prompt))
        
        # If no prompts file, use defaults
        if not prompts:
            prompts = [
                "Explain quantum computing in simple terms.",
                "Write a Python function to calculate Fibonacci sequence.",
                "What are the benefits of renewable energy?",
                "Create a marketing plan for a new smartphone.",
                "Generate a JSON object representing a user profile with name, email, and preferences."
            ]
        
        return prompts
    
    async def get_vram_baseline(self):
        """Get baseline VRAM before starting tests"""
        self.vram_baseline = await self._measure_vram_usage()
        return self.vram_baseline
    
    async def _measure_vram_usage(self) -> Dict:
        """Measure current VRAM usage"""
        vram_info = {}
        
        try:
            system = platform.system().lower()  # Now platform is defined
            if system == "linux":
                # Linux - try nvidia-smi
                cmd = ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    lines = result.stdout.strip().split('\n')
                    for i, line in enumerate(lines):
                        if line.strip():
                            used_mb, total_mb = map(float, line.split(','))
                            vram_info[f"gpu_{i}"] = {
                                "used_mb": used_mb,
                                "total_mb": total_mb,
                                "used_percent": (used_mb / total_mb) * 100 if total_mb > 0 else 0
                            }
            elif system == "windows":
                # Windows - limited VRAM info
                # Try wmic for basic GPU memory info
                try:
                    cmd = ["wmic", "path", "win32_VideoController", "get", "AdapterRAM", "/value"]
                    result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
                    if result.returncode == 0:
                        lines = result.stdout.strip().split('\n')
                        for line in lines:
                            if "AdapterRAM" in line and "=" in line:
                                vram_bytes = line.split('=')[1].strip()
                                if vram_bytes.isdigit():
                                    vram_mb = int(vram_bytes) / (1024 * 1024)
                                    vram_info["gpu_0"] = {
                                        "total_mb": vram_mb,
                                        "used_mb": 0,  # Can't get used VRAM easily on Windows
                                        "used_percent": 0
                                    }
                except:
                    pass
            elif system == "darwin":
                # macOS - unified memory
                mem = psutil.virtual_memory()
                vram_info["system"] = {
                    "used_mb": mem.used / (1024 * 1024),
                    "total_mb": mem.total / (1024 * 1024),
                    "used_percent": mem.percent
                }
        except Exception as e:
            print(f"  ⚠️  Could not measure VRAM: {e}")
        
        return vram_info
    
    async def test_engine(self, engine_name: str, engine_info: Dict, 
                         model_name: str, hardware_info: Dict) -> Dict:
        """Test a specific engine with a model"""
        
        test_methods = {
            "ollama": self._test_ollama,
            # "vllm": self._test_vllm,
            # "llama.cpp": self._test_llamacpp
        }
        
        if engine_name in test_methods:
            # Get VRAM before test
            vram_before = await self._measure_vram_usage()
            
            result = await test_methods[engine_name](engine_info, model_name, hardware_info)
            
            # Get VRAM after test
            vram_after = await self._measure_vram_usage()
            
            # Add VRAM info to result
            result["vram_before"] = vram_before
            result["vram_after"] = vram_after
            result["vram_delta"] = self._calculate_vram_delta(vram_before, vram_after)
            
            # Cleanup
            await self._cleanup_after_test(engine_name)
            
            return result
        else:
            return {
                "timestamp": datetime.now().isoformat(),
                "engine": engine_name,
                "model": model_name,
                "success": False,
                "error": f"No test method for engine {engine_name}",
                "hardware": hardware_info['cpu']['brand']
            }
    
    def _calculate_vram_delta(self, vram_before: Dict, vram_after: Dict) -> Dict:
        """Calculate VRAM usage delta"""
        delta = {}
        
        for key in vram_after:
            if key in vram_before:
                if isinstance(vram_after[key], dict) and isinstance(vram_before[key], dict):
                    if "used_mb" in vram_after[key] and "used_mb" in vram_before[key]:
                        delta[key] = {
                            "delta_mb": vram_after[key]["used_mb"] - vram_before[key]["used_mb"],
                            "before_mb": vram_before[key]["used_mb"],
                            "after_mb": vram_after[key]["used_mb"]
                        }
        
        return delta
    
    async def _cleanup_after_test(self, engine_name: str):
        """Cleanup after testing an engine"""
        print(f"    🧹 Cleaning up after {engine_name} test...")
        
        # Force garbage collection
        gc.collect()
        
        # Engine-specific cleanup
        if engine_name == "vllm":
            try:
                import vllm
                # Try to clear any caches
                gc.collect()
            except:
                pass
        
        # Clear any hanging HTTP sessions
        await asyncio.sleep(0.5)
    
    async def _test_ollama(self, engine_info: Dict, model_name: str, hardware_info: Dict) -> Dict:
        """Test Ollama engine with model reuse"""
        print(f"    📊 Testing Ollama with {model_name}...")
        
        # Check if model exists locally
        model_exists = False
        if self.model_manager:
            model_exists = self.model_manager._is_model_downloaded(model_name, "ollama")
        
        if not model_exists:
            print(f"      ⚠️  Model not found locally, will download")
        
        api_url = engine_info.get('api_url', 'http://localhost:11434')
        metrics = {
            "ttft_ms": [],
            "total_latency_ms": [],
            "tokens_per_sec": [],
            "prompts_tested": 0
        }
        
        successful_responses = 0
        
        for i, prompt in enumerate(self.prompts[:3]):  # Test first 3 prompts
            print(f"      Prompt {i+1}/{min(3, len(self.prompts))}...")
            
            try:
                async with aiohttp.ClientSession() as session:
                    # Prepare request
                    payload = {
                        "model": model_name,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": self.config['benchmark'].get('temperature', 0.1),
                            "num_predict": self.config['benchmark'].get('max_tokens', 512)
                        }
                    }
                    
                    # Measure response time
                    start_time = time.perf_counter()
                    
                    async with session.post(
                        f"{api_url}/api/generate",
                        json=payload,
                        timeout=self.config['benchmark'].get('timeout_seconds', 30)
                    ) as response:
                        
                        first_token_time = time.perf_counter()
                        response_data = await response.json()
                        end_time = time.perf_counter()
                        
                        if response.status == 200:
                            successful_responses += 1
                            
                            # Calculate metrics
                            total_time_ms = (end_time - start_time) * 1000
                            ttft_ms = (first_token_time - start_time) * 1000
                            
                            # Get token count
                            token_count = response_data.get('eval_count', 
                                                          len(response_data.get('response', '').split()))
                            
                            tokens_per_sec = (token_count / total_time_ms * 1000) if total_time_ms > 0 else 0
                            
                            metrics["ttft_ms"].append(ttft_ms)
                            metrics["total_latency_ms"].append(total_time_ms)
                            metrics["tokens_per_sec"].append(tokens_per_sec)
                            
                            print(f"        ✅ {total_time_ms:.0f}ms, {tokens_per_sec:.1f} tokens/sec")
                        else:
                            print(f"        ❌ HTTP {response.status}")
                            
            except Exception as e:
                print(f"        ❌ Error: {str(e)[:50]}")
        
        metrics["prompts_tested"] = successful_responses
        
        # Calculate averages
        result = {
            "timestamp": datetime.now().isoformat(),
            "engine": "ollama",
            "model": model_name,
            "model_exists": model_exists,
            "success": successful_responses > 0,
            "hardware": hardware_info['cpu']['brand'],
            "metrics": {
                "ttft_ms": statistics.mean(metrics["ttft_ms"]) if metrics["ttft_ms"] else 0,
                "total_latency_ms": statistics.mean(metrics["total_latency_ms"]) if metrics["total_latency_ms"] else 0,
                "tokens_per_sec": statistics.mean(metrics["tokens_per_sec"]) if metrics["tokens_per_sec"] else 0,
                "prompts_tested": metrics["prompts_tested"]
            }
        }
        
        return result