import time
from playwright.sync_api import sync_playwright
import urllib.parse

def crawl_google_knowledge_panel(search_query):
    """Crawl Google search page to extract basic info from Knowledge Panel."""
    enriched_data = {}
    
    with sync_playwright() as p:
        # Launch browser in headless mode. 
        # Note for production: Consider using undetected-chromedriver or BrightData via proxy.
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            locale="ko-KR"
        )
        page = context.new_page()
        
        try:
            url = f"https://www.google.com/search?q={urllib.parse.quote(search_query)}"
            page.goto(url, wait_until="domcontentloaded")
            
            # Simple wait to avoid triggering bot detection too fast
            time.sleep(2)
            
            # Extract Address (Usually in the LrzXr class within knowledge panel)
            address_elem = page.query_selector('span.LrzXr')
            if address_elem:
                enriched_data['address'] = address_elem.inner_text()
                
            # Extract Phone Number (Usually in LrzXr zdqRlf kno-fv)
            phone_elem = page.query_selector('span.LrzXr.zdqRlf.kno-fv a span, span.LrzXr.zdqRlf.kno-fv')
            if phone_elem:
                enriched_data['phone'] = phone_elem.inner_text()
                
            # Note: Google's DOM updates frequently. The above selectors might need tuning.
                
        except Exception as e:
            print(f"Crawler encountered an error: {e}")
        finally:
            browser.close()
            
    return enriched_data

if __name__ == "__main__":
    print(crawl_google_knowledge_panel("속초 중앙시장 횟집"))
