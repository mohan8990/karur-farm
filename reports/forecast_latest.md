# Price forecast (latest)

> **SYNTHETIC DATA** - illustrates the method only.

> **STALENESS: forecast origin 2025-12 (last month with data); today 2026-12-10; the data is 12 months old. Horizons 1-9 from the origin end in 2026-09. Every month after today is more than 9 months past the origin: BEYOND TESTED RANGE — CLIMATOLOGY ONLY. Load recent Agmarknet CSVs (`farm ingest --from-csv`) to bring the origin forward.**

Generated 2026-12-10 10:09. Models fitted: climatology, seasonal_naive, gbm_quantile, ridge. Model per commodity x horizon comes from `reports/forecast_selection.json` (backtest). Prices are modal Rs/quintal; quantiles q10/q50/q90; floors (MSP/FRP) applied where configured. Scope `local` = the market basket the planner uses.

### acid_lime (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 7,386 | 8,704 | 10,159 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 8,738 | 10,090 | 12,678 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 9,862 | 13,170 | 14,638 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 9,854 | 13,613 | 15,264 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 9,813 | 13,170 | 14,607 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 9,157 | 10,454 | 11,900 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 6,360 | 7,390 | 9,310 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,558 | 5,407 | 6,674 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,955 | 4,734 | 5,639 | target month already past (not yet in the data) |

### amaranthus (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,046 | 2,270 | 2,786 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,147 | 2,550 | 3,186 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,561 | 3,089 | 3,872 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,831 | 3,408 | 4,323 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,113 | 3,913 | 4,844 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,516 | 4,336 | 5,338 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,657 | 4,552 | 5,536 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,143 | 3,937 | 4,713 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,730 | 3,325 | 4,144 | target month already past (not yet in the data) |

### aonla (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 3,524 | 3,997 | 4,244 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,194 | 3,722 | 3,979 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,108 | 3,539 | 3,874 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,262 | 3,710 | 4,003 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,607 | 4,037 | 4,373 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,941 | 4,405 | 4,772 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 4,268 | 4,801 | 5,299 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,690 | 5,333 | 5,824 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 4,853 | 5,550 | 5,995 | target month already past (not yet in the data) |

### ash_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 1,230 | 1,445 | 1,674 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,211 | 1,424 | 1,671 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,244 | 1,497 | 1,797 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,373 | 1,586 | 1,959 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 1,476 | 1,781 | 2,162 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 1,593 | 1,972 | 2,409 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 1,749 | 2,181 | 2,609 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 1,742 | 2,135 | 2,558 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 1,896 | 2,312 | 2,726 | target month already past (not yet in the data) |

### banana (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,636 | 2,838 | 3,029 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,375 | 2,607 | 2,848 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,286 | 2,462 | 2,745 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,079 | 2,300 | 2,529 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,078 | 2,292 | 2,503 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,369 | 2,614 | 2,874 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,719 | 3,051 | 3,226 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,999 | 3,438 | 3,592 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,325 | 3,573 | 3,914 | target month already past (not yet in the data) |

### bhindi (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,658 | 3,052 | 3,268 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,171 | 3,567 | 3,953 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,686 | 4,143 | 4,742 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 4,097 | 4,811 | 5,580 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,963 | 4,727 | 5,610 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,041 | 4,784 | 5,570 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,744 | 4,482 | 5,054 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,342 | 3,934 | 4,437 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,932 | 3,416 | 3,884 | target month already past (not yet in the data) |

### bitter_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,792 | 3,185 | 3,664 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,060 | 3,632 | 4,159 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,283 | 4,016 | 4,948 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,884 | 4,659 | 5,875 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 4,282 | 5,158 | 6,625 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,244 | 5,098 | 6,446 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,959 | 4,782 | 6,194 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,993 | 4,836 | 6,262 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,318 | 4,009 | 5,090 | target month already past (not yet in the data) |

### black_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 9,121 | 9,698 | 10,337 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 8,780 | 9,150 | 10,122 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 8,213 | 9,140 | 9,996 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 8,232 | 9,216 | 10,208 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 8,594 | 9,735 | 10,924 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,780 | 9,876 | 11,258 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 8,916 | 10,061 | 11,677 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 9,897 | 11,288 | 13,217 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,796 | 11,258 | 13,116 | target month already past (not yet in the data) |

