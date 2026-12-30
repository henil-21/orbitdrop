import os
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog

import customtkinter as ctk
import cv2
import numpy as np
import qrcode
from PIL import Image
from pyzbar.pyzbar import ZBarSymbol, decode as zbar_decode

from protocol import encode_file_to_packets, parse_packet, reassemble_file

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

TILE_SIZE = 220
PAD = 10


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


def decode_quadrant(img: np.ndarray):
    return zbar_decode(img, symbols=[ZBarSymbol.QRCODE])


class OrbitDropApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("OrbitDrop")
        self.geometry("1260x740")
        self.minsize(1160, 680)

        self.sending = False
        self.receiving = False
        self.send_paused = False
        self.selected_file = None
        self.cap = None
        self.recv_reset_flag = False

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(14, 6))

        ctk.CTkLabel(
            header,
            text="OrbitDrop",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(side="left")

        ctk.CTkLabel(
            header,
            text="Offline Optical File Transfer",
            font=ctk.CTkFont(size=12),
            text_color="#8e95a2",
        ).pack(side="right", pady=(6, 0))

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=16, pady=(4, 16))
        main.grid_columnconfigure(0, weight=1)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        self.send_panel = ctk.CTkFrame(main, corner_radius=14, fg_color="#17191f")
        self.send_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.recv_panel = ctk.CTkFrame(main, corner_radius=14, fg_color="#17191f")
        self.recv_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        self._build_send_panel()
        self._build_recv_panel()

    def _build_send_panel(self):
        title_row = ctk.CTkFrame(self.send_panel, fg_color="transparent")
        title_row.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(title_row, text="SEND", font=ctk.CTkFont(size=14, weight="bold"), text_color="#60a5fa").pack(side="left")
        self.send_status = ctk.CTkLabel(title_row, text="Ready", text_color="#9ca3af", font=ctk.CTkFont(size=12))
        self.send_status.pack(side="right")

        controls = ctk.CTkFrame(self.send_panel, fg_color="#1e212a", corner_radius=10)
        controls.pack(fill="x", padx=14, pady=(0, 8))

        self.pick_btn = ctk.CTkButton(controls, text="Choose File", width=110, command=self._choose_file)
        self.pick_btn.pack(side="left", padx=10, pady=10)

        self.file_label = ctk.CTkLabel(controls, text="No file selected", text_color="#a0a7b4", anchor="w")
        self.file_label.pack(side="left", fill="x", expand=True, padx=4)

        self.fps_var = tk.IntVar(value=5)
        fps_controls = ctk.CTkFrame(controls, fg_color="transparent")
        fps_controls.pack(side="right", padx=10)

        self.fps_minus_btn = ctk.CTkButton(
            fps_controls,
            text="-",
            width=28,
            height=28,
            fg_color="#333742",
            hover_color="#404554",
            command=lambda: self._adjust_fps(-1),
        )
        self.fps_minus_btn.pack(side="left")

        self.fps_label = ctk.CTkLabel(fps_controls, text="5 FPS", width=48)
        self.fps_label.pack(side="left", padx=4)

        self.fps_plus_btn = ctk.CTkButton(
            fps_controls,
            text="+",
            width=28,
            height=28,
            fg_color="#333742",
            hover_color="#404554",
            command=lambda: self._adjust_fps(1),
        )
        self.fps_plus_btn.pack(side="left")

        action_row = ctk.CTkFrame(self.send_panel, fg_color="transparent")
        action_row.pack(fill="x", padx=14, pady=(0, 4))

        self.start_send_btn = ctk.CTkButton(
            action_row,
            text="Start Sending",
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=self._toggle_send,
        )
        self.start_send_btn.pack(side="left", padx=(0, 8))

        self.pause_send_btn = ctk.CTkButton(
            action_row,
            text="Pause",
            width=84,
            fg_color="#333742",
            hover_color="#404554",
            state="disabled",
            command=self._toggle_pause,
        )
        self.pause_send_btn.pack(side="left")

        ctk.CTkLabel(
            self.send_panel,
            text="Recommended: 5–8 FPS for best reliability (use + if decode stays < 80 ms & 4 QR)",
            text_color="#9ca3af",
            font=ctk.CTkFont(size=11),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 8))

        qr_box_size = TILE_SIZE * 2 + PAD * 3
        self.qr_frame = ctk.CTkFrame(self.send_panel, fg_color="#ffffff", corner_radius=12)
        self.qr_frame.pack(expand=True, pady=(0, 14))

        self.qr_label = ctk.CTkLabel(
            self.qr_frame,
            text="Select a file and click Start Sending",
            text_color="#4b5563",
            width=qr_box_size,
            height=qr_box_size,
        )
        self.qr_label.pack(padx=6, pady=6)

    def _build_recv_panel(self):
        title_row = ctk.CTkFrame(self.recv_panel, fg_color="transparent")
        title_row.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(title_row, text="RECEIVE", font=ctk.CTkFont(size=14, weight="bold"), text_color="#4ade80").pack(side="left")
        self.recv_status = ctk.CTkLabel(title_row, text="Camera stopped", text_color="#9ca3af", font=ctk.CTkFont(size=12))
        self.recv_status.pack(side="right")

        top_bar = ctk.CTkFrame(self.recv_panel, fg_color="#1e212a", corner_radius=10)
        top_bar.pack(fill="x", padx=14, pady=(0, 10))

        self.start_recv_btn = ctk.CTkButton(
            top_bar,
            text="Start Camera",
            fg_color="#16a34a",
            hover_color="#15803d",
            command=self._toggle_receive,
        )
        self.start_recv_btn.pack(side="left", padx=10, pady=10)

        self.reset_recv_btn = ctk.CTkButton(
            top_bar,
            text="Reset",
            width=76,
            fg_color="#333742",
            hover_color="#404554",
            command=self._reset_receive,
        )
        self.reset_recv_btn.pack(side="left", padx=(0, 10))

        self.cam_label = ctk.CTkLabel(
            self.recv_panel,
            text="Click Start Camera to scan a 4x QR grid",
            text_color="#6b7280",
            fg_color="#111318",
            corner_radius=12,
            width=560,
            height=340,
        )
        self.cam_label.pack(expand=True, padx=14, pady=4)

        self.progress_bar = ctk.CTkProgressBar(self.recv_panel, height=12, corner_radius=6)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=16, pady=(10, 6))

        metrics = ctk.CTkFrame(self.recv_panel, fg_color="#1e212a", corner_radius=10)
        metrics.pack(fill="x", padx=14, pady=(0, 14))

        self.metric_progress = ctk.CTkLabel(metrics, text="Progress: 0.0%", font=ctk.CTkFont(size=12, weight="bold"))
        self.metric_progress.pack(side="left", padx=12, pady=10)

        self.metric_speed = ctk.CTkLabel(metrics, text="Speed: 0.00 KB/s", font=ctk.CTkFont(size=12, weight="bold"))
        self.metric_speed.pack(side="left", padx=12, pady=10)

        self.metric_eta = ctk.CTkLabel(metrics, text="ETA: --", font=ctk.CTkFont(size=12))
        self.metric_eta.pack(side="left", padx=12, pady=10)

        self.metric_decode = ctk.CTkLabel(metrics, text="Decode: -- ms (0 QR)", text_color="#9ca3af", font=ctk.CTkFont(size=11))
        self.metric_decode.pack(side="right", padx=12, pady=10)

    def _choose_file(self):
        path = filedialog.askopenfilename(title="Select file to send via OrbitDrop")
        if path:
            self.selected_file = path
            size_kb = os.path.getsize(path) / 1024.0
            self.file_label.configure(text=f"{os.path.basename(path)} ({size_kb:.1f} KB)", text_color="#f3f4f6")
            self.send_status.configure(text="File ready", text_color="#d1d5db")

    def _adjust_fps(self, delta: int):
        new_fps = max(1, min(20, int(self.fps_var.get()) + delta))
        self.fps_var.set(new_fps)
        self.fps_label.configure(text=f"{new_fps} FPS")

    def _toggle_pause(self):
        self.send_paused = not self.send_paused
        self.pause_send_btn.configure(text="Resume" if self.send_paused else "Pause")

    def _toggle_send(self):
        if self.sending:
            self.sending = False
            self.send_paused = False
            self.start_send_btn.configure(text="Start Sending", fg_color="#2563eb", hover_color="#1d4ed8")
            self.pause_send_btn.configure(state="disabled", text="Pause")
            self.send_status.configure(text="Stopped", text_color="#9ca3af")
            self.qr_label.configure(image=None, text="Select a file and click Start Sending")
            self.qr_label.image = None
            return

        if not self.selected_file:
            self.send_status.configure(text="Pick a file first", text_color="#f87171")
            return

        self.sending = True
        self.send_paused = False
        self.start_send_btn.configure(text="Stop Sending", fg_color="#dc2626", hover_color="#b91c1c")
        self.pause_send_btn.configure(state="normal")
        self.send_status.configure(text="Preparing 4x QR...", text_color="#9ca3af")
        threading.Thread(target=self._send_loop, args=(self.selected_file,), daemon=True).start()

    def _send_loop(self, file_path: str):
        packets = encode_file_to_packets(file_path, chunk_size=750)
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
        canvas_h = TILE_SIZE * 2 + PAD * 3
        positions = [
            (PAD, PAD),
            (PAD * 2 + TILE_SIZE, PAD),
            (PAD, PAD * 2 + TILE_SIZE),
            (PAD * 2 + TILE_SIZE, PAD * 2 + TILE_SIZE),
        ]

        batch_pos = 0
        loop_num = 1
        last_step = time.time()

        while self.sending:
            fps = max(1, int(self.fps_var.get()))
            now = time.time()
            if not self.send_paused and (now - last_step) >= (1.0 / fps):
                batch_pos += 1
                if batch_pos >= len(batches):
                    batch_pos = 0
                    loop_num += 1
                last_step = now

            group = batches[batch_pos]
            canvas = np.full((canvas_h, canvas_w, 3), 255, dtype=np.uint8)
            for (x, y), pkt_idx in zip(positions, group):
                canvas[y : y + TILE_SIZE, x : x + TILE_SIZE] = qr_frames[pkt_idx]

            rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(canvas_w, canvas_h))

            status = f"Batch {batch_pos + 1}/{len(batches)} • Loop #{loop_num} • {fps} FPS"
            self.after(0, self._update_send_frame, ctk_img, status)
            time.sleep(0.015)

    def _update_send_frame(self, ctk_img, status: str):
        if self.sending:
            self.qr_label.configure(image=ctk_img, text="")
            self.qr_label.image = ctk_img
            self.send_status.configure(text=status, text_color="#d1d5db")

    def _toggle_receive(self):
        if self.receiving:
            self.receiving = False
            self.start_recv_btn.configure(text="Start Camera", fg_color="#16a34a", hover_color="#15803d")
            self.recv_status.configure(text="Camera stopped", text_color="#9ca3af")
            self.cam_label.configure(image=None, text="Click Start Camera to scan a 4x QR grid")
            self.cam_label.image = None
            return

        self.receiving = True
        self.start_recv_btn.configure(text="Stop Camera", fg_color="#dc2626", hover_color="#b91c1c")
        self.recv_status.configure(text="Point camera at 4x QR grid...", text_color="#fcd34d")
        threading.Thread(target=self._receive_loop, daemon=True).start()

    def _reset_receive(self):
        self.recv_reset_flag = True

    def _receive_loop(self, output_dir: str = "received_files"):
        os.makedirs(output_dir, exist_ok=True)
        cap = cv2.VideoCapture(0, cv2.CAP_AVFOUNDATION)
        if not cap.isOpened():
            cap = cv2.VideoCapture(1, cv2.CAP_AVFOUNDATION)
        if not cap.isOpened():
            self.after(0, lambda: self.recv_status.configure(text="Could not open camera", text_color="#f87171"))
            self.receiving = False
            return
        self.cap = cap

        meta = None
        received_chunks: dict[int, str] = {}
        start_time = None
        bytes_received = 0
        transfer_done = False
        status_msg = "Point camera at 4x QR grid..."
        decode_ms = 0.0
        found_count = 0

        with ThreadPoolExecutor(max_workers=4) as executor:
            while self.receiving:
                if self.recv_reset_flag:
                    self.recv_reset_flag = False
                    meta = None
                    received_chunks.clear()
                    start_time = None
                    bytes_received = 0
                    transfer_done = False
                    status_msg = "Reset. Point camera at 4x QR grid..."

                ret, frame = cap.read()
                if not ret:
                    continue

                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                h, w = gray.shape[:2]
                my, mx = h // 2, w // 2
                pad_y, pad_x = int(h * 0.08), int(w * 0.08)

                if not transfer_done:
                    t0 = time.time()
                    quads = [
                        gray[0 : my + pad_y, 0 : mx + pad_x],
                        gray[0 : my + pad_y, mx - pad_x : w],
                        gray[my - pad_y : h, 0 : mx + pad_x],
                        gray[my - pad_y : h, mx - pad_x : w],
                    ]
                    results = []
                    for res in executor.map(decode_quadrant, quads):
                        results.extend(res)
                    decode_ms = (time.time() - t0) * 1000.0
                    found_count = len(results)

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
                                status_msg = f"Receiving {meta['filename']} ({meta['total_packets']} pkts)"
                        elif parsed["type"] == "DATA" and meta and parsed["file_id"] == meta["file_id"]:
                            idx = parsed["index"]
                            if idx not in received_chunks:
                                received_chunks[idx] = parsed["payload"]
                                bytes_received += len(parsed["payload"]) * 3 // 4
                                if len(received_chunks) == meta["total_packets"]:
                                    ok, out_path, msg = reassemble_file(meta, received_chunks, output_dir)
                                    status_msg = msg
                                    transfer_done = True

                progress = 0.0
                speed_kbps = 0.0
                eta_text = "--"
                if meta and meta["total_packets"] > 0:
                    progress = len(received_chunks) / meta["total_packets"]
                    elapsed = max(0.01, time.time() - start_time) if start_time else 0.01
                    speed_kbps = (bytes_received / 1024.0) / elapsed
                    if speed_kbps > 0 and not transfer_done:
                        remaining_kb = max(0.0, (meta["file_size"] - bytes_received) / 1024.0)
                        eta_text = f"{remaining_kb / speed_kbps:.1f}s"
                    elif transfer_done:
                        eta_text = "Done"

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                pil_cam = Image.fromarray(rgb)
                ctk_cam = ctk.CTkImage(light_image=pil_cam, dark_image=pil_cam, size=(560, 340))

                self.after(
                    0,
                    self._update_recv_ui,
                    ctk_cam,
                    status_msg,
                    progress,
                    speed_kbps,
                    eta_text,
                    decode_ms,
                    found_count,
                    transfer_done,
                )

        cap.release()
        self.cap = None

    def _update_recv_ui(self, ctk_cam, status_msg, progress, speed_kbps, eta_text, decode_ms, found_count, done):
        if not self.receiving:
            return
        self.cam_label.configure(image=ctk_cam, text="")
        self.cam_label.image = ctk_cam
        self.progress_bar.set(progress)
        self.metric_progress.configure(text=f"Progress: {progress * 100:5.1f}%")
        self.metric_speed.configure(text=f"Speed: {speed_kbps:.2f} KB/s")
        self.metric_eta.configure(text=f"ETA: {eta_text}")
        self.metric_decode.configure(text=f"Decode: {decode_ms:.0f} ms ({found_count} QR)")
        self.recv_status.configure(text=status_msg, text_color="#4ade80" if done else "#fcd34d")

    def _on_close(self):
        self.sending = False
        self.receiving = False
        if self.cap is not None:
            self.cap.release()
        self.destroy()


if __name__ == "__main__":
    app = OrbitDropApp()
    app.mainloop()