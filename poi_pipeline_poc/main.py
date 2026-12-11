import json
from naver_api import fetch_places_from_naver
from google_crawler import crawl_google_knowledge_panel
from entity_matcher import clean_text

def run_pipeline():
    query = "속초시 교동 카페"
    print(f"=============================================")
    print(f"1. Fetching base POIs from Naver for: '{query}'")
    print(f"=============================================")
    
    # Limit to 3 items for the PoC to keep runtime short
    naver_places = fetch_places_from_naver(query, display=3)
    
    if not naver_places:
        print("No places fetched from Naver. Ending pipeline.")
        return
        
    results = []
    
    for idx, place in enumerate(naver_places):
        title_raw = place.get('title', '')
        clean_title = clean_text(title_raw)
        address = place.get('address', '')
        
        print(f"\n[{idx+1}/{len(naver_places)}] Target: {clean_title} ({address})")
        
        # 2. Enrich via Google
        # We use Title + Address to narrow down the search and get accurate Knowledge panel
        search_query = f"{clean_title} {address}"
        print(f" -> 2. Crawling Google with query: '{search_query}'")
        google_data = crawl_google_knowledge_panel(search_query)
        
        print(f" -> Result from Google: {google_data}")
        
        # 3. Save matching data mapping
        enriched_poi = {
            "id": place.get('link') or f"poi_{idx}",
            "naver_raw_title": title_raw,
            "matched_title": clean_title,
            "naver_address": address,
            "naver_category": place.get('category', ''),
            "google_enriched_data": google_data
        }
        results.append(enriched_poi)
        
    # Output to JSON
    output_file = "output_results.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    print(f"\n=============================================")
    print(f"Pipeline completed. Saved {len(results)} results to {output_file}")
    print(f"=============================================")

if __name__ == "__main__":
    run_pipeline()
