import subprocess
import os

# === CONFIG ===
OTB_BIN = r"OTB5.2.0\bin"  # Path to OTB bin folder
INPUT_TIF = r"frontend/public_map/assets/sample_image.tif"
NDVI_TIF = r"output/ndvi_output.tif"
NDVI_PNG = r"frontend/public_map/assets/ndvi_output.png"

def run_otb_ndvi():
    print("[🛰] Running NDVI BandMath...")
    cmd = [
        os.path.join(OTB_BIN, "otbcli_BandMath"),
        "-il", INPUT_TIF,
        "-out", NDVI_TIF, "float",
        "-exp", "(im1b4 - im1b3) / (im1b4 + im1b3)"
    ]
    subprocess.run(cmd, check=True)
    print(f"[✔] NDVI saved to {NDVI_TIF}")

def convert_to_png():
    print("[🖼️] Converting TIF to PNG...")
    cmd = [
        os.path.join(OTB_BIN, "otbcli_Convert"),
        "-in", NDVI_TIF,
        "-out", NDVI_PNG, "uint8"
    ]
    subprocess.run(cmd, check=True)
    print(f"[✔] PNG image saved to {NDVI_PNG}")

if __name__ == "__main__":
    os.makedirs("output", exist_ok=True)
    os.makedirs("frontend/public_map/assets", exist_ok=True)

    run_otb_ndvi()
    convert_to_png()
