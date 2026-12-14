# Data sources and reuse | 資料來源與再利用

Public accessibility and an open-source software license do not themselves authorize redistribution of all underlying content. This document records source categories identifiable from the repository, not a completed legal or licensing audit.

| Source | Project use | Reference |
| --- | --- | --- |
| NTHU shuttle notices | Campus timetable updates and exceptions | [Official notices](https://affairs.site.nthu.edu.tw/p/403-1165-1065-1.php?Lang=zh-tw) |
| Ministry of Transportation and Communications TDX | Selected routes, stops, schedules and operational alerts | [TDX API documentation](https://tdx.transportdata.tw/api-service/swagger) |
| Highway Bureau bus information | Schedule cross-checking and reviewed exceptions | [Public bus information](https://www.taiwanbus.tw/) |
| Directorate-General of Personnel Administration | Closure notices, calendar and holiday information | [Closure notices](https://www.dgpa.gov.tw/typh/daily/nds.html), [calendar dataset](https://data.gov.tw/dataset/14718) |
| Bus operators | Route-specific verification | [Central routes](docs/transit-central.md), [southern routes](docs/transit-south.md), [sync notes](docs/transit-sync.md) |

## License boundaries

- MIT applies to original project-owned software and documentation only, to the extent contributors can grant those rights.
- Upstream schedules, notices, source-derived data and other third-party materials retain their applicable rights and conditions. No blanket MIT grant applies to `docs/v1/`, `state.json`, or third-party-derived fixtures and content.
- Before reuse or redistribution, verify each applicable dataset license, terms of service, attribution requirements, API access conditions and operator or university restrictions. Do not assume a single open-data license covers every TDX endpoint.
- App-specific notices and slogans are not automatically licensed for reuse with the software.
- Naming a source or service does not imply its endorsement.

## Accuracy and provenance

See [synchronization](docs/transit-sync.md) and [monitoring](docs/transit-monitoring.md) for source handling and failure behavior. Data may be delayed or incomplete. Corrections should include official URLs, route and direction, service date, retrieval date and relevant exceptions.

## 待確認事項

第三方資料的逐資料集授權、轉載條件與引用方式仍需由維護者確認。本文件不是已完成的權利清查。若有權利人提出疑義，應核對適用條件，必要時調整或移除相關內容。程式碼 MIT 授權不等於第三方班表及公告亦採 MIT 授權。