### bottle_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,420 | 1,628 | 1,826 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 1,526 | 1,814 | 2,117 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,794 | 2,107 | 2,579 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,988 | 2,289 | 2,782 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,064 | 2,411 | 2,930 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,228 | 2,580 | 3,110 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,275 | 2,588 | 2,970 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,238 | 2,497 | 2,865 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 1,825 | 2,162 | 2,623 | target month already past (not yet in the data) |

### brinjal (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,138 | 2,404 | 2,710 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,208 | 2,526 | 2,891 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,431 | 2,785 | 3,197 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,100 | 3,541 | 3,984 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,249 | 3,839 | 4,318 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,322 | 3,824 | 4,432 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,370 | 3,970 | 4,613 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,027 | 3,382 | 3,953 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,629 | 2,966 | 3,428 | target month already past (not yet in the data) |

### castor (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 7,778 | 8,115 | 8,457 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,602 | 7,955 | 8,359 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,534 | 7,822 | 8,205 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,599 | 8,009 | 8,387 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 7,756 | 8,143 | 8,517 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 7,807 | 8,279 | 8,802 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 8,228 | 8,649 | 9,092 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 8,195 | 8,748 | 9,302 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 8,662 | 9,232 | 9,840 | target month already past (not yet in the data) |

### chrysanthemum (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 6,663 | 8,577 | 10,646 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 5,390 | 6,965 | 8,560 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 4,764 | 6,016 | 7,691 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 4,478 | 5,528 | 7,139 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,478 | 5,557 | 7,139 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 5,144 | 6,564 | 7,918 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 5,621 | 7,333 | 9,287 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 7,830 | 9,836 | 12,470 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,293 | 11,991 | 15,605 | target month already past (not yet in the data) |

### cluster_beans (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,821 | 3,186 | 3,595 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,199 | 3,855 | 4,323 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,945 | 4,452 | 5,102 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 4,632 | 5,412 | 6,324 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,413 | 5,242 | 6,062 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,311 | 4,955 | 5,532 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,891 | 4,370 | 4,834 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,148 | 3,859 | 4,568 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,833 | 3,440 | 4,046 | target month already past (not yet in the data) |

### coriander (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,687 | 3,283 | 4,206 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,206 | 4,168 | 5,849 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 4,838 | 6,442 | 8,838 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 5,737 | 8,012 | 10,390 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 5,971 | 8,231 | 10,666 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 5,411 | 7,698 | 10,013 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 4,063 | 5,732 | 7,526 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,268 | 4,346 | 5,882 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,642 | 3,665 | 5,413 | target month already past (not yet in the data) |

### cotton (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 9,169 | 9,926 | 10,199 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 9,028 | 9,913 | 10,220 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 9,030 | 9,923 | 10,302 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 9,107 | 9,957 | 10,517 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 8,910 | 9,974 | 11,441 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 9,069 | 10,212 | 11,639 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 9,153 | 10,313 | 11,757 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 9,402 | 10,602 | 12,239 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,640 | 10,992 | 12,626 | target month already past (not yet in the data) |

### cowpea_grain (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 8,014 | 8,371 | 8,722 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,924 | 8,343 | 8,661 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,772 | 8,255 | 8,575 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 7,826 | 8,368 | 8,887 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 7,915 | 8,467 | 9,019 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,168 | 8,744 | 9,298 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 8,594 | 9,178 | 9,718 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 8,945 | 9,537 | 10,106 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,063 | 9,707 | 10,239 | target month already past (not yet in the data) |

### cowpea_veg (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 3,238 | 3,651 | 4,126 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,566 | 4,224 | 4,832 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 4,050 | 4,743 | 5,687 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 4,344 | 5,152 | 6,245 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 4,667 | 5,488 | 6,739 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,768 | 5,578 | 6,817 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,615 | 5,528 | 6,085 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 4,486 | 5,149 | 6,014 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,875 | 4,700 | 5,566 | target month already past (not yet in the data) |

### crossandra (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 40,265 | 50,182 | 62,432 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 34,432 | 45,615 | 58,562 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 27,906 | 36,856 | 49,190 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 23,861 | 32,002 | 41,872 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 17,929 | 23,376 | 31,923 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 15,134 | 20,044 | 27,858 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 14,125 | 18,716 | 25,590 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 15,434 | 20,705 | 28,000 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 18,183 | 24,917 | 33,651 | target month already past (not yet in the data) |

