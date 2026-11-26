import json
import os
import numpy as np
from PIL import Image

try:
    from tflite_runtime.interpreter import Interpreter
except ImportError:
    from tensorflow.lite.python.interpreter import Interpreter


class DiseasePredictor:
    def __init__(self, model_path: str, classes_path: str):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model not found at {model_path}.")
            
        with open(classes_path) as f:
            meta = json.load(f)
        self.labels = meta["labels"]
        self.category_of = meta["category"]

        self.interpreter = Interpreter(model_path=model_path, num_threads=2)
        self.interpreter.allocate_tensors()
        self.input_detail = self.interpreter.get_input_details()[0]
        self.output_detail = self.interpreter.get_output_details()[0]
        self.input_size = self.input_detail["shape"][1:3]

    def _is_likely_a_plant(self, image: Image.Image) -> bool:
        """
        Gatekeeper: Scans the image. If it doesn't have enough green pixels,
        it returns False.
        """
        img = image.resize((100, 100)).convert("RGB")
        pixels = np.array(img)
        
        # Flatten the image into a list of (R, G, B) tuples
        flat_pixels = pixels.reshape(-1, 3)
        
        # A pixel is "green" if the Green channel is significantly larger than Red and Blue
        r = flat_pixels[:, 0].astype(int)
        g = flat_pixels[:, 1].astype(int)
        b = flat_pixels[:, 2].astype(int)
        
        green_mask = (g > r + 15) & (g > b + 15)
        green_ratio = np.sum(green_mask) / len(flat_pixels)
        
        # If at least 10% of the image is green, we accept it.
        return green_ratio > 0.10

    def _preprocess(self, image: Image.Image) -> np.ndarray:
        image = image.convert("RGB").resize(
            (self.input_size[1], self.input_size[0]), Image.BILINEAR
        )
        arr = np.asarray(image, dtype=np.float32)
        arr = (arr / 127.5) - 1.0
        return np.expand_dims(arr, axis=0)

    def predict(self, image: Image.Image, top_k: int = 5):
        # 1. Check if it is a plant
        if not self._is_likely_a_plant(image):
            return [{
                "label": "Not a Plant",
                "category": "unknown",
                "score": 0.0,
                "error": "The image does not appear to be a plant. Please upload a clear photo of a crop leaf."
            }]

        # 2. Run the AI
        arr = self._preprocess(image)
        self.interpreter.set_tensor(self.input_detail["index"], arr)
        self.interpreter.invoke()
        scores = self.interpreter.get_tensor(self.output_detail["index"])[0]

        idx = np.argsort(scores)[::-1][:top_k]
        results = [
            {
                "label": self.labels[i],
                "category": self.category_of.get(self.labels[i], "unknown"),
                "score": float(scores[i]),
            }
            for i in idx
        ]
        return results