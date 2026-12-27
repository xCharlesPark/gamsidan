# 종로구 의정감시단 홈페이지

종로구의회의 의정활동을 구민의 눈으로 기록하고 공개하는 사이트입니다. "구민이 보고 있습니다."

- 원칙: 비정파, 여야 동일 기준, 사실과 출처 중심, 점수·순위 없음
- 방식: GitHub Pages가 이 저장소의 파일로 사이트를 자동으로 만듭니다(Jekyll). 보고서 파일을 하나 추가하면 목록에 자동으로 반영됩니다.

## 안내 문서

- [보고서 올리는 법](docs/보고서-올리는-법.md)
- [의사록 갱신하는 법](docs/의사록-갱신하는-법.md)
- [보고서 양식](docs/보고서-양식.md)
- [jongnoeye.kr 도메인 연결하기](docs/도메인-연결.md)

## 폴더 구성

| 위치 | 내용 |
|---|---|
| `_reports/` | 보고서 한 편당 파일 하나 (검수 끝난 것만) |
| `_minutes/`, `_data/minutes_source.json` | 의사록 목록 자료(회의 정보와 안건 제목, 자동 생성). 회의록 본문은 [원자료 저장소](https://github.com/xCharlesPark/jongno-council-minutes)에만 둡니다 |
| `_data/members.yml` | 의원별 기록표 |
| `_config.yml` | 사이트 이름, 주소, 신청서 주소, 문의처 |
| `index.html`, `about.html` … | 홈, 단체 소개 등 고정 페이지 |
| `_layouts/`, `_includes/`, `assets/` | 디자인 (보통 고칠 일 없음) |
| `docs/` | 안내 문서 (사이트에는 나오지 않음) |

**주의:** 이 저장소는 공개입니다. 검수 전 초안, 실명 판정, 개인 연락처는 올리지 않습니다.

## 내 컴퓨터에서 미리 보기 (개발자용)

```
gem install jekyll
jekyll serve
```