### cucumber (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,361 | 2,662 | 3,017 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,786 | 3,198 | 3,714 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,256 | 3,748 | 4,409 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,507 | 4,297 | 4,660 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,507 | 4,391 | 4,768 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,488 | 4,300 | 4,657 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,110 | 3,726 | 4,346 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,665 | 3,232 | 3,786 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,416 | 2,894 | 3,418 | target month already past (not yet in the data) |

### curry_leaf (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,744 | 3,197 | 3,763 | target month already past (not yet in the data) |
| 2 | 2026-02 | seasonal_naive | 2,622 | 3,368 | 4,485 | target month already past (not yet in the data) |
| 3 | 2026-03 | seasonal_naive | 3,697 | 4,883 | 6,718 | target month already past (not yet in the data) |
| 4 | 2026-04 | seasonal_naive | 3,599 | 4,832 | 6,749 | target month already past (not yet in the data) |
| 5 | 2026-05 | climatology | 3,560 | 4,509 | 5,039 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,264 | 5,041 | 5,721 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,281 | 5,006 | 5,800 | target month already past (not yet in the data) |
| 8 | 2026-08 | seasonal_naive | 3,697 | 5,023 | 7,176 | target month already past (not yet in the data) |
| 9 | 2026-09 | seasonal_naive | 3,122 | 4,267 | 6,062 | target month already past (not yet in the data) |

### dry_chilli (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 18,525 | 19,942 | 21,480 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 17,128 | 20,667 | 22,469 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 16,378 | 18,531 | 21,179 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 16,643 | 19,353 | 22,140 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 17,785 | 21,229 | 24,218 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 19,601 | 22,881 | 26,301 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 21,694 | 24,609 | 27,805 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 20,452 | 25,921 | 30,123 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 23,257 | 26,758 | 30,004 | target month already past (not yet in the data) |

### green_chilli (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,729 | 3,049 | 3,479 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,963 | 3,398 | 3,995 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,005 | 3,417 | 3,941 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,318 | 3,951 | 4,734 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,523 | 4,277 | 5,034 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,239 | 5,109 | 5,957 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,559 | 5,776 | 6,522 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 5,029 | 6,149 | 7,046 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 4,509 | 5,668 | 6,384 | target month already past (not yet in the data) |

### green_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 10,249 | 10,957 | 11,682 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 9,420 | 10,359 | 11,379 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 9,323 | 10,334 | 11,594 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 10,275 | 11,356 | 12,905 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 10,155 | 11,388 | 13,073 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 10,222 | 11,514 | 13,490 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 10,397 | 11,839 | 13,676 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 10,636 | 12,127 | 14,055 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 10,749 | 12,164 | 14,270 | target month already past (not yet in the data) |

### groundnut (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 7,405 | 7,789 | 8,104 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,258 | 7,774 | 8,129 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,430 | 7,982 | 8,175 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,638 | 8,173 | 8,446 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 7,832 | 8,486 | 8,800 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 8,311 | 8,984 | 9,460 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 8,543 | 9,417 | 9,693 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 8,592 | 9,613 | 9,773 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 8,998 | 9,780 | 10,429 | target month already past (not yet in the data) |

### guava (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,767 | 3,109 | 3,291 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,181 | 3,768 | 4,070 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,785 | 4,624 | 5,364 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 4,402 | 5,112 | 6,028 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,467 | 5,322 | 6,096 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,497 | 5,657 | 6,543 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,498 | 5,571 | 6,325 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,197 | 4,853 | 5,462 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,730 | 4,311 | 4,928 | target month already past (not yet in the data) |

### horse_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 6,584 | 6,965 | 7,298 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 6,407 | 6,718 | 7,168 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 6,042 | 6,504 | 6,822 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 6,026 | 6,466 | 6,812 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 5,990 | 6,478 | 6,805 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 6,132 | 6,592 | 6,937 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 6,364 | 6,808 | 7,143 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 6,770 | 7,215 | 7,663 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 6,876 | 7,283 | 7,727 | target month already past (not yet in the data) |

### jasmine (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 75,650 | 91,491 | 114,923 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 72,182 | 92,554 | 120,737 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 51,484 | 65,839 | 81,455 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 36,373 | 44,879 | 61,779 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 26,080 | 33,104 | 45,404 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 20,858 | 26,610 | 36,941 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 20,027 | 26,023 | 35,794 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 21,318 | 28,370 | 39,109 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 32,408 | 43,076 | 59,414 | target month already past (not yet in the data) |

