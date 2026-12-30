
import pandas as pd

# Input Parquet file
input_file = "virinchi_hyderabad_software_companies.parquet"

# Output CSV file
output_file = "virinchi_hyderabad_software_companies.csv"

# Read the complete Parquet dataset
df = pd.read_parquet(input_file)

# Export all rows and columns
df.to_csv(
    output_file,
    index=False,
    encoding="utf-8-sig"
)

# Verification
print("=" * 50)
print("PARQUET TO CSV CONVERSION COMPLETED")
print("=" * 50)

print(f"Total rows: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print(f"Columns: {df.columns.tolist()}")
print(f"Output file: {output_file}")
print("\nFirst 5 records:")
print(df.head())
