"""
Moondream diagnostic script.
Loads the model directly via transformers and tests captioning, querying,
object detection, and pointing.
"""

import sys
import torch
from transformers import AutoModelForCausalLM
from PIL import Image, ImageDraw

MODEL_ID = "vikhyatk/moondream2"
REVISION = "2025-06-21"

# Test with a remote image from Supabase storage
TEST_IMAGE_URL = "https://hdtclvealbixdikkxjwe.supabase.co/storage/v1/object/public/blog-images/posts/draft-0da5a2f7/429fe7fa_img_2.jpeg"


def get_device():
    """Pick the best available device."""
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def load_model():
    """Load the Moondream model."""
    device = get_device()
    print(f"Loading {MODEL_ID} (revision {REVISION}) on {device}...")
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        revision=REVISION,
        trust_remote_code=True,
        device_map={"": device},
    )
    print("Model loaded successfully.")
    return model


def load_test_image() -> Image.Image:
    """Load the test image. Tries the remote URL first, falls back to a generated image."""
    try:
        import urllib.request
        from io import BytesIO

        print(f"Downloading test image from {TEST_IMAGE_URL}...")
        with urllib.request.urlopen(TEST_IMAGE_URL, timeout=15) as resp:
            img = Image.open(BytesIO(resp.read())).convert("RGB")
            print(f"   Image size: {img.size}")
            return img
    except Exception as e:
        print(f"   Could not download image ({e}), generating a test image instead.")
        img = Image.new("RGB", (300, 200), color="white")
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 20, 140, 180], fill="blue", outline="black", width=2)
        draw.ellipse([160, 40, 280, 160], fill="red", outline="black", width=2)
        draw.line([20, 100, 280, 100], fill="green", width=3)
        return img


def test_caption(model, image):
    """Test captioning (short, normal, long)."""
    print()
    print("=" * 60)
    print("1. Captioning")
    print("=" * 60)

    for length in ("short", "normal", "long"):
        try:
            result = model.caption(image, length=length)
            caption = result["caption"]
            print(f"   [{length:6s}] {caption!r}")
        except Exception as e:
            print(f"   [{length:6s}] FAILED: {e}")
            return False

    # Streaming test
    print()
    print("   Streaming (normal):", end=" ")
    try:
        for token in model.caption(image, length="normal", stream=True)["caption"]:
            print(token, end="", flush=True)
        print()
    except Exception as e:
        print(f"\n   Streaming FAILED: {e}")
        return False

    return True


def test_query(model, image):
    """Test visual querying."""
    print()
    print("=" * 60)
    print("2. Visual Querying")
    print("=" * 60)

    questions = [
        "What is the main subject of this image?",
        "What section of a report or blog post would this image belong to?",
    ]
    for q in questions:
        try:
            answer = model.query(image, q)["answer"]
            print(f"   Q: {q}")
            print(f"   A: {answer!r}")
            print()
        except Exception as e:
            print(f"   Q: {q}")
            print(f"   FAILED: {e}")
            return False

    return True


def test_detect(model, image):
    """Test object detection."""
    print()
    print("=" * 60)
    print("3. Object Detection")
    print("=" * 60)

    targets = ["text", "person", "face"]
    for target in targets:
        try:
            objects = model.detect(image, target)["objects"]
            print(f"   detect('{target}'): found {len(objects)} object(s)")
            for i, obj in enumerate(objects[:3]):
                print(f"      [{i}] {obj}")
        except Exception as e:
            print(f"   detect('{target}'): FAILED: {e}")
            return False

    return True


def test_point(model, image):
    """Test pointing."""
    print()
    print("=" * 60)
    print("4. Pointing")
    print("=" * 60)

    targets = ["text", "person"]
    for target in targets:
        try:
            points = model.point(image, target)["points"]
            print(f"   point('{target}'): found {len(points)} point(s)")
            for i, pt in enumerate(points[:3]):
                print(f"      [{i}] {pt}")
        except Exception as e:
            print(f"   point('{target}'): FAILED: {e}")
            return False

    return True


def main():
    print("Moondream Direct Model Diagnostic")
    print(f"Model: {MODEL_ID} @ {REVISION}")
    print(f"PyTorch: {torch.__version__}")
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"CUDA device: {torch.cuda.get_device_name(0)}")
    print()

    model = load_model()
    image = load_test_image()

    results = {}
    results["caption"] = test_caption(model, image)
    results["query"] = test_query(model, image)
    results["detect"] = test_detect(model, image)
    results["point"] = test_point(model, image)

    # Summary
    print()
    print("=" * 60)
    print("Summary")
    print("=" * 60)
    for name, passed in results.items():
        status = "PASS" if passed else "FAIL"
        print(f"   {name:12s} {status}")

    if all(results.values()):
        print("\nAll tests passed. Moondream is working correctly.")
        sys.exit(0)
    else:
        print("\nSome tests failed. Check the output above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
