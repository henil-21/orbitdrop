import os
import time

import cv2
import numpy as np
from pyzbar.pyzbar import ZBarSymbol, decode as zbar_decode

from protocol import parse_packet, reassemble_file


def run_receiver(output_dir: str = "received_files"):
    cap = cv2.VideoCapture(0, cv2.CAP_AVFOUNDATION)
    if not cap.isOpened():
        cap = cv2.VideoCapture(1, cv2.CAP_AVFOUNDATION)
    if not cap.isOpened():
        print("Error: Could not open camera.")
        return

    meta = None
    received_chunks: dict[int, str] = {}
    start_time = None
    bytes_received = 0
    transfer_done = False
    status_msg = "Point camera at 4x QR grid..."

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        if not transfer_done:
            results = zbar_decode(gray, symbols=[ZBarSymbol.QRCODE])
            for obj in results:
                text = obj.data.decode("utf-8", errors="ignore")
                parsed = parse_packet(text)
                if not parsed:
                    continue

                if parsed["type"] == "META":
                    if meta is None or meta["file_id"] != parsed["file_id"]:
                        meta = parsed
                        received_chunks.clear()
                        start_time = time.time()
                        bytes_received = 0
                        status_msg = f"Receiving: {meta['filename']} ({meta['total_packets']} pkts)"
                elif parsed["type"] == "DATA" and meta and parsed["file_id"] == meta["file_id"]:
                    idx = parsed["index"]
                    if idx not in received_chunks:
                        received_chunks[idx] = parsed["payload"]
                        bytes_received += len(parsed["payload"]) * 3 // 4
                        if len(received_chunks) == meta["total_packets"]:
                            ok, out_path, msg = reassemble_file(meta, received_chunks, output_dir)
                            status_msg = msg
                            transfer_done = True
                            print(msg)

        progress = 0.0
        speed_kbps = 0.0
        eta_sec = 0.0
        if meta and meta["total_packets"] > 0:
            progress = (len(received_chunks) / meta["total_packets"]) * 100.0
            elapsed = max(0.01, time.time() - start_time) if start_time else 0.01
            speed_kbps = (bytes_received / 1024.0) / elapsed
            if speed_kbps > 0 and not transfer_done:
                remaining_kb = max(0.0, (meta["file_size"] - bytes_received) / 1024.0)
                eta_sec = remaining_kb / speed_kbps

        h, w = frame.shape[:2]
        hud = np.full((80, w, 3), (20, 20, 20), dtype=np.uint8)
        color = (100, 240, 140) if transfer_done else (255, 220, 120)
        cv2.putText(hud, status_msg[:90], (16, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.58, color, 1, cv2.LINE_AA)
        stats = f"Progress: {progress:5.1f}%  |  Speed: {speed_kbps:.2f} KB/s  |  ETA: {eta_sec:.1f}s  |  [R] Reset  [Q] Quit"
        cv2.putText(hud, stats, (16, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (230, 230, 230), 1, cv2.LINE_AA)

        cv2.imshow("OrbitDrop 4x Receiver", np.vstack([frame, hud]))

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q") or key == 27:
            break
        elif key == ord("r"):
            meta = None
            received_chunks.clear()
            start_time = None
            bytes_received = 0
            transfer_done = False
            status_msg = "Reset. Point camera at 4x QR grid..."

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    os.makedirs("received_files", exist_ok=True)
    run_receiver()