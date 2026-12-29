"""
CC8: the price of a loaf of bread in each UK region, from the long-run prices data (LRPD).

How to run (Terminal), with the folder that holds db_prices.csv, db_item_clean.csv, db_date.csv and db_region.csv:
    python3 cc8_bread_prices.py "/path/to/that/folder"
It writes two small files next to the script: bread_regions.csv (12 rows, used by the charts) and bread_by_region_year.csv.
"""
import sys
import pathlib
import pandas as pd

FOLDER = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
ITEM_ID = 210102          # LARGE LOAF-WHITE-UNSLICED-800G: quotes from February 1988 to November 2025
START_YEAR = 2019         # the year the growth is measured from: change it to look at a longer or shorter span
CHUNK = 2_000_000         # the prices file is too big to open at once, so it is read in pieces of two million rows

# The ONS price regions, matched to the regions of the map (ITL1 codes). East Anglia is shown as East of England and North as North East.
REGIONS = {2: ("TLI", "London"), 3: ("TLJ", "South East"), 4: ("TLK", "South West"), 5: ("TLH", "East of England"),
           6: ("TLF", "East Midlands"), 7: ("TLG", "West Midlands"), 8: ("TLE", "Yorkshire and The Humber"),
           9: ("TLD", "North West"), 10: ("TLC", "North East"), 11: ("TLL", "Wales"), 12: ("TLM", "Scotland"), 13: ("TLN", "Northern Ireland")}

# ---------- 1. the item ----------
items = pd.read_csv(FOLDER / "db_item_clean.csv")
print("item:", items.loc[items["item_id"] == ITEM_ID, "description"].iloc[0])

# ---------- 2. read the big file in pieces and keep only the bread (43 million rows -> about 57 thousand) ----------
path = FOLDER / "db_prices.csv"
header = pd.read_csv(path, nrows=0).columns.tolist()
print("columns of db_prices.csv:", header)
needed = ["quote_date", "region", "price", "item_id"]
assert all(c in header for c in needed), f"expected the columns {needed}"

pieces, read = [], 0
for chunk in pd.read_csv(path, usecols=needed, chunksize=CHUNK):
    read += len(chunk)
    pieces.append(chunk[chunk["item_id"] == ITEM_ID])
    print(f"  read {read:,} rows", end="\r")
bread = pd.concat(pieces)
print(f"\nread {read:,} rows, kept {len(bread):,} bread prices")

# ---------- 3. clean ----------
bread = bread[bread["region"].isin(REGIONS) & bread["price"].between(0.2, 6)].copy()     # real regions only (not the catalogue), sensible prices
bread["year"] = bread["quote_date"] // 100                                                 # 201905 -> 2019
bread["itl1"] = bread["region"].map(lambda r: REGIONS[r][0])
bread["name"] = bread["region"].map(lambda r: REGIONS[r][1])
print(f"{len(bread):,} prices after cleaning, {bread['year'].min()}-{bread['year'].max()}")

# ---------- 4. collapse: the average price of each region in each year ----------
def trimmed_mean(prices):
    """The average price, ignoring the cheapest and the dearest 5% of prices: a few odd quotes cannot pull it far."""
    low, high = prices.quantile([0.05, 0.95])
    return prices[(prices >= low) & (prices <= high)].mean()

# (the median is not used: prices are quoted in round amounts, so many regions would share exactly the same median)
by_year = (bread.groupby(["itl1", "name", "year"])["price"].agg(mean=trimmed_mean, quotes="count").round(3).reset_index())
LATEST_YEAR = int(bread["year"].max())
months_latest = int(bread.loc[bread["year"] == LATEST_YEAR, "quote_date"].nunique())

start = by_year[by_year["year"] == START_YEAR].set_index("itl1")
latest = by_year[by_year["year"] == LATEST_YEAR].set_index("itl1")
out = pd.DataFrame({"region": latest["name"], "start_year": START_YEAR, "start_price": start["mean"], "n_start": start["quotes"],
                    "latest_year": LATEST_YEAR, "latest_price": latest["mean"], "n_latest": latest["quotes"]})
out["growth_pct"] = ((out["latest_price"] / out["start_price"] - 1) * 100).round(1)
out["latest_months"] = months_latest

# ---------- 5. for comparison: how much did prices in general (all-items CPI) grow over the same years? ----------
dates = pd.read_csv(FOLDER / "db_date.csv")
cpi = dates.groupby("year")["cpiindex00allitems2015100"].mean()
out["cpi_growth_pct"] = round((cpi[LATEST_YEAR] / cpi[START_YEAR] - 1) * 100, 1)

# ---------- 6. checks and save ----------
out = out.reset_index().rename(columns={"itl1": "itl1"})
assert len(out) == 12, "expected 12 regions: check the region codes"
assert out[["n_start", "n_latest"]].min().min() >= 30, "a region has fewer than 30 prices in the start or the latest year"
assert out["growth_pct"].between(-50, 400).all(), "a growth rate looks wrong"
out.sort_values("growth_pct", ascending=False).to_csv("bread_regions.csv", index=False)
by_year.to_csv("bread_by_region_year.csv", index=False)
print(out.sort_values("growth_pct", ascending=False).to_string(index=False))
print("\nsaved bread_regions.csv and bread_by_region_year.csv")
