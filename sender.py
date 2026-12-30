import sys
import time

import cv2
import numpy as np
import qrcode
from PIL import Image

from protocol import encode_file_to_packets

TILE_SIZE = 340
PAD = 18
DEFAULT_FPS = 5


def generate_qr_bgr(data: str, size: int) -> np.ndarray:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=6,
        border=2,
    )
    qr.add_data(data)
    qr.make(fit=True)
    pil_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    pil_img = pil_img.resize((size, size), Image.NEAREST)
    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)


def run_sender(file_path: str, fps: int = DEFAULT_FPS):
    packets = encode_file_to_packets(file_path, chunk_size=750)
    filename = packets[0].split("|", 5)[5]

    qr_frames = [generate_qr_bgr(pkt, TILE_SIZE) for pkt in packets]

    data_indices = list(range(1, len(qr_frames)))
    batches = []
    for i in range(0, len(data_indices), 4):
        group = data_indices[i : i + 4]
        while len(group) < 4:
            group.append(0)
        if (i // 4) % 3 == 0:
            batches.append([0] + data_indices[i : i + 3] + [0] * max(0, 3 - len(data_indices[i : i + 3])))
        batches.append(group)

    canvas_w = TILE_SIZE * 2 + PAD * 3
    canvas_h = TILE_SIZE * 2 + PAD * 3 + 48
    cv2.namedWindow("OrbitDrop 4x Sender", cv2.WINDOW_AUTOSIZE)

    batch_pos = 0
    loop_num = 1
    paused = False
    last_step = time.time()

    while True:
        now = time.time()
        if not paused and (now - last_step) >= (1.0 / max(1, fps)):
            batch_pos += 1
            if batch_pos >= len(batches):
                batch_pos = 0
                loop_num += 1
            last_step = now

        group = batches[batch_pos]
        canvas = np.full((canvas_h, canvas_w, 3), 255, dtype=np.uint8)

        positions = [
            (PAD, PAD),
            (PAD * 2 + TILE_SIZE, PAD),
            (PAD, PAD * 2 + TILE_SIZE),
            (PAD * 2 + TILE_SIZE, PAD * 2 + TILE_SIZE),
        ]
        for (x, y), pkt_idx in zip(positions, group):
            canvas[y : y + TILE_SIZE, x : x + TILE_SIZE] = qr_frames[pkt_idx]

        status = f"4x QR  |  {filename}  |  Batch {batch_pos + 1}/{len(batches)}  |  Loop #{loop_num}  |  {fps} FPS"
        cv2.putText(canvas, status, (PAD, canvas_h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 2, cv2.LINE_AA)

        cv2.imshow("OrbitDrop 4x Sender", canvas)
        key = cv2.waitKey(10) & 0xFF
        if key == ord("q") or key == 27:
            break
        elif key == ord(" "):
            paused = not paused
        elif key in (ord("+"), ord("=")):
            fps = min(30, fps + 1)
        elif key == ord("-"):
            fps = max(1, fps - 1)

    cv2.destroyAllWindows()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 sender.py <path_to_file>")
        sys.exit(1)
    run_sender(sys.argv[1])