### lablab (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 4,027 | 4,537 | 5,128 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 4,638 | 5,351 | 6,261 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 5,178 | 6,103 | 7,110 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 5,783 | 7,006 | 7,937 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 6,142 | 7,692 | 8,371 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 6,039 | 7,279 | 8,142 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 5,342 | 6,312 | 7,438 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,682 | 5,565 | 6,660 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 4,150 | 4,975 | 6,055 | target month already past (not yet in the data) |

### maize (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,297 | 2,373 | 2,498 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,339 | 2,481 | 2,624 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,382 | 2,534 | 2,693 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,457 | 2,629 | 2,811 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,577 | 2,760 | 2,970 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,727 | 2,924 | 3,170 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,740 | 2,924 | 3,099 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,751 | 2,943 | 3,213 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,727 | 2,937 | 3,155 | target month already past (not yet in the data) |

### mango (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 6,192 | 7,174 | 7,982 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 6,267 | 7,459 | 8,663 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 5,883 | 7,135 | 8,299 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 5,455 | 6,425 | 7,628 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 4,884 | 5,683 | 6,474 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 4,068 | 4,974 | 5,792 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,914 | 4,570 | 5,243 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,836 | 4,433 | 5,013 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,904 | 4,521 | 5,222 | target month already past (not yet in the data) |

### marigold (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 4,386 | 5,167 | 6,177 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 3,296 | 4,089 | 5,061 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,755 | 3,443 | 4,200 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,634 | 3,226 | 4,006 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,721 | 3,538 | 4,644 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,641 | 4,479 | 5,475 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 4,804 | 6,075 | 7,021 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 6,054 | 7,628 | 8,965 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 6,794 | 8,460 | 10,665 | target month already past (not yet in the data) |

### moringa_annual (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 6,122 | 7,221 | 8,785 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 4,267 | 5,434 | 7,149 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,260 | 4,290 | 5,693 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,812 | 3,716 | 4,821 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,810 | 3,734 | 4,554 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,956 | 3,979 | 4,936 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,407 | 4,524 | 5,780 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,658 | 5,922 | 7,767 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 6,189 | 7,859 | 10,635 | target month already past (not yet in the data) |

### moringa_ratoon (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 6,122 | 7,221 | 8,785 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 4,267 | 5,434 | 7,149 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,260 | 4,290 | 5,693 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,812 | 3,716 | 4,821 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,810 | 3,734 | 4,554 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,956 | 3,979 | 4,936 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,407 | 4,524 | 5,780 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,658 | 5,922 | 7,767 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 6,189 | 7,859 | 10,635 | target month already past (not yet in the data) |

### muskmelon (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,850 | 2,103 | 2,380 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,162 | 2,542 | 2,996 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 2,525 | 3,007 | 3,583 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,001 | 3,464 | 4,107 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,216 | 3,742 | 4,398 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,902 | 3,462 | 4,057 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,576 | 3,104 | 3,702 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,281 | 2,759 | 3,264 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 1,859 | 2,233 | 2,648 | target month already past (not yet in the data) |

### paddy (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,823 | 2,896 | 3,006 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,760 | 2,878 | 3,018 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,739 | 2,844 | 2,960 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,748 | 2,913 | 3,006 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,813 | 2,972 | 3,078 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,870 | 3,060 | 3,190 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,982 | 3,124 | 3,267 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,058 | 3,226 | 3,401 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,061 | 3,225 | 3,401 | target month already past (not yet in the data) |

### papaya (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 1,942 | 2,158 | 2,496 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,957 | 2,172 | 2,522 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,964 | 2,281 | 2,640 | target month already past (not yet in the data) |
| 4 | 2026-04 | seasonal_naive | 2,251 | 2,748 | 3,406 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,288 | 2,563 | 2,983 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,364 | 2,691 | 3,161 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,381 | 2,725 | 3,171 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,242 | 2,532 | 2,942 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,031 | 2,268 | 2,664 | target month already past (not yet in the data) |

### pearl_millet (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 3,239 | 3,395 | 3,558 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,182 | 3,334 | 3,448 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,054 | 3,219 | 3,390 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,079 | 3,223 | 3,417 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,200 | 3,346 | 3,501 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,299 | 3,541 | 3,663 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,463 | 3,735 | 3,856 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,570 | 3,890 | 3,942 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 3,580 | 3,838 | 4,042 | target month already past (not yet in the data) |

