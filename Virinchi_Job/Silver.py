
import pandas as pd

# Input file
input_file = "output_Virinchi_Hyderabad_with_pincode.parquet"

# Output files
software_output = "virinchi_hyderabad_software_companies.parquet"
others_output = "virinchi_hyderabad_other_companies.parquet"

# Hyderabad PIN codes
hyderabad_pincodes = [
    "500081", "500032", "500084", "500089",
    "500096", "500033", "500072", "500049",
    "500019", "502032", "500075"
]

# Read Parquet
df = pd.read_parquet(input_file)

# Check available columns
print("Available columns:", df.columns.tolist())

# Actual column names
pincode_column = "pin code"
store_type_column = "Store_Type"

# Normalize PIN codes
df[pincode_column] = (
    df[pincode_column]
    .astype("string")
    .str.strip()
    .str.replace(r"\.0$", "", regex=True)
    .str.zfill(6)
)

# Normalize store type
store_type = df[store_type_column].astype("string").str.strip()

# Filter both conditions
mask = (
    df[pincode_column].isin(hyderabad_pincodes) &
    (store_type == "Software company")
)

# Split datasets
software_companies = df[mask].copy()
other_companies = df[~mask].copy()

# Save Parquet files
software_companies.to_parquet(software_output, index=False)
other_companies.to_parquet(others_output, index=False)

# Summary
print("\n" + "=" * 50)
print("FILTERING COMPLETED")
print("=" * 50)

print(f"Total records: {len(df):,}")
print(f"Software companies in target PIN codes: {len(software_companies):,}")
print(f"All other companies: {len(other_companies):,}")
print(f"Total output records: {len(software_companies) + len(other_companies):,}")

print("\nGenerated files:")
print(software_output)
print(others_output)

print("\nSoftware companies by PIN code:")
print(software_companies[pincode_column].value_counts().sort_index())
