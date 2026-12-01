# data/geo: 지역 간 왕복 시간 표

지연 모델에 넣을 지역 간 왕복 시간(ms)이다. 퍼블릭 클라우드 지역 아홉 곳의 9x9 표를 두 가지 출처로 만들었다.

모든 수치는 아래 출처 페이지를 2026년 12월 1일(KST, 2026-11-30T20:53Z)에 직접 열어 추출했다. 기억에 기댄 값은 없다.

| 파일 | 내용 |
| --- | --- |
| `rtt_azure.csv` | 주 표. Microsoft 공식 문서의 Azure 지역 간 중앙값 왕복 시간. 9x9 대칭 |
| `rtt_aws_cloudping.csv` | 강건성 확인용. cloudping.co의 AWS 지역 간 중앙값. 9x9 대칭 |

출처 원문은 이 저장소에 두지 않았다. 원문은 `/mnt/data8tb/jypark/bigdata-course/geo/raw/`에 있다.

CSV 형식은 이렇다.

- 첫 행은 헤더이고, 첫 열은 지역 이름이다.
- 행과 열의 순서는 같다.
- 대각선은 0이다.
- 단위는 ms다.
- 두 표는 출처가 다르다. 한 표 안에서 섞지 않았다.

## 지역 순서

두 파일이 같은 순서를 쓴다. `analysis/placement.py`는 이 순서대로 세 곳씩 묶어 대륙으로 본다(0~2, 3~5, 6~8).

| 번호 | 대륙 | `rtt_azure.csv` (물리적 위치) | `rtt_aws_cloudping.csv` (cloudping 표기) |
| --- | --- | --- | --- |
| 1 | 북미 | East US (Virginia) | us-east-1, US East (N. Virginia) |
| 2 | 북미 | West US 2 (Washington) | us-west-2, US West (Oregon) |
| 3 | 북미 | Canada Central (Toronto) | ca-central-1, Canada (Central) |
| 4 | 유럽 | North Europe (Ireland) | eu-west-1, Europe (Ireland) |
| 5 | 유럽 | Germany West Central (Frankfurt) | eu-central-1, Europe (Frankfurt) |
| 6 | 유럽 | France Central (Paris) | eu-west-3, Europe (Paris) |
| 7 | 아시아·태평양 | Japan East (Tokyo, Saitama) | ap-northeast-1, Asia Pacific (Tokyo) |
| 8 | 아시아·태평양 | Korea Central (Seoul) | ap-northeast-2, Asia Pacific (Seoul) |
| 9 | 아시아·태평양 | Southeast Asia (Singapore) | ap-southeast-1, Asia Pacific (Singapore) |

## rtt_azure.csv (주 출처)

- 출처: Microsoft Learn, "Azure network round-trip latency statistics"
  https://learn.microsoft.com/en-us/azure/networking/azure-network-latency
- 지역의 물리적 위치 출처: "Azure regions list"
  https://learn.microsoft.com/azure/reliability/regions-list
- 출처가 적은 날짜는 이렇다. "The current dataset dates from *July 30, 2026* and covers the 30-day period ending on *July 30, 2026*." 페이지 메타데이터는 `ms.date` 2026-07-30, `updated_at` 2026-08-20이다.
- 값의 뜻은 지역 간 왕복 시간의 중앙값(P50)이다. 30일 창이고 단위는 ms다. 출처 원문은 이렇다.
  - "Azure measures round-trip latency using internal network probes that continuously monitor the performance of the Azure backbone network. ... The measurements are collected in 1-minute intervals"
  - "The following tabs show the monthly percentile P50 round-trip times between Azure regions for a 30-day window. Latency values are in milliseconds (ms)."
- 출처 표는 방향별 값이다("Each latency value is directional"). 이 파일은 두 방향의 산술평균으로 대칭을 만들었다. 원문이 정수 ms라서 평균에 .5가 생긴다.
- 36개 쌍 중 16개는 두 방향 값이 같다. 20개는 다르다. 가장 큰 차이는 9 ms(Germany West Central에서 Korea Central 244, 반대 방향 235)다. 그다음은 5 ms(France Central에서 Korea Central 239, 반대 방향 234)이고, 나머지는 2 ms 이하다.
- 출처 표에서 같은 지역 칸은 비어 있다(지역 안 값을 주지 않는다). 형식에 맞춰 0으로 채웠다.
- 빠진 쌍은 없다. 아홉 지역의 방향별 72칸이 모두 출처에 있다.
- 검증은 이렇게 했다. 페이지의 탭별 표 2,916칸과 CSV 블록이 모두 일치했다. CSV 블록 55줄이 페이지 HTML에 그대로 있는 것도 확인했다.
- 출처는 "Expect an update to these tables every 6 to 9 months"라고 적고 있다.

## rtt_aws_cloudping.csv (강건성 확인)

- 출처: cloudping.co "AWS Region Latency Matrix" https://www.cloudping.co/
  - 수치는 이 페이지의 표가 부르는 엔드포인트에서 받았다. https://www.cloudping.co/api/latencies?percentile=p_50&timeframe=1M
  - 측정 방법의 출처는 프로젝트 저장소의 README와 소스 코드다. https://github.com/mda590/cloudping.co (`ping_from_region/app.py`, `scheduled_functions/chalicelib/calculate_avgs.py`, `cloudping-api/app.py`)
  - 소개 페이지는 https://www.cloudping.co/about 이다. 이 프로젝트는 AWS와 관계가 없다고 적혀 있다("This project is in no way associated with Amazon or AWS.").
