# OrbitDrop

**Offline Optical File Transfer** — Send and receive files between devices using animated 2×2 grayscale QR grids and parallel camera decoding. No internet, Wi-Fi, Bluetooth, or browser required.

---

## Features

- **Dual Side-by-Side Desktop UI:** Built with CustomTkinter — view both **Send** and **Receive** panels simultaneously.
- **4× Parallel QR Grid:** Displays 4 QR codes simultaneously per frame (`750` chars/chunk).
- **4-Quadrant Parallel Decoding:** Uses `ThreadPoolExecutor` with `ZBarSymbol.QRCODE` filtering on native camera resolution (~8 KB/s measured on MacBook Pro M4 + iPhone Continuity Camera).
- **Packet Integrity Verification:**
  - `META` packets include file ID, total packet count, file size, filename, and **SHA-256** hash.
  - `DATA` packets include per-chunk **CRC32** checksums.
- **Live Controls & Telemetry:** Real-time `-` / `+` FPS controls, Pause/Resume, progress bar, speed (KB/s), ETA, and decode latency (ms & QR count).

---

## Requirements

- Python 3.10+
- `zbar` system library (required by `pyzbar`):
  - **macOS:** `brew install zbar`
  - **Ubuntu / Debian:** `sudo apt-get install libzbar0`
  - **Windows:** Bundled automatically with the `pyzbar` wheel.

---

## Quick Start

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/henil-21/orbit-drop.git](https://github.com/henil-21/orbit-drop.git)
   cd orbit-drop
   ```

2. **Create a virtual environment and install dependencies:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Run OrbitDrop:**
   - **macOS:**
     ```bash
     DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix zbar)/lib" python3 app.py
     ```
   - **Windows / Linux:**
     ```bash
     python3 app.py
     ```

> **Note:** On macOS, make sure Camera permission is enabled for Terminal / VS Code under **System Settings → Privacy & Security → Camera**.

---

## How to Use

1. **Send Panel (Left):**
   - Click **Choose File** and select a file (e.g., `demo.txt`).
   - Adjust speed with **`-` / `+`** (Recommended: **5–8 FPS**; raise FPS if decode time stays `< 80 ms` with `4 QR` detected).
   - Click **Start Sending**.
2. **Receive Panel (Right):**
   - Click **Start Camera**.
   - Point the camera straight at the 2×2 QR grid (keep screen brightness around **65–75%** to avoid glare).
   - Wait for progress to reach **100%** and the status to turn green with `Verified! Saved to received_files/received_<filename>`.
3. **Verify Integrity (Optional):**
   ```bash
   shasum -a 256 <original_file> received_files/received_<original_file>
   ```

---

## Project Structure

```text
orbit-drop/
├── app.py             # CustomTkinter dual-view desktop app (Send & Receive)
├── protocol.py        # File chunking, Base64, CRC32 & SHA-256 verification
├── requirements.txt   # Python dependencies
├── .gitignore
└── README.md
```

---
