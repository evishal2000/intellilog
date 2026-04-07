"""
IntelliLog Anomaly Detection
Isolation Forest-based anomaly detection for log streams
"""

import asyncio
import hashlib
import math
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
import structlog

from config import settings

logger = structlog.get_logger(__name__)


class AnomalyDetector:
    """
    Isolation Forest-based anomaly detector for log streams.
    
    Features extracted:
    - Log rate (logs per second)
    - Error rate (ratio of error/critical logs)
    - Message entropy (diversity of messages)
    - Unique message count
    - Average message length
    """
    
    def __init__(self):
        self.model: Optional[IsolationForest] = None
        self.model_path = Path(settings.model_path)
        self.threshold = settings.anomaly_threshold
        self._lock = asyncio.Lock()
        self._load_model()
    
    def _load_model(self) -> None:
        """Load model from disk if exists, otherwise create new."""
        if self.model_path.exists():
            try:
                self.model = joblib.load(self.model_path)
                logger.info("model_loaded", path=str(self.model_path))
            except Exception as e:
                logger.warning("model_load_failed", error=str(e))
                self._create_default_model()
        else:
            self._create_default_model()
    
    def _create_default_model(self) -> None:
        """Create a default Isolation Forest model."""
        self.model = IsolationForest(
            n_estimators=100,
            max_samples='auto',
            contamination=0.1,
            random_state=42,
            n_jobs=-1
        )
        
        # Pre-fit with synthetic normal data
        normal_data = self._generate_normal_training_data()
        self.model.fit(normal_data)
        
        # Save model
        self._save_model()
        logger.info("default_model_created")
    
    def _generate_normal_training_data(self, n_samples: int = 1000) -> np.ndarray:
        """Generate synthetic normal training data."""
        np.random.seed(42)
        
        # Normal log patterns
        log_rate = np.random.normal(10, 3, n_samples).clip(1, 100)
        error_rate = np.random.beta(2, 20, n_samples)  # Low error rate
        message_entropy = np.random.normal(3, 0.5, n_samples).clip(0, 5)
        unique_messages = np.random.poisson(20, n_samples).clip(1, 100)
        avg_message_length = np.random.normal(100, 30, n_samples).clip(10, 500)
        
        return np.column_stack([
            log_rate,
            error_rate,
            message_entropy,
            unique_messages,
            avg_message_length
        ])
    
    def _save_model(self) -> None:
        """Save model to disk."""
        try:
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            joblib.dump(self.model, self.model_path)
            logger.debug("model_saved", path=str(self.model_path))
        except Exception as e:
            logger.error("model_save_failed", error=str(e))
    
    def _extract_features(
        self,
        logs: List[Dict[str, Any]],
        window_seconds: float = 60.0
    ) -> Dict[str, float]:
        """
        Extract features from a batch of logs.
        
        Args:
            logs: List of log entry dictionaries
            window_seconds: Time window for rate calculations
            
        Returns:
            Dictionary of extracted features
        """
        if not logs:
            return {
                "log_rate": 0,
                "error_rate": 0,
                "message_entropy": 0,
                "unique_messages": 0,
                "avg_message_length": 0,
                "time_bucket": datetime.now(timezone.utc).isoformat()
            }
        
        # Calculate log rate
        log_count = len(logs)
        log_rate = log_count / window_seconds
        
        # Calculate error rate
        error_levels = {"ERROR", "CRITICAL"}
        error_count = sum(1 for log in logs if log.get("level", "").upper() in error_levels)
        error_rate = error_count / log_count if log_count > 0 else 0
        
        # Calculate message entropy
        messages = [log.get("message", "") for log in logs]
        message_counts = Counter(messages)
        total = sum(message_counts.values())
        
        if total > 0:
            probabilities = [count / total for count in message_counts.values()]
            message_entropy = -sum(p * math.log2(p) for p in probabilities if p > 0)
        else:
            message_entropy = 0
        
        # Unique messages
        unique_messages = len(message_counts)
        
        # Average message length
        if messages:
            avg_message_length = sum(len(m) for m in messages) / len(messages)
        else:
            avg_message_length = 0
        
        return {
            "log_rate": round(log_rate, 4),
            "error_rate": round(error_rate, 4),
            "message_entropy": round(message_entropy, 4),
            "unique_messages": unique_messages,
            "avg_message_length": round(avg_message_length, 2),
            "time_bucket": datetime.now(timezone.utc).isoformat()
        }
    
    def _features_to_array(self, features: Dict[str, float]) -> np.ndarray:
        """Convert feature dict to numpy array for model input."""
        return np.array([[
            features["log_rate"],
            features["error_rate"],
            features["message_entropy"],
            features["unique_messages"],
            features["avg_message_length"]
        ]])
    
    def _determine_severity(self, anomaly_score: float) -> str:
        """Determine anomaly severity based on score."""
        if anomaly_score >= 0.9:
            return "critical"
        elif anomaly_score >= 0.8:
            return "high"
        elif anomaly_score >= 0.7:
            return "medium"
        else:
            return "low"
    
    def _identify_contributing_factors(
        self,
        features: Dict[str, float],
        baseline: Optional[Dict[str, float]] = None
    ) -> List[str]:
        """Identify which features contributed to the anomaly."""
        factors = []
        
        # Default baselines for comparison
        if baseline is None:
            baseline = {
                "log_rate": 10,
                "error_rate": 0.05,
                "message_entropy": 3,
                "unique_messages": 20,
                "avg_message_length": 100
            }
        
        # Check each feature
        if features["error_rate"] > baseline["error_rate"] * 3:
            factors.append(f"High error rate: {features['error_rate']*100:.1f}%")
        
        if features["log_rate"] > baseline["log_rate"] * 5:
            factors.append(f"Log spike: {features['log_rate']:.1f} logs/sec")
        elif features["log_rate"] < baseline["log_rate"] * 0.1 and features["log_rate"] > 0:
            factors.append(f"Log drop: {features['log_rate']:.1f} logs/sec")
        
        if features["message_entropy"] < baseline["message_entropy"] * 0.3:
            factors.append("Low message diversity (repeated errors)")
        
        if features["unique_messages"] > baseline["unique_messages"] * 5:
            factors.append(f"Unusual message variety: {features['unique_messages']} unique")
        
        return factors if factors else ["Anomalous pattern detected"]
    
    async def detect(
        self,
        logs: List[Dict[str, Any]],
        service_name: str,
        window_seconds: float = 60.0
    ) -> Dict[str, Any]:
        """
        Run anomaly detection on a batch of logs.
        
        Args:
            logs: List of log entry dictionaries
            service_name: Name of the service
            window_seconds: Time window for feature extraction
            
        Returns:
            Detection result dictionary
        """
        async with self._lock:
            # Extract features
            features = self._extract_features(logs, window_seconds)
            
            # Convert to model input
            X = self._features_to_array(features)
            
            # Get anomaly score
            # Isolation Forest returns -1 for anomalies, 1 for normal
            # decision_function returns negative for anomalies
            raw_score = self.model.decision_function(X)[0]
            
            # Convert to 0-1 scale where higher = more anomalous
            # decision_function output is typically in range [-0.5, 0.5]
            anomaly_score = 1 / (1 + np.exp(raw_score * 5))
            anomaly_score = float(np.clip(anomaly_score, 0, 1))
            
            is_anomaly = anomaly_score >= self.threshold
            
            result = {
                "service_name": service_name,
                "is_anomaly": is_anomaly,
                "anomaly_score": round(anomaly_score, 4),
                "severity": self._determine_severity(anomaly_score) if is_anomaly else None,
                "features": features,
                "contributing_factors": self._identify_contributing_factors(features) if is_anomaly else [],
                "log_count": len(logs),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
            if is_anomaly:
                logger.warning(
                    "anomaly_detected",
                    service=service_name,
                    score=anomaly_score,
                    severity=result["severity"],
                    factors=result["contributing_factors"]
                )
            
            return result
    
    async def retrain(self, training_data: np.ndarray) -> None:
        """
        Retrain the model with new data.
        
        Args:
            training_data: Feature matrix for training
        """
        async with self._lock:
            logger.info("retraining_model", samples=len(training_data))
            
            self.model = IsolationForest(
                n_estimators=100,
                max_samples='auto',
                contamination=0.1,
                random_state=42,
                n_jobs=-1
            )
            
            self.model.fit(training_data)
            self._save_model()
            
            logger.info("model_retrained")
    
    async def batch_detect(
        self,
        log_batches: Dict[str, List[Dict[str, Any]]],
        window_seconds: float = 60.0
    ) -> Dict[str, Dict[str, Any]]:
        """
        Run detection on multiple services' logs.
        
        Args:
            log_batches: Dict mapping service names to their logs
            window_seconds: Time window for feature extraction
            
        Returns:
            Dict mapping service names to detection results
        """
        results = {}
        for service_name, logs in log_batches.items():
            results[service_name] = await self.detect(logs, service_name, window_seconds)
        return results
