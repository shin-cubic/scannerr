import cv2
import numpy as np
import os

class PostProcessor:
    @staticmethod
    def process_image(image_path, auto_crop=True, deskew=True, rotate180=False):
        """
        Process the image: auto-crop, deskew, and rotate.
        Returns the path to the processed image (as PNG).
        """
        img = cv2.imread(image_path)
        if img is None:
            return image_path

        processed = img.copy()

        if rotate180:
            processed = cv2.rotate(processed, cv2.ROTATE_180)

        if auto_crop or deskew:
            # Step 1: Sample background color from the four corners
            h, w = processed.shape[:2]
            corners = [processed[0,0], processed[0, w-1], processed[h-1, 0], processed[h-1, w-1]]
            bg_color = np.mean(corners, axis=0)

            # Step 2: Create a mask of pixels that are DIFFERENT from the background
            # We use a threshold of 30 for color difference
            diff = cv2.absdiff(processed.astype(np.float32), bg_color.astype(np.float32))
            diff = np.max(diff, axis=2).astype(np.uint8)
            _, mask = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)

            # Clean up mask
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

            # Step 3: Find contours from the mask
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            if contours:
                c = max(contours, key=cv2.contourArea)
                
                # Approximate the contour to get the corners
                peri = cv2.arcLength(c, True)
                approx = cv2.approxPolyDP(c, 0.02 * peri, True)

                # If we found 4 corners, use perspective transform
                if len(approx) == 4 and deskew:
                    pts = approx.reshape(4, 2)
                    # Order points: TL, TR, BR, BL
                    rect = np.zeros((4, 2), dtype="float32")
                    s = pts.sum(axis=1)
                    rect[0] = pts[np.argmin(s)]
                    rect[2] = pts[np.argmax(s)]
                    diff = np.diff(pts, axis=1)
                    rect[1] = pts[np.argmin(diff)]
                    rect[3] = pts[np.argmax(diff)]

                    (tl, tr, br, bl) = rect
                    widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
                    widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
                    maxWidth = max(int(widthA), int(widthB))
                    heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
                    heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
                    maxHeight = max(int(heightA), int(heightB))

                    dst = np.array([
                        [0, 0],
                        [maxWidth - 1, 0],
                        [maxWidth - 1, maxHeight - 1],
                        [0, maxHeight - 1]], dtype="float32")

                    M = cv2.getPerspectiveTransform(rect, dst)
                    processed = cv2.warpPerspective(processed, M, (maxWidth, maxHeight), 
                                                 borderMode=cv2.BORDER_CONSTANT, 
                                                 borderValue=(255, 255, 255))
                    
                    # Add a tiny inset (2 pixels) to remove any remaining edge artifacts
                    inset = 2
                    if maxWidth > inset*2 and maxHeight > inset*2:
                        processed = processed[inset:maxHeight-inset, inset:maxWidth-inset]
                else:
                    # Fallback to simple crop if perspective is not possible
                    if auto_crop:
                        x, y, cw, ch = cv2.boundingRect(c)
                        if cw > 100 and ch > 100:
                            processed = processed[y:y+ch, x:x+cw]
                            # Fill background of non-paper area with white (optional but good)
                            # For simplicity in fallback, we just crop
                            
                # Final rotation if deskew was requested but perspective transform was not used
                # (handled above in approx check)

        # Step 4: Detect if the page is Monochrome or Color (Optimized)
        h, w = processed.shape[:2]
        small = cv2.resize(processed, (0, 0), fx=0.25, fy=0.25)
        hsv_small = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        avg_saturation = np.mean(hsv_small[:, :, 1])
        # Increased threshold to be more inclusive of "mostly black" pages
        is_monochrome = avg_saturation < 10.0

        # Shadow Removal / Illumination Correction (Optimized & Fast)
        sigma = 25 if is_monochrome else 60
        bg_small = cv2.GaussianBlur(small, (0, 0), sigma)
        bg_img = cv2.resize(bg_small, (w, h))
        bg_img[bg_img == 0] = 1
        
        if is_monochrome:
            processed = cv2.divide(processed, bg_img, scale=255)
            # Contrast Boost for text
            processed = cv2.convertScaleAbs(processed, alpha=1.05, beta=0)
        else:
            # Stronger blend for color pages to remove more shadows
            normalized = cv2.divide(processed, bg_img, scale=255)
            processed = cv2.addWeighted(processed, 0.4, normalized, 0.6, 0)

        # White Level Correction
        img_gray = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
        # Tightened white levels even for color pages
        p_val = np.percentile(img_gray, 85 if is_monochrome else 95)

        if p_val > 0 and p_val < 255:
            f = 255.0 / p_val
            processed = (processed.astype(np.float32) * f)
            processed = np.clip(processed, 0, 255).astype(np.uint8)

        # Save as temporary png for preview and PDF
        out_path = image_path.replace(".pnm", ".png")
        cv2.imwrite(out_path, processed)
        return out_path

    @staticmethod
    def get_preview_image(image_path):
        """Returns a smaller version for preview if needed, or just the processed image path."""
        # For now, just return the processed path
        return image_path.replace(".pnm", ".png")
