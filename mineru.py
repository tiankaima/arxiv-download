import os
import subprocess
from pathlib import Path


def process_pdfs():
    pdf_dir = Path("./downloads/pdf")
    output_dir = Path("./downloads/pdf-md")

    # Create output directory if it doesn't exist
    output_dir.mkdir(parents=True, exist_ok=True)

    # Find all PDF files recursively
    pdf_files = list(pdf_dir.rglob("*.pdf"))

    print(f"Found {len(pdf_files)} PDF files")

    for pdf_file in pdf_files:
        # Get the PDF filename without extension
        pdf_name = pdf_file.stem

        # Check if output folder already exists
        output_folder = output_dir / pdf_name

        if output_folder.exists():
            print(f"Skipping {pdf_file} (output folder already exists)")
            continue

        # Process the PDF with mineru
        print(f"Processing {pdf_file}")
        try:
            subprocess.run(
                ["mineru", "-p", str(pdf_file), "-o", str(output_dir)], check=True
            )
            print(f"Successfully processed {pdf_file}")
        except subprocess.CalledProcessError as e:
            print(f"Error processing {pdf_file}: {e}")
        except FileNotFoundError:
            print(
                "Error: mineru command not found. Please ensure it's installed and in PATH"
            )
            break


if __name__ == "__main__":
    process_pdfs()
