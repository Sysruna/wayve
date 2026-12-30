# Sysruna / wayve

100% ToS 준수·제로-시크릿 LLM 정책, SAAR 스티키 캐시 어피니티 및 비용 최적화 심(`:8791`)입니다.

[English README](./README.md) · [`llms.txt`](./llms.txt) · [`llms-full.txt`](./llms-full.txt) · [서비스 매니페스트](./manifest/sysruna-service.json) · [쇼케이스](https://www.sysruna.com/oss/wayve?lang=ko)

## 핵심 기능
- 공식 API / BYOK / 로컬 모델 전용 ToS 안전 LLM 라우터 심
- 결정론적 프롬프트·스키마 압축기(`/v1/optimize/compact`)
- Bifrost, LiteLLM, OmniRoute 등 교체 가능한 업스트림 어댑터 지원

## 빠른 시작
```bash
git clone https://github.com/Sysruna/wayve.git
```

## 생태계 호환성 및 라이선스
- **독립 실행 우선**: 다른 모듈 없이 단독으로 설치·실행·검증할 수 있습니다.
- **공통 계약**: Draft 2020-12 JSON Schema(`v0.2.2` 바이트 잠금) 및 RFC 9457 Problem Details 준수.
- **MSA 오케스트레이션**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon) 뒤에 표준 HTTP/MCP 인터페이스로 연결됩니다.
- **라이선스 및 기여**: `Apache-2.0` (`git commit -s` DCO 1.1 서명 필수). 보안 제보: [`SECURITY.md`](./SECURITY.md) / `space@sysruna.com`.
