"""
Customer satisfaction tracking service.

This module handles satisfaction scoring, feedback collection, and analytics
for customer support interactions.
"""

import logging
import json
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from pathlib import Path
import statistics

logger = logging.getLogger(__name__)


class SatisfactionScore:
    """Represents a customer satisfaction score."""
    
    def __init__(self, session_id: str, client_id: str, score: int, 
                 feedback: str = None, category: str = None):
        self.session_id = session_id
        self.client_id = client_id
        self.score = score  # 1-5 scale
        self.feedback = feedback
        self.category = category
        self.timestamp = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'session_id': self.session_id,
            'client_id': self.client_id,
            'score': self.score,
            'feedback': self.feedback,
            'category': self.category,
            'timestamp': self.timestamp.isoformat()
        }


class SatisfactionTracker:
    """Tracks and analyzes customer satisfaction scores."""
    
    def __init__(self, client_id: str, storage_file: str = None):
        self.client_id = client_id
        self.storage_file = storage_file or f"data/satisfaction_{client_id}.json"
        
        # In-memory storage for current session
        self.scores = []
        self.feedback_patterns = {}
        
        # Load existing data
        self._load_scores()
        
        # Satisfaction thresholds
        self.excellent_threshold = 5
        self.good_threshold = 4
        self.poor_threshold = 2
        
        # Feedback analysis patterns
        self.positive_keywords = [
            "great", "excellent", "amazing", "perfect", "wonderful", "fantastic",
            "helpful", "quick", "fast", "efficient", "satisfied", "happy",
            "thank", "appreciate", "good", "nice", "awesome"
        ]
        
        self.negative_keywords = [
            "terrible", "awful", "horrible", "worst", "bad", "poor", "slow",
            "unhelpful", "rude", "frustrated", "disappointed", "angry",
            "useless", "waste", "problem", "issue", "complaint"
        ]
    
    def _load_scores(self):
        """Load existing satisfaction scores from storage."""
        try:
            storage_path = Path(self.storage_file)
            if storage_path.exists():
                with open(storage_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                self.scores = []
                for score_data in data.get('scores', []):
                    score = SatisfactionScore(
                        session_id=score_data['session_id'],
                        client_id=score_data['client_id'],
                        score=score_data['score'],
                        feedback=score_data.get('feedback'),
                        category=score_data.get('category')
                    )
                    score.timestamp = datetime.fromisoformat(score_data['timestamp'])
                    self.scores.append(score)
                
                logger.info(f"Loaded {len(self.scores)} satisfaction scores for client {self.client_id}")
            
        except Exception as e:
            logger.error(f"Error loading satisfaction scores: {e}")
            self.scores = []
    
    def _save_scores(self):
        """Save satisfaction scores to storage."""
        try:
            storage_path = Path(self.storage_file)
            storage_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                'client_id': self.client_id,
                'last_updated': datetime.now().isoformat(),
                'scores': [score.to_dict() for score in self.scores]
            }
            
            with open(storage_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, default=str)
            
        except Exception as e:
            logger.error(f"Error saving satisfaction scores: {e}")
    
    def record_score(self, session_id: str, score: int, feedback: str = None, 
                    category: str = None) -> bool:
        """Record a customer satisfaction score."""
        try:
            # Validate score
            if not (1 <= score <= 5):
                logger.error(f"Invalid satisfaction score: {score}. Must be 1-5.")
                return False
            
            # Create satisfaction score
            satisfaction_score = SatisfactionScore(
                session_id=session_id,
                client_id=self.client_id,
                score=score,
                feedback=feedback,
                category=category
            )
            
            # Add to collection
            self.scores.append(satisfaction_score)
            
            # Save to storage
            self._save_scores()
            
            logger.info(f"Recorded satisfaction score {score} for session {session_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error recording satisfaction score: {e}")
            return False
    
    def parse_satisfaction_from_message(self, message: str) -> Optional[Tuple[int, str]]:
        """Parse satisfaction score and feedback from a message."""
        try:
            message_lower = message.lower().strip()
            
            # Look for numeric ratings
            score = None
            feedback = message
            
            # Check for explicit ratings
            rating_patterns = [
                r'(\d)/5', r'(\d) out of 5', r'(\d) stars?', r'rate (\d)',
                r'score (\d)', r'(\d)/10'
            ]
            
            import re
            for pattern in rating_patterns:
                match = re.search(pattern, message_lower)
                if match:
                    raw_score = int(match.group(1))
                    
                    # Convert 10-point scale to 5-point
                    if '/10' in pattern:
                        score = max(1, min(5, round(raw_score / 2)))
                    else:
                        score = max(1, min(5, raw_score))
                    break
            
            # If no explicit rating, infer from sentiment
            if score is None:
                score = self._infer_score_from_sentiment(message_lower)
            
            return (score, feedback) if score else None
            
        except Exception as e:
            logger.error(f"Error parsing satisfaction from message: {e}")
            return None
    
    def _infer_score_from_sentiment(self, message_lower: str) -> Optional[int]:
        """Infer satisfaction score from message sentiment."""
        positive_count = sum(1 for word in self.positive_keywords if word in message_lower)
        negative_count = sum(1 for word in self.negative_keywords if word in message_lower)
        
        # Strong positive sentiment
        if positive_count >= 2 and negative_count == 0:
            return 5
        elif positive_count >= 1 and negative_count == 0:
            return 4
        
        # Strong negative sentiment
        elif negative_count >= 2 and positive_count == 0:
            return 1
        elif negative_count >= 1 and positive_count == 0:
            return 2
        
        # Mixed or neutral
        elif positive_count > negative_count:
            return 4
        elif negative_count > positive_count:
            return 2
        else:
            return 3  # Neutral
    
    def get_session_score(self, session_id: str) -> Optional[SatisfactionScore]:
        """Get satisfaction score for a specific session."""
        for score in reversed(self.scores):  # Get most recent
            if score.session_id == session_id:
                return score
        return None
    
    def get_average_score(self, days: int = 30) -> Optional[float]:
        """Get average satisfaction score for the last N days."""
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            recent_scores = [
                score.score for score in self.scores 
                if score.timestamp >= cutoff_date
            ]
            
            if recent_scores:
                return statistics.mean(recent_scores)
            return None
            
        except Exception as e:
            logger.error(f"Error calculating average score: {e}")
            return None
    
    def get_score_distribution(self, days: int = 30) -> Dict[int, int]:
        """Get distribution of satisfaction scores."""
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            recent_scores = [
                score.score for score in self.scores 
                if score.timestamp >= cutoff_date
            ]
            
            distribution = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
            for score in recent_scores:
                distribution[score] += 1
            
            return distribution
            
        except Exception as e:
            logger.error(f"Error calculating score distribution: {e}")
            return {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    
    def get_satisfaction_trends(self, days: int = 30) -> Dict[str, Any]:
        """Get satisfaction trends and insights."""
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            recent_scores = [
                score for score in self.scores 
                if score.timestamp >= cutoff_date
            ]
            
            if not recent_scores:
                return {"error": "No recent satisfaction data"}
            
            scores_only = [score.score for score in recent_scores]
            
            # Calculate metrics
            avg_score = statistics.mean(scores_only)
            median_score = statistics.median(scores_only)
            
            # Score distribution
            distribution = self.get_score_distribution(days)
            
            # Satisfaction levels
            excellent_count = sum(1 for s in scores_only if s >= self.excellent_threshold)
            good_count = sum(1 for s in scores_only if s >= self.good_threshold)
            poor_count = sum(1 for s in scores_only if s <= self.poor_threshold)
            
            total_scores = len(scores_only)
            
            # Feedback analysis
            feedback_analysis = self._analyze_feedback([s for s in recent_scores if s.feedback])
            
            return {
                "period_days": days,
                "total_responses": total_scores,
                "average_score": round(avg_score, 2),
                "median_score": median_score,
                "score_distribution": distribution,
                "satisfaction_levels": {
                    "excellent_percent": round((excellent_count / total_scores) * 100, 1),
                    "good_percent": round((good_count / total_scores) * 100, 1),
                    "poor_percent": round((poor_count / total_scores) * 100, 1)
                },
                "feedback_analysis": feedback_analysis,
                "trend_direction": self._calculate_trend_direction(recent_scores)
            }
            
        except Exception as e:
            logger.error(f"Error calculating satisfaction trends: {e}")
            return {"error": str(e)}
    
    def _analyze_feedback(self, scores_with_feedback: List[SatisfactionScore]) -> Dict[str, Any]:
        """Analyze feedback text for common themes."""
        if not scores_with_feedback:
            return {"total_feedback": 0}
        
        all_feedback = " ".join([score.feedback.lower() for score in scores_with_feedback if score.feedback])
        
        # Count positive and negative keywords
        positive_mentions = sum(1 for word in self.positive_keywords if word in all_feedback)
        negative_mentions = sum(1 for word in self.negative_keywords if word in all_feedback)
        
        # Find most common words (simple approach)
        words = all_feedback.split()
        word_count = {}
        for word in words:
            if len(word) > 3:  # Skip short words
                word_count[word] = word_count.get(word, 0) + 1
        
        # Get top words
        top_words = sorted(word_count.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            "total_feedback": len(scores_with_feedback),
            "positive_mentions": positive_mentions,
            "negative_mentions": negative_mentions,
            "sentiment_ratio": positive_mentions / max(negative_mentions, 1),
            "common_words": [{"word": word, "count": count} for word, count in top_words]
        }
    
    def _calculate_trend_direction(self, recent_scores: List[SatisfactionScore]) -> str:
        """Calculate if satisfaction is trending up, down, or stable."""
        if len(recent_scores) < 5:
            return "insufficient_data"
        
        # Split into two halves and compare averages
        mid_point = len(recent_scores) // 2
        first_half = [score.score for score in recent_scores[:mid_point]]
        second_half = [score.score for score in recent_scores[mid_point:]]
        
        first_avg = statistics.mean(first_half)
        second_avg = statistics.mean(second_half)
        
        difference = second_avg - first_avg
        
        if difference > 0.3:
            return "improving"
        elif difference < -0.3:
            return "declining"
        else:
            return "stable"
    
    def get_low_satisfaction_alerts(self, threshold: int = 2, days: int = 7) -> List[Dict[str, Any]]:
        """Get alerts for low satisfaction scores."""
        try:
            cutoff_date = datetime.now() - timedelta(days=days)
            low_scores = [
                score for score in self.scores 
                if score.timestamp >= cutoff_date and score.score <= threshold
            ]
            
            alerts = []
            for score in low_scores:
                alerts.append({
                    "session_id": score.session_id,
                    "score": score.score,
                    "feedback": score.feedback,
                    "category": score.category,
                    "timestamp": score.timestamp.isoformat(),
                    "days_ago": (datetime.now() - score.timestamp).days
                })
            
            return alerts
            
        except Exception as e:
            logger.error(f"Error getting low satisfaction alerts: {e}")
            return []
    
    def should_request_feedback(self, session_id: str, conversation_turns: int) -> bool:
        """Determine if feedback should be requested for this session."""
        # Don't request if already have feedback for this session
        if self.get_session_score(session_id):
            return False
        
        # Request after sufficient interaction
        if conversation_turns >= 3:
            return True
        
        return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get overall satisfaction tracking statistics."""
        try:
            total_scores = len(self.scores)
            
            if total_scores == 0:
                return {
                    "total_scores": 0,
                    "client_id": self.client_id,
                    "storage_file": self.storage_file
                }
            
            all_scores = [score.score for score in self.scores]
            
            return {
                "client_id": self.client_id,
                "total_scores": total_scores,
                "average_score": round(statistics.mean(all_scores), 2),
                "score_range": f"{min(all_scores)}-{max(all_scores)}",
                "latest_score": self.scores[-1].score if self.scores else None,
                "storage_file": self.storage_file,
                "recent_trends": self.get_satisfaction_trends(30)
            }
            
        except Exception as e:
            logger.error(f"Error getting satisfaction stats: {e}")
            return {"error": str(e)}