import sys
sys.stdout = open('output_log.txt', 'w', encoding='utf-8')
sys.stderr = sys.stdout

import os
import pandas as pd
from sqlalchemy import create_engine, text

DB_URL = "postgresql://poi_user:poi_password@127.0.0.1:5433/poi_db"

def insert_into_db(df):
    engine = create_engine(DB_URL)
    
    insert_query = text("""
        INSERT INTO poi_baseline (poi_id, name, road_address, geom, category, last_naver_sync)
        VALUES (:poi_id, :name, :address, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), :category, NULL)
        ON CONFLICT (poi_id) DO UPDATE SET
            name = EXCLUDED.name,
            road_address = EXCLUDED.road_address,
            geom = EXCLUDED.geom;
    """)
    
    success_count = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            try:
                conn.execute(insert_query, {
                    "poi_id": f"pub_{row['pub_id']}",
                    "name": row['name'],
                    "address": row['address'],
                    "lng": float(row['lng']),
                    "lat": float(row['lat']),
                    "category": row['category']
                })
                success_count += 1
            except Exception as e:
                print(f"[!] ID {row['pub_id']} Insert Error: {e}")
                
    print(f"[*] DB Load Complete: {success_count} records saved to poi_baseline.")

if __name__ == "__main__":
    print("=====================================================")
    print("Phase 2: Level 0 Data Loading Pipeline (Mock)")
    print("=====================================================")
    
    # Bypass reading from file to avoid Unicode issues on Windows PoC
    # In production, this will be: pd.read_csv("gangwon_poi.csv", encoding="cp949")
    mock_data = [
        {"pub_id": "001", "name": "만석닭강정 (Manseok)", "si_gun_gu": "Sokchosi", "category": "Food", "address": "Sokcho Road 72", "lng": 128.5901, "lat": 38.2045},
        {"pub_id": "002", "name": "봉포머구리집 (Bongpo)", "si_gun_gu": "Sokchosi", "category": "Food", "address": "Sokcho Road 223", "lng": 128.5857, "lat": 38.2202},
        {"pub_id": "003", "name": "칠성조선소 (Chilsung)", "si_gun_gu": "Sokchosi", "category": "Cafe", "address": "Sokcho Road 45", "lng": 128.5860, "lat": 38.1990}
    ]
    
    df = pd.DataFrame(mock_data)
    insert_into_db(df)
