from thefuzz import fuzz
import re

def clean_text(text):
    """Remove HTML tags (like <b> from Naver) and special characters, and remove spaces."""
    if not text:
        return ""
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    # Remove special chars (keep alphanumeric and whitespace)
    text = re.sub(r'[^\w\s]', '', text)
    # Remove all spaces
    text = text.replace(" ", "")
    return text.strip()

def is_same_entity(naver_title, google_title, threshold=85):
    """
    Fuzzy match logic to determine if it's the same place based on string similarity.
    Returns: (boolean indicating match, match score)
    """
    clean_naver = clean_text(naver_title)
    clean_google = clean_text(google_title)
    
    # Calculate similarity score using Levenshtein distance
    score = fuzz.ratio(clean_naver, clean_google)
    return score >= threshold, score
