from PIL import Image

from cv_privacy_processor.extractors.ocr import preprocess_for_ocr


def test_ocr_preprocessing_normalises_mode_and_upscales_small_images():
    source = Image.new("RGB", (100, 50), "white")
    prepared = preprocess_for_ocr(source)
    assert prepared.mode == "L"
    assert prepared.width > source.width and prepared.height > source.height
