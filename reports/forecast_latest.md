# Price forecast (latest)

> **SYNTHETIC DATA** - illustrates the method only.

> **STALENESS: forecast origin 2025-12 (last month with data); today 2026-12-10; the data is 12 months old. Horizons 1-9 from the origin end in 2026-09. Every month after today is more than 9 months past the origin: BEYOND TESTED RANGE — CLIMATOLOGY ONLY. Load recent Agmarknet CSVs (`farm ingest --from-csv`) to bring the origin forward.**

Generated 2026-12-10 10:59. Models fitted: climatology, seasonal_naive, gbm_quantile, ridge. Model per commodity x horizon comes from `reports/forecast_selection.json` (backtest). Prices are modal Rs/quintal; quantiles q10/q50/q90; floors (MSP/FRP) applied where configured. Scope `local` = the market basket the planner uses.

### acid_lime (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 7,471 | 8,873 | 10,349 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 8,796 | 10,273 | 12,733 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 9,682 | 13,394 | 16,053 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 10,605 | 12,625 | 16,108 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 10,530 | 12,855 | 16,138 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 9,025 | 11,020 | 12,702 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 6,825 | 7,804 | 9,921 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,561 | 5,462 | 6,798 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,984 | 4,784 | 5,894 | target month already past (not yet in the data) |

### amaranthus (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,934 | 2,280 | 2,724 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,167 | 2,603 | 3,288 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,584 | 3,202 | 4,044 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,718 | 3,420 | 4,395 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,934 | 3,772 | 4,850 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,139 | 4,105 | 5,253 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,595 | 4,255 | 5,194 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,330 | 4,030 | 4,422 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,941 | 3,487 | 4,035 | target month already past (not yet in the data) |

### aonla (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 3,535 | 3,825 | 4,112 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,236 | 3,764 | 4,073 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,132 | 3,545 | 3,841 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,258 | 3,698 | 4,035 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,785 | 4,106 | 4,380 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,040 | 4,483 | 4,818 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,431 | 4,859 | 5,298 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,644 | 5,254 | 5,768 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 4,823 | 5,317 | 6,147 | target month already past (not yet in the data) |

### ash_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,248 | 1,424 | 1,656 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,229 | 1,440 | 1,756 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,352 | 1,562 | 1,896 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,408 | 1,663 | 1,979 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 1,423 | 1,734 | 2,175 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 1,523 | 1,873 | 2,310 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 1,672 | 2,109 | 2,527 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 1,650 | 2,034 | 2,466 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 1,786 | 2,202 | 2,680 | target month already past (not yet in the data) |

### banana (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,658 | 2,839 | 3,041 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,345 | 2,571 | 2,882 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,179 | 2,426 | 2,660 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,079 | 2,311 | 2,541 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,068 | 2,276 | 2,512 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,342 | 2,594 | 2,895 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,704 | 2,926 | 3,250 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,987 | 3,262 | 3,613 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,285 | 3,571 | 3,908 | target month already past (not yet in the data) |

### bhindi (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,608 | 3,047 | 3,378 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,006 | 3,490 | 4,470 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,436 | 3,998 | 4,972 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,966 | 4,640 | 5,728 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,828 | 4,622 | 5,787 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,632 | 4,402 | 5,523 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,396 | 4,118 | 5,148 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,297 | 3,683 | 4,504 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,760 | 3,257 | 3,934 | target month already past (not yet in the data) |

### bitter_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,743 | 3,147 | 3,760 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,114 | 3,705 | 4,744 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,430 | 4,259 | 5,443 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,879 | 4,461 | 5,696 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,307 | 4,821 | 5,956 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,136 | 4,773 | 5,966 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,066 | 4,503 | 5,572 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,066 | 4,531 | 5,584 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,092 | 3,747 | 4,889 | target month already past (not yet in the data) |

### black_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 9,053 | 9,569 | 10,361 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 8,827 | 9,391 | 10,269 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 8,142 | 9,121 | 10,197 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 8,054 | 9,241 | 10,291 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 8,401 | 9,690 | 10,994 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,534 | 9,650 | 11,126 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 8,724 | 9,864 | 11,588 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 9,612 | 11,094 | 13,083 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 9,949 | 11,541 | 13,034 | target month already past (not yet in the data) |