- 출처가 적은 날짜는 없다. 페이지와 API 응답 어디에도 날짜가 없다. 2026-11-30T20:53Z에 받았다. `1M`은 집계 시점에서 30일을 거슬러 가는 이동 창이다(코드의 `timedelta(days=30)`). 대략 2026-10-31부터 2026-11-30까지로 보면 된다. 정확한 집계 시각은 확인하지 못했다.
- 값의 뜻은 이렇다. 각 지역의 Lambda 함수가 다른 지역의 `dynamodb.<region>.amazonaws.com:443`에 TCP 연결을 맺는 데 걸린 시간(ms)이다.
  - 6시간마다(UTC 00, 06, 12, 18시) 실행한다.
  - 한 번에 5회 연결(제한 시간 1초)의 평균을 표본 하나로 저장한다.
  - API의 `p_50`은 창 안의 표본들의 중앙값이다.
  - 원문은 "Runs every 6 hours in each active AWS region", "Measures TCP connection time to AWS service endpoints"다.
- TCP 연결 시간은 SYN과 SYN-ACK 한 번의 왕복이므로 왕복 시간에 해당한다. 다만 코드가 호스트 이름으로 `connect()`를 부르기 때문에 DNS 조회 시간이 들어간다. 순수한 망 왕복보다 조금 크게 나온다.
- 30일 창의 방향별 표본은 약 120개(하루 4회 x 30일)로 추정한다. Azure의 1분 간격보다 훨씬 성기다.
- API는 `data[from][to]`를 준다. 이 파일은 두 방향의 산술평균이다(소수 둘째 자리 반올림).
- 출처에는 지역 안 값이 있다. 30일 중앙값은 us-east-1 1.55, us-west-2 8.93, ca-central-1 1.09, eu-west-1 1.47, eu-central-1 1.58, eu-west-3 1.42, ap-northeast-1 1.36, ap-northeast-2 1.61, ap-southeast-1 1.20 ms다. 형식에 맞춰 0으로 바꿨다.
- 빠진 쌍은 없다. 35x35 전체에 빈 칸이 없다.
- us-west-2는 주의가 필요하다.
  - us-west-2로 들어가는 값이 반대 방향보다 8개 쌍 모두에서 6.7~7.4 ms 크다.
  - us-west-2의 지역 안 값도 8.93 ms다. 나머지 여덟 지역(1.1~1.6 ms)보다 유독 크다.
  - us-west-2 DynamoDB 엔드포인트 쪽의 고정 오버헤드로 보인다. 원인은 확인하지 못했다. 망 거리와는 무관해 보인다.
  - 그래서 이 파일의 us-west-2 행과 열은 평균 과정에서 약 3.5 ms 부풀었다.
  - 원하면 원문의 us-west-2에서 X로 가는 방향 값만 쓰면 된다. us-east-1 62.43, ca-central-1 60.58, eu-west-1 118.28, eu-central-1 144.01, eu-west-3 135.78, ap-northeast-1 99.47, ap-northeast-2 119.22, ap-southeast-1 174.23이다.
- 창은 Azure가 30일 중앙값이라서 `1M`으로 맞췄다. 같은 아홉 지역에서 `1Y` 대칭값과의 차이는 최대 5.73 ms다(us-west-2와 ap-southeast-1, 177.79 대 172.06). `1D`와는 최대 1.92 ms다.

## 관측된 범위

대칭 표 기준이고 단위는 ms다.

| 구간 | Azure | AWS (cloudping) |
| --- | --- | --- |
| 북미 안 | 18 ~ 72 | 16.11 ~ 66.11 |
| 유럽 안 | 12 ~ 26.5 | 10.18 ~ 21.65 |
| 아시아·태평양 안 | 29.5 ~ 72 | 34.61 ~ 69.94 |
| 북미와 유럽 | 72 ~ 154.5 | 68.71 ~ 147.36 |
| 북미와 아시아·태평양 | 100.5 ~ 224 | 102.99 ~ 221.44 |
| 유럽과 아시아·태평양 | 162 ~ 239.5 | 158.45 ~ 248.83 |

같은 번호끼리 비교한 36개 쌍에서 Azure와 AWS의 차이는 중앙값 4.5 ms, 평균 6.0 ms, 최대 22.5 ms다(Ireland와 Tokyo, Azure 226, AWS 203.54). Azure 값을 AWS 값으로 나눈 비율의 중앙값은 1.04다.

## 주의

- 두 출처 모두 왕복 시간이다. 편도가 필요하면 2로 나눈다. 이때는 경로가 대칭이라고 가정한 것이다.
- 두 출처 모두 클라우드 사업자 백본을 지나는 데이터센터 사이의 지연이다. 일반 인터넷 사용자 구간의 지연이 아니다.
- 대칭 표는 방향별 값의 평균이다. 출처 표에 그대로 있는 숫자가 아니다. 인용할 때는 "두 방향 평균"이라고 밝히거나 원문의 방향별 값을 쓴다.
- 두 사업자의 지역 위치가 완전히 같지는 않다. Azure West US 2는 Washington이고 AWS us-west-2는 Oregon이다. Azure Canada Central은 Toronto다. AWS ca-central-1은 cloudping이 "Canada (Central)"로만 적는다. 도시는 이번에 연 출처에서 확인하지 못했다.
- AWS 수치는 제3자 프로젝트(cloudping.co)의 측정이다. AWS가 공식으로 발표한 값이 아니다. AWS가 직접 공개한 지역 간 지연 표는 이번에 확인하지 않았다.
- 시도하지 않은 출처가 있다. Google Cloud(Performance Dashboard, gcping)와 WonderNetwork다. 열기에 실패한 페이지는 없다.
- 북미 세 번째 지역으로 Central US(Iowa) 같은 곳을 쓰려면 원문의 전체 표에서 같은 방식(두 방향 평균)으로 뽑는다.
