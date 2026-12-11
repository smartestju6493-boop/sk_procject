import cv2
from paddleocr import PaddleOCR

# Convert jfif to jpg
img = cv2.imread('sample_menu.jfif')
cv2.imwrite('sample_menu.jpg', img)

# Run OCR with new predict API
ocr = PaddleOCR(use_textline_orientation=True, lang='korean', enable_mkldnn=False)
results = ocr.predict('sample_menu.jpg')

print("--- OCR RESULT START ---")
for res in results:
    print("rec_texts:", res.get('rec_texts', []))
    print("rec_scores:", res.get('rec_scores', []))
print("--- OCR RESULT END ---")
