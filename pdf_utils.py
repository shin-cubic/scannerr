import img2pdf
import os

def create_pdf(image_paths, output_path):
    """
    Assemble a list of images into a single PDF.
    """
    try:
        with open(output_path, "wb") as f:
            # img2pdf handles a list of file paths
            f.write(img2pdf.convert(image_paths))
        return True
    except Exception as e:
        print(f"Error creating PDF: {e}")
        return False