### bottle_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,410 | 1,646 | 1,848 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,429 | 1,853 | 2,247 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,628 | 2,115 | 2,647 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,958 | 2,344 | 2,923 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,057 | 2,406 | 2,832 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,247 | 2,665 | 2,982 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,264 | 2,718 | 2,986 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,220 | 2,654 | 2,982 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 1,879 | 2,195 | 2,620 | target month already past (not yet in the data) |

### brinjal (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,093 | 2,361 | 2,742 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,180 | 2,560 | 3,035 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,494 | 2,888 | 3,471 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,036 | 3,437 | 4,071 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,219 | 3,698 | 4,498 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,328 | 3,824 | 4,299 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,328 | 3,954 | 4,384 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,906 | 3,378 | 3,929 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,460 | 2,938 | 3,517 | target month already past (not yet in the data) |

### castor (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 7,884 | 8,106 | 8,375 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,682 | 7,915 | 8,335 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,509 | 7,792 | 8,226 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,655 | 7,955 | 8,392 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 7,871 | 8,162 | 8,485 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 7,879 | 8,243 | 8,700 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 8,085 | 8,645 | 9,033 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 8,005 | 8,548 | 9,095 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 8,537 | 9,080 | 9,684 | target month already past (not yet in the data) |

### chrysanthemum (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 6,677 | 8,554 | 10,557 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 5,698 | 7,028 | 8,283 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 4,717 | 5,903 | 7,115 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 4,349 | 5,416 | 7,002 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,397 | 5,474 | 7,001 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 5,256 | 6,599 | 7,678 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 6,014 | 7,530 | 9,412 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 7,773 | 9,664 | 12,246 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,408 | 11,933 | 15,288 | target month already past (not yet in the data) |

### cluster_beans (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,747 | 3,168 | 3,648 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,191 | 3,781 | 4,635 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,860 | 4,717 | 5,562 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 4,518 | 5,547 | 6,741 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 4,312 | 5,361 | 6,566 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,907 | 4,902 | 6,184 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,270 | 4,268 | 5,391 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,779 | 3,657 | 4,597 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,854 | 3,300 | 3,993 | target month already past (not yet in the data) |

### coriander (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,613 | 3,346 | 4,284 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,075 | 4,393 | 6,162 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 4,324 | 6,048 | 8,816 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 5,518 | 7,641 | 10,075 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 5,466 | 7,816 | 10,413 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,973 | 6,997 | 9,383 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,470 | 5,579 | 7,417 | target month already past (not yet in the data) |
| 8 | 2026-08 | seasonal_naive | 2,030 | 3,175 | 4,983 | target month already past (not yet in the data) |
| 9 | 2026-09 | seasonal_naive | 1,701 | 2,628 | 3,937 | target month already past (not yet in the data) |

### cotton (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 9,127 | 9,793 | 10,353 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 8,955 | 9,785 | 10,508 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 8,846 | 9,817 | 10,508 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 8,902 | 9,891 | 10,582 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 8,760 | 10,034 | 11,483 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,768 | 10,051 | 11,462 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 8,933 | 10,284 | 11,722 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 9,212 | 10,586 | 12,112 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,588 | 11,079 | 12,740 | target month already past (not yet in the data) |

### cowpea_grain (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 8,183 | 8,406 | 8,742 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,927 | 8,317 | 8,746 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,844 | 8,226 | 8,646 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,936 | 8,286 | 8,717 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 8,131 | 8,474 | 8,856 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 8,218 | 8,685 | 9,270 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 8,717 | 9,112 | 9,748 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 9,038 | 9,372 | 10,076 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 9,123 | 9,475 | 10,139 | target month already past (not yet in the data) |

### cowpea_veg (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 3,206 | 3,689 | 4,235 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,653 | 4,352 | 5,189 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 4,158 | 4,942 | 6,298 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 4,258 | 5,248 | 6,696 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 4,268 | 5,400 | 6,801 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,346 | 5,336 | 6,632 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,390 | 5,356 | 6,258 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,198 | 5,058 | 6,016 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,833 | 4,647 | 5,844 | target month already past (not yet in the data) |

### crossandra (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 40,872 | 50,911 | 63,404 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 35,390 | 46,103 | 59,879 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 28,605 | 37,260 | 49,690 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 23,517 | 31,714 | 37,844 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 18,078 | 23,548 | 32,005 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 14,814 | 19,995 | 26,864 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 14,774 | 19,484 | 25,290 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 15,978 | 20,931 | 27,766 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 18,345 | 25,203 | 32,877 | target month already past (not yet in the data) |

