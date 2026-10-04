import os

import requests

data_dir = ["test", "./test/green", "./test/yellow"]
green_base = "https://d37ci6vzurychx.cloudfront.net/trip-data/green_tripdata_2025-"
yellow_base = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-"


# create directory for data
def extract_taxi():
    for i in data_dir:
        try:
            os.mkdir(i)
            print(f"Directory '{i}' created successfully.")
        except FileExistsError:
            print(f"Directory '{i}' already exists.")
        except PermissionError:
            print(f"Permission denied: Unable to create '{i}'.")
        except Exception as e:
            print(f"An error occurred: {e}")

    for j in range(1, 3):
        for i in range(1, 13):
            color = "/green" if j == 1 else "/yellow"
            url = (green_base if j == 1 else yellow_base) + f"{i:0>2}" + ".parquet"
            # request for file
            response = requests.get(url)
            print("Downloading from", url)
            fp = data_dir[j] + color + f"{i:0>2}" + ".parquet"

            # save to filepath
            if response.status_code == 200:
                with open(fp, "wb") as file:
                    file.write(response.content)
                print("Successfully Saved", fp)
            else:
                print("Failed Saving", fp)
