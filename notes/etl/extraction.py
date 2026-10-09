import os
from pathlib import Path
import requests

data_dir = ["data", "data/green", "data/yellow"]
green_base = "https://d37ci6vzurychx.cloudfront.net/trip-data/green_tripdata_2025-"
yellow_base = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-"
zone_url = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
base_dir = Path(__file__).resolve().parent.parent.parent

# create directory for data
def extract_taxi():
    for relative_path in data_dir:
        dir_path = base_dir / relative_path
        os.makedirs(dir_path, exist_ok=True)
        print(f"Directory ready: '{dir_path}'")
        
    for j in range(1, 3):
        color_name = "green" if j == 1 else "yellow"
        base_url = green_base if j == 1 else yellow_base

        for i in range(1, 13):
            # request for file
            month_str = f"{i:02d}"
            url = f"{base_url}{month_str}.parquet"
            response = requests.get(url)
            print("Downloading from", url)

            # target file path
            filename = f"{color_name}{month_str}.parquet"
            fp = base_dir / data_dir[j] / filename
            
            # save to filepath
            if response.status_code == 200:
                with open(fp, "wb") as file:
                    file.write(response.content)
                print("Successfully Saved", fp)
            else:
                print("Failed Saving", fp)

def extract_zone():
    for relative_path in data_dir:
        dir_path = base_dir / relative_path
        os.makedirs(dir_path, exist_ok=True)
        print(f"Directory ready: '{dir_path}'")
        
    # request for file
    response = requests.get(zone_url)
    print("Downloading taxi zone...")
    
    # target file path
    filename = f"taxi_zone_lookup.csv"
    fp = base_dir / "data" / filename
    
     # save to filepath
    if response.status_code == 200:
        with open(fp, "wb") as file:
            file.write(response.content)
        print("Successfully Saved", fp)
    else:
        print("Failed Saving", fp)
    
    