### cucumber (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,377 | 2,677 | 3,076 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,798 | 3,244 | 3,893 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,247 | 3,891 | 4,651 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,507 | 4,312 | 5,238 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,500 | 4,332 | 5,250 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,275 | 4,135 | 4,949 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,890 | 3,671 | 4,355 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,426 | 3,110 | 3,684 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,139 | 2,716 | 3,318 | target month already past (not yet in the data) |

### curry_leaf (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,822 | 3,295 | 3,901 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,799 | 3,459 | 4,166 | target month already past (not yet in the data) |
| 3 | 2026-03 | seasonal_naive | 3,297 | 4,498 | 6,087 | target month already past (not yet in the data) |
| 4 | 2026-04 | seasonal_naive | 3,322 | 4,606 | 6,372 | target month already past (not yet in the data) |
| 5 | 2026-05 | seasonal_naive | 2,941 | 4,115 | 5,803 | target month already past (not yet in the data) |
| 6 | 2026-06 | seasonal_naive | 2,963 | 4,166 | 5,658 | target month already past (not yet in the data) |
| 7 | 2026-07 | seasonal_naive | 3,081 | 4,256 | 5,795 | target month already past (not yet in the data) |
| 8 | 2026-08 | seasonal_naive | 3,605 | 4,889 | 6,747 | target month already past (not yet in the data) |
| 9 | 2026-09 | seasonal_naive | 3,098 | 4,123 | 5,721 | target month already past (not yet in the data) |

### dry_chilli (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 18,639 | 20,024 | 21,538 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 17,375 | 19,056 | 21,148 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 16,585 | 18,629 | 20,758 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 16,863 | 19,383 | 21,775 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 17,873 | 21,092 | 23,862 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 20,038 | 23,028 | 25,346 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 21,776 | 24,578 | 26,994 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 22,938 | 26,003 | 29,166 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 23,748 | 27,268 | 29,690 | target month already past (not yet in the data) |

### green_chilli (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,749 | 3,064 | 3,556 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,005 | 3,464 | 4,344 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,102 | 3,679 | 4,624 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,366 | 4,071 | 4,991 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,427 | 4,210 | 5,050 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,926 | 4,905 | 5,887 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 4,545 | 5,586 | 6,770 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,893 | 6,326 | 7,619 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 4,564 | 5,533 | 6,609 | target month already past (not yet in the data) |

### green_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 10,331 | 11,033 | 11,683 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 9,874 | 10,598 | 11,144 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 9,245 | 10,352 | 11,466 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 10,256 | 11,442 | 12,970 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 10,023 | 11,359 | 12,928 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 9,974 | 11,254 | 13,125 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 11,032 | 12,225 | 13,530 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 11,184 | 12,611 | 14,297 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 10,713 | 12,115 | 14,104 | target month already past (not yet in the data) |

### groundnut (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 7,379 | 7,730 | 8,153 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,094 | 7,665 | 8,165 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 7,298 | 8,085 | 8,630 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 7,614 | 8,326 | 9,020 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 7,897 | 8,364 | 8,721 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,089 | 8,839 | 9,582 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 8,489 | 9,195 | 10,025 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 8,568 | 9,241 | 10,100 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 8,971 | 9,666 | 10,417 | target month already past (not yet in the data) |

### guava (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,781 | 3,059 | 3,269 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,049 | 3,717 | 4,159 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,549 | 4,752 | 5,344 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 4,214 | 5,314 | 6,043 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,376 | 5,429 | 6,070 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,432 | 5,594 | 6,356 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,432 | 5,563 | 6,295 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,852 | 4,869 | 5,611 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,474 | 4,228 | 4,977 | target month already past (not yet in the data) |

### horse_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 6,584 | 6,956 | 7,305 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 6,430 | 6,707 | 7,084 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 6,401 | 6,603 | 7,008 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 6,327 | 6,579 | 7,037 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 6,347 | 6,648 | 7,037 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 6,403 | 6,806 | 7,131 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 6,488 | 7,067 | 7,498 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 6,773 | 7,439 | 7,648 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 6,819 | 7,197 | 7,671 | target month already past (not yet in the data) |

