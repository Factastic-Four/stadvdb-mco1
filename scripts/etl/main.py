from extraction import extract_taxi, extract_zone
from transform_data import concat_and_export, green_taxi, yellow_taxi, denom_and_export

config = {
    "months": 12,
    "green": True,
    "yellow": True,
    "extract": True,
    "clean": True,
    "zone": True,
    "export": True,
    "denormal": True
}

if __name__ == "__main__":
    # extract
    print("Extracting data....")
    if config["zone"]:
        extract_zone()
        
    if config["extract"]:
        extract_taxi()

    # transform data
    yellow_data = []
    green_data = []

    # clean data
    if config["clean"]:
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
            
    # denormalize
    if config["denormal"]:
        if config["green"]:
            denom_and_export("green_taxi")
        if config["yellow"]:
            denom_and_export("yellow_taxi")