import os
import random
import csv
from datetime import datetime, timedelta

output_dir = r"c:\Users\Harshit Bhoir\OneDrive\Desktop\cagstapp\demo_csvs"
os.makedirs(output_dir, exist_ok=True)

file_names = [
    "TechCorp_Solutions_March_2026.csv",
    "TechCorp_Solutions_April_2026.csv",
    "Alpha_Industries_March_2026.csv",
    "Alpha_Industries_April_2026.csv",
    "Global_Traders_March_2026.csv",
    "Global_Traders_April_2026.csv",
    "Nexus_Logistics_Q1_2026.csv",
    "Zenith_Manufacturing_March_2026.csv",
    "Pioneer_Retail_April_2026.csv",
    "Stellar_Services_March_2026.csv"
]

headers = [
    "gstin of supplier", "invoice number", "invoice value", 
    "taxable value", "integrated tax", "central tax", "state/ut tax"
]

def get_random_date(month_str):
    if "March" in month_str:
        start = datetime(2026, 3, 1)
        end = datetime(2026, 3, 31)
    elif "April" in month_str:
        start = datetime(2026, 4, 1)
        end = datetime(2026, 4, 30)
    else: # Q1
        start = datetime(2026, 1, 1)
        end = datetime(2026, 3, 31)
    delta = start + timedelta(days=random.randint(0, (end - start).days))
    return delta.strftime("%d-%m-%Y")

def generate_random_row(index, prefix):
    states = ["27", "29", "07", "09", "24", "33"]
    gstin = f"{random.choice(states)}AAAAA{random.randint(1000, 9999)}A1Z{random.randint(1,9)}"
    
    if random.random() < 0.08:
        gstin = "" 
        
    inv_num = f"{prefix}-26-{index:05d}"
    taxable = round(random.uniform(1000, 150000), 2)
    
    if random.random() < 0.05:
        taxable = -taxable
        
    if gstin.startswith("27"):
        cgst = round(taxable * 0.09, 2)
        sgst = round(taxable * 0.09, 2)
        igst = 0
        inv_val = taxable + cgst + sgst
    else:
        igst = round(taxable * 0.18, 2)
        cgst = 0
        sgst = 0
        inv_val = taxable + igst
        
    return [
        gstin, 
        inv_num, 
        str(round(inv_val, 2)), 
        str(round(taxable, 2)), 
        str(round(igst, 2)), 
        str(round(cgst, 2)), 
        str(round(sgst, 2))
    ]

for filename in file_names:
    filepath = os.path.join(output_dir, filename)
    prefix = filename.split("_")[0][:4].upper()
    start_index = random.randint(1000, 90000)
    
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        
        num_rows = random.randint(15, 60)
        for i in range(num_rows):
            writer.writerow(generate_random_row(start_index + i, prefix))

print(f"Refreshed {len(file_names)} demo files with extremely unique indices.")