### jasmine (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 74,064 | 89,861 | 111,614 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 72,756 | 92,144 | 118,885 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 55,466 | 74,092 | 96,187 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 40,594 | 52,738 | 70,868 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 26,199 | 33,134 | 45,488 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 20,659 | 26,382 | 36,663 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 19,576 | 25,577 | 35,313 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 20,735 | 27,387 | 38,548 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 31,585 | 42,042 | 58,029 | target month already past (not yet in the data) |

### lablab (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 3,998 | 4,524 | 5,212 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 4,610 | 5,452 | 6,535 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 5,230 | 6,023 | 7,231 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 5,830 | 6,914 | 8,126 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 5,969 | 7,443 | 8,752 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 5,873 | 6,981 | 7,851 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 5,333 | 6,242 | 7,037 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,611 | 5,486 | 6,528 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 4,176 | 4,841 | 5,826 | target month already past (not yet in the data) |

### maize (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,317 | 2,372 | 2,472 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,306 | 2,361 | 2,479 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,367 | 2,537 | 2,724 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,393 | 2,481 | 2,587 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,558 | 2,767 | 2,980 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,649 | 2,883 | 3,130 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,752 | 2,960 | 2,983 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,774 | 2,970 | 3,224 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,729 | 2,961 | 3,117 | target month already past (not yet in the data) |

### mango (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 6,294 | 7,233 | 8,156 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 6,397 | 7,603 | 8,831 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 5,982 | 7,164 | 8,411 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 5,526 | 6,516 | 7,741 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,929 | 5,851 | 6,400 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,306 | 4,955 | 5,763 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,142 | 4,548 | 5,279 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,082 | 4,508 | 5,130 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 4,142 | 4,554 | 5,282 | target month already past (not yet in the data) |

### marigold (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 4,389 | 5,202 | 6,251 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,364 | 4,212 | 4,809 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,758 | 3,511 | 4,295 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,641 | 3,286 | 4,056 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,755 | 3,538 | 4,447 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,530 | 4,441 | 5,476 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,916 | 5,970 | 7,199 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 6,226 | 7,506 | 9,438 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 6,523 | 8,165 | 11,035 | target month already past (not yet in the data) |

### moringa_annual (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 5,769 | 7,106 | 8,856 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 4,157 | 5,580 | 7,419 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,875 | 4,127 | 5,878 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,543 | 3,598 | 5,066 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,614 | 3,585 | 5,072 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,683 | 3,529 | 4,652 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,211 | 4,331 | 5,689 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,193 | 5,607 | 7,903 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 5,620 | 7,350 | 10,228 | target month already past (not yet in the data) |

### moringa_ratoon (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 5,769 | 7,106 | 8,856 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 4,157 | 5,580 | 7,419 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,875 | 4,127 | 5,878 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,543 | 3,598 | 5,066 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,614 | 3,585 | 5,072 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,683 | 3,529 | 4,652 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,211 | 4,331 | 5,689 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,193 | 5,607 | 7,903 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 5,620 | 7,350 | 10,228 | target month already past (not yet in the data) |

### muskmelon (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,824 | 2,112 | 2,407 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,182 | 2,627 | 3,123 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,566 | 3,189 | 3,737 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,969 | 3,613 | 4,220 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,062 | 3,713 | 4,319 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,726 | 3,345 | 3,930 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,465 | 3,054 | 3,618 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,184 | 2,703 | 3,213 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 1,814 | 2,246 | 2,719 | target month already past (not yet in the data) |

### paddy (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,791 | 2,883 | 2,987 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,737 | 2,849 | 2,986 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,726 | 2,818 | 2,946 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,723 | 2,863 | 2,984 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,814 | 2,944 | 3,041 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,841 | 3,014 | 3,180 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,910 | 3,109 | 3,221 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,018 | 3,170 | 3,354 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,015 | 3,182 | 3,398 | target month already past (not yet in the data) |

### papaya (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 1,997 | 2,158 | 2,525 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,949 | 2,176 | 2,586 | target month already past (not yet in the data) |
| 3 | 2026-03 | seasonal_naive | 2,280 | 2,764 | 3,387 | target month already past (not yet in the data) |
| 4 | 2026-04 | seasonal_naive | 2,251 | 2,748 | 3,406 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,399 | 2,670 | 3,022 | target month already past (not yet in the data) |
| 6 | 2026-06 | seasonal_naive | 2,228 | 2,704 | 3,354 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,377 | 2,703 | 3,182 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,200 | 2,494 | 2,915 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,021 | 2,233 | 2,636 | target month already past (not yet in the data) |