### pomegranate (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 6,296 | 7,113 | 8,148 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 6,240 | 7,050 | 8,522 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 6,728 | 7,771 | 9,418 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 7,582 | 8,695 | 10,345 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 8,671 | 9,902 | 11,579 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 9,250 | 10,690 | 12,590 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 10,304 | 12,636 | 14,285 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 10,856 | 13,333 | 15,010 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 10,708 | 13,018 | 14,536 | target month already past (not yet in the data) |

### pumpkin (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,320 | 1,491 | 1,708 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,325 | 1,562 | 1,770 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,466 | 1,680 | 1,908 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,569 | 1,840 | 2,196 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 1,863 | 2,088 | 2,608 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 1,990 | 2,286 | 2,783 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,032 | 2,340 | 2,826 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 1,948 | 2,227 | 2,673 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 1,863 | 2,067 | 2,604 | target month already past (not yet in the data) |

### red_gram (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 8,607 | 9,389 | 10,262 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 8,391 | 9,100 | 10,329 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,828 | 8,858 | 10,123 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,970 | 8,948 | 10,255 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 8,319 | 9,347 | 10,361 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 8,599 | 9,850 | 10,981 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 9,116 | 10,506 | 11,902 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 9,451 | 10,932 | 12,367 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 9,758 | 11,382 | 12,921 | target month already past (not yet in the data) |

### ridge_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,440 | 2,782 | 3,208 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 2,654 | 3,177 | 3,811 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 3,026 | 3,572 | 4,373 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,408 | 3,973 | 4,880 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,647 | 4,371 | 5,029 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 3,611 | 4,222 | 4,949 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 3,484 | 4,074 | 4,814 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 3,427 | 3,886 | 4,664 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,087 | 3,553 | 4,394 | target month already past (not yet in the data) |

### sapota (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,638 | 2,998 | 3,343 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 2,640 | 2,980 | 3,230 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,847 | 3,239 | 3,702 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 3,005 | 3,546 | 4,215 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 3,139 | 3,723 | 4,369 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 3,441 | 4,079 | 4,794 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 3,695 | 4,471 | 5,364 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 3,937 | 4,742 | 5,756 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 3,893 | 4,460 | 5,392 | target month already past (not yet in the data) |

### sesame (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 14,571 | 15,303 | 15,815 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 14,421 | 15,020 | 15,359 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 14,295 | 15,020 | 15,391 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 14,378 | 15,035 | 15,574 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 14,504 | 15,260 | 16,027 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 14,937 | 15,945 | 16,469 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 15,597 | 16,605 | 17,237 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 15,890 | 17,057 | 17,770 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 16,025 | 17,060 | 17,894 | target month already past (not yet in the data) |

### small_onion (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 2,307 | 2,738 | 3,104 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 1,937 | 2,446 | 2,946 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,676 | 2,159 | 2,730 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,580 | 2,143 | 2,768 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 1,628 | 2,281 | 3,080 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 1,947 | 2,560 | 3,132 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,340 | 2,975 | 3,757 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,518 | 3,189 | 4,238 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 2,864 | 3,419 | 4,906 | target month already past (not yet in the data) |

### snake_gourd (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,714 | 1,954 | 2,202 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,893 | 2,178 | 2,505 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 2,124 | 2,501 | 2,993 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 2,452 | 2,820 | 3,287 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 2,609 | 3,056 | 3,519 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,773 | 3,260 | 3,745 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,722 | 3,186 | 3,670 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,413 | 2,856 | 3,479 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,120 | 2,499 | 3,002 | target month already past (not yet in the data) |

### sorghum (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 3,860 | 4,016 | 4,158 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 3,753 | 3,926 | 4,109 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 3,731 | 3,917 | 4,069 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 3,847 | 4,024 | 4,180 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 3,925 | 4,157 | 4,310 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 4,186 | 4,469 | 4,730 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 4,292 | 4,555 | 4,830 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 4,438 | 4,680 | 4,946 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 4,452 | 4,728 | 4,946 | target month already past (not yet in the data) |

### sunflower (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 7,721 | 8,007 | 8,374 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 7,615 | 7,992 | 8,304 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 7,517 | 7,887 | 8,130 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 7,564 | 7,946 | 8,253 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 7,630 | 8,084 | 8,532 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 7,771 | 8,354 | 8,679 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 8,081 | 8,551 | 9,008 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 8,347 | 8,829 | 9,305 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 8,737 | 9,514 | 11,242 | target month already past (not yet in the data) |

