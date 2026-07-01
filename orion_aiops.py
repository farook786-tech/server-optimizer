#!/usr/bin/env python3
"""
Orion-AIOps Platform - Complete Implementation with Dependency Handling
"""

import sys
import subprocess
import importlib
import os

# ============================================================
# DEPENDENCY CHECK AND INSTALLATION
# ============================================================

def check_and_install_dependencies():
    """Check and install required dependencies"""
    required_packages = {
        'fastapi': 'fastapi',
        'uvicorn': 'uvicorn',
        'websockets': 'websockets',
        'tensorflow': 'tensorflow',
        'numpy': 'numpy',
        'pandas': 'pandas',
        'plotly': 'plotly',
        'streamlit': 'streamlit',
        'requests': 'requests',
        'aiohttp': 'aiohttp',
        'websocket': 'websocket-client',
        'pydantic': 'pydantic',
        'multipart': 'python-multipart'
    }
    
    missing_packages = []
    
    for import_name, package_name in required_packages.items():
        try:
            importlib.import_module(import_name if import_name != 'websocket' else 'websocket')
        except ImportError:
            missing_packages.append(package_name)
    
    if missing_packages:
        print(f"Installing missing packages: {', '.join(missing_packages)}")
        try:
            # Try using uv first
            subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--upgrade', 'pip'])
            subprocess.check_call([sys.executable, '-m', 'pip', 'install'] + missing_packages)
        except Exception as e:
            print(f"Error installing packages: {e}")
            print("Please install manually:")
            print(f"pip install {' '.join(missing_packages)}")
            return False
    
    return True

# Check dependencies before importing
if not check_and_install_dependencies():
    sys.exit(1)

# Now import all packages
import asyncio
import json
import logging
import random
import time
import threading
import pickle
import numpy as np
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout, Input
from tensorflow.keras.optimizers import Adam
from tensorflow.keras.callbacks import EarlyStopping
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from collections import deque
import requests
import aiohttp
import uvicorn
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from contextlib import asynccontextmanager
import websocket
from threading import Thread
import warnings
warnings.filterwarnings('ignore')

# ============================================================
# LOGGING CONFIGURATION
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================
# DATA MODELS
# ============================================================

class MetricPoint(BaseModel):
    timestamp: float
    cpu_load: float
    memory_usage: float
    disk_io: float
    network_bandwidth: float
    active_pids: List[int]
    process_signatures: Dict[str, Dict[str, float]]

class RemediationAction(BaseModel):
    action: str
    target: str
    parameters: Optional[Dict[str, Any]] = {}

# ============================================================
# LAYER A: TELEMETRY ENGINE
# ============================================================

