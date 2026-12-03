# 공개 조달 데이터 계약

`data/manifest.json`은 하나 이상의 공개 조달 항목을 가진 국가와 제도축을 열거한다. `data/institutions/{slug}.json`은 국가, 축, 캔버스, 출처, 검증과 절차 노드를 제공한다. `publication.coverage = reviewed-steps-only`인 모델에서 `full`은 캔버스와 절차 블록이 제공된다는 뜻이다. 절차 전체의 완결성을 표시하지 않는다.

`process.nodes[]`에는 원문과 대조한 주체·행위 및 `legal_basis[]`가 있다. 각 근거의 발행기관·판본·위치·URL을 함께 읽는다. `verification.sources[]`에는 확인일과 원문 지문이 있다. 연도별 KOICA 사업 안내와 국가의 법적 의무는 `publication.label`과 `scope`로 식별한다. 확인한 연결이 없는 항목의 `edges`는 빈 배열이다.

`data/catalog.json`에서 건축을 포함한 공개 범위와 모델별 항목 수를 확인할 수 있다. 미등재 축의 이전 파일과 상세 주소는 제공하지 않는다. [원문 검토 기준](../publication/README.md)

모델의 `process.purpose`와 목록의 `workflow`는 확인한 업무의 목적을 요약한다. 노드의 `stage`와 `purpose`는 기능 구간과 역할이다. `signals`와 `outcomes`는 각각 지도에 표시할 참고 값과 조건별 결과를 같은 노드의 `facts` 라벨로 가리킨다. `process.edges[]`에는 출발·도착 ID, 연결 유형과 조건, 대조일, `legal_basis`가 있다. 한 노드 안의 결과는 별도 절차로 집계하지 않는다. `diagramPath`는 공개 사이트 기준 세로판 SVG 경로이며 `transitions`는 단계 간 연결 수다.
