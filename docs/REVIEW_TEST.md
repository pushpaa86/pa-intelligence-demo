# Review reading test, 30 December 2026

**Question:** can Bhavna read reviews from a kind of business she has never seen?

**Method:** a simple word model (logistic regression on words and word pairs) was trained on public reviews that already have stars or a positive/negative label. For each row below, that kind of business was left out of training completely, then used as the test.

| Never seen before | Right on all reviews | Right when she gives an opinion |
|---|---|---|
| Electronics | 90% | 94% |
| Local businesses | 89% | 93% |
| Mobile apps | 86% | 91% |
| Restaurants | 85% | 92% |
| Airlines | 84% | 89% |
| Clothes shop | 82% | 88% |
| Films | 81% | 87% |
| Airline tweets | 78% | 85% |
| Airports | 73% | 77% |
| **Average** | **83%** | **88%** |

When she is less than about 65% sure, she says neutral. This happens for 13% to 26% of reviews. The model in the app was trained on all these groups.

**Limits**
- Only English. Sarcasm and mixed reviews are often misread.
- 3-star reviews were left out of training and testing.
- No hospital, taxi or finance reviews were available, so those are untested.
- Complaint themes come from a word list and have not been measured.
- The example clothes shop reviews in `data/sample_reviews.csv` were kept out of training.

**Public data used** (GitHub paths): `AFAgarap/ecommerce-reviews-analysis`, `sharmaroshan/Amazon-Alexa-Reviews`, `justmarkham/DAT7` (yelp.csv), `Ankit152/IMDB-sentiment-analysis`, `quankiquanki/skytrax-reviews-dataset`, `satyajeetkrjha/kaggle-Twitter-US-Airline-Sentiment-`, `pycaret/pycaret` (amazon.csv), `futurexskill/ml-model-deployment`. Only the clothes shop sample is copied here. Check each licence before the app is sold.
