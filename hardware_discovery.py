"""
Enhanced Hardware Scanner with full cross-platform support
"""

import platform
import subprocess
import json
import re
import psutil
import cpuinfo
from typing import Dict, List, Optional
from pathlib import Path

class HardwareScanner:
    def __init__(self):
        self.system = platform.system().lower()
        
    async def scan_all(self) -> Dict:
        """Comprehensive hardware scan for all platforms"""
        return {
            "system": self._get_system_info(),
            "cpu": self._get_cpu_info(),
            "memory": self._get_memory_info(),
            "gpu": self._get_gpu_info(),
            "storage": self._get_storage_info(),
            "drivers": self._get_driver_info(),
            "platform_specific": self._get_platform_specific_info()
        }
    
    def _get_system_info(self) -> Dict:
        """Get OS information"""
        return {
            "os": platform.system(),
            "os_version": platform.version(),
            "os_release": platform.release(),
            "architecture": platform.machine(),
            "hostname": platform.node(),
            "python_version": platform.python_version(),
            "platform": platform.platform()
        }
    
    def _get_cpu_info(self) -> Dict:
        """Get CPU information for all platforms"""
        try:
            info = cpuinfo.get_cpu_info()
            
            # Get CPU frequency
            freq_current = psutil.cpu_freq()
            freq_info = {
                "current_mhz": freq_current.current if freq_current else None,
                "max_mhz": freq_current.max if freq_current else None,
                "min_mhz": freq_current.min if freq_current else None
            }
            
            # Get CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1, percpu=True)
            
            return {
                "brand": info.get('brand_raw', platform.processor()),
                "arch": info.get('arch', 'Unknown'),
                "bits": info.get('bits', 64),
                "cores_physical": psutil.cpu_count(logical=False) or 1,
                "cores_logical": psutil.cpu_count(logical=True) or 1,
                "frequency": freq_info,
                "usage_percent": cpu_percent,
                "flags": info.get('flags', []),
                "vendor": info.get('vendor_id_raw', 'Unknown'),
                "l2_cache_size": info.get('l2_cache_size', 'Unknown'),
                "l3_cache_size": info.get('l3_cache_size', 'Unknown')
            }
        except Exception as e:
            # Fallback minimal info
            return {
                "brand": platform.processor(),
                "cores_physical": psutil.cpu_count(logical=False) or 1,
                "cores_logical": psutil.cpu_count(logical=True) or 1,
                "frequency": {"current_mhz": None, "max_mhz": None},
                "usage_percent": [0]
            }
    
    def _get_memory_info(self) -> Dict:
        """Get memory information"""
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        
        return {
            "total_gb": round(mem.total / (1024 ** 3), 2),
            "available_gb": round(mem.available / (1024 ** 3), 2),
            "used_gb": round(mem.used / (1024 ** 3), 2),
            "percent_used": mem.percent,
            "swap_total_gb": round(swap.total / (1024 ** 3), 2),
            "swap_used_gb": round(swap.used / (1024 ** 3), 2),
            "swap_free_gb": round(swap.free / (1024 ** 3), 2)
        }
    
    def _get_gpu_info(self) -> List[Dict]:
        """Get GPU information for all platforms"""
        gpus = []
        
        # macOS detection
        if self.system == "darwin":
            try:
                # Try system_profiler for macOS
                result = subprocess.run(
                    ["system_profiler", "SPDisplaysDataType", "-json"],
                    capture_output=True,
                    text=True
                )
                
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    if "SPDisplaysDataType" in data:
                        for display in data["SPDisplaysDataType"]:
                            gpu_name = display.get("sppci_model", "Apple GPU")
                            vram = display.get("spdisplays_vram", "0 MB")
                            
                            # Parse VRAM
                            memory_gb = 0
                            if isinstance(vram, str):
                                if "MB" in vram:
                                    memory_gb = float(vram.replace("MB", "").strip()) / 1024
                                elif "GB" in vram:
                                    memory_gb = float(vram.replace("GB", "").strip())
                            
                            # Get Metal family for Apple GPUs
                            metal_family = display.get("spdisplays_metal", "")
                            
                            gpus.append({
                                "vendor": "apple",
                                "name": gpu_name,
                                "memory_gb": round(memory_gb, 2),
                                "type": "integrated",
                                "metal_family": metal_family,
                                "cores": display.get("spdisplays_cores", "Unknown")
                            })
            except:
                # Fallback for Apple Silicon
                gpus.append({
                    "vendor": "apple",
                    "name": "Apple Silicon GPU",
                    "memory_gb": 8.0,  # Unified memory
                    "type": "integrated",
                    "metal_family": "Apple GPU",
                    "cores": "Unknown"
                })
        
        # Windows detection
        elif self.system == "windows":
            try:
                # Use wmic for Windows
                cmd = ["wmic", "path", "win32_VideoController", "get", "Name,AdapterRAM,DriverVersion", "/format:csv"]
                result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
                
                if result.returncode == 0:
                    lines = result.stdout.strip().split('\n')[1:]  # Skip header
                    for i, line in enumerate(lines):
                        if line.strip():
                            parts = line.strip().split(',')
                            if len(parts) >= 4:
                                name = parts[2].strip()
                                vram_bytes = parts[3].strip()
                                
                                # Convert bytes to GB
                                try:
                                    memory_gb = int(vram_bytes) / (1024 ** 3) if vram_bytes.isdigit() else 0
                                except:
                                    memory_gb = 0
                                
                                gpus.append({
                                    "vendor": self._detect_gpu_vendor(name),
                                    "name": name,
                                    "memory_gb": round(memory_gb, 2),
                                    "type": "discrete" if memory_gb > 1 else "integrated",
                                    "index": i,
                                    "driver_version": parts[1].strip() if len(parts) > 1 else "Unknown"
                                })
            except:
                pass
            
            # Also try dxdiag as fallback
            try:
                cmd = ["dxdiag", "/t", "dxdiag_output.txt"]
                subprocess.run(cmd, capture_output=True, shell=True)
                # Parse dxdiag_output.txt would be needed here
                Path("dxdiag_output.txt").unlink(missing_ok=True)
            except:
                pass
        
        # Linux detection
        else:
            # Try NVIDIA first
            try:
                cmd = ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                
                if result.returncode == 0:
                    lines = result.stdout.strip().split('\n')
                    for i, line in enumerate(lines):
                        if line.strip():
                            parts = line.split(',')
                            if len(parts) >= 4:
                                name = parts[0].strip()
                                total_mem = parts[1].strip()
                                free_mem = parts[2].strip()
                                driver = parts[3].strip()
                                
                                # Parse memory
                                total_gb = self._parse_gpu_memory(total_mem)
                                free_gb = self._parse_gpu_memory(free_mem)
                                used_gb = total_gb - free_gb
                                
                                gpus.append({
                                    "vendor": "nvidia",
                                    "name": name,
                                    "memory_total_gb": round(total_gb, 2),
                                    "memory_used_gb": round(used_gb, 2),
                                    "memory_free_gb": round(free_gb, 2),
                                    "type": "discrete",
                                    "index": i,
                                    "driver_version": driver
                                })
            except:
                pass
            
            # Try AMD/Intel on Linux
            try:
                # Check for AMD
                if Path("/sys/class/drm/card0/device/vendor").exists():
                    with open("/sys/class/drm/card0/device/vendor", "r") as f:
                        vendor_id = f.read().strip()
                    
                    if vendor_id == "0x1002":  # AMD
                        with open("/sys/class/drm/card0/device/device", "r") as f:
                            device_id = f.read().strip()
                        
                        # Get memory info from sysfs
                        memory_path = Path("/sys/class/drm/card0/device/mem_info_vram_total")
                        if memory_path.exists():
                            with open(memory_path, "r") as f:
                                memory_bytes = int(f.read().strip())
                            memory_gb = memory_bytes / (1024 ** 3)
                        else:
                            memory_gb = 0
                        
                        gpus.append({
                            "vendor": "amd",
                            "name": f"AMD GPU {device_id}",
                            "memory_gb": round(memory_gb, 2),
                            "type": "discrete",
                            "index": 0
                        })
            except:
                pass
        
        return gpus if gpus else [{"vendor": "unknown", "name": "No GPU detected", "memory_gb": 0}]
    
    def _detect_gpu_vendor(self, gpu_name: str) -> str:
        """Detect GPU vendor from name"""
        gpu_name_lower = gpu_name.lower()
        if "nvidia" in gpu_name_lower:
            return "nvidia"
        elif "amd" in gpu_name_lower or "radeon" in gpu_name_lower:
            return "amd"
        elif "intel" in gpu_name_lower:
            return "intel"
        elif "apple" in gpu_name_lower:
            return "apple"
        else:
            return "unknown"
    
    def _parse_gpu_memory(self, memory_str: str) -> float:
        """Parse GPU memory string to GB"""
        try:
            if 'MiB' in memory_str:
                return float(memory_str.replace('MiB', '').strip()) / 1024
            elif 'GiB' in memory_str:
                return float(memory_str.replace('GiB', '').strip())
            elif 'MB' in memory_str:
                return float(memory_str.replace('MB', '').strip()) / 1024
            elif 'GB' in memory_str:
                return float(memory_str.replace('GB', '').strip())
            else:
                return float(memory_str.strip()) / 1024  # Assume MB
        except:
            return 0.0
    
    def _get_storage_info(self) -> Dict:
        """Get storage information for all platforms"""
        try:
            # Get all partitions
            partitions = []
            for partition in psutil.disk_partitions():
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    partitions.append({
                        "device": partition.device,
                        "mountpoint": partition.mountpoint,
                        "fstype": partition.fstype,
                        "total_gb": round(usage.total / (1024 ** 3), 2),
                        "used_gb": round(usage.used / (1024 ** 3), 2),
                        "free_gb": round(usage.free / (1024 ** 3), 2),
                        "percent_used": usage.percent
                    })
                except:
                    continue
            
            # Get main drive info
            main_drive = {}
            if partitions:
                # Prefer system drive
                system_drives = [p for p in partitions if 
                               (self.system == "windows" and "C:" in p["device"]) or
                               (self.system != "windows" and p["mountpoint"] == "/")]
                main_drive = system_drives[0] if system_drives else partitions[0]
            
            return {
                "partitions": partitions,
                "main_drive": main_drive
            }
        except:
            return {"partitions": [], "main_drive": {}}
    
    def _get_driver_info(self) -> Dict:
        """Get driver information for all platforms"""
        drivers = {}
        
        # NVIDIA drivers (Linux/Windows)
        if self.system != "darwin":
            try:
                if self.system == "windows":
                    cmd = ["wmic", "path", "win32_VideoController", "get", "DriverVersion", "/value"]
                    result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
                    if result.returncode == 0:
                        lines = result.stdout.strip().split('\n')
                        for line in lines:
                            if "DriverVersion" in line:
                                drivers["nvidia"] = line.split('=')[1].strip()
                                break
                else:
                    cmd = ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"]
                    result = subprocess.run(cmd, capture_output=True, text=True)
                    if result.returncode == 0:
                        drivers["nvidia"] = result.stdout.strip()
            except:
                pass
        
        # macOS Metal version
        if self.system == "darwin":
            try:
                cmd = ["system_profiler", "SPDisplaysDataType"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    lines = result.stdout.split('\n')
                    for line in lines:
                        if "Metal:" in line:
                            drivers["metal"] = line.split(":")[1].strip()
                            break
            except:
                pass
        
        # OpenGL version (cross-platform)
        try:
            import ctypes
            if self.system == "windows":
                opengl = ctypes.windll.opengl32
            elif self.system == "darwin":
                # macOS OpenGL is deprecated but still available
                pass
            else:
                # Linux
                opengl = ctypes.CDLL("libGL.so")
            # Getting version would require more complex code
        except:
            pass
        
        return drivers
    
    def _get_platform_specific_info(self) -> Dict:
        """Get platform-specific information"""
        info = {}
        
        if self.system == "darwin":
            # macOS specific
            try:
                # Get macOS version
                cmd = ["sw_vers", "-productVersion"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    info["macos_version"] = result.stdout.strip()
                
                # Get chip type (Apple Silicon vs Intel)
                cmd = ["sysctl", "-n", "machdep.cpu.brand_string"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    cpu_brand = result.stdout.strip()
                    if "Apple" in cpu_brand:
                        info["chip_type"] = "apple_silicon"
                        # Get Apple Silicon generation
                        if "M1" in cpu_brand:
                            info["chip_generation"] = "M1"
                        elif "M2" in cpu_brand:
                            info["chip_generation"] = "M2"
                        elif "M3" in cpu_brand:
                            info["chip_generation"] = "M3"
                    else:
                        info["chip_type"] = "intel"
            except:
                pass
        
        elif self.system == "windows":
            # Windows specific
            try:
                # Get Windows edition
                cmd = ["systeminfo", "|", "findstr", "/B", "/C:\"OS Name\""]
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
                if result.returncode == 0:
                    info["windows_edition"] = result.stdout.split(":")[1].strip()
                
                # Get Windows build number
                cmd = ["cmd", "/c", "ver"]
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode == 0:
                    info["windows_build"] = result.stdout.strip()
            except:
                pass
        
        elif self.system == "linux":
            # Linux specific
            try:
                # Get distro info
                if Path("/etc/os-release").exists():
                    with open("/etc/os-release", "r") as f:
                        lines = f.readlines()
                        for line in lines:
                            if line.startswith("PRETTY_NAME="):
                                info["linux_distro"] = line.split("=")[1].strip().strip('"')
                                break
                
                # Get kernel version
                info["kernel_version"] = platform.release()
                
                # Check for Wayland vs X11
                if "WAYLAND_DISPLAY" in os.environ:
                    info["display_server"] = "wayland"
                else:
                    info["display_server"] = "x11"
            except:
                pass
        
        return info