#!/usr/bin/env python3
"""
Enhanced ELITS Main Controller - Cross-platform with resource management
"""

import asyncio
import json
import yaml
import sys
import argparse
import gc
import signal
import psutil
import platform 
from pathlib import Path
from datetime import datetime
import subprocess

class ELITS:
    def __init__(self, config_path="config.yaml"):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.results = []
        self.engine_manager = None
        self.hardware_info = None
        
    def _load_config(self):
        """Load configuration from YAML file"""
        if not self.config_path.exists():
            return self._create_default_config()
        
        with open(self.config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _create_default_config(self):
        """Create default configuration for all platforms"""
        config = {
            "hardware_scan": {
                "enabled": True,
                "generate_report": True
            },
            "engines": [
                {
                    "name": "ollama",
                    "enabled": True,
                    "port": 11434,
                    "models": ["qwen2.5:7b", "llama3.1:8b"]
                },
                {
                    "name": "vllm",
                    "enabled": True,  # Enable with CPU fallback
                    "port": 8000,
                    "models": ["Qwen/Qwen2.5-7B-Instruct"]
                },
                {
                    "name": "llama.cpp",
                    "enabled": True,
                    "port": 8080,
                    "models": ["qwen2.5-7b-q4_0.gguf"]
                }
            ],
            "benchmark": {
                "iterations": 3,
                "timeout_seconds": 30,
                "max_tokens": 512,
                "temperature": 0.1,
                "model_pull_timeout_seconds": 300
            },
            "prompts_file": "prompts.txt",
            "output_dir": "results",
            "model_cache": {
                "enabled": True,
                "cleanup_after_tests": True
            }
        }
        
        with open(self.config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        
        return config
    
    async def run_hardware_scan(self):
        """Run hardware discovery"""
        print("\n🔍 Scanning Hardware...")
        
        try:
            from hardware_discovery import HardwareScanner
            
            scanner = HardwareScanner()
            hardware_info = await scanner.scan_all()
            
            # Save hardware report
            report_dir = Path("reports")
            report_dir.mkdir(exist_ok=True)
            
            report_file = report_dir / f"hardware_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(report_file, 'w') as f:
                json.dump(hardware_info, f, indent=2, default=str)
            
            print(f"✅ Hardware scan complete. Report saved to {report_file}")
            
            # Print summary
            print(f"\n📊 Hardware Summary:")
            print(f"  OS: {hardware_info['system']['os']} {hardware_info['system'].get('os_version', '')}")
            print(f"  CPU: {hardware_info['cpu']['brand']}")
            print(f"  Cores: {hardware_info['cpu']['cores_physical']}P/{hardware_info['cpu']['cores_logical']}L")
            print(f"  Memory: {hardware_info['memory']['total_gb']:.1f} GB")
            print(f"  GPU: {len(hardware_info['gpu'])} detected")
            if hardware_info['gpu']:
                for gpu in hardware_info['gpu']:
                    print(f"    - {gpu['name']} ({gpu.get('memory_gb', 'N/A')} GB)")
            
            self.hardware_info = hardware_info
            return hardware_info
            
        except Exception as e:
            print(f"❌ Hardware scan failed: {e}")
            return None
    
    async def setup_engines(self, hardware_info):
        """Setup and configure inference engines"""
        print("\n🔧 Setting up Inference Engines...")
        
        from engine_manager import EngineManager
        self.engine_manager = EngineManager(self.config)
        
        engine_status = {}
        
        for engine_config in self.config['engines']:
            if not engine_config.get('enabled', True):
                print(f"⏭️  Skipping {engine_config['name']} (disabled)")
                continue
                
            engine_name = engine_config['name']
            print(f"\n⚙️  Setting up {engine_name}...")
            
            try:
                status = await self.engine_manager.setup_engine(engine_name, engine_config, hardware_info)
                engine_status[engine_name] = status
                
                if status.get('status') == 'ready':
                    print(f"✅ {engine_name} ready on port {status.get('port', 'N/A')}")
                else:
                    print(f"⚠️  {engine_name} setup incomplete: {status.get('message', 'Unknown error')}")
                    
            except Exception as e:
                print(f"❌ Failed to setup {engine_name}: {e}")
                engine_status[engine_name] = {'status': 'failed', 'error': str(e)}
        
        return engine_status
    
    async def run_benchmarks(self, hardware_info, engine_status):
        """Run benchmarks on all configured engines"""
        print("\n🚀 Running Benchmarks...")
        
        from benchmark_orchestrator import BenchmarkOrchestrator
        
        # Filter to only ready engines
        ready_engines = {name: status for name, status in engine_status.items() 
                        if status.get('status') == 'ready'}
        
        if not ready_engines:
            print("❌ No engines are ready for benchmarking")
            return []
        
        benchmarker = BenchmarkOrchestrator(self.config, self.engine_manager)
        
        # Get VRAM baseline
        print("  📊 Measuring baseline VRAM...")
        vram_baseline = await benchmarker.get_vram_baseline()
        
        all_results = []
        
        for engine_name, engine_info in ready_engines.items():
            print(f"\n🤖 Testing {engine_name}...")
            
            # Get engine config
            engine_config = next((e for e in self.config['engines'] 
                                if e['name'] == engine_name), {})
            
            # Test each model for this engine
            for model_name in engine_config.get('models', []):
                print(f"  📦 Model: {model_name}")
                
                try:
                    # Run garbage collection before test
                    gc.collect()
                    
                    result = await benchmarker.test_engine(
                        engine_name=engine_name,
                        engine_info=engine_info,
                        model_name=model_name,
                        hardware_info=hardware_info
                    )
                    
                    all_results.append(result)
                    
                    # Print results with VRAM info
                    if result.get('success'):
                        metrics = result.get('metrics', {})
                        print(f"    ✅ TTFT: {metrics.get('ttft_ms', 'N/A')}ms")
                        print(f"    ✅ TPS: {metrics.get('tokens_per_sec', 'N/A'):.1f}")
                        print(f"    ✅ Latency: {metrics.get('total_latency_ms', 'N/A')}ms")
                        
                        # Print VRAM delta if available
                        if 'vram_delta' in result:
                            for gpu_key, delta in result['vram_delta'].items():
                                if 'delta_mb' in delta:
                                    print(f"    📊 VRAM Δ: {delta['delta_mb']:.1f} MB")
                    else:
                        print(f"    ❌ Failed: {result.get('error', 'Unknown error')}")
                        
                except Exception as e:
                    print(f"    ❌ Benchmark failed: {e}")
        
        return all_results
    
    async def cleanup_engines(self):
        """Cleanup all engine processes and resources"""
        print("\n🧹 Cleaning up engines...")
        
        if self.engine_manager:
            # Cleanup each engine
            for engine_config in self.config['engines']:
                if engine_config.get('enabled', True):
                    await self.engine_manager.cleanup_engine(engine_config['name'])
        
        # Force garbage collection
        gc.collect()
        print("✅ Cleanup complete")
    
    async def generate_reports(self, hardware_info, engine_status, benchmark_results):
        """Generate comprehensive reports"""
        print("\n📊 Generating Reports...")
        
        output_dir = Path(self.config.get('output_dir', 'results'))
        output_dir.mkdir(exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_dir = output_dir / timestamp
        report_dir.mkdir(exist_ok=True)
        
        # Save all data
        with open(report_dir / 'hardware.json', 'w') as f:
            json.dump(hardware_info, f, indent=2, default=str)
        
        with open(report_dir / 'engines.json', 'w') as f:
            json.dump(engine_status, f, indent=2, default=str)
        
        if benchmark_results:
            with open(report_dir / 'benchmarks.json', 'w') as f:
                json.dump(benchmark_results, f, indent=2, default=str)
            
            # Create CSV summary
            import pandas as pd
            
            df_data = []
            for result in benchmark_results:
                if result.get('success'):
                    row = {
                        'timestamp': result.get('timestamp'),
                        'engine': result.get('engine'),
                        'model': result.get('model'),
                        'model_exists': result.get('model_exists', True),
                        'ttft_ms': result.get('metrics', {}).get('ttft_ms'),
                        'tokens_per_sec': result.get('metrics', {}).get('tokens_per_sec'),
                        'total_latency_ms': result.get('metrics', {}).get('total_latency_ms'),
                        'prompts_tested': result.get('metrics', {}).get('prompts_tested', 0)
                    }
                    
                    # Add VRAM delta if available
                    if 'vram_delta' in result:
                        for gpu_key, delta in result['vram_delta'].items():
                            row[f'vram_delta_{gpu_key}_mb'] = delta.get('delta_mb')
                    
                    df_data.append(row)
            
            if df_data:
                df = pd.DataFrame(df_data)
                df.to_csv(report_dir / 'summary.csv', index=False)
                print(f"✅ CSV summary saved: {report_dir / 'summary.csv'}")
        
        # Generate markdown report
        self._generate_markdown_report(report_dir, hardware_info, engine_status, benchmark_results)
        
        print(f"\n🎉 All reports saved to: {report_dir}")
        
        return report_dir
    
    def _generate_markdown_report(self, report_dir, hardware_info, engine_status, benchmark_results):
        """Generate markdown report"""
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        markdown = f"""# ELITS Benchmark Report
Generated: {timestamp}

## System Information

### Platform
- **OS**: {hardware_info['system']['os']} {hardware_info['system'].get('os_version', '')}
- **Architecture**: {hardware_info['system']['architecture']}
- **Hostname**: {hardware_info['system']['hostname']}
- **Python**: {hardware_info['system']['python_version']}

### CPU
- **Model**: {hardware_info['cpu']['brand']}
- **Cores**: {hardware_info['cpu']['cores_physical']} physical, {hardware_info['cpu']['cores_logical']} logical
- **Frequency**: {hardware_info['cpu']['frequency'].get('current_mhz', 'N/A')} MHz

### Memory
- **Total**: {hardware_info['memory']['total_gb']:.1f} GB
- **Available**: {hardware_info['memory']['available_gb']:.1f} GB
- **Used**: {hardware_info['memory']['used_gb']:.1f} GB ({hardware_info['memory']['percent_used']:.1f}%)

### GPU
"""
        
        if hardware_info['gpu']:
            for i, gpu in enumerate(hardware_info['gpu']):
                memory = gpu.get('memory_gb', gpu.get('memory_total_gb', 'N/A'))
                markdown += f"- **GPU {i+1}**: {gpu['name']} ({memory} GB)\n"
        else:
            markdown += "- No dedicated GPU detected\n"
        
        markdown += f"""
## Engine Status
"""
        
        for engine_name, status in engine_status.items():
            markdown += f"### {engine_name}\n"
            markdown += f"- **Status**: {status.get('status', 'unknown')}\n"
            if 'port' in status:
                markdown += f"- **Port**: {status['port']}\n"
            if 'message' in status:
                markdown += f"- **Message**: {status['message']}\n"
            
            # Add model status
            if 'models_status' in status:
                markdown += "- **Models**:\n"
                for model, model_status in status['models_status'].items():
                    markdown += f"  - {model}: {model_status}\n"
            
            markdown += "\n"
        
        if benchmark_results:
            markdown += """## Benchmark Results

| Engine | Model | TTFT (ms) | TPS | Latency (ms) | VRAM Δ (MB) | Model Exists |
|--------|-------|-----------|-----|--------------|-------------|--------------|
"""
            
            for result in benchmark_results:
                if result.get('success'):
                    metrics = result.get('metrics', {})
                    
                    # Get VRAM delta
                    vram_delta = "N/A"
                    if 'vram_delta' in result:
                        for delta in result['vram_delta'].values():
                            if 'delta_mb' in delta:
                                vram_delta = f"{delta['delta_mb']:.1f}"
                                break
                    
                    markdown += f"| {result['engine']} | {result['model']} | "
                    markdown += f"{metrics.get('ttft_ms', 'N/A'):.1f} | "
                    markdown += f"{metrics.get('tokens_per_sec', 'N/A'):.1f} | "
                    markdown += f"{metrics.get('total_latency_ms', 'N/A'):.1f} | "
                    markdown += f"{vram_delta} | "
                    markdown += f"{'✅' if result.get('model_exists', True) else '❌'} |\n"
        
        with open(report_dir / 'report.md', 'w') as f:
            f.write(markdown)
    
    async def run(self):
        """Run complete testing pipeline with proper lifecycle management"""
        print("=" * 60)
        print("🚀 ELITS - Enterprise LLM Inference Testing Suite")
        print(f"📋 Platform: {platform.system()} {platform.release()}")
        print("=" * 60)
        
        try:
            # Step 1: Hardware Discovery
            hardware_info = await self.run_hardware_scan()
            if not hardware_info:
                print("❌ Cannot proceed without hardware information")
                return
            
            # Step 2: Engine Setup
            engine_status = await self.setup_engines(hardware_info)
            
            # Step 3: Run Benchmarks
            benchmark_results = await self.run_benchmarks(hardware_info, engine_status)
            
            # Step 4: Generate Reports
            if benchmark_results:
                await self.generate_reports(hardware_info, engine_status, benchmark_results)
            
            # Step 5: Cleanup
            if self.config.get('model_cache', {}).get('cleanup_after_tests', True):
                await self.cleanup_engines()
            
            # Summary
            print("\n" + "=" * 60)
            print("🎉 ELITS Testing Complete!")
            print("=" * 60)
            
            if benchmark_results:
                print(f"\n📊 Results Summary:")
                for result in benchmark_results:
                    if result.get('success'):
                        print(f"  {result['engine']} + {result['model']}:")
                        print(f"    TTFT: {result['metrics'].get('ttft_ms', 'N/A'):.1f}ms")
                        print(f"    TPS: {result['metrics'].get('tokens_per_sec', 'N/A'):.1f}")
                        if 'vram_delta' in result:
                            for gpu_key, delta in result['vram_delta'].items():
                                if 'delta_mb' in delta:
                                    print(f"    VRAM Δ: {delta['delta_mb']:.1f} MB")
            else:
                print("\n⚠️  No benchmark results collected")
                
        except KeyboardInterrupt:
            print("\n\n⚠️  Interrupted by user")
            await self.cleanup_engines()
        except Exception as e:
            print(f"\n❌ Unexpected error: {e}")
            await self.cleanup_engines()
            raise

async def main():
    parser = argparse.ArgumentParser(description="ELITS - LLM Inference Testing Suite")
    parser.add_argument("--config", default="config.yaml", help="Configuration file")
    parser.add_argument("--quick", action="store_true", help="Quick test mode")
    parser.add_argument("--no-cleanup", action="store_true", help="Don't cleanup after tests")
    
    args = parser.parse_args()
    
    elits = ELITS(args.config)
    await elits.run()

if __name__ == "__main__":
    import platform
    asyncio.run(main())