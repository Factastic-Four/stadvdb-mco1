from extraction import extract_taxi
from transform_data import concat_and_export, green_taxi, yellow_taxi

config = {
    "months": 12,
    "extract": False,
    "export": True,
    "green": True,
    "yellow": False,
}

if __name__ == "__main__":
    # extract
    print("Extracting data....")
    if config["extract"]:
        extract_taxi()

    # transform data
    yellow_data = []
    green_data = []

    # clean data
    print("\nCleaning data...")
    for j in range(config["months"]):  # from 1 to 12 months
        if config["green"]:
            green_data.append(green_taxi(j + 1))
        if config["yellow"]:
            yellow_data.append(yellow_taxi(j + 1))

    # concat data and export as csv
    if config["export"]:
        if config["green"]:
            concat_and_export(green_data, "green_taxi", config["months"])
        if config["yellow"]:
            concat_and_export(yellow_data, "yellow_taxi", config["months"])