class TelemetryEngine:
    """Core telemetry collection and management engine"""
    
    def __init__(self):
        self.metrics_history: List[MetricPoint] = []
        self.active_websockets: List[WebSocket] = []
        self.is_running = False
        self.collection_interval = 5
        self.max_history = 1000
        
        self.mock_processes = {
            'nginx': {'cpu': 0.02, 'memory': 0.03, 'pid': 1001},
            'postgres': {'cpu': 0.15, 'memory': 0.25, 'pid': 1002},
            'redis': {'cpu': 0.05, 'memory': 0.08, 'pid': 1003},
            'app_server': {'cpu': 0.35, 'memory': 0.40, 'pid': 1004},
            'worker': {'cpu': 0.20, 'memory': 0.15, 'pid': 1005},
        }
        
    def generate_metric(self) -> MetricPoint:
        """Generate realistic synthetic metric"""
        base_cpu = random.uniform(30, 70)
        base_memory = random.uniform(40, 80)
        base_disk = random.uniform(20, 60)
        base_network = random.uniform(10, 50)
        
        if random.random() < 0.05:
            base_cpu += random.uniform(20, 40)
            base_memory += random.uniform(10, 30)
        
        if random.random() < 0.03 and len(self.metrics_history) > 10:
            last_memory = self.metrics_history[-1].memory_usage
            base_memory = min(100, last_memory + random.uniform(0.5, 2.0))
        
        active_pids = []
        process_signatures = {}
        
        for proc_name, proc_info in self.mock_processes.items():
            if random.random() < 0.9:
                pid = proc_info['pid'] + random.randint(0, 10)
                active_pids.append(pid)
                process_signatures[str(pid)] = {
                    'name': proc_name,
                    'cpu_usage': proc_info['cpu'] * (1 + random.uniform(-0.2, 0.2)),
                    'memory_usage': proc_info['memory'] * (1 + random.uniform(-0.1, 0.1))
                }
        
        return MetricPoint(
            timestamp=time.time(),
            cpu_load=min(100, max(0, base_cpu)),
            memory_usage=min(100, max(0, base_memory)),
            disk_io=min(100, max(0, base_disk)),
            network_bandwidth=min(100, max(0, base_network)),
            active_pids=active_pids,
            process_signatures=process_signatures
        )
    
    async def collect_metrics(self):
        """Continuous metric collection"""
        self.is_running = True
        while self.is_running:
            try:
                metric = self.generate_metric()
                self.metrics_history.append(metric)
                if len(self.metrics_history) > self.max_history:
                    self.metrics_history = self.metrics_history[-self.max_history:]
                await self.broadcast_metric(metric)
                await asyncio.sleep(self.collection_interval)
            except Exception as e:
                logger.error(f"Error collecting metrics: {e}")
                await asyncio.sleep(1)
    
    async def broadcast_metric(self, metric: MetricPoint):
        """Broadcast to WebSocket clients"""
        if not self.active_websockets:
            return
        
        message = json.dumps({
            'type': 'metric_update',
            'data': metric.dict()
        })
        
        disconnected = []
        for websocket in self.active_websockets:
            try:
                await websocket.send_text(message)
            except WebSocketDisconnect:
                disconnected.append(websocket)
            except Exception as e:
                logger.error(f"Error broadcasting: {e}")
                disconnected.append(websocket)
        
        for ws in disconnected:
            if ws in self.active_websockets:
                self.active_websockets.remove(ws)
    
    def get_latest_metrics(self, limit: int = 60) -> List[Dict[str, Any]]:
        return [m.dict() for m in self.metrics_history[-limit:]]
    
    def execute_remediation(self, action: RemediationAction) -> Dict[str, Any]:
        logger.info(f"Executing remediation: {action.action} on {action.target}")
        
        result = {
            'success': True,
            'action': action.action,
            'target': action.target,
            'timestamp': time.time(),
            'status': 'completed'
        }
        
        if action.action == 'kill_process':
            result['message'] = f"Process {action.target} terminated"
            result['pid_terminated'] = int(action.target) if action.target.isdigit() else None
        elif action.action == 'clear_cache':
            result['message'] = "Cache cleared"
            result['cache_cleared_mb'] = random.randint(100, 500)
        elif action.action == 'scale_container':
            replicas = action.parameters.get('replicas', 2)
            result['message'] = f"Container scaled to {replicas} replicas"
            result['new_replicas'] = replicas
        else:
            result['success'] = False
            result['message'] = f"Unknown action: {action.action}"
        
        return result

# ============================================================
# LAYER B: PREDICTIVE ENGINE (with model fallback)
# ============================================================

