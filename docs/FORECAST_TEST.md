# Forecast test, 30 December 2026

**Question:** which forecasting method should the app use when it must work for any company?

**Answer:** no single method. "Same as last week" was best for hospitals and among the worst for shops. So the app tests five simple methods on each company's own past weeks and uses the best one if it beats the usual method by 10%.

**Result:** the typical miss was 22% smaller than the old straight line, and smaller in all 14 groups. 647 real weekly series, 9,668 forecasts, each made without seeing the week it predicts.

| Group | Series | Straight line: typical miss | Now: typical miss |
|---|---|---|---|
| Shops | 100 | 19.6% | 18.5% |
| Supermarkets | 45 | 8.2% | 6.7% |
| Food | 108 | 17.8% | 16.4% |
| Hotels | 4 | 12.2% | 11.9% |
| Taxis | 1 | 7.7% | 7.0% |
| Hospitals | 26 | 46.6% | 20.1% |
| Website visits | 1 | 83.6% | 62.4% |
| Energy | 3 | 13.8% | 13.0% |
| Finance (M4) | 164 | 1.5% | 1.0% |
| Industry (M4) | 6 | 4.1% | 3.1% |
| Population (M4) | 24 | 7.1% | 3.8% |
| Wider economy (M4) | 41 | 6.2% | 6.1% |
| Small-scale business (M4) | 112 | 10.5% | 9.1% |
| Other (M4) | 12 | 12.3% | 8.0% |

Confidence means something: the median miss was 1.4% when the app said high, 13.1% for medium and 23.7% for low.

**Limits**
- Taxis, website visits, energy and hotels have very few series, so those rows are weak evidence.
- The 10% rule and the 26-week test length were chosen on the earlier half of these series and confirmed on the later half (23% smaller miss there). The table uses weeks from both halves.
- It predicts one week ahead, from past figures only. It does not know about holidays, weather or offers.

**Public data used** (GitHub paths): `RPI-DATA/tutorials-intro` rossmann-store-sales train.csv; `Masterx-AI/Project_Retail_Analysis_with_Walmart` Walmart.csv; `chainhaus/pythoncourse` avocado.csv (saved as avocado2.csv); `rfordatascience/tidytuesday` 2020-02-11 hotels.csv; `numenta/NAB` nyc_taxi.csv; `owid/covid-19-data` covid-hospitalizations.csv; `facebook/prophet` example_wp_log_peyton_manning.csv; `jenfly/opsd` opsd_germany_daily.csv (saved as opsd.csv); `Mcompetitions/M4-methods` Weekly-train.csv and M4-info.csv (saved as m4w.csv and m4info.csv).
The data files are not copied into this project. Run it again with `scripts/test_forecast.py`.
