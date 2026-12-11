import json
import logging
from sqlalchemy import create_engine, text
from datetime import datetime

# Setup basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DB_URL = "postgresql://poi_user:poi_password@127.0.0.1:5433/poi_db"
INPUT_JSONL = "poi_enriched_batch.jsonl"

# Dummy mapping from filename to poi_id for the POC
# In a real environment, filenames would typically include the poi_id (e.g., pub_001_menu.jpg)
FILENAME_TO_POI = {
    "sample_menu.jpg": "pub_001",
    "sample_menu.jfif": "pub_002"
}

def load_enriched_data():
    engine = create_engine(DB_URL)
    
    # 1. Read JSONL file
    records = []
    try:
        with open(INPUT_JSONL, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    except FileNotFoundError:
        logging.error(f"지정된 JSONL 파일({INPUT_JSONL})을 찾을 수 없습니다.")
        return
        
    logging.info(f"총 {len(records)}개의 파싱된 데이터를 읽었습니다.")
    
    # 2. Update the Database
    success_count = 0
    with engine.begin() as conn:
        for record in records:
            source_file = record.pop('source_file', None)
            poi_id = FILENAME_TO_POI.get(source_file)
            
            if not poi_id:
                logging.warning(f"매핑 실패: {source_file}에 해당하는 poi_id가 없습니다.")
                continue
                
            # Convert the remaining dict (hours, closed_days, menu) into JSON for Postgres JSONB
            menu_json_str = json.dumps(record, ensure_ascii=False)
            
            # Since poi_enriched doesn't have a UNIQUE constraint explicitly in init_db.sql,
            # we'll use an UPDATE first. If no rows affected, we INSERT.
            
            update_sql = text("""
                UPDATE poi_enriched 
                SET llm_parsed_menu = CAST(:menu_json AS jsonb), 
                    last_llm_sync = :now
                WHERE poi_id = :poi_id
            """)
            
            result = conn.execute(update_sql, {
                "menu_json": menu_json_str, "now": datetime.now(), "poi_id": poi_id
            })
            
            if result.rowcount == 0:
                insert_sql = text("""
                    INSERT INTO poi_enriched (poi_id, llm_parsed_menu, last_llm_sync)
                    VALUES (:poi_id, CAST(:menu_json AS jsonb), :now)
                """)
                conn.execute(insert_sql, {
                    "poi_id": poi_id, "menu_json": menu_json_str, "now": datetime.now()
                })
                
            logging.info(f"DB 저장 성공: {source_file} -> {poi_id}")
            success_count += 1
            
    logging.info(f"총 {success_count}건의 데이터가 poi_enriched 테이블에 적재되었습니다.")

if __name__ == "__main__":
    print("=====================================================")
    print("Phase 3: Load Enriched Data (LLM Parsed Menu) to DB")
    print("=====================================================")
    load_enriched_data()
