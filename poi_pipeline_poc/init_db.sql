-- 1. PostGIS 확장 활성화 (공간 쿼리용)
CREATE EXTENSION IF NOT EXISTS postgis;

-- 2. 기초 베이스라인 테이블 (Level 0 + Level 1)
CREATE TABLE IF NOT EXISTS poi_baseline (
    poi_id VARCHAR PRIMARY KEY,      -- 고유 식별자
    name VARCHAR NOT NULL,           -- 상호명
    road_address VARCHAR,            -- 도로명 주소 (텍스트 매칭용)
    geom geometry(Point, 4326),      -- 공간 좌표 (EPSG:4326 위경도)
    category VARCHAR,                -- 업종 카테고리
    last_naver_sync TIMESTAMP        -- Level 1 (네이버) 갱신일
);

-- 빠른 공간 검색(ST_DWithin 연산 등)을 위한 GIST 공간 인덱스 생성
CREATE INDEX IF NOT EXISTS idx_poi_baseline_geom ON poi_baseline USING GIST (geom);

-- 3. 데이터 보강 테이블 (Level 2 + Level 3)
CREATE TABLE IF NOT EXISTS poi_enriched (
    poi_id VARCHAR REFERENCES poi_baseline(poi_id),
    business_hours JSONB,            -- 구글 SerpApi 수집 영업시간
    phone VARCHAR,                   -- 연락처
    rating FLOAT,                    -- 구글 사용자 평점
    llm_parsed_menu JSONB,           -- VLM을 통해 추출한 비정형 데이터 (메뉴/가격 등)
    last_google_sync TIMESTAMP,      -- 구글 데이터 동기화 시간
    last_llm_sync TIMESTAMP,         -- VLM 에이전트 갱신 시간
    next_sync_due TIMESTAMP          -- 차등 업데이트 예정일
);