class TimeSeriesPredictor:
    """LSTM time series predictor with fallback"""
    
    def __init__(self, model_path: str = "models/lstm_model.h5", 
                 scaler_path: str = "models/scaler.pkl"):
        self.model_path = model_path
        self.scaler_path = scaler_path
        self.model = None
        self.scaler = None
        self.sequence_length = 60
        self.prediction_horizon = 180
        self.is_training = False
        
        os.makedirs(os.path.dirname(model_path), exist_ok=True)
        
        try:
            if os.path.exists(model_path) and os.path.exists(scaler_path):
                self.load_model()
            else:
                self.create_and_train_model()
        except Exception as e:
            logger.warning(f"Model initialization failed: {e}. Using fallback.")
            self.model = None
    
    def create_model(self, input_shape: Tuple[int, int]) -> Sequential:
        """Create LSTM model with Input layer"""
        model = Sequential([
            Input(shape=input_shape),
            LSTM(64, return_sequences=True),
            Dropout(0.2),
            LSTM(32, return_sequences=False),
            Dropout(0.2),
            Dense(16, activation='relu'),
            Dense(4, activation='linear')
        ])
        
        model.compile(
            optimizer=Adam(learning_rate=0.001),
            loss='mse',
            metrics=['mae']
        )
        
        return model
    
    def generate_synthetic_data(self, n_samples: int = 5000) -> np.ndarray:
        """Generate synthetic training data"""
        logger.info(f"Generating {n_samples} synthetic samples")
        
        samples = []
        for _ in range(n_samples):
            base_cpu = np.random.normal(45, 15)
            base_memory = np.random.normal(55, 20)
            base_disk = np.random.normal(30, 10)
            base_network = np.random.normal(25, 12)
            
            if np.random.random() < 0.3:
                base_memory += np.random.normal(10, 5)
            if np.random.random() < 0.2:
                base_cpu += np.random.normal(25, 10)
            
            samples.append([
                np.clip(base_cpu, 0, 100),
                np.clip(base_memory, 0, 100),
                np.clip(base_disk, 0, 100),
                np.clip(base_network, 0, 100)
            ])
        
        return np.array(samples)
    
    def prepare_sequences(self, data: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Prepare sequences for training"""
        X, y = [], []
        for i in range(len(data) - self.sequence_length - self.prediction_horizon):
            X.append(data[i:i + self.sequence_length])
            future = data[i + self.sequence_length:i + self.sequence_length + self.prediction_horizon]
            y.append(np.mean(future, axis=0))
        return np.array(X), np.array(y)
    
    def create_and_train_model(self):
        """Create and train model"""
        if self.is_training:
            return
        
        self.is_training = True
        logger.info("Training LSTM model...")
        
        try:
            data = self.generate_synthetic_data(5000)
            
            self.scaler = {
                'min': np.min(data, axis=0),
                'max': np.max(data, axis=0),
                'range': np.max(data, axis=0) - np.min(data, axis=0)
            }
            
            scaled_data = (data - self.scaler['min']) / (self.scaler['range'] + 1e-8)
            X, y = self.prepare_sequences(scaled_data)
            
            if len(X) == 0:
                logger.error("Insufficient data for training")
                self.is_training = False
                return
            
            split = int(0.8 * len(X))
            X_train, X_val = X[:split], X[split:]
            y_train, y_val = y[:split], y[split:]
            
            self.model = self.create_model((self.sequence_length, 4))
            
            early_stopping = EarlyStopping(
                monitor='val_loss',
                patience=10,
                restore_best_weights=True
            )
            
            self.model.fit(
                X_train, y_train,
                validation_data=(X_val, y_val),
                epochs=30,
                batch_size=32,
                callbacks=[early_stopping],
                verbose=0
            )
            
            self.save_model()
            logger.info("Model training completed successfully")
            
        except Exception as e:
            logger.error(f"Training error: {e}")
            self.model = None
        finally:
            self.is_training = False
    
    def save_model(self):
        if self.model:
            try:
                self.model.save(self.model_path)
                with open(self.scaler_path, 'wb') as f:
                    pickle.dump(self.scaler, f)
                logger.info(f"Model saved")
            except Exception as e:
                logger.error(f"Save error: {e}")
    
    def load_model(self):
        try:
            self.model = tf.keras.models.load_model(self.model_path)
            with open(self.scaler_path, 'rb') as f:
                self.scaler = pickle.load(f)
            logger.info("Model loaded successfully")
        except Exception as e:
            logger.error(f"Load error: {e}")
            raise
    
    def predict_bottleneck_probability(self, metrics_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Predict bottleneck probability"""
        try:
            if len(metrics_list) < self.sequence_length:
                return {
                    'status': 'insufficient_data',
                    'needs_more_samples': self.sequence_length - len(metrics_list),
                    'bottleneck_probability': 0.0,
                    'predicted_metrics': None
                }
            
            if self.model is None:
                # Fallback: heuristic-based prediction
                return self._heuristic_prediction(metrics_list)
            
            # Prepare input
            features = []
            for metric in metrics_list[-self.sequence_length:]:
                features.append([
                    metric.get('cpu_load', 0),
                    metric.get('memory_usage', 0),
                    metric.get('disk_io', 0),
                    metric.get('network_bandwidth', 0)
                ])
            
            input_data = np.array(features)
            scaled_input = (input_data - self.scaler['min']) / (self.scaler['range'] + 1e-8)
            scaled_input = scaled_input.reshape(1, self.sequence_length, 4)
            
            # Predict
            prediction = self.model.predict(scaled_input, verbose=0)
            unscaled_prediction = prediction * (self.scaler['range'] + 1e-8) + self.scaler['min']
            
            predicted_cpu = unscaled_prediction[0][0]
            predicted_memory = unscaled_prediction[0][1]
            predicted_disk = unscaled_prediction[0][2]
            
            # Calculate probability
            cpu_threshold = 85
            memory_threshold = 85
            disk_threshold = 80
            
            bottleneck_probability = 0.0
            if predicted_cpu > cpu_threshold:
                bottleneck_probability += 0.4 * (predicted_cpu - cpu_threshold) / (100 - cpu_threshold)
            if predicted_memory > memory_threshold:
                bottleneck_probability += 0.4 * (predicted_memory - memory_threshold) / (100 - memory_threshold)
            if predicted_disk > disk_threshold:
                bottleneck_probability += 0.2 * (predicted_disk - disk_threshold) / (100 - disk_threshold)
            
            bottleneck_probability = min(1.0, max(0.0, bottleneck_probability))
            
            return {
                'status': 'success',
                'bottleneck_probability': float(bottleneck_probability),
                'predicted_metrics': {
                    'cpu_load': float(predicted_cpu),
                    'memory_usage': float(predicted_memory),
                    'disk_io': float(predicted_disk),
                    'network_bandwidth': float(unscaled_prediction[0][3])
                },
                'anomaly_detected': bottleneck_probability > 0.6
            }
            
        except Exception as e:
            logger.error(f"Prediction error: {e}")
            return self._heuristic_prediction(metrics_list)
    
    def _heuristic_prediction(self, metrics_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Fallback heuristic prediction"""
        if len(metrics_list) < 10:
            return {
                'status': 'insufficient_data',
                'bottleneck_probability': 0.0,
                'predicted_metrics': None,
                'anomaly_detected': False
            }
        
        recent = metrics_list[-10:]
        cpu_avg = np.mean([m['cpu_load'] for m in recent])
        memory_avg = np.mean([m['memory_usage'] for m in recent])
        disk_avg = np.mean([m['disk_io'] for m in recent])
        
        cpu_trend = (recent[-1]['cpu_load'] - recent[0]['cpu_load']) / 100
        memory_trend = (recent[-1]['memory_usage'] - recent[0]['memory_usage']) / 100
        
        prob = (cpu_avg / 100) * 0.4 + (memory_avg / 100) * 0.4 + (disk_avg / 100) * 0.2
        prob += max(0, cpu_trend) * 0.2 + max(0, memory_trend) * 0.2
        prob = min(1.0, prob)
        
        return {
            'status': 'heuristic',
            'bottleneck_probability': float(prob),
            'predicted_metrics': {
                'cpu_load': float(cpu_avg + cpu_trend * 20),
                'memory_usage': float(memory_avg + memory_trend * 20),
                'disk_io': float(disk_avg),
                'network_bandwidth': float(np.mean([m['network_bandwidth'] for m in recent]))
            },
            'anomaly_detected': prob > 0.6
        }

# ============================================================
# LAYER C: MULTI-AGENT ORCHESTRATION
# ============================================================

class Agent:
    """Base agent class"""
    
    def __init__(self, name: str, role: str, goal: str):
        self.name = name
        self.role = role
        self.goal = goal
        self.reasoning_chain = []
    
    def log_reasoning(self, thought: str, observation: str, action: str):
        step = {
            'timestamp': time.time(),
            'agent': self.name,
            'role': self.role,
            'thought': thought,
            'observation': observation,
            'action': action
        }
        self.reasoning_chain.append(step)
        return step

class TelemetryAnalystAgent(Agent):
    def __init__(self):
        super().__init__(
            name="TelemetryAnalyst",
            role="Infrastructure Telemetry Analyst",
            goal="Monitor and analyze real-time metrics"
        )
        self.anomaly_threshold = 0.6
    
    def analyze_metrics(self, metrics: List[Dict[str, Any]], 
                       prediction: Dict[str, Any]) -> Dict[str, Any]:
        anomalies = []
        recent_metrics = metrics[-10:] if len(metrics) >= 10 else metrics
        
        # Memory leak detection
        memory_values = [m['memory_usage'] for m in recent_metrics]
        if len(memory_values) >= 5:
            gradient = (memory_values[-1] - memory_values[0]) / len(memory_values)
            if gradient > 0.5:
                anomalies.append({
                    'type': 'memory_leak_pattern',
                    'gradient': gradient,
                    'severity': 'high' if gradient > 1.0 else 'medium'
                })
        
        # CPU spike detection
        cpu_values = [m['cpu_load'] for m in recent_metrics]
        if len(cpu_values) >= 5:
            if max(cpu_values) - min(cpu_values) > 30:
                anomalies.append({
                    'type': 'cpu_spike',
                    'max_cpu': max(cpu_values),
                    'severity': 'high' if max(cpu_values) > 80 else 'medium'
                })
        
        # Prediction-based anomaly
        bottleneck_prob = prediction.get('bottleneck_probability', 0)
        if bottleneck_prob > self.anomaly_threshold:
            anomalies.append({
                'type': 'predicted_bottleneck',
                'probability': bottleneck_prob,
                'severity': 'critical' if bottleneck_prob > 0.8 else 'high'
            })
        
        return {
            'status': 'healthy' if not anomalies else 'anomaly_detected',
            'anomalies': anomalies,
            'severity': max([a.get('severity', 'low') for a in anomalies], default='low'),
            'recommendation': self.generate_recommendation(anomalies)
        }
    
    def generate_recommendation(self, anomalies: List[Dict[str, Any]]) -> str:
        if not anomalies:
            return "System appears healthy"
        
        recommendations = []
        for anomaly in anomalies:
            if anomaly['type'] == 'memory_leak_pattern':
                recommendations.append("Investigate memory leak")
            elif anomaly['type'] == 'cpu_spike':
                recommendations.append("Check CPU-intensive operations")
            elif anomaly['type'] == 'predicted_bottleneck':
                recommendations.append("Prepare for potential bottleneck")
        
        return "; ".join(recommendations)

class SRERemediationAgent(Agent):
    def __init__(self, telemetry_endpoint: str = "http://localhost:8000"):
        super().__init__(
            name="SRERemediation",
            role="Site Reliability Engineer",
            goal="Execute automated remediation"
        )
        self.telemetry_endpoint = telemetry_endpoint
        self.remediation_history = []
    
    def evaluate_severity(self, diagnosis: Dict[str, Any]) -> Dict[str, Any]:
        anomalies = diagnosis.get('anomalies', [])
        remediation_actions = []
        
        for anomaly in anomalies:
            if anomaly['type'] == 'memory_leak_pattern':
                remediation_actions.append({
                    'priority': 1,
                    'action': 'kill_process',
                    'target': 'suspected_leaking_process',
                    'parameters': {'force': True}
                })
            elif anomaly['type'] == 'cpu_spike' and anomaly.get('max_cpu', 0) > 80:
                remediation_actions.append({
                    'priority': 2,
                    'action': 'scale_container',
                    'target': 'cpu-intensive_service',
                    'parameters': {'replicas': 3}
                })
            elif anomaly['type'] == 'predicted_bottleneck' and anomaly.get('probability', 0) > 0.8:
                remediation_actions.append({
                    'priority': 1,
                    'action': 'clear_cache',
                    'target': 'system',
                    'parameters': {'levels': ['page_cache']}
                })
        
        remediation_actions.sort(key=lambda x: x['priority'])
        
        return {
            'severity': diagnosis.get('severity', 'low'),
            'actions': remediation_actions,
            'should_remediate': len(remediation_actions) > 0
        }
    
    async def execute_remediation_async(self, action: Dict[str, Any]) -> Dict[str, Any]:
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    'action': action['action'],
                    'target': action['target'],
                    'parameters': action.get('parameters', {})
                }
                
                async with session.post(
                    f"{self.telemetry_endpoint}/api/v1/remediate",
                    json=payload
                ) as response:
                    result = await response.json()
                    self.remediation_history.append({
                        'timestamp': time.time(),
                        'action': action,
                        'result': result
                    })
                    return result
        except Exception as e:
            return {'status': 'failed', 'error': str(e)}

class OrionAIOpsCrew:
    def __init__(self):
        self.analyst = TelemetryAnalystAgent()
        self.sre = SRERemediationAgent()
        self.last_diagnosis = None
    
    async def analyze_and_remediate(self, metrics: List[Dict[str, Any]], 
                                   prediction: Dict[str, Any]) -> Dict[str, Any]:
        diagnosis = self.analyst.analyze_metrics(metrics, prediction)
        self.last_diagnosis = diagnosis
        
        evaluation = self.sre.evaluate_severity(diagnosis)
        
        remediation_results = []
        if evaluation['should_remediate']:
            for action in evaluation['actions']:
                result = await self.sre.execute_remediation_async(action)
                remediation_results.append(result)
        
        return {
            'diagnosis': diagnosis,
            'evaluation': evaluation,
            'remediation_results': remediation_results
        }

# ============================================================
# FASTAPI APPLICATION
# ============================================================

# Global instances
telemetry_engine = TelemetryEngine()
predictor = TimeSeriesPredictor()
crew = OrionAIOpsCrew()

@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(telemetry_engine.collect_metrics())
    logger.info("🚀 Orion-AIOps platform started")
    yield
    telemetry_engine.is_running = False
    logger.info("🛑 Orion-AIOps platform stopped")

app = FastAPI(
    title="Orion-AIOps Platform",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/v1/metrics")
async def get_metrics(limit: int = 60):
    metrics = telemetry_engine.get_latest_metrics(limit)
    return {'status': 'success', 'data': metrics, 'count': len(metrics)}

@app.get("/api/v1/health")
async def health_check():
    return {
        'status': 'healthy',
        'websocket_connections': len(telemetry_engine.active_websockets),
        'metrics_collected': len(telemetry_engine.metrics_history),
        'model_trained': predictor.model is not None,
        'timestamp': time.time()
    }

@app.post("/api/v1/remediate")
async def remediate_action(action: RemediationAction):
    result = telemetry_engine.execute_remediation(action)
    return {'status': 'success', 'data': result}

@app.websocket("/ws/telemetry")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    telemetry_engine.active_websockets.append(websocket)
    
    try:
        historical = telemetry_engine.get_latest_metrics(60)
        await websocket.send_text(json.dumps({
            'type': 'historical_data',
            'data': historical
        }))
        
        while True:
            await websocket.receive_text()
            
    except WebSocketDisconnect:
        if websocket in telemetry_engine.active_websockets:
            telemetry_engine.active_websockets.remove(websocket)

@app.post("/api/v1/predict")
async def predict_bottleneck():
    metrics = telemetry_engine.get_latest_metrics(60)
    prediction = predictor.predict_bottleneck_probability(metrics)
    return prediction

@app.post("/api/v1/agent/analyze")
async def trigger_agent_analysis():
    metrics = telemetry_engine.get_latest_metrics(60)
    prediction = predictor.predict_bottleneck_probability(metrics)
    result = await crew.analyze_and_remediate(metrics, prediction)
    return {'status': 'success', 'data': result}

@app.get("/api/v1/agent/reasoning")
async def get_agent_reasoning():
    return {'chain': crew.analyst.reasoning_chain + crew.sre.reasoning_chain}

@app.get("/api/v1/agent/actions")
async def get_agent_actions():
    return {'actions': crew.sre.remediation_history}

# ============================================================
# STREAMLIT DASHBOARD
# ============================================================

def run_dashboard():
    """Run Streamlit dashboard"""
    
    st.set_page_config(
        page_title="Orion-AIOps",
        page_icon="🔄",
        layout="wide"
    )
    
    st.title("🚀 Orion-AIOps Platform")
    st.markdown("---")
    
    # Sidebar
    with st.sidebar:
        st.subheader("System Status")
        
        try:
            response = requests.get("http://localhost:8000/api/v1/health", timeout=2)
            if response.status_code == 200:
                st.success("✅ System Online")
                health = response.json()
                st.metric("Metrics Buffer", health.get('metrics_collected', 0))
                st.metric("Model Status", "✅" if health.get('model_trained') else "⚠️")
        except:
            st.error("❌ System Offline")
        
        st.markdown("---")
        
        if st.button("🔄 Refresh Data"):
            st.rerun()
        
        if st.button("🤖 Run Agent Analysis"):
            try:
                response = requests.post("http://localhost:8000/api/v1/agent/analyze")
                if response.status_code == 200:
                    st.success("Analysis complete!")
                    st.balloons()
            except:
                st.error("Failed to run analysis")
    
    # Main content
    col1, col2, col3, col4 = st.columns(4)
    
    # Get latest metrics
    try:
        response = requests.get("http://localhost:8000/api/v1/metrics?limit=10")
        if response.status_code == 200:
            metrics = response.json().get('data', [])
            if metrics:
                latest = metrics[-1]
                col1.metric("CPU Load", f"{latest.get('cpu_load', 0):.1f}%")
                col2.metric("Memory Usage", f"{latest.get('memory_usage', 0):.1f}%")
                col3.metric("Disk I/O", f"{latest.get('disk_io', 0):.1f}%")
                col4.metric("Processes", len(latest.get('active_pids', [])))
    except:
        st.error("Could not fetch metrics")
    
    st.markdown("---")
    
    # Prediction
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("📈 Real-Time Metrics Chart")
        
        try:
            response = requests.get("http://localhost:8000/api/v1/metrics?limit=60")
            if response.status_code == 200:
                metrics = response.json().get('data', [])
                if metrics:
                    df = pd.DataFrame(metrics)
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(x=df.index, y=df['cpu_load'], mode='lines', name='CPU'))
                    fig.add_trace(go.Scatter(x=df.index, y=df['memory_usage'], mode='lines', name='Memory'))
                    fig.update_layout(height=300)
                    st.plotly_chart(fig, use_container_width=True)
        except:
            st.warning("No metrics available")
    
    with col2:
        st.subheader("🎯 Prediction")
        
        try:
            response = requests.post("http://localhost:8000/api/v1/predict")
            if response.status_code == 200:
                prediction = response.json()
                prob = prediction.get('bottleneck_probability', 0)
                
                if prob < 0.3:
                    st.success(f"Low Risk ({prob:.1%})")
                elif prob < 0.6:
                    st.warning(f"Medium Risk ({prob:.1%})")
                else:
                    st.error(f"High Risk ({prob:.1%})")
                
                pred_metrics = prediction.get('predicted_metrics', {})
                if pred_metrics:
                    st.metric("Predicted CPU", f"{pred_metrics.get('cpu_load', 0):.1f}%")
                    st.metric("Predicted Memory", f"{pred_metrics.get('memory_usage', 0):.1f}%")
        except:
            st.warning("Prediction unavailable")
    
    st.markdown("---")
    
    # Agent logs
    st.subheader("🤖 Agent Actions Log")
    
    try:
        response = requests.get("http://localhost:8000/api/v1/agent/actions")
        if response.status_code == 200:
            actions = response.json().get('actions', [])
            for action in actions[-5:]:
                with st.expander(f"Action: {action.get('action', {}).get('action', 'Unknown')}"):
                    st.json(action)
    except:
        st.info("No agent actions yet")

# ============================================================
# MAIN EXECUTION
# ============================================================

def print_help():
    print("""
    🚀 Orion-AIOps Platform
    ======================
    
    Usage:
        python orion_aiops.py api       - Start API server (port 8000)
        python orion_aiops.py dashboard - Start dashboard (port 8501)
    
    Quick Start:
        Terminal 1: python orion_aiops.py api
        Terminal 2: python orion_aiops.py dashboard
        Browser: http://localhost:8501
    
    Troubleshooting:
        - If you see import errors, install missing packages:
          pip install fastapi uvicorn tensorflow numpy pandas plotly streamlit requests aiohttp websocket-client pydantic python-multipart
        - First run will train the LSTM model (~30 seconds)
    """)

def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "dashboard":
            run_dashboard()
        elif sys.argv[1] == "api":
            uvicorn.run(
                "orion_aiops:app",
                host="0.0.0.0",
                port=8000,
                log_level="info",
                reload=False
            )
        else:
            print(f"Unknown command: {sys.argv[1]}")
            print_help()
    else:
        print_help()

if __name__ == "__main__":
    main()