### sweet_potato (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 2,011 | 2,224 | 2,484 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,973 | 2,200 | 2,505 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,955 | 2,161 | 2,455 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 2,164 | 2,393 | 2,722 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 2,305 | 2,548 | 2,926 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 2,520 | 2,818 | 3,217 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 2,714 | 3,059 | 3,479 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 2,861 | 3,206 | 3,648 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 2,710 | 3,019 | 3,437 | target month already past (not yet in the data) |

### tamarind (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 11,198 | 11,740 | 12,508 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 10,520 | 11,342 | 12,871 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 10,955 | 11,785 | 13,489 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 11,115 | 12,145 | 14,043 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 11,449 | 12,467 | 14,993 | target month already past (not yet in the data) |
| 6 | 2026-06 | ridge | 11,681 | 12,765 | 15,535 | target month already past (not yet in the data) |
| 7 | 2026-07 | ridge | 11,929 | 13,114 | 16,343 | target month already past (not yet in the data) |
| 8 | 2026-08 | ridge | 12,162 | 13,529 | 16,740 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 12,070 | 13,424 | 16,853 | target month already past (not yet in the data) |

### tapioca (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,229 | 1,330 | 1,460 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 1,223 | 1,438 | 1,634 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 1,249 | 1,453 | 1,710 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,234 | 1,448 | 1,724 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 1,124 | 1,357 | 1,542 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 1,070 | 1,302 | 1,538 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 987 | 1,190 | 1,463 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 920 | 1,146 | 1,422 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 866 | 1,103 | 1,373 | target month already past (not yet in the data) |

### tomato (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 973 | 1,197 | 1,521 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 906 | 1,145 | 1,573 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 859 | 1,298 | 1,613 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 1,394 | 1,959 | 2,494 | target month already past (not yet in the data) |
| 5 | 2026-05 | ridge | 1,756 | 2,491 | 4,014 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 2,175 | 2,938 | 3,328 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 2,424 | 3,044 | 3,712 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 2,175 | 2,875 | 3,317 | target month already past (not yet in the data) |
| 9 | 2026-09 | ridge | 1,386 | 2,259 | 3,193 | target month already past (not yet in the data) |

### tuberose (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | gbm_quantile | 8,374 | 10,824 | 12,615 | target month already past (not yet in the data) |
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
| 1 | 2026-01 | ridge | 9,816 | 10,526 | 11,386 | target month already past (not yet in the data) |
| 2 | 2026-02 | gbm_quantile | 8,993 | 10,865 | 11,765 | target month already past (not yet in the data) |
| 3 | 2026-03 | gbm_quantile | 9,266 | 11,227 | 12,568 | target month already past (not yet in the data) |
| 4 | 2026-04 | gbm_quantile | 9,893 | 11,939 | 13,439 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 10,154 | 12,091 | 14,352 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 10,459 | 12,513 | 14,915 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 10,454 | 12,456 | 15,004 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 10,352 | 12,261 | 14,804 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 9,870 | 11,998 | 14,628 | target month already past (not yet in the data) |

### watermelon (beyond tested range — climatology only)

| horizon | target_month | model | q10 | q50 | q90 | label |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-01 | ridge | 1,146 | 1,319 | 1,469 | target month already past (not yet in the data) |
| 2 | 2026-02 | ridge | 1,348 | 1,587 | 1,825 | target month already past (not yet in the data) |
| 3 | 2026-03 | ridge | 1,554 | 1,888 | 2,198 | target month already past (not yet in the data) |
| 4 | 2026-04 | ridge | 1,789 | 2,164 | 2,522 | target month already past (not yet in the data) |
| 5 | 2026-05 | gbm_quantile | 1,913 | 2,181 | 2,589 | target month already past (not yet in the data) |
| 6 | 2026-06 | gbm_quantile | 1,797 | 2,150 | 2,339 | target month already past (not yet in the data) |
| 7 | 2026-07 | gbm_quantile | 1,623 | 1,848 | 2,014 | target month already past (not yet in the data) |
| 8 | 2026-08 | gbm_quantile | 1,270 | 1,470 | 1,750 | target month already past (not yet in the data) |
| 9 | 2026-09 | gbm_quantile | 1,079 | 1,219 | 1,459 | target month already past (not yet in the data) |
