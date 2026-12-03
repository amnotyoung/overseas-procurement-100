# 공개 건축 데이터 계약

`data/catalog.json`에 공개한 건축 제도축을 개별적으로 등재한다. 국가별 `data/construction-regulations/{country}.json`의 `publicModels`와 `processBoard`에는 그 국가에서 원문을 확인한 항목만 있다. `nodeIds`는 같은 국가 자료의 노드를 가리키며, 각 노드의 `refs`는 법령·기관 안내와 근거 조문 또는 절을 가리킨다. `procedureScope`에서 항목별 적용 범위를 확인할 수 있다.

기존 3축 소비자용 `data/construction-regulations/manifest.json`에는 세 축에 **각각 한 개 이상의 공개 항목**이 있는 국가를 등재한다. 일부 축만 준비된 국가의 확인 항목은 전체 공개 목록에서 계속 제공한다. 빈 질문·허가목록은 별도 검토한 항목이 없다는 뜻이다. 허가가 면제된다는 뜻으로 해석하지 않는다. [공개 모델 목록](../data/catalog.json) · [원문 검토 기준](../publication/README.md)

제도축의 `workflow`는 공개 범위의 업무 목적이다. 노드의 `lane`은 담당 주체, `stage`는 기능 구간, `purpose`는 그 노드의 역할을 가리킨다. 제도축 `edges`와 국가 `processBoard.edges`는 같은 원문 대조 기록에서 나온다. `outcomes`에 연결한 조건별 결과는 노드 안에 표시한다.
