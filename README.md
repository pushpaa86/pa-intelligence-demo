# PA Intelligence

**A team of 16 agents that reads weekly business figures, finds what changed, checks its own numbers and suggests one next step.** It works for a shop, a taxi company, a hospital, a website or an Instagram page, and it is shown as a virtual office where you can watch each agent work.

[![The front page of PA Intelligence](docs/images/home.png)](https://pa-intelligence.onrender.com)

**[Open the live demo](https://pa-intelligence.onrender.com)**. It is on a free plan, so the first visit can take about a minute.

![The agents working through a review](docs/images/review.gif)

## The problem

Small businesses have weekly figures but often no analyst. A report says sales fell. It does not say which product matters most, whether the change is real, or what to check first. AI tools can answer, but they can also state a wrong number with confidence.

This project does the work of a first-line analyst, and one agent's only job is to trace every number back to the data.

## What it does

1. **Upload** a CSV or Excel file, daily or weekly. The app works out the kind of business.
2. **Netra**, the manager, checks every item and picks the one that matters most.
3. **The team** finds where and when it changed, forecasts next week, checks the figures and recommends one step. The senior data analyst puts it on one page with four numbers and two charts, ready to save as a PDF.
4. **The research floor** adds holidays, weather, official UK figures and customer reviews.
5. **The joined report** puts every source of one business side by side on the same weeks, in the five steps a customer takes, and looks for the first step that went wrong.
6. **The Customers page** shows who buys again, who is slipping away and what sells together, from a file of orders. Names are not kept.
7. **You decide.** The agents never act on their own.

**Connections instead of files.** A Connect page covers company databases (PostgreSQL and MySQL, read-only weekly totals), Instagram, YouTube, Google reviews and Google Analytics. The database connection was tested with real PostgreSQL and MariaDB servers holding made-up data. The Google and Instagram ones were tested with made-up answers and still need registering before they work with real accounts. All are switched off in the live demo. See [docs/CONNECT.md](docs/CONNECT.md).

![The result of a review](docs/images/result.png)

## Tested, with the limits written down

| Question | Result | Details |
|---|---|---|
| Does choosing a forecast method for each business help? | Typical miss 22% smaller than a straight line, across 647 real weekly series in 14 groups | [Forecast test](docs/FORECAST_TEST.md) |
| Can it read reviews from a kind of business it has never seen? | Right on 83% of reviews on average, from 73% (airports) to 90% (electronics) | [Review test](docs/REVIEW_TEST.md) |
| Do the customer groups mean anything? | At six past dates in a real shop's orders, the group order held every time: regulars bought again most (64 to 73%), one-time buyers least (16 to 25%) | [Customer test](docs/CUSTOMER_TEST.md) |
| Does the code work? | Automatic tests run on every change, and an agent tests the others each day | `backend/tests` |

![The quality floor](docs/images/quality.png)

## The team

| Agent | Role | Must not |
|---|---|---|
| Netra | Manager: picks what matters most | Make the final decision |
| Dhara | Data: cleans the figures | Fill in missing figures |
| Anvesha | Investigator: where and when it changed | Claim a cause the data cannot show |
| Bhavi | Forecaster: tests five methods on past weeks, uses the best | Claim high confidence on a short history |
| Satya | Checker: traces every figure to the data | Pass a figure it cannot trace |
| Nirnaya | Decision: one next step | Act on its own |
| Kalpana | What-if planner: sliders for amount and price, with the break-even point | Promise a result or guess how customers will react |
| Uttara | Answers questions typed in plain words | Guess, or show a figure that cannot be traced to the data |
| Chitra | Studies Instagram and YouTube posts and suggests one test | Promise views, or call luck a pattern |
| Pushpanjali | Senior data analyst: a one-page report and dashboard | Release a page with a figure that does not match the data |
| Prachar | Marketing: the step where a website loses people | Post, message or spend |
| Gati | Operations: cancelled and late trips | Contact anyone or blame a person |
| Ritu | Season and events: holidays, festivals, weather | Say an event caused the change |
| Bhavna | Customer voice: what reviews praise and complain about | Show names or make up reviews |
| Khoj | Sector research: official ONS figures | Use a figure without its source |
| Pariksha | Quality tester: known-answer tests every day | Hide a failure |

Most agents use plain rules and statistics. Two of them (Anvesha and Nirnaya) can use a free language model to write their text. Without a key they use built-in rules, and the screen always says which.

## How it is built

- **Backend:** Python, FastAPI, pandas, NumPy, SQLAlchemy, SQLite, with read-only links to PostgreSQL and MySQL
- **Frontend:** React, Vite, an office drawn in code on a canvas
- **Tests:** pytest, run by GitHub Actions
- **Demo:** one Docker service, read-only, with example data only

## Run it

In GitHub Codespaces (nothing to install): **Code > Codespaces > Create codespace on main**, then `sh start.sh` and open port 5173. See [setup](docs/SETUP.md).

## Limits

- Weekly figures show where and when something changed, not why.
- It compares recent weeks with the weeks before, so a normal seasonal fall can still look urgent.
- Official figures are for the UK only. Reviews must be in English.
- Signing in is off by default (`LOGIN_REQUIRED=1` turns it on) and has had no outside security review, so do not put real customer data in it.
- The weather service is free for non-commercial use only.

## Data

Only made-up or public data is included. The shop example is from Chen, D. (2012), *Online Retail II*, UCI Machine Learning Repository, CC BY 4.0. See [data/README.md](data/README.md).

## About

By **Pushpanjali Mamidakula**: [portfolio](https://pushpaa86.github.io), [LinkedIn](https://www.linkedin.com/in/pushpanjali-mamidakula). The idea, the agents' roles and the product decisions are mine. The code was written with an AI assistant (Claude).
