# Console design and accessibility review

The phase 10 console uses original design tokens and system type. Desktop navigation becomes a compact header and keyboard-operable menu at narrow widths. Tables have contained horizontal scrolling. State icons have text equivalents, and the overview chart has an expandable data table with drilldown actions.

The automated matrix uses a verified local sender, PostgreSQL, an owned worker and an owned synthetic receiver. It creates uniquely named delivered and quarantined events, then cleans them. Captures are local, ignored and free of credential values. Review dimensions are 360, 768 and 1440 CSS pixels in both themes. The test checks document overflow and axe rules tagged WCAG 2.0, 2.1 and 2.2 A/AA.

## Defects observed and repaired during review

| Finding | Repair |
| --- | --- |
| API reference opened via navigation but returned 404 on refresh | Narrow the Vite proxy to the API path prefix followed by a slash. |
| Copy actions and nearby event links had insufficient pointer target sizes | Provide at least a 24px target dimension and separate the links and copy controls. |
| Horizontally scrollable code samples were inaccessible to keyboard focus | Place code samples in the tab order. |
| Light-theme chart legend labels had low contrast on manual inspection | Use foreground-colored text and theme-specific queue series colors. |
| Large initial production chunk | Load overview and its chart dependencies only when the route is requested. |
| Narrow tables contain more columns than the viewport | Preserve readable column widths in a horizontally scrollable, contained region. |

The first complete matrix captured 78 real pages with zero document overflow; six screen configurations had target-size or scrollable-region findings. The keyboard check also exposed a timing race in the test's initial Tab before route loading completed. The corrected matrix passed all 78 configurations in 2.3 minutes with zero axe violations and zero document overflow. Keyboard navigation passed in both themes. The local findings JSON SHA-256 is 0BAE142C23BBE6A3D9A776650740CDDDCF6ABE717D5564E9FCD9759B0F921520. Six review sheets and individual full-page captures were inspected. Code samples and wide tables retain local horizontal scroll.


The recovery-state browser test identified a false freshness label before the first response. The console now distinguishes awaiting observation and unavailable observation from successful observation. It passed stale feed, refresh recovery, cookie expiry redirect and chart keyboard table checks. The event investigation regression also passed. The production built chunks are about 342 and 439 kB uncompressed. This review is an engineering assessment of implemented routes and automated/manual observations, with release review remaining for the lab, benchmark, and comparison journeys.

## Phase 13 route matrix

The expanded normal-profile matrix passed all 96 configurations (16 routes at 360, 768 and 1440 pixels in both themes). No document-level overflow or axe violations were found. Six contact sheets were inspected: narrow tables and commands retain contained scrolling, headings and navigation remain visible and the disabled lab and empty comparison states are clear. Findings JSON SHA-256: 35116D2B02954F2258931F6F78475612DB84AD9AA0730AFF975D39D6150E7E26. The enabled lab suite captured another 18 configurations with genuine completed lab and paired benchmark evidence. The populated comparison exposed a keyboard-inaccessible scrolling table at 360 pixels. Its labelled region now accepts keyboard focus, and an ArrowRight regression proves horizontal scrolling. The rerun passed all six comparison configurations, including dark mode. The shell test was scoped to the public navigation after the additional API reference link exposed an ambiguous locator. All eight normal contracts, four lab contracts and one static offline replay passed across the initial and focused corrective runs. Lint, formatting and production build passed after the change. Twelve contact sheets and individual captures were inspected. This evidence supports the console release review within the tested Chromium environment.
