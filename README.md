# 그 나라, 조달하고 건축하려면?

공식 원문에서 주체와 행위를 대조한 조달·사업형성·건축 항목을 국가별로 제공한다. 각 항목에서 적용 범위, 판본, 조문 또는 원본 PDF 면수를 확인할 수 있다. [공개 제도 대장](https://amnotyoung.github.io/overseas-procurement-100/)

## 공개 범위

[공개 모델·항목 수](data/catalog.json)와 [국가별 검수 대장](docs/country-review-register.md)은 같은 검토 기록에서 생성한다. KOICA 국가별 자료집은 해당 연도 안내로 표시한다. 각국 법령과 발주기관 규정, 기관 운영안내도 각각 대조한 판본과 적용 주체를 표시한다. 목록의 ‘도식 보기’를 열면 제도 전체의 목적과 기능별 업무 흐름이 보인다. 한 노드를 선택하면 그 역할·요건·원문을 확인하고, 근거가 있는 이전·다음 업무로 이동할 수 있다. 담당 주체별 보기와 Korea 100 Studio 세로판 SVG도 제공한다.

기존 44개 협력국과 KOICA에 대한 전체 조사 자료는 검수·보강용으로 보존한다. 미등재는 해당 국가에 제도가 없다는 뜻이 아니다. [전체 조사 자료](research/README.md) · [모델별 공개 여부](research/publication-status.md)

## 데이터와 빌드

- 검토한 본문과 원문 위치는 `publication/models/`, 발행기관·판본·원문 지문은 `publication/sources.json`에 있다. [공개 근거 작성법](publication/README.md)
- 공개 조달 모델은 `data/institutions/`, 건축 모델은 `data/construction-regulations/`, 전체 모델 목록은 `data/catalog.json`에 있다. [조달 데이터 계약](docs/data-contract.md) · [건축 데이터 계약](docs/construction-regulations-data-contract.md)
- `site/`는 GitHub Pages 배포 트리, `dist/`는 국가별 오프라인 단일 HTML이다. 재빌드할 때 철회한 상세 페이지, 옛 주소, 보드와 오프라인 파일도 제거한다.
- 원천 PDF와 국가별 추출문은 기존 `sources/`와 지역 자료집 디렉터리에 있다. 연구용 전체 모델·검수 문서는 `research/`에 둔다.

Python 3.9 이상, Node.js 20 이상, Poppler의 `pdftotext`를 사용한다.

```bash
npm ci
python3 tools/publication.py
python3 tools/validate.py
python3 tools/build_site.py
npm run build:construction-boards
python3 tools/check_public_site.py
python3 tools/check_public_sources.py
python3 -m unittest discover -s tests
```

`python3 tools/publication.py --check`는 공개 JSON과 문서의 원문 대조 결과를 검사한다. `check_public_sources.py`는 발행기관 파일의 지문, 웹페이지의 대조 구절, ALIO 최신 첨부판을 다시 확인한다. `python3 tools/check_research_render.py`는 전체 조사 코퍼스의 과거 렌더링 검사들을 별도 임시 디렉터리에서 실행한다. 정상적인 공개 빌드는 검토용 렌더링을 배포 경로에 복사하지 않는다.

## 원작

이 저장소의 사이트 구조·빌드 도구·저작 방식은 [korea100](https://github.com/hosungseo/korea100)과
[korea100studio](https://github.com/hosungseo/korea100studio)에서 가져왔다.

조달 도메인을 제도 구조도로 다루는 틀은 [how-did-they-do-all-that-procurement](https://github.com/Milkbuttercheese2/how-did-they-do-all-that-procurement)를
따랐다. korea100을 공공조달로 옮긴 작업이며, 이 저장소는 그 접근을 국내 조달에서 협력국 조달로 확장한 것이다.

세 저장소 모두 MIT 라이선스이며, 원저작권 표시는 [LICENSE](LICENSE)에 그대로 남겨 두었다.

## PR 미리보기와 운영 배포

1. 모든 변경은 `main` 대상 Pull Request로 올린다.
2. `Build PR Preview`는 쓰기 권한 없이 PR을 검증·빌드하고 정적 artifact만 만든다.
3. `main`에 고정된 `Publish PR Preview`가 artifact를 실행하지 않고 검사한 뒤 전용 공개 저장소 `amnotyoung/overseas-procurement-100-preview`의 `/pr-{번호}/`에 게시한다.
4. 게시 URL에서 정확한 커밋 SHA를 확인한 뒤 PR에 미리보기 댓글, **View deployment**, `Preview Published` 상태가 표시된다.
5. 사람이 미리보기를 확인하고 승인하기 전에는 병합하지 않는다. 승인·병합 후에만 기존 `Deploy GitHub Pages`가 운영 사이트를 배포한다.
6. `Reconcile PR Previews`가 15분마다 열린 PR과 대조해 종료된 PR의 미리보기와 deployment를 정리한다.

저장소 정책이 Actions bot의 PR 댓글 작성을 제한할 수 있으므로 댓글은 보조 기능이다. **View deployment**와 `Preview Published`의 실제 URL이 미리보기의 권위 있는 진입점이며, 댓글 실패가 게시·상태·정리를 막지 않는다.

미리보기 게시 권한은 전용 저장소 한 곳에만 유효한 deploy key로 제한하고, 키는 `main`만 접근 가능한 `preview-publisher` Environment secret에 둔다. PR 빌드는 읽기 권한만 가지며, 게시기는 PR artifact를 정적 데이터로만 취급한다. 다운로드한 ZIP은 SHA-256, 경로, 파일형식, 개수, 압축·해제 용량을 검사한 뒤 신뢰된 게시기로만 푼다. 자동 미리보기는 같은 저장소에서 만든 PR만 대상으로 한다. 루트 상대 URL 검사는 `/pr-{번호}/` 하위경로 호환성을 위한 보조 검사이며 실행 코드의 완전한 보안 격리를 뜻하지 않는다.

`main` 보호 규칙은 직접 push를 막고 `validate`와 `Preview Published`를 필수 상태로 요구한다. 승인 리뷰 수는 0이며, 화면 검토 완료 여부는 PR 체크리스트를 사람이 확인한 뒤 병합으로 확정한다.

전용 저장소와 배포 경로는 운영 배포와 분리되지만 두 GitHub Pages URL은 모두 `amnotyoung.github.io` 아래라 웹 origin 자체는 같다. 따라서 이 미리보기는 로그인·쿠키·민감정보를 다루지 않는 공개 정적 사이트 검토용으로만 사용한다. origin 격리가 필요한 서비스에는 별도 도메인이나 별도 호스트를 사용해야 한다.

최초 도입 PR에서는 `workflow_run` 게시기가 아직 `main`에 없으므로 자동 게시가 시작되지 않는다. 이 PR만 검증된 로컬 빌드를 전용 Preview Pages에 수동 게시하고 실제 URL 확인 뒤 `Preview Published` 상태를 1회 기록한다. 병합 후에는 별도 canary PR에서 자동 build → publish → 상태 갱신 → 정리 전 과정을 확인하며, 이후에는 수동 상태 기록을 사용하지 않는다.

canary가 통과하면 branch protection의 `Preview Published` required check를 GitHub Actions App에서 생성된 상태로 고정해 같은 이름의 수동 상태가 gate를 대신하지 못하게 한다. 아래 명령은 이미 GitHub Actions App에 묶인 `validate` check의 App ID를 재사용하면서 기존 required check 목록을 보존한다. `canary_pr`만 실제 PR 번호로 바꿔 실행한다.

```bash
repo_slug=amnotyoung/overseas-procurement-100
branch_name=main
canary_pr=123

required_checks="$(gh api "repos/$repo_slug/branches/$branch_name/protection/required_status_checks")"
actions_app_id="$(jq -er '
  [.checks[] | select(.context == "validate" and .app_id != null) | .app_id]
  | unique
  | if length == 1 then .[0] else error("validate App ID is not unique") end
' <<< "$required_checks")"
test "$(jq '[.checks[] | select(.context == "Preview Published")] | length' <<< "$required_checks")" = 1

jq --argjson actions_app_id "$actions_app_id" '
  {
    strict: .strict,
    checks: [
      .checks[]
      | if .context == "Preview Published"
        then .app_id = $actions_app_id
        else .
        end
    ]
  }
' <<< "$required_checks" \
  | gh api --method PATCH \
      "repos/$repo_slug/branches/$branch_name/protection/required_status_checks" \
      --input -

test "$(gh api "repos/$repo_slug/branches/$branch_name/protection/required_status_checks" \
  --jq '.checks[] | select(.context == "Preview Published") | .app_id')" = "$actions_app_id"
gh pr checks "$canary_pr" --repo "$repo_slug"
```

마지막 두 명령에서 App ID 비교가 성공하고 canary의 `Preview Published`가 통과해야 고정이 완료된 것이다. 이후 수동 상태 기록은 사용하지 않는다.

## 소비자 저장소 업데이트 알림

국가보고서 스킬의 개발과 자동 연동은 현재 보류 중이다. 2026년 11월 12일에
이 저장소의 발신 워크플로와 국가보고서 저장소의 수신 워크플로가 수동 중지됐다.

이 저장소의 `Notify dependency consumers`와 국가보고서 저장소의
`Update repository dependencies`가 활성화돼 있으면, `main`의 CI 성공 뒤에
`dependency-updated` 이벤트로 원천 커밋 SHA를 전달한다. 국가보고서 저장소는
세 조달 제도축의 데이터 계약을 검증하고 해당 SHA를 기록하는 잠금파일 갱신 PR을 만든다.
잠금파일의 SHA는 마지막으로 계약을 검증한 판본이다. 국가보고서의 조달 모델 조회기는
원천 저장소의 `main`에서 모델을 읽는다. [조회기 소스](https://github.com/amnotyoung/io-mcp/blob/c3d3813963f0c5758b2a22f9bef3e966ab143414/src/procurement-client.mjs#L10)

자동 연동을 운영할 때는 `country-report-skill`의 **Contents: write**만 허용한
fine-grained personal access token을 Actions secret `DEPENDENCY_DISPATCH_TOKEN`으로 사용한다.

## 라이선스

소스 코드·템플릿·도구는 [MIT 라이선스](LICENSE)를 따른다.

**데이터는 별개다.** KOICA 참여전략 자료집, 각국 법령, 정부 간행물, 그 밖의 원문은 각 출처의
조건을 그대로 유지한다. 이 저장소가 그 조건을 바꾸지 않는다. 재배포하거나 인용하기 전에
`verification.sources`의 원출처와 그 이용 조건을 확인해야 한다.
