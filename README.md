# PhoneWorth BD

Understanding and predicting used smartphone prices in Bangladesh.
CSE 466 – Python Based Project Development, East Delta University, Fall 2026.
Author: Fatima Noor (233008812)

A Django website that (1) tells the story of Bangladesh's used-phone market with
interactive charts and (2) estimates a fair price in BDT for a phone the user describes.

## Project structure (grows each section)

```
PhoneWorthBD/
├── scraper/collect_bikroy.py   # collects listings from Bikroy (Section 1)
├── data/raw/                   # raw collected data (bikroy_listings.csv)
├── data/processed/             # cleaned data used for analysis and training
├── data/fresh/                 # Fresh-Data Test samples (collected by hand, later)
├── notebooks/                  # EDA and model training notebooks
├── PROGRESS.md                 # weekly progress log (Annex C)
└── AI_USAGE_LOG.md             # AI usage log (Annex A)
```

## Install and run (Windows)

```
git clone <repo-url>
cd PhoneWorthBD
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

## Data collection ethics

* Source: public used-phone ads on bikroy.com (Mobile Phones category).
* robots.txt allows the listing and ad pages; we only visit those.
* One request every 3 seconds; the script stops itself if the site blocks or errors.
* No personal data is stored (no seller names, phone numbers or user ids).
* Data is used for this coursework only. Collection date is recorded in every row.

## Credits

* AI assistance is disclosed in `AI_USAGE_LOG.md`.
