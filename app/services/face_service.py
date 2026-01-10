import cv2
import numpy as np
import json
import os
import uuid
from deepface import DeepFace
from pathlib import Path
from typing import Tuple, Optional, List, Dict, Any
from app.core.config import settings

class FaceRecognitionService:
    def __init__(self):
        self.model = settings.FACE_MODEL
        self.threshold = settings.FACE_RECOGNITION_THRESHOLD
        self.upload_dir = Path(settings.UPLOAD_DIR)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        
        # Subdirectories
        self.faces_dir = self.upload_dir / "faces"
        self.verifications_dir = self.upload_dir / "verifications"
        self.faces_dir.mkdir(exist_ok=True)
        self.verifications_dir.mkdir(exist_ok=True)
    
    def save_image(self, image_bytes: bytes, subdir: str = "faces") -> str:
        """Save uploaded image and return the path."""
        filename = f"{uuid.uuid4()}.jpg"
        if subdir == "faces":
            filepath = self.faces_dir / filename
        else:
            filepath = self.verifications_dir / filename
        
        with open(filepath, "wb") as f:
            f.write(image_bytes)
        
        return str(filepath)
    
    def extract_embedding(self, image_path: str) -> Optional[List[float]]:
        """
        Extract face embedding from image.
        Returns: embedding vector as list of floats, or None if no face detected
        """
        try:
            # Get embedding using DeepFace
            embedding_objs = DeepFace.represent(
                img_path=image_path,
                model_name=self.model,
                detector_backend="mtcnn",
                enforce_detection=True,
            )
            
            if embedding_objs and len(embedding_objs) > 0:
                # Return the first face's embedding
                embedding = embedding_objs[0].get("embedding", [])
                return embedding
            return None
        except Exception as e:
            print(f"Embedding extraction error: {e}")
            return None
    
    def embedding_to_json(self, embedding: List[float]) -> str:
        """Convert embedding to JSON string for storage."""
        return json.dumps(embedding)
    
    def json_to_embedding(self, json_str: str) -> List[float]:
        """Convert JSON string back to embedding list."""
        return json.loads(json_str)
    
    def cosine_similarity(self, emb1: List[float], emb2: List[float]) -> float:
        """Calculate cosine similarity between two embeddings."""
        a = np.array(emb1)
        b = np.array(emb2)
        
        dot_product = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        
        if norm_a == 0 or norm_b == 0:
            return 0.0
        
        return float(dot_product / (norm_a * norm_b))
    
    def euclidean_distance(self, emb1: List[float], emb2: List[float]) -> float:
        """Calculate euclidean distance between two embeddings."""
        a = np.array(emb1)
        b = np.array(emb2)
        return float(np.linalg.norm(a - b))
    
    def verify_embedding(
        self, 
        input_embedding: List[float], 
        stored_embedding: List[float]
    ) -> Tuple[bool, float]:
        """
        Compare input embedding against stored embedding.
        Returns: (is_match, confidence_score)
        """
        # Using cosine similarity - higher is better
        similarity = self.cosine_similarity(input_embedding, stored_embedding)
        
        # Convert similarity to match decision
        # For Facenet512, typical threshold is 0.4-0.6 for cosine distance
        # Cosine similarity threshold - higher means more similar
        is_match = similarity > (1 - self.threshold)  # e.g., > 0.4 for threshold 0.6
        
        return is_match, similarity
    
    def find_matching_face(
        self, 
        input_embedding: List[float],
        stored_embeddings: List[Dict[str, Any]]  # [{employee_id, embedding_json, ...}]
    ) -> Tuple[Optional[int], float]:
        """
        Find the best matching face from stored embeddings.
        Returns: (employee_id, confidence) or (None, 0.0) if no match
        """
        best_match_id = None
        best_confidence = 0.0
        
        for stored in stored_embeddings:
            stored_emb = self.json_to_embedding(stored["embedding"])
            is_match, confidence = self.verify_embedding(input_embedding, stored_emb)
            
            if is_match and confidence > best_confidence:
                best_confidence = confidence
                best_match_id = stored["employee_id"]
        
        return best_match_id, best_confidence
    
    def verify_face(self, img1_path: str, img2_path: str) -> Tuple[bool, float]:
        """
        Compare two face images directly.
        Returns: (is_match, similarity_score)
        """
        try:
            result = DeepFace.verify(
                img1_path=img1_path,
                img2_path=img2_path,
                model_name=self.model,
                enforce_detection=True,
            )
            
            distance = result.get("distance", 1.0)
            is_match = distance < self.threshold
            confidence = 1 - distance
            
            return is_match, confidence
        except Exception as e:
            print(f"Face verification error: {e}")
            return False, 0.0
    
    def detect_face(self, image_path: str) -> bool:
        """Check if image contains a valid face."""
        try:
            faces = DeepFace.extract_faces(
                img_path=image_path,
                detector_backend="mtcnn",
                enforce_detection=True,
            )
            return len(faces) > 0
        except:
            return False
    
    def is_live_face(self, image_path: str) -> bool:
        """
        Anti-spoofing check using DeepFace's built-in functionality.
        Returns True if the face is real (not a spoof), False otherwise.
        """
        try:
            # DeepFace.extract_faces returns a list of dictionaries
            # Each dict contains 'face', 'facial_area', 'confidence', 'is_real'
            results = DeepFace.extract_faces(
                img_path=image_path,
                detector_backend="mtcnn",
                enforce_detection=True,
                anti_spoofing=True
            )
            
            if not results:
                print("No face detected during liveness check")
                return False
                
            # Check is_real property of the first face
            # Note: anti_spoofing feature adds 'is_real' key (True/False)
            is_real = results[0].get("is_real", True)
            
            if not is_real:
                print(f"Spoof detected! Image: {image_path}")
                
            return is_real
            
        except TypeError as te:
            # Using try-except for backward compatibility if anti_spoofing arg not supported
            print(f"Anti-spoofing not supported or error: {te}")
            # Fallback to just detecting face
            return self.detect_face(image_path)
        except Exception as e:
            print(f"Liveness detection error: {e}")
            # If error occurs (e.g. no face), return False
            return False

    def check_emotion(self, image_path: str, expected_emotion: str = 'happy') -> bool:
        """
        Check if the face expression matches the expected emotion.
        Used for active liveness detection (e.g. asking user to smile).
        """
        try:
            # DeepFace.analyze returns a list of result objects
            results = DeepFace.analyze(
                img_path=image_path,
                actions=['emotion'],
                detector_backend="mtcnn",
                enforce_detection=True,
                silent=True
            )
            
            if not results:
                return False
                
            # Get dominant emotion from first result
            dominant_emotion = results[0].get('dominant_emotion')
            print(f"Detected emotion: {dominant_emotion}, Expected: {expected_emotion}")
            
            # Allow some flexibility
            if expected_emotion == 'happy':
                 return dominant_emotion == 'happy'
            
            return dominant_emotion == expected_emotion
            
        except Exception as e:
            print(f"Emotion detection error: {e}")
            return False # Fail safe

    def cleanup_image(self, image_path: str) -> None:
        """Delete an image file."""
        try:
            if os.path.exists(image_path):
                os.remove(image_path)
        except Exception as e:
            print(f"Failed to cleanup image: {e}")

face_service = FaceRecognitionService()

