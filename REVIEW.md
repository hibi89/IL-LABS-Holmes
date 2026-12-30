# 두 사람이 검증 결과를 주고받는 방법 · 0.3

예시 역할은 기준 담당자와 재현 담당자다. 혼자 시연해도 된다. 아래 예제는 공개 합성 자료여서 정답이 보인다. 블라인드 평가를 하려면 기준 담당자가 별도로 만든 기준 파일을 관찰 결과 고정 전까지 비공개로 둔다.

## 1. 기준 담당자가 작업 전에 할 일

[표 기준](examples/rows-plan.json)이나 [이력 기준](examples/events-plan.json)을 복사한다. 약속(claim), 사건 번호(case_id), 자료 유형(kind), 올바른 결과(reference), 출처와 상위 근거(lineage)를 채운다. 입력은 [파일 규격](FIELD.md)을 따른다. 권한은 compare-only로 고정한다.

PowerShell에서 압축을 푼 폴더로 이동해 실행한다.

~~~powershell
$anchor = python -B review.py pin examples/rows-plan.json
$anchor
~~~

출력된 64자 기준 지문을 별도로 보관한다. 결과가 나온 뒤 지문을 다시 만들어 교체하면 기준 변경을 탐지할 수 없다. 이 기능은 서명이나 시각 인증을 제공하지 않는다.

## 2. 실행 담당자가 기록할 것

[표 결과](examples/rows-run.json)나 [이력 결과](examples/events-run.json)에 수정 전과 후의 관찰값을 입력한다. revision은 각 판본을 구별할 수 있는 값, data는 관찰한 세 칸짜리 행 배열이다. lineage는 결과를 계산한 직접 출처부터 공통으로 사용한 가공 자료나 함수까지 각각 적는다. 출처를 모르면 독립 검증에 사용하지 않는다. 두 판본이 같은 수집기를 쓰는 것은 허용한다. 기준과 관찰이 동일한 계산 근거를 재사용하면 미확인으로 처리한다. 사람이 빠뜨린 공통 근거는 자동 발견할 수 없다.

관찰 자료를 고정한 뒤 기준 담당자가 비교한다. 다음은 같은 PowerShell 창에서 이어서 실행하는 예다.

~~~powershell
$run = python -B review.py compare examples/rows-plan.json examples/rows-run.json reports/rows --anchor $anchor
$code = $LASTEXITCODE
$run
$receipt = ($run | ConvertFrom-Json).receipt
$code
~~~

reports/rows/report.html로 근거와 두 판본의 차이를 확인한다. report.json에는 기계용 판정, manifest.json에는 두 보고서의 지문이 남는다. 출력된 receipt는 별도로 보관한다. 입력과 보고서는 외부로 전송되지 않는다. 지정한 폴더에 원문이나 민감한 값이 저장될 수 있다.

## 3. 다른 환경에서 재현하기

같은 판본의 HOLMES와 허용된 입력 두 파일, 보고서 폴더를 사용한다. 별도로 보관한 기준 지문과 영수증을 각각 $anchor와 $receipt에 넣는다. 줄바꿈과 인코딩까지 그대로 복사한다.

~~~powershell
python -B review.py verify examples/rows-plan.json examples/rows-run.json reports/rows --anchor $anchor --receipt $receipt
$LASTEXITCODE
~~~

이력은 위 세 단계의 rows를 모두 events로 바꿔 실행한다. 비교하다 중단되면 같은 compare 명령을 다시 실행한다. 동일한 파일은 재사용하고 없어진 파일만 채운다. 내용이 충돌하면 기존 파일을 그대로 두고 중지한다.

| 종료 코드 | 판정 |
|---|---|
| 0 | 수정 후 자료가 기준과 일치한다. |
| 1 | 수정 후 자료에도 차이가 남았다. |
| 2 | 출처 중복, 권한·입력·기준 변경, 보고서 충돌 또는 오류로 확인할 수 없다. |

reproduced가 true이면 지정한 보고서를 같은 내용으로 다시 계산했다는 의미다. 실패 판정도 재현할 수 있다. 외부 프로그램을 직접 실행하거나 원본의 진위를 증명하지 않는다. 검증기와 구현이 같은 결함을 공유할 수 있으므로 별도로 작성한 기준이 필요하다.

## 시험 범위

표와 이력 양쪽에서 report.json 작성 직후 실제 별도 프로세스를 끝내고 재실행했다. 원래 JSON의 수정 시각이 유지되고 나머지 두 파일이 복구됐는지 확인했다. HTML을 바꾼 뒤에는 재검증과 덮어쓰기가 모두 중지됐다. 전원 차단과 디스크 고장은 시험하지 않았다.
