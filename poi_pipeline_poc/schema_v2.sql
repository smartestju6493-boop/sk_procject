-- =====================================================================
-- Schema v2: 리뷰/블로그 메뉴 사진 수집 + 여러 장 병합을 위한 확장
-- (api_server 시작 시 자동 실행됨. 여러 번 실행해도 안전 / 기존 데이터 유지)
-- =====================================================================

-- 가게 기본 정보 보강 (카카오 장소검색으로 추가한 가게의 전화/링크)
ALTER TABLE poi_baseline ADD COLUMN IF NOT EXISTS phone VARCHAR;
ALTER TABLE poi_baseline ADD COLUMN IF NOT EXISTS place_url VARCHAR;
ALTER TABLE poi_baseline ADD COLUMN IF NOT EXISTS source VARCHAR;

-- 메뉴 사진 1장 = 1행. 사진별 OCR 원문 / LLM 결과 / 검증 상태 / 촬영(업로드) 날짜를 보관
CREATE TABLE IF NOT EXISTS menu_images (
    id            SERIAL PRIMARY KEY,
    poi_id        VARCHAR NOT NULL REFERENCES poi_baseline(poi_id) ON DELETE CASCADE,
    source        VARCHAR NOT NULL,              -- naver_image | user_upload
    image_url     TEXT,                          -- 원본 출처 링크 (이미지 자체는 저장하지 않음)
    thumbnail_url TEXT,
    source_title  TEXT,                          -- 출처 글 제목 (블로그 제목 등)
    image_hash    VARCHAR NOT NULL,              -- URL 또는 파일 해시 (중복 분석 방지)
    photo_date    DATE,                          -- 사진 날짜 (URL 에서 추정 / 업로드일)
    status        VARCHAR NOT NULL DEFAULT 'pending', -- pending|parsed|not_menu|rejected|error
    ocr_text      TEXT,
    parsed        JSONB,
    confidence    INT,
    reason        TEXT,
    created_at    TIMESTAMP NOT NULL DEFAULT now(),
    processed_at  TIMESTAMP,
    UNIQUE (poi_id, image_hash)
);
CREATE INDEX IF NOT EXISTS idx_menu_images_poi ON menu_images (poi_id, status);