### pearl_millet (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 3,218 | 3,383 | 3,608 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,161 | 3,317 | 3,491 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,092 | 3,205 | 3,406 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,102 | 3,263 | 3,425 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,187 | 3,353 | 3,535 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,329 | 3,508 | 3,715 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,439 | 3,679 | 3,871 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,561 | 3,852 | 4,013 | target month already past (not yet in the data) |
| 9 | 2026-09 | seasonal_naive | 3,928 | 4,289 | 4,637 | target month already past (not yet in the data) |

### pomegranate (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 6,390 | 7,344 | 8,641 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 6,227 | 7,068 | 8,630 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 6,619 | 7,776 | 9,404 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 7,535 | 8,700 | 10,305 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 8,316 | 9,571 | 11,447 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,933 | 10,558 | 12,178 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 9,960 | 12,177 | 13,734 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 10,530 | 12,948 | 14,364 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 10,442 | 12,893 | 14,194 | target month already past (not yet in the data) |

### pumpkin (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,329 | 1,501 | 1,732 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,292 | 1,582 | 1,923 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,386 | 1,704 | 2,190 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,598 | 1,844 | 2,400 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 1,890 | 2,062 | 2,600 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 1,820 | 2,235 | 2,806 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 1,825 | 2,292 | 2,866 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 1,660 | 2,103 | 2,674 | target month already past (not yet in the data) |
| 9 | 2026-09 | seasonal_naive | 1,409 | 1,929 | 2,545 | target month already past (not yet in the data) |

### red_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 8,728 | 9,235 | 9,819 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 8,544 | 9,110 | 10,125 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,994 | 9,016 | 10,032 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 8,154 | 9,136 | 10,079 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 8,697 | 9,176 | 10,289 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,377 | 9,647 | 10,788 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 8,942 | 10,244 | 11,735 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 9,214 | 10,602 | 12,163 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,573 | 11,077 | 12,938 | target month already past (not yet in the data) |

### ridge_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,548 | 2,842 | 3,266 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,659 | 3,273 | 4,181 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,031 | 3,777 | 4,822 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,282 | 4,070 | 5,062 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,482 | 4,379 | 5,438 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,604 | 4,219 | 5,180 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,604 | 4,200 | 4,939 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,527 | 4,053 | 4,937 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,194 | 3,684 | 4,555 | target month already past (not yet in the data) |

### sapota (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,690 | 3,017 | 3,344 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,659 | 2,992 | 3,336 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,842 | 3,226 | 3,691 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,294 | 3,626 | 4,208 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,136 | 3,724 | 4,264 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,605 | 4,079 | 5,086 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,799 | 4,458 | 5,423 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,992 | 4,790 | 5,778 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,761 | 4,362 | 5,403 | target month already past (not yet in the data) |

### sesame (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 14,533 | 15,244 | 15,989 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 14,390 | 15,001 | 15,483 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 14,314 | 15,001 | 15,462 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 14,442 | 15,081 | 15,565 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 14,440 | 15,308 | 15,812 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 14,935 | 15,937 | 16,503 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 15,366 | 16,509 | 17,177 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 15,904 | 17,002 | 17,860 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 15,940 | 17,087 | 17,865 | target month already past (not yet in the data) |

### small_onion (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,318 | 2,759 | 3,114 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,017 | 2,614 | 3,109 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,580 | 2,459 | 3,064 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,504 | 2,184 | 2,816 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 1,597 | 2,358 | 3,010 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 1,833 | 2,666 | 3,250 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,346 | 3,066 | 3,959 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,458 | 3,253 | 4,500 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,635 | 3,494 | 5,155 | target month already past (not yet in the data) |

### snake_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,702 | 1,960 | 2,196 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,791 | 2,246 | 2,787 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,061 | 2,558 | 3,241 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,405 | 2,878 | 3,444 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,616 | 3,045 | 3,567 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,818 | 3,306 | 3,755 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,818 | 3,313 | 3,753 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,304 | 2,776 | 3,419 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,025 | 2,439 | 3,024 | target month already past (not yet in the data) |

### sorghum (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 3,883 | 3,990 | 4,182 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,786 | 3,950 | 4,100 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,766 | 3,925 | 4,093 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,839 | 3,998 | 4,172 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,970 | 4,153 | 4,294 | target month already past (not yet in the data) |
| 6 | 2026-06 | seasonal_naive | 4,168 | 4,540 | 4,894 | target month already past (not yet in the data) |
| 7 | 2026-07 | seasonal_naive | 4,372 | 4,743 | 5,152 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,359 | 4,619 | 4,898 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 4,396 | 4,627 | 4,910 | target month already past (not yet in the data) |

