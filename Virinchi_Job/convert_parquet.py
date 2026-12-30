
import pandas as pd
import os

# File paths
input_file = "Virinchi_Hyderabad_with_pincode.csv"
output_file = "output_Virinchi_Hyderabad_with_pincode.parquet"

print("Reading CSV...")

# Strict reading: don't silently discard malformed records
df = pd.read_csv(
    input_file,
    dtype=str,
    engine="python",
    on_bad_lines="error"
)

print("\nCSV loaded successfully!")

# Display basic information
print("\nTotal rows:", len(df))
print("Total columns:", len(df.columns))

print("\nColumn names:")
print(df.columns.tolist())

# Convert CSV to Parquet
print("\nConverting to Parquet...")

df.to_parquet(
    output_file,
    engine="pyarrow",
    index=False,
    compression="snappy"
)

print("\nConversion completed!")

# Read Parquet back to verify
parquet_df = pd.read_parquet(output_file)

print("\n========== PARQUET FILE DETAILS ==========")

print("File:", output_file)
print("File size:", round(os.path.getsize(output_file) / (1024 * 1024), 2), "MB")
print("Total rows:", len(parquet_df))
print("Total columns:", len(parquet_df.columns))

print("\nColumn names and data types:")
print(parquet_df.dtypes)

print("\n========== FIRST 10 RECORDS ==========")
print(parquet_df.head(10).to_string())

print("\n========== RANDOM 10 RECORDS ==========")
print(parquet_df.sample(min(10, len(parquet_df))).to_string(index=False))
