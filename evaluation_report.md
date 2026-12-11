# 성능 평가 결과 리포트 (Quality Evaluation Report)

두 가지 방식(`PaddleOCR+LLM` 투 스테이지 vs `Qwen2.5-VL` VLM 단일)에 대해 샘플 이미지를 통과시켜 비교 평가를 진행했습니다.

## 테스트 결과 요약

| 평가 항목 | 1. PaddleOCR + Qwen2.5 (Text) | 2. Qwen2.5-VL (Vision) |
| --- | --- | --- |
| **작동 여부** | 성공 (JSON 정상 출력) | 실패 (Null 반환) |
| **소요 시간** | 약 50초 / 이미지장 | N/A (초기 구동 에러) |
| **정확도(이슈)** | 오타 일부 발생 ("된장피개", "주혁함") | N/A |

### 🚨 VLM 파이프라인(Qwen2.5-VL) 실패 원인 분석
Ollama 내부 로그와 직접적인 구동 테스트([test_qwen.py](file:///c:/sk_procject/poi_pipeline_poc/test_qwen.py))를 통해 원인을 확인한 결과, **로컬 하드웨어(GPU/RAM) VRAM 메모리 부족(OOM: Out Of Memory) 현상**으로 밝혀졌습니다.
- 에러 메시지: `{'error': 'model requires more memory than is available...}`
- VLM 모델인 `qwen2.5vl:7b`은 이미지 텐서를 처리하기 위해 대량의 메모리를 요구하나 시스템 메모리가 부족하여 동작하지 못합니다.

## 결론 및 다음 단계 제안
Garbage In, Garbage Out 방지 및 스키마 고정을 위한 추출 엔진으로 현재 하드웨어 환경에서 구동 가능한 **[1번: PaddleOCR + LLM 투 스테이지] 방식을 우선 확정**해야 합니다.

성능 평가가 완료되었으므로, 다음 단계인 **"배치 처리(Batch Processing) 자동화"**로 넘어가 다수의 더미 데이터를 안정적으로 JSONL로 변환해 보는 작업을 진행할 것을 권장합니다!