### sunflower (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 7,708 | 8,038 | 8,393 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,597 | 8,010 | 8,353 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,544 | 7,948 | 8,229 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,572 | 8,038 | 8,380 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 7,657 | 8,162 | 8,587 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 7,850 | 8,366 | 8,699 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 8,037 | 8,502 | 9,097 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 8,204 | 8,709 | 9,397 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 8,744 | 9,634 | 11,158 | target month already past (not yet in the data) |

### sweet_potato (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 1,923 | 2,229 | 2,535 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,863 | 2,205 | 2,596 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,812 | 2,251 | 2,714 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,045 | 2,384 | 2,789 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,120 | 2,524 | 2,954 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,267 | 2,707 | 3,184 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,525 | 2,957 | 3,536 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,626 | 3,087 | 3,662 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,740 | 3,031 | 3,779 | target month already past (not yet in the data) |

### tamarind (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 10,874 | 11,337 | 12,869 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 10,605 | 11,026 | 12,562 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 10,821 | 11,607 | 13,414 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 11,131 | 11,998 | 13,854 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 11,264 | 12,506 | 15,126 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 11,376 | 12,682 | 15,214 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 11,739 | 13,123 | 16,113 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 12,046 | 13,522 | 16,546 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 12,088 | 13,575 | 16,919 | target month already past (not yet in the data) |

### tapioca (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,224 | 1,362 | 1,525 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,157 | 1,517 | 1,802 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,308 | 1,620 | 1,945 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,170 | 1,539 | 1,823 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 1,121 | 1,416 | 1,572 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 954 | 1,267 | 1,558 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 879 | 1,208 | 1,486 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 821 | 1,161 | 1,423 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 773 | 1,134 | 1,406 | target month already past (not yet in the data) |

### tomato (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,001 | 1,228 | 1,577 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 964 | 1,218 | 1,741 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,001 | 1,318 | 1,978 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,375 | 1,894 | 2,963 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 1,735 | 2,421 | 3,809 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,046 | 2,906 | 4,473 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,217 | 3,250 | 4,867 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 1,935 | 2,834 | 4,251 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 1,488 | 2,226 | 3,229 | target month already past (not yet in the data) |

### tuberose (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 8,352 | 11,109 | 13,499 | target month already past (not yet in the data) |
| 2 | 2026-02 | climatology | 7,626 | 9,391 | 11,181 | target month already past (not yet in the data) |
| 3 | 2026-03 | climatology | 5,399 | 6,597 | 8,532 | target month already past (not yet in the data) |
| 4 | 2026-04 | climatology | 5,002 | 6,471 | 8,002 | target month already past (not yet in the data) |
| 5 | 2026-05 | climatology | 5,552 | 6,726 | 8,628 | target month already past (not yet in the data) |
| 6 | 2026-06 | climatology | 6,719 | 7,722 | 11,257 | target month already past (not yet in the data) |
| 7 | 2026-07 | climatology | 7,482 | 8,979 | 13,825 | target month already past (not yet in the data) |
| 8 | 2026-08 | climatology | 9,926 | 13,260 | 16,382 | target month already past (not yet in the data) |
| 9 | 2026-09 | climatology | 13,550 | 17,386 | 20,388 | target month already past (not yet in the data) |

### turmeric (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 9,858 | 10,554 | 11,391 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 9,196 | 10,862 | 11,650 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 9,236 | 11,269 | 12,605 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 9,851 | 11,910 | 13,726 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 10,071 | 12,107 | 14,686 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 10,379 | 12,696 | 15,443 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 10,389 | 12,610 | 15,441 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 10,310 | 12,429 | 15,087 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 9,860 | 11,989 | 14,842 | target month already past (not yet in the data) |

### watermelon (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,130 | 1,314 | 1,500 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 1,338 | 1,625 | 1,950 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,626 | 1,982 | 2,446 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,772 | 2,223 | 2,721 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 1,968 | 2,402 | 2,975 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 1,738 | 2,096 | 2,610 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 1,484 | 1,761 | 2,214 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 1,211 | 1,444 | 1,814 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 1,079 | 1,247 | 1,486 | target month already past (not yet in the data) |
