"""Loads the trained brain tumour model once and runs predictions on MRI images.

The preprocessing here matches the training notebook
("Brain Tumour Classificaiton Model.ipynb"):

  * Pillow checks the file; TensorFlow decodes it (tf.io.decode_image, as in training);
  * images are RGB, resized to 224 x 224 with bilinear resizing (what
    keras.utils.image_dataset_from_directory uses), with raw pixel values 0-255;
  * NO division by 255 and NO vgg16.preprocess_input here: the model has its own
    VGGPreprocess layer (RGB -> BGR, subtract the ImageNet mean) built in;
  * the last layer is already softmax, so the output is probabilities;
  * if meta.json says "use_tta", the prediction is the average of the image and
    its horizontally flipped copy (same as predict_tta in the notebook).

Educational project: the output is not a medical diagnosis.

Command-line test (from the project root):
    venv\\Scripts\\python backend\\predictor.py path\\to\\image.jpg
"""

import argparse
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")  # hide TensorFlow's startup info messages

import keras
import numpy as np
import tensorflow as tf
from keras import layers
from PIL import Image, UnidentifiedImageError

MODELS_DIR = Path(__file__).resolve().parent / "ml_models"
MODEL_PATH = MODELS_DIR / "final_model.keras"
META_PATH = MODELS_DIR / "meta.json"

# Formats keras.utils.image_dataset_from_directory accepted during training (GIF left out).
SUPPORTED_FORMATS = {"JPEG", "PNG", "BMP"}
MIN_IMAGE_SIDE = 32  # anything smaller cannot be a usable MRI slice

# Friendly names for printing; the model itself uses the names in meta.json.
DISPLAY_NAMES = {
    "glioma": "Glioma",
    "meningioma": "Meningioma",
    "notumor": "No Tumor",
    "pituitary": "Pituitary",
}


class PredictionError(Exception):
    """Raised with a readable message when an image cannot be classified."""


# Copied exactly from Cell 7 of the training notebook. The saved model refers to it
# as "brain_tumour>VGGPreprocess", so it must be registered before loading.
@keras.saving.register_keras_serializable(package="brain_tumour")
class VGGPreprocess(layers.Layer):
    """Same maths as vgg16.preprocess_input (RGB->BGR, subtract ImageNet mean), but saves and loads cleanly."""

    def call(self, x):
        x = keras.ops.flip(x, axis=-1)
        return x - keras.ops.convert_to_tensor([103.939, 116.779, 123.68], dtype=x.dtype)


@lru_cache(maxsize=1)
def load_metadata() -> dict:
    with META_PATH.open("r", encoding="utf-8") as metadata_file:
        return json.load(metadata_file)


@lru_cache(maxsize=1)
def load_model():
    """Load the model once. compile=False: inference needs no optimizer or loss."""
    if not MODEL_PATH.is_file():
        raise PredictionError(f"Model file not found: {MODEL_PATH}")
    return keras.models.load_model(MODEL_PATH, compile=False)


def open_image(image) -> Image.Image:
    """Open and check an image (a file path or a PIL image) and return it as RGB."""
    if isinstance(image, Image.Image):
        img = image
    else:
        path = Path(image)
        if not path.is_file():
            raise PredictionError(f"Image not found: {path}")
        try:
            with Image.open(path) as probe:
                probe.verify()  # detects truncated or corrupted files
            img = Image.open(path)
            img.load()
        except UnidentifiedImageError:
            raise PredictionError(f"Not a recognised image file: {path.name}") from None
        except (OSError, SyntaxError, ValueError) as exc:
            raise PredictionError(f"Image file is corrupted or unreadable: {path.name} ({exc})") from None

        if img.format not in SUPPORTED_FORMATS:
            raise PredictionError(
                f"Unsupported image format '{img.format}'. Use JPEG, PNG or BMP."
            )

    width, height = img.size
    if width < MIN_IMAGE_SIDE or height < MIN_IMAGE_SIDE:
        raise PredictionError(
            f"Image is too small ({width}x{height}); at least {MIN_IMAGE_SIDE}x{MIN_IMAGE_SIDE} is needed."
        )
    return img.convert("RGB")  # grayscale/RGBA -> 3 channels, as color_mode="rgb" did in training


def preprocess(image, image_size: int) -> np.ndarray:
    """Return a (1, size, size, 3) float32 batch with raw 0-255 pixels, like the training data."""
    rgb = open_image(image)  # validates the image (Pillow)
    if isinstance(image, Image.Image):
        pixels = np.asarray(rgb, dtype=np.uint8)
    else:
        # Decode the pixels with TensorFlow, as training did: Pillow's JPEG decoder gives
        # slightly different pixel values (differences of a few levels were measured).
        raw = tf.io.read_file(str(image))
        pixels = tf.io.decode_image(raw, channels=3, expand_animations=False)
    # Bilinear resize, as image_dataset_from_directory did during training.
    resized = tf.image.resize(pixels, [image_size, image_size], method="bilinear")
    # Training cached images as rounded uint8, then fed them as float32.
    resized = tf.cast(tf.clip_by_value(tf.round(resized), 0, 255), tf.uint8)
    batch = tf.cast(resized, tf.float32)[tf.newaxis, ...]
    return batch.numpy()


def check_probabilities(probabilities: np.ndarray, num_classes: int) -> np.ndarray:
    """Make sure the model returned one valid probability per class."""
    if probabilities.shape != (num_classes,):
        raise PredictionError(
            f"Unexpected model output shape {probabilities.shape}; expected ({num_classes},)."
        )
    if not np.all(np.isfinite(probabilities)):
        raise PredictionError("Model returned non-finite values (NaN or infinity).")
    if np.any(probabilities < 0) or np.any(probabilities > 1) or not np.isclose(probabilities.sum(), 1.0, atol=1e-3):
        raise PredictionError(f"Model output is not a valid probability distribution: {probabilities}")
    return probabilities


def predict(image) -> dict:
    """Return the predicted class, its confidence and all class probabilities.

    `image` can be a file path or a PIL image. Raises PredictionError on bad input.
    """
    metadata = load_metadata()
    class_names = metadata["class_names"]
    batch = preprocess(image, int(metadata["img_size"]))

    model = load_model()
    probabilities = model.predict(batch, verbose=0)[0]
    if metadata.get("use_tta"):
        # Test-time augmentation: average with the horizontally flipped image.
        flipped = batch[:, :, ::-1, :]
        probabilities = (probabilities + model.predict(flipped, verbose=0)[0]) / 2

    probabilities = check_probabilities(np.asarray(probabilities, dtype=np.float64), len(class_names))
    class_index = int(np.argmax(probabilities))
    return {
        "predicted_class": str(class_names[class_index]),
        "confidence": float(probabilities[class_index]),
        "probabilities": {
            str(name): float(prob) for name, prob in zip(class_names, probabilities)
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Test the brain tumour classification model.")
    parser.add_argument("image", type=Path, help="Path to an MRI image to classify")
    args = parser.parse_args()

    try:
        result = predict(args.image)
    except PredictionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    def name(label: str) -> str:
        return DISPLAY_NAMES.get(label, label)

    print("Brain Tumor Classification Result\n")
    print(f"Predicted Class: {name(result['predicted_class'])}")
    print(f"Confidence: {result['confidence']:.2%}\n")
    print("Class Probabilities:")
    for label, prob in result["probabilities"].items():
        print(f"{name(label) + ':':<12} {prob:>7.2%}")
    print("\nEducational prototype, not a medical diagnosis.")


if __name__ == "__main__":
    main()
