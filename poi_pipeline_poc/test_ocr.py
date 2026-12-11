from paddleocr import PaddleOCR
ocr = PaddleOCR(use_textline_orientation=True, lang='korean')
result = ocr.ocr('sample_menu.jfif')
print("--- OCR RESULT START ---")
print(type(result))
print(result)
print("--- OCR RESULT END ---")
