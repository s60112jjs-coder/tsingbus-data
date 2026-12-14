# TsingBus Data | 清 Bus 交通資料

**Independent transit-data infrastructure for National Tsing Hua University (NTHU), Hsinchu, Taiwan.**

TsingBus Data collects, validates and publishes campus shuttle schedules, selected off-campus bus timetables and service information for the TsingBus app. It aims to reduce fragmented transport information and help the university community plan journeys. This repository contains the data infrastructure, not the mobile app source code.

**Early adoption:** As of December 2026, approximately one month after the app launched, the maintainer reports that hundreds of people use it and that adoption is growing. This is a maintainer-reported approximate figure, not an independently verified download count or monthly active user metric.

[繁體中文介紹](#繁體中文) · [Public data manifest](https://s60112jjs-coder.github.io/tsingbus-data/v1/manifest.json) · [Report a problem](https://github.com/s60112jjs-coder/tsingbus-data/issues) · [Automation runs](https://github.com/s60112jjs-coder/tsingbus-data/actions)

## Published application

TsingBus: Aba Timetable (清BUS：阿巴時刻表), independently developed by Cuttlefish Ball (花枝丸), is publicly listed on both mobile app stores. Its core transit lookup features are free.

- [Google Play — Android](https://play.google.com/store/apps/details?id=com.cuttlefishball.tsingbus)
- [Apple App Store — iPhone and iPad](https://apps.apple.com/tw/app/%E6%B8%85bus-%E9%98%BF%E5%B7%B4%E6%99%82%E5%88%BB%E8%A1%A8/id6818289013)
- [Official product website](https://cuttlefishball-e01d2.web.app/tsingbus.html)

The store listings independently establish that the app is published. They do not establish the aggregate number of active users or independently audit the app's integration with this repository. The technical integration is documented in [transit synchronization notes](docs/transit-sync.md).

## Features

- Source-verified campus shuttle timetable updates.
- Synchronization of selected city and intercity bus schedules from Taiwan's Transport Data eXchange (TDX).
- Operational alert monitoring that distinguishes confirmed suspensions from unconfirmed closure-related risks.
- Validation of route, operator, stop sequence and service-day data, with protection against missing routes and unexpected timetable reductions.
- Last-verified-data retention and stale-data status where appropriate; no invented stop times.
- Versioned JSON publication on GitHub Pages, post-publication verification, automated regression tests and maintenance notifications.

This is not a real-time vehicle tracking service. Coverage is selective; missing alerts do not guarantee normal operations. Confirm travel details with the university or operator.

## Public data interface

Base URL: `https://s60112jjs-coder.github.io/tsingbus-data/v1/`

| File | Purpose |
| --- | --- |
| [manifest.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/manifest.json) | File inventory and update timestamps (schema version 2) |
| [campus.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/campus.json) | Campus shuttle schedules |
| [nanda.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/nanda.json) | Nanda campus shuttle data |
| [overrides.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/overrides.json) | Schedule exceptions and overrides |
| [transit.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/transit.json) | Selected off-campus bus schedules (schema version 1) |
| [transit-status.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/transit-status.json) | Freshness and synchronization status |
| [transit-alerts.json](https://s60112jjs-coder.github.io/tsingbus-data/v1/transit-alerts.json) | Service alerts and closure hints |
| notice.json, slogan.json | App notices and other content |

Inspect the manifest without credentials:

```sh
curl -fsSL https://s60112jjs-coder.github.io/tsingbus-data/v1/manifest.json
```

Consumers should check timestamps, handle missing data and unknown fields gracefully, and avoid excessive polling. See [data provenance and reuse conditions](DATA_SOURCES.md) before redistributing data.

## Architecture

```mermaid
flowchart TD
    A[University notices] --> B[Campus collection and validation]
    C[TDX schedules and alerts] --> D[Transit sync and monitoring]
    E[Government closure notices] --> D
    B --> F[Versioned JSON and manifest]
    D --> F
    F --> G[GitHub Pages publication]
    G --> H[TsingBus app]
    G --> I[Post-publication verification]
```

| Directory | Role |
| --- | --- |
| [scripts/](scripts/) | Collection, synchronization, monitoring and verification |
| [tests/](tests/) | Regression tests and fixtures |
| [docs/](docs/) | Technical notes, schemas and published data |
| [.github/workflows/](.github/workflows/) | Scheduled automation and publication |

Scheduled checks (Taiwan time): campus notices at 09:00 and 21:00; off-campus timetables at 05:30 and 17:30; off-campus service alerts every two hours; maintenance checks daily at 05:45 and after relevant runs. GitHub may delay scheduled execution. Workflow files are authoritative.

## Local development

Use Python 3.12, matching the workflows. Run tests in an isolated checkout without production credentials:

```sh
git clone https://github.com/s60112jjs-coder/tsingbus-data.git
cd tsingbus-data
python3 -m venv .venv
source .venv/bin/activate
python -m pip install requests beautifulsoup4
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for safe development. Live synchronization and deployment are separate from local tests and may require authorization or consume API quota.

## Documentation

- [Timetable synchronization](docs/transit-sync.md)
- [Monitoring and failure handling](docs/transit-monitoring.md)
- [Central Taiwan routes](docs/transit-central.md) and [southern Taiwan routes](docs/transit-south.md)
- [Freshness status schema](docs/schema/transit-status.schema.json) and [service alert schema](docs/schema/transit-alerts.schema.json)
- [Data sources](DATA_SOURCES.md) and [maintenance milestones](CHANGELOG.md)

## Maintenance and licensing

This independently maintained project welcomes verified timetable corrections, reproducible bugs, regression tests and documentation contributions. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

**Automated maintenance issues:** GitHub Actions opens issues when official notices need manual review, timetable coverage is nearing expiry, or synchronization and publication checks identify a problem. These are operational maintenance alerts, not necessarily user-reported software defects. Open alerts may require action; the maintainer reviews them against official sources. External bug reports and data corrections are also welcome through GitHub Issues.

Original project-owned software and documentation are offered under the [MIT License](LICENSE), to the extent contributors have authority to license them. Third-party data, timetables, notices and other materials are excluded; see [DATA_SOURCES.md](DATA_SOURCES.md). This project is not an official NTHU or transport-operator service.

## 繁體中文

清 Bus 交通資料是獨立維護的交通資料基礎設施，支援清 Bus App，服務國立清華大學（新竹）校園交通需求。本專案包含校巴公告擷取、校外班表同步、營運異動監測、資料驗證、GitHub Pages 發布及發布後複檢，不包含 App 本身原始碼。

截至 2026 年 12 月，App 上架約一個月，依維護者提供的概略資訊，已有數百人使用，使用規模持續成長；此為概述，並非經獨立驗證的下載量或月活躍使用者統計。

專案重視資料正確性：不任意推估未提供的站點時刻、不將未確認的停班停課視為公車停駛，並依規則保留最後驗證通過的資料與標記狀態。搭乘仍應以校方及客運業者最新公告為準。

下載清 Bus：[Google Play（Android）](https://play.google.com/store/apps/details?id=com.cuttlefishball.tsingbus)｜[App Store（iPhone／iPad）](https://apps.apple.com/tw/app/%E6%B8%85bus-%E9%98%BF%E5%B7%B4%E6%99%82%E5%88%BB%E8%A1%A8/id6818289013)｜[官方產品介紹](https://cuttlefishball-e01d2.web.app/tsingbus.html)。商店頁面可查證正式上架情形，但不代表已獨立驗證整體使用人數。

**自動化維護提醒：** GitHub Actions 會在官方公告需要人工核對、班表涵蓋期間即將到期，或同步及發布檢查發現異常時建立 Issue。這些是維護工作提醒，不等同於使用者回報的軟體錯誤；尚未關閉的提醒可能仍需人工處理，維護者會依官方來源核對。

歡迎透過 [GitHub Issues](https://github.com/s60112jjs-coder/tsingbus-data/issues) 回報錯誤，附上路線、方向、日期與官方來源。資料再利用前請參閱[來源與授權說明](DATA_SOURCES.md)。
