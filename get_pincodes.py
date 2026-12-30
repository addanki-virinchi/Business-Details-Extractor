
import pandas as pd
import re

# Input and output CSV paths
input_file = "Virinchi_Hyderabad.csv"
output_file = "Virinchi_Hyderabad_with_pincode.csv"

# Read CSV
df = pd.read_csv(
    input_file,
    dtype=str,
    engine="python",
    on_bad_lines="warn"
)
# Extract 6-digit Indian PIN code
def extract_pincode(address):
    if pd.isna(address):
        return ""

    # Find 6-digit PIN code, preferably at the end of address
    match = re.search(r'\b(\d{6})\b\s*$', address.strip())

    return match.group(1) if match else ""

# Check address column
if "Address" not in df.columns:
    raise ValueError("Column 'address' not found in CSV")

# Extract PIN codes
pincodes = df["Address"].apply(extract_pincode)

# Insert column immediately after address
address_index = df.columns.get_loc("Address")
df.insert(address_index + 1, "pin code", pincodes)

# Save output
df.to_csv(output_file, index=False, encoding="utf-8-sig")

print(f"Completed!")
print(f"Total records: {len(df)}")
print(f"PIN codes found: {(pincodes != '').sum()}")
print(f"PIN codes missing: {(pincodes == '').sum()}")
print(f"Output saved to: {output_file